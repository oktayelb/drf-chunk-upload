import io
import stat
import tempfile
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase, override_settings
from rest_framework.exceptions import NotFound

from drf_chunk_upload import temp_storage
from drf_chunk_upload.exceptions import OffsetConflict, UploadInUse
from tests.temporary_directories import TemporaryDirectoriesMixin

TOTAL_SIZE = 1_000_000


def append_bytes(temp_id, content, offset, total_size=TOTAL_SIZE):
    return temp_storage.append_chunk(
        temp_id, io.BytesIO(content), offset, len(content), total_size
    )


class InterruptedStream:
    def __init__(self, received):
        self.received = io.BytesIO(received)

    def read(self, size):
        block = self.received.read(size)
        if not block:
            raise ConnectionResetError("The client disconnected.")
        return block


class RecordingStream:
    def __init__(self, content):
        self.content = io.BytesIO(content)
        self.requested_sizes = []

    def read(self, size=-1):
        self.requested_sizes.append(size)
        return self.content.read(size)


class TempDirectoryTests(TemporaryDirectoriesMixin, SimpleTestCase):
    def test_temp_file_is_created_empty_in_the_configured_directory(self):
        temp_id = temp_storage.create_temp_file()

        self.assertEqual(
            list(self.upload_directory.iterdir()),
            [self.upload_directory / temp_id],
        )
        self.assertEqual(temp_storage.get_current_size(temp_id), 0)

    def test_directory_is_created_private(self):
        temp_storage.create_temp_file()

        mode = stat.S_IMODE(self.upload_directory.stat().st_mode)
        self.assertEqual(mode, 0o700)

    def test_setting_is_read_at_call_time(self):
        other_directory = self.upload_directory.parent / "other"

        with override_settings(CHUNK_UPLOAD_TEMP_DIR=str(other_directory)):
            temp_id = temp_storage.create_temp_file()

        self.assertTrue((other_directory / temp_id).exists())
        self.assertFalse(self.upload_directory.exists())

    def test_default_directory_is_used_without_the_setting(self):
        with override_settings():
            del settings.CHUNK_UPLOAD_TEMP_DIR
            directory = temp_storage.get_temp_directory()

        self.assertEqual(
            directory, Path(tempfile.gettempdir()) / "drf_chunk_upload"
        )


class AppendChunkTests(TemporaryDirectoriesMixin, SimpleTestCase):
    def setUp(self):
        super().setUp()
        self.temp_id = temp_storage.create_temp_file()

    def append(self, content, offset):
        return append_bytes(self.temp_id, content, offset)

    def read_temp_file(self):
        return temp_storage.get_temp_path(self.temp_id).read_bytes()

    def test_append_returns_the_new_offset(self):
        new_offset = self.append(b"hello", 0)

        self.assertEqual(new_offset, 5)
        self.assertEqual(self.read_temp_file(), b"hello")

    def test_resume_continues_from_the_current_size(self):
        self.append(b"hello", 0)

        new_offset = self.append(b" world", temp_storage.get_current_size(self.temp_id))

        self.assertEqual(new_offset, 11)
        self.assertEqual(self.read_temp_file(), b"hello world")

    def test_large_chunk_is_read_in_blocks(self):
        content = b"0123456789" * temp_storage.BLOCK_SIZE
        stream = RecordingStream(content)

        new_offset = temp_storage.append_chunk(
            self.temp_id, stream, 0, len(content), TOTAL_SIZE
        )

        self.assertEqual(new_offset, len(content))
        self.assertEqual(self.read_temp_file(), content)
        self.assertEqual(set(stream.requested_sizes), {temp_storage.BLOCK_SIZE})

    def test_offset_mismatch_writes_nothing(self):
        self.append(b"hello", 0)

        for wrong_offset in [0, 4, 6]:
            with self.subTest(wrong_offset=wrong_offset):
                with self.assertRaises(OffsetConflict) as caught:
                    self.append(b"wrong", wrong_offset)

                self.assertEqual(caught.exception.detail["offset"], 5)
                self.assertEqual(self.read_temp_file(), b"hello")

    def test_interrupted_stream_keeps_received_bytes_and_can_resume(self):
        received = b"a" * (temp_storage.BLOCK_SIZE + 10)

        with self.assertRaises(ConnectionResetError):
            temp_storage.append_chunk(
                self.temp_id,
                InterruptedStream(received),
                0,
                len(received) + 3,
                TOTAL_SIZE,
            )

        self.assertEqual(temp_storage.get_current_size(self.temp_id), len(received))
        self.append(b"end", len(received))
        self.assertEqual(self.read_temp_file(), received + b"end")

    def test_locked_upload_is_refused_until_released(self):
        with temp_storage.open_locked(self.temp_id):
            with self.assertRaises(UploadInUse):
                self.append(b"hello", 0)
            self.assertEqual(self.read_temp_file(), b"")

        self.assertEqual(self.append(b"hello", 0), 5)

    def test_missing_file_is_not_created(self):
        temp_storage.delete_temp_file(self.temp_id)

        with self.assertRaises(NotFound):
            self.append(b"hello", 0)

        self.assertFalse(temp_storage.get_temp_path(self.temp_id).exists())


class AssembledFileTests(TemporaryDirectoriesMixin, SimpleTestCase):
    def setUp(self):
        super().setUp()
        self.temp_id = temp_storage.create_temp_file()
        append_bytes(self.temp_id, b"hello ", 0)
        append_bytes(self.temp_id, b"world", 6)

    def test_assembled_file_has_contents_name_size_and_path(self):
        with temp_storage.open_assembled_file(
            self.temp_id, "notes.txt", 11
        ) as assembled:
            self.assertEqual(assembled.read(), b"hello world")
            self.assertEqual(assembled.name, "notes.txt")
            self.assertEqual(assembled.size, 11)
            self.assertEqual(
                assembled.temporary_file_path(),
                str(self.upload_directory / self.temp_id),
            )

    def test_content_type_is_guessed_from_the_name(self):
        expected_content_types = {
            "notes.txt": "text/plain",
            "archive.tar.gz": "application/octet-stream",
            "unknown": "application/octet-stream",
        }
        for filename, content_type in expected_content_types.items():
            with self.subTest(filename=filename):
                with temp_storage.open_assembled_file(
                    self.temp_id, filename, 11
                ) as assembled:
                    self.assertEqual(assembled.content_type, content_type)

    def test_upload_is_locked_while_the_assembled_file_is_open(self):
        with temp_storage.open_assembled_file(self.temp_id, "notes.txt", 11):
            with self.assertRaises(UploadInUse):
                append_bytes(self.temp_id, b"!", 11)

    def test_upload_stays_locked_when_the_assembled_file_is_closed_early(self):
        with temp_storage.open_assembled_file(
            self.temp_id, "notes.txt", 11
        ) as assembled:
            assembled.close()
            with self.assertRaises(UploadInUse):
                append_bytes(self.temp_id, b"!", 11)

    def test_missing_file_cannot_be_opened(self):
        temp_storage.delete_temp_file(self.temp_id)

        with self.assertRaises(NotFound):
            with temp_storage.open_assembled_file(self.temp_id, "notes.txt", 11):
                pass


class DeleteTempFileTests(TemporaryDirectoriesMixin, SimpleTestCase):
    def test_delete_removes_the_file_and_tolerates_a_missing_one(self):
        temp_id = temp_storage.create_temp_file()

        temp_storage.delete_temp_file(temp_id)
        self.assertFalse(temp_storage.get_temp_path(temp_id).exists())

        temp_storage.delete_temp_file(temp_id)

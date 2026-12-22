from django.contrib.auth.models import User

from django_batch_upload import temp_storage
from django_batch_upload.upload_id import read_upload_id
from tests.upload_api import UploadAPITestCase


class UploadChunkTests(UploadAPITestCase):
    def setUp(self):
        super().setUp()
        self.upload_id = self.start_and_get_id()
        self.temp_path = self.get_temp_path(self.upload_id)

    def test_chunks_are_appended_in_order(self):
        chunks = [b"a" * (temp_storage.BLOCK_SIZE + 1), b"\x00\xff\r\n", b"end"]
        offset = 0

        for chunk in chunks:
            response = self.send_chunk(self.upload_id, chunk, offset)
            offset += len(chunk)

            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.data, {"offset": offset})

        self.assertEqual(self.temp_path.read_bytes(), b"".join(chunks))

    def test_mismatch_writes_nothing_and_its_offset_allows_resuming(self):
        self.send_chunk(self.upload_id, b"hello", 0)

        conflict = self.send_chunk(self.upload_id, b"wrong", 0)

        self.assertEqual(conflict.status_code, 409)
        self.assertEqual(conflict.data["offset"], 5)
        self.assertIn("detail", conflict.data)
        self.assertEqual(self.temp_path.read_bytes(), b"hello")

        resumed = self.send_chunk(self.upload_id, b" world", conflict.data["offset"])

        self.assertEqual(resumed.status_code, 200)
        self.assertEqual(self.temp_path.read_bytes(), b"hello world")

    def test_invalid_offset_header_is_refused(self):
        for offset in ["", "abc", "1.5", "-1"]:
            with self.subTest(offset=offset):
                response = self.send_chunk(self.upload_id, b"hello", offset)

                self.assertEqual(response.status_code, 400)
                self.assertEqual(self.temp_path.read_bytes(), b"")

    def test_missing_offset_header_is_refused(self):
        response = self.client.put(
            self.get_url("upload-chunk", upload_id=self.upload_id),
            b"hello",
            content_type="application/octet-stream",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.temp_path.read_bytes(), b"")

    def test_empty_body_reports_the_offset(self):
        self.send_chunk(self.upload_id, b"hello", 0)

        matching = self.send_chunk(self.upload_id, b"", 5, CONTENT_LENGTH="0")
        mismatching = self.send_chunk(self.upload_id, b"", 0, CONTENT_LENGTH="0")

        self.assertEqual(matching.status_code, 200)
        self.assertEqual(matching.data, {"offset": 5})
        self.assertEqual(mismatching.status_code, 409)
        self.assertEqual(mismatching.data["offset"], 5)
        self.assertEqual(self.temp_path.read_bytes(), b"hello")

    def test_missing_content_length_is_refused(self):
        response = self.send_chunk(self.upload_id, b"hello", 0, CONTENT_LENGTH="")

        self.assertEqual(response.status_code, 411)
        self.assertEqual(self.temp_path.read_bytes(), b"")

    def test_wrong_content_type_is_refused(self):
        for content_type in ["application/json", "multipart/form-data; boundary=x"]:
            with self.subTest(content_type=content_type):
                response = self.client.put(
                    self.get_url("upload-chunk", upload_id=self.upload_id),
                    b"{}",
                    content_type=content_type,
                    HTTP_UPLOAD_OFFSET="0",
                )

                self.assertEqual(response.status_code, 415)
                self.assertEqual(self.temp_path.read_bytes(), b"")

    def test_locked_upload_is_refused(self):
        with temp_storage.open_locked(self.temp_path.name):
            response = self.send_chunk(self.upload_id, b"hello", 0)

        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.temp_path.read_bytes(), b"")

    def test_missing_temp_file_is_not_found(self):
        self.temp_path.unlink()

        response = self.send_chunk(self.upload_id, b"hello", 0)

        self.assertEqual(response.status_code, 404)
        self.assertFalse(self.temp_path.exists())


class DeclaredSizeTests(UploadAPITestCase):
    def setUp(self):
        super().setUp()
        self.upload_id = self.upload(b"hello", size=8)
        self.temp_path = self.get_temp_path(self.upload_id)

    def test_chunk_past_the_declared_size_is_refused(self):
        response = self.send_chunk(self.upload_id, b"four", 5)

        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.temp_path.read_bytes(), b"hello")

    def test_chunk_that_reaches_the_declared_size_is_accepted(self):
        response = self.send_chunk(self.upload_id, b"end", 5)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {"offset": 8})

    def test_wrong_offset_is_reported_before_the_size(self):
        response = self.send_chunk(self.upload_id, b"too large", 0)

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data["offset"], 5)


class UploadOwnerTests(UploadAPITestCase):
    def setUp(self):
        super().setUp()
        self.owner = User.objects.create_user("owner")
        self.client.force_authenticate(self.owner)
        self.upload_id = self.start_and_get_id()
        self.temp_path = self.get_temp_path(self.upload_id, self.owner)

    def assert_not_found(self, upload_id):
        response = self.send_chunk(upload_id, b"hello", 0)

        self.assertEqual(response.status_code, 404)
        self.assertEqual(self.temp_path.read_bytes(), b"")

    def test_owner_can_send_a_chunk(self):
        response = self.send_chunk(self.upload_id, b"hello", 0)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.temp_path.read_bytes(), b"hello")

    def test_tampered_id_is_not_found(self):
        other_id = self.start_and_get_id()
        payload = self.upload_id.split(":", 1)[0]
        other_signature = other_id.split(":", 1)[1]

        self.assert_not_found(f"{payload}:{other_signature}")

    def test_unsigned_temp_id_is_not_found(self):
        temp_id = read_upload_id(self.upload_id, self.owner)["temp_id"]

        self.assert_not_found(temp_id)

    def test_id_of_another_user_is_not_found(self):
        self.client.force_authenticate(User.objects.create_user("other"))

        self.assert_not_found(self.upload_id)

    def test_id_of_a_logged_in_user_is_not_found_when_anonymous(self):
        self.client.force_authenticate(None)

        self.assert_not_found(self.upload_id)

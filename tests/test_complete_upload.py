from unittest import mock

from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.core.files.storage import InMemoryStorage

from django_batch_upload import temp_storage
from tests.models import Document
from tests.upload_api import UploadAPITestCase
from tests.views import DocumentViewSet


class CompleteUploadTests(UploadAPITestCase):
    def assert_nothing_created(self):
        self.assertFalse(Document.objects.exists())
        self.assertFalse(self.media_directory.exists())

    def assert_no_temp_files(self):
        self.assertEqual(list(self.upload_directory.iterdir()), [])

    def read_stored_file(self, document):
        return (self.media_directory / document.file.name).read_bytes()

    def test_full_flow_creates_the_object(self):
        chunks = [b"a" * (temp_storage.BLOCK_SIZE + 1), b"\x00\xff\r\n", b"end"]

        for body_format in ["json", "multipart"]:
            with self.subTest(body_format=body_format):
                Document.objects.all().delete()
                size = sum(len(chunk) for chunk in chunks)
                upload_id = self.start_and_get_id(size=size)
                offset = 0
                for chunk in chunks:
                    offset = self.send_chunk(upload_id, chunk, offset).data["offset"]

                response = self.complete(upload_id, {"title": "Film"}, body_format)

                self.assertEqual(response.status_code, 201, response.data)
                document = Document.objects.get()
                self.assertEqual(document.title, "Film")
                self.assertRegex(document.file.name, r"^documents/video.*\.mp4$")
                self.assertEqual(self.read_stored_file(document), b"".join(chunks))
                self.assert_no_temp_files()

                retrieved = self.client.get(self.get_url("detail", pk=document.pk))
                self.assertEqual(response.data, retrieved.data)

    def test_incomplete_upload_is_refused_and_can_be_finished(self):
        upload_id = self.upload(b"hello", size=11)

        refused = self.complete(upload_id, {"title": "Film"})

        self.assertEqual(refused.status_code, 409)
        self.assertEqual(refused.data["offset"], 5)
        self.assert_nothing_created()

        self.send_chunk(upload_id, b" world", refused.data["offset"])
        completed = self.complete(upload_id, {"title": "Film"})

        self.assertEqual(completed.status_code, 201)
        self.assertEqual(self.read_stored_file(Document.objects.get()), b"hello world")

    def test_flow_resumes_after_a_conflict(self):
        upload_id = self.upload(b"hello", size=11)
        conflict = self.send_chunk(upload_id, b"wrong", 0)
        self.assertEqual(conflict.status_code, 409)
        self.send_chunk(upload_id, b" world", conflict.data["offset"])

        response = self.complete(upload_id, {"title": "Film"})

        self.assertEqual(response.status_code, 201)
        self.assertEqual(self.read_stored_file(Document.objects.get()), b"hello world")

    def test_validation_failure_can_be_corrected(self):
        upload_id = self.upload(b"hello")

        refused = self.complete(upload_id, {})

        self.assertEqual(refused.status_code, 400)
        self.assertEqual(set(refused.data), {"title"})
        self.assert_nothing_created()
        self.assertEqual(self.get_temp_path(upload_id).read_bytes(), b"hello")

        corrected = self.complete(upload_id, {"title": "Film"})

        self.assertEqual(corrected.status_code, 201)
        self.assertEqual(self.read_stored_file(Document.objects.get()), b"hello")
        self.assert_no_temp_files()

    def test_empty_upload_is_refused(self):
        upload_id = self.start_and_get_id(size=0)

        response = self.complete(upload_id, {"title": "Film"})

        self.assertEqual(response.status_code, 400)
        self.assertEqual(set(response.data), {"file"})
        self.assert_nothing_created()

    def test_client_value_for_the_file_field_is_overridden(self):
        client_values = {
            "json": "client value",
            "multipart": ContentFile(b"client file", name="client.txt"),
        }
        for body_format, client_value in client_values.items():
            with self.subTest(body_format=body_format):
                Document.objects.all().delete()
                upload_id = self.upload(b"assembled")

                response = self.complete(
                    upload_id, {"title": "Film", "file": client_value}, body_format
                )

                self.assertEqual(response.status_code, 201, response.data)
                document = Document.objects.get()
                self.assertEqual(self.read_stored_file(document), b"assembled")

    def test_body_that_is_not_an_object_is_refused(self):
        upload_id = self.upload(b"hello")

        response = self.complete(upload_id, [{"title": "Film"}])

        self.assertEqual(response.status_code, 400)
        self.assert_nothing_created()
        self.assertTrue(self.get_temp_path(upload_id).exists())

    def test_second_complete_is_not_found(self):
        upload_id = self.upload(b"hello")
        self.complete(upload_id, {"title": "Film"})

        response = self.complete(upload_id, {"title": "Film"})

        self.assertEqual(response.status_code, 404)
        self.assertEqual(Document.objects.count(), 1)

    def test_locked_upload_is_refused(self):
        upload_id = self.upload(b"hello")

        with temp_storage.open_locked(self.get_temp_path(upload_id).name):
            response = self.complete(upload_id, {"title": "Film"})

        self.assertEqual(response.status_code, 409)
        self.assert_nothing_created()

    def test_tampered_id_is_not_found(self):
        payload = self.upload(b"hello").split(":", 1)[0]
        other_signature = self.upload(b"other").split(":", 1)[1]

        response = self.complete(f"{payload}:{other_signature}", {"title": "Film"})

        self.assertEqual(response.status_code, 404)
        self.assert_nothing_created()

    def test_id_of_another_user_is_not_found(self):
        self.client.force_authenticate(User.objects.create_user("owner"))
        upload_id = self.upload(b"hello")

        for user in [User.objects.create_user("other"), None]:
            with self.subTest(user=user):
                self.client.force_authenticate(user)
                response = self.complete(upload_id, {"title": "Film"})

                self.assertEqual(response.status_code, 404)
                self.assert_nothing_created()

    def test_id_from_a_viewset_with_another_serializer_is_refused(self):
        upload_id = self.upload(b"hello")
        self.basename = "read-only-file"

        response = self.complete(upload_id, {"title": "Film"})

        self.assertEqual(response.status_code, 400)
        self.assert_nothing_created()
        self.assertTrue(self.get_temp_path(upload_id).exists())

    def test_missing_file_error_in_perform_create_is_not_hidden(self):
        upload_id = self.upload(b"hello")

        with mock.patch.object(
            DocumentViewSet, "perform_create", side_effect=FileNotFoundError
        ):
            with self.assertRaises(FileNotFoundError):
                self.complete(upload_id, {"title": "Film"})

        self.assertEqual(self.get_temp_path(upload_id).read_bytes(), b"hello")

    def test_storage_that_copies_leaves_no_temp_file(self):
        upload_id = self.upload(b"hello")
        file_field = Document._meta.get_field("file")

        with mock.patch.object(file_field, "storage", InMemoryStorage()):
            response = self.complete(upload_id, {"title": "Film"})

            self.assertEqual(response.status_code, 201)
            self.assertEqual(Document.objects.get().file.read(), b"hello")

        self.assertFalse(self.media_directory.exists())
        self.assert_no_temp_files()


class PerformCreateTests(UploadAPITestCase):
    basename = "owned-document"

    def test_complete_uses_perform_create_of_the_viewset(self):
        owner = User.objects.create_user("owner")
        self.client.force_authenticate(owner)
        upload_id = self.upload(b"hello")

        response = self.complete(upload_id, {"title": "Film"})

        self.assertEqual(response.status_code, 201)
        self.assertEqual(Document.objects.get().owner, owner)

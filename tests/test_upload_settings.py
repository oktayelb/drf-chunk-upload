from django.test import override_settings

from tests.models import Document
from tests.upload_api import UploadAPITestCase


@override_settings(CHUNK_UPLOAD_MAX_SIZE=10)
class MaxSizeTests(UploadAPITestCase):
    def test_size_at_the_limit_is_accepted(self):
        self.assertEqual(self.start(size=10).status_code, 201)

    def test_size_over_the_limit_is_refused_at_start(self):
        response = self.start(size=11)

        self.assertEqual(response.status_code, 400)
        self.assertIn("size", response.data)
        self.assertFalse(self.upload_directory.exists())


@override_settings(CHUNK_UPLOAD_MAX_SIZE=10)
class ViewSetMaxSizeTests(UploadAPITestCase):
    basename = "small-upload"

    def test_viewset_limit_replaces_the_setting(self):
        self.assertEqual(self.start(size=5).status_code, 201)
        self.assertEqual(self.start(size=6).status_code, 400)


@override_settings(CHUNK_UPLOAD_REQUIRE_SIZE=False)
class OptionalSizeTests(UploadAPITestCase):
    def start_without_size(self):
        response = self.client.post(
            self.get_url("upload"),
            {"field": "file", "filename": "video.mp4"},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        return response.data["upload_id"]

    def test_upload_of_unknown_size_can_be_completed(self):
        upload_id = self.start_without_size()
        self.send_chunk(upload_id, b"hello", 0)
        self.send_chunk(upload_id, b" world", 5)

        response = self.complete(upload_id, {"title": "Film"})

        self.assertEqual(response.status_code, 201)
        with Document.objects.get().file.open() as stored_file:
            self.assertEqual(stored_file.read(), b"hello world")

    @override_settings(CHUNK_UPLOAD_MAX_SIZE=10)
    def test_maximum_still_applies_to_an_unknown_size(self):
        upload_id = self.start_without_size()

        self.assertEqual(self.send_chunk(upload_id, b"a" * 10, 0).status_code, 200)
        self.assertEqual(self.send_chunk(upload_id, b"a", 10).status_code, 400)

    def test_size_is_still_checked_when_it_is_sent(self):
        upload_id = self.upload(b"hello", size=11)

        response = self.complete(upload_id, {"title": "Film"})

        self.assertEqual(response.status_code, 409)

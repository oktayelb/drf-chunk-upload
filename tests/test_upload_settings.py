from django.test import override_settings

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

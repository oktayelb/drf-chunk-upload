from django_batch_upload.upload_id import read_upload_id
from tests.upload_api import UploadAPITestCase


class StartUploadTests(UploadAPITestCase):
    def assert_refused(self, response, invalid_name):
        self.assertEqual(response.status_code, 400)
        self.assertIn(invalid_name, response.data)
        self.assertFalse(self.upload_directory.exists())

    def test_start_returns_an_id_and_creates_an_empty_temp_file(self):
        response = self.start()

        self.assertEqual(response.status_code, 201)
        self.assertEqual(set(response.data), {"upload_id", "offset"})
        self.assertEqual(response.data["offset"], 0)
        temp_path = self.get_temp_path(response.data["upload_id"])
        self.assertEqual(temp_path.read_bytes(), b"")

    def test_missing_values_are_refused(self):
        complete_body = {"field": "file", "filename": "video.mp4"}
        for missing_name in complete_body:
            with self.subTest(missing_name=missing_name):
                body = dict(complete_body)
                del body[missing_name]
                response = self.client.post(self.get_url("upload"), body, format="json")

                self.assert_refused(response, missing_name)

    def test_body_that_is_not_an_object_is_refused(self):
        response = self.client.post(self.get_url("upload"), ["file"], format="json")

        self.assertEqual(response.status_code, 400)

    def test_unknown_field_is_refused(self):
        self.assert_refused(self.start(field="unknown"), "field")

    def test_field_that_is_not_a_file_is_refused(self):
        self.assert_refused(self.start(field="title"), "field")

    def test_unusable_filenames_are_refused(self):
        for filename in ["", ".", "..", "/", "directory/", "directory\\", "../.."]:
            with self.subTest(filename=filename):
                self.assert_refused(self.start(filename=filename), "filename")

    def test_directories_are_stripped_from_the_filename(self):
        for filename in [
            "/etc/video.mp4",
            "../../video.mp4",
            "C:\\videos\\video.mp4",
            "videos/holiday\\video.mp4",
        ]:
            with self.subTest(filename=filename):
                response = self.start(filename=filename)

                self.assertEqual(response.status_code, 201)
                upload = read_upload_id(response.data["upload_id"], None)
                self.assertEqual(upload["filename"], "video.mp4")


class ReadOnlyFileTests(UploadAPITestCase):
    basename = "read-only-file"

    def test_read_only_file_field_is_refused(self):
        response = self.start()

        self.assertEqual(response.status_code, 400)
        self.assertIn("field", response.data)

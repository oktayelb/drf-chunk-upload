from django.urls import reverse
from rest_framework.test import APITestCase

from django_batch_upload import temp_storage
from django_batch_upload.upload_id import read_upload_id
from tests.temporary_directories import TemporaryDirectoriesMixin


class UploadAPITestCase(TemporaryDirectoriesMixin, APITestCase):
    basename = "document"

    def get_url(self, name, **kwargs):
        return reverse(f"{self.basename}-{name}", kwargs=kwargs)

    def start(self, field="file", filename="video.mp4", size=1_000_000):
        return self.client.post(
            self.get_url("upload"),
            {"field": field, "filename": filename, "size": size},
            format="json",
        )

    def start_and_get_id(self, **values):
        response = self.start(**values)
        self.assertEqual(response.status_code, 201, response.data)
        return response.data["upload_id"]

    def send_chunk(self, upload_id, content, offset, **extra):
        return self.client.put(
            self.get_url("upload-chunk", upload_id=upload_id),
            content,
            content_type="application/octet-stream",
            HTTP_UPLOAD_OFFSET=str(offset),
            **extra,
        )

    def get_temp_path(self, upload_id, user=None):
        upload = read_upload_id(upload_id, user)
        return temp_storage.get_temp_path(upload["temp_id"])

    def upload(self, content, size=None):
        if size is None:
            size = len(content)
        upload_id = self.start_and_get_id(size=size)
        response = self.send_chunk(upload_id, content, 0)
        self.assertEqual(response.status_code, 200, response.data)
        return upload_id

    def complete(self, upload_id, data, format="json"):
        return self.client.post(
            self.get_url("upload-complete", upload_id=upload_id), data, format=format
        )

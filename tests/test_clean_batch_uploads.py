import io
import os
import time

from django.core.management import call_command
from django.test import SimpleTestCase, override_settings

from django_batch_upload import temp_storage
from tests.temporary_directories import TemporaryDirectoriesMixin


@override_settings(BATCH_UPLOAD_EXPIRE_SECONDS=60)
class CleanBatchUploadsTests(TemporaryDirectoriesMixin, SimpleTestCase):
    def clean(self):
        output = io.StringIO()
        call_command("clean_batch_uploads", stdout=output)
        return output.getvalue().strip()

    def make_old(self, path):
        two_minutes_ago = time.time() - 120
        os.utime(path, (two_minutes_ago, two_minutes_ago))

    def create_upload(self, is_old):
        path = temp_storage.get_temp_path(temp_storage.create_temp_file())
        if is_old:
            self.make_old(path)
        return path

    def test_only_expired_uploads_are_deleted(self):
        expired = self.create_upload(is_old=True)
        active = self.create_upload(is_old=False)

        self.assertEqual(self.clean(), "Deleted 1 unfinished uploads.")
        self.assertFalse(expired.exists())
        self.assertTrue(active.exists())

    def test_upload_in_use_is_kept(self):
        expired = self.create_upload(is_old=True)

        with temp_storage.open_locked(expired.name):
            self.clean()

        self.assertTrue(expired.exists())

    def test_unrelated_files_are_kept(self):
        self.create_upload(is_old=True)
        unrelated = self.upload_directory / "notes.txt"
        unrelated.write_text("keep")
        self.make_old(unrelated)

        self.clean()

        self.assertTrue(unrelated.exists())

    def test_missing_directory_is_not_an_error(self):
        self.assertEqual(self.clean(), "Deleted 0 unfinished uploads.")

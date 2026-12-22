import tempfile
from pathlib import Path

from django.test import override_settings


class TemporaryDirectoriesMixin:
    def setUp(self):
        super().setUp()
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)

        self.upload_directory = Path(root.name) / "uploads"
        self.media_directory = Path(root.name) / "media"

        directory_settings = override_settings(
            BATCH_UPLOAD_TEMP_DIR=self.upload_directory,
            MEDIA_ROOT=self.media_directory,
        )
        directory_settings.enable()
        self.addCleanup(directory_settings.disable)

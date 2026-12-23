import tempfile
from pathlib import Path

from django.conf import settings

SEVEN_DAYS_IN_SECONDS = 7 * 24 * 60 * 60


def get_temp_directory():
    default_directory = Path(tempfile.gettempdir()) / "django_batch_upload"
    return Path(getattr(settings, "BATCH_UPLOAD_TEMP_DIR", default_directory))


def get_max_size():
    return getattr(settings, "BATCH_UPLOAD_MAX_SIZE", None)


def is_size_required():
    return getattr(settings, "BATCH_UPLOAD_REQUIRE_SIZE", True)


def get_expire_seconds():
    return getattr(settings, "BATCH_UPLOAD_EXPIRE_SECONDS", SEVEN_DAYS_IN_SECONDS)

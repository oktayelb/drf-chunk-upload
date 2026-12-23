import tempfile
from pathlib import Path

from django.conf import settings


def get_temp_directory():
    default_directory = Path(tempfile.gettempdir()) / "drf_chunk_upload"
    return Path(getattr(settings, "CHUNK_UPLOAD_TEMP_DIR", default_directory))


def get_max_size():
    return getattr(settings, "CHUNK_UPLOAD_MAX_SIZE", None)


def is_size_required():
    return getattr(settings, "CHUNK_UPLOAD_REQUIRE_SIZE", True)

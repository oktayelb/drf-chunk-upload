import mimetypes
import os
import re
import time
import uuid
from contextlib import contextmanager

from django.core.files import locks
from django.core.files.uploadedfile import UploadedFile

from django_batch_upload.upload_settings import get_temp_directory

BLOCK_SIZE = 64 * 1024
DEFAULT_CONTENT_TYPE = "application/octet-stream"
TEMP_ID_PATTERN = re.compile("[0-9a-f]{32}")


class TempFileMissing(FileNotFoundError):
    pass


class UploadLocked(Exception):
    pass


class OffsetMismatch(Exception):
    def __init__(self, current_offset):
        super().__init__(f"The current offset is {current_offset}.")
        self.current_offset = current_offset


class ChunkTooLarge(Exception):
    pass


class IncompleteUpload(OffsetMismatch):
    pass


class AssembledFile(UploadedFile):
    def __init__(self, file, path, filename, size):
        super().__init__(
            file=file,
            name=filename,
            content_type=guess_content_type(filename),
            size=size,
        )
        self.path = path

    def temporary_file_path(self):
        return str(self.path)


def guess_content_type(filename):
    content_type, encoding = mimetypes.guess_type(filename)
    is_compressed = encoding is not None
    if content_type is None or is_compressed:
        return DEFAULT_CONTENT_TYPE
    return content_type


def get_temp_path(temp_id):
    return get_temp_directory() / temp_id


def create_temp_file():
    get_temp_directory().mkdir(mode=0o700, parents=True, exist_ok=True)
    temp_id = uuid.uuid4().hex
    get_temp_path(temp_id).touch(mode=0o600, exist_ok=False)
    return temp_id


def get_current_size(temp_id):
    return get_temp_path(temp_id).stat().st_size


def append_chunk(temp_id, stream, expected_offset, chunk_size, size_limit):
    with open_locked(temp_id) as temp_file:
        current_offset = temp_file.seek(0, os.SEEK_END)
        if current_offset != expected_offset:
            raise OffsetMismatch(current_offset)
        if size_limit is not None and current_offset + chunk_size > size_limit:
            raise ChunkTooLarge()

        block = stream.read(BLOCK_SIZE)
        while block:
            temp_file.write(block)
            block = stream.read(BLOCK_SIZE)

        return temp_file.tell()


@contextmanager
def open_assembled_file(temp_id, filename, total_size):
    path = get_temp_path(temp_id)
    with open_locked(temp_id), path.open("rb") as readable_file:
        current_size = get_current_size(temp_id)
        if total_size is not None and current_size != total_size:
            raise IncompleteUpload(current_size)

        yield AssembledFile(
            file=readable_file,
            path=path,
            filename=filename,
            size=current_size,
        )


def delete_temp_file(temp_id):
    get_temp_path(temp_id).unlink(missing_ok=True)


def delete_expired_temp_files(expire_seconds):
    directory = get_temp_directory()
    if not directory.exists():
        return 0

    deleted_count = 0
    for path in directory.iterdir():
        is_upload = TEMP_ID_PATTERN.fullmatch(path.name) is not None
        if is_upload and delete_if_expired(path.name, expire_seconds):
            deleted_count += 1
    return deleted_count


def delete_if_expired(temp_id, expire_seconds):
    try:
        with open_locked(temp_id):
            last_change = get_temp_path(temp_id).stat().st_mtime
            is_expired = time.time() - last_change > expire_seconds
            if is_expired:
                delete_temp_file(temp_id)
            return is_expired
    except (TempFileMissing, UploadLocked):
        return False


@contextmanager
def open_locked(temp_id):
    path = get_temp_path(temp_id)
    try:
        temp_file = path.open("r+b")
    except FileNotFoundError as error:
        raise TempFileMissing(path) from error

    with temp_file:
        if not locks.lock(temp_file, locks.LOCK_EX | locks.LOCK_NB):
            raise UploadLocked()

        removed_while_opening = not path.exists()
        if removed_while_opening:
            raise TempFileMissing(path)

        yield temp_file

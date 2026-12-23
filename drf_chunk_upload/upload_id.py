from django.core import signing

SALT = "drf_chunk_upload.upload_id"


class InvalidUploadId(Exception):
    pass


def create_upload_id(temp_id, field, filename, size, user, instance_pk=None):
    upload = {
        "temp_id": temp_id,
        "field": field,
        "filename": filename,
        "size": size,
        "user_pk": get_user_pk(user),
        "instance_pk": instance_pk,
    }
    return signing.dumps(upload, salt=SALT)


def read_upload_id(upload_id, user):
    try:
        upload = signing.loads(upload_id, salt=SALT)
    except signing.BadSignature as error:
        raise InvalidUploadId("The upload id is not valid.") from error

    if upload["user_pk"] != get_user_pk(user):
        raise InvalidUploadId("The upload id belongs to another user.")

    return upload


def get_user_pk(user):
    if user is None or user.pk is None:
        return None
    return str(user.pk)

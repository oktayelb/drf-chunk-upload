from django.core import signing
from rest_framework.exceptions import NotFound

SALT = "drf_chunk_upload.upload_id"


def create_upload_id(temp_id, field, filename, size, user, instance=None):
    upload = {
        "temp_id": temp_id,
        "field": field,
        "filename": filename,
        "size": size,
        "user_pk": get_pk(user),
        "instance_pk": get_pk(instance),
    }
    return signing.dumps(upload, salt=SALT)


def read_upload_id(upload_id, user, instance=None):
    try:
        upload = signing.loads(upload_id, salt=SALT)
    except signing.BadSignature:
        raise NotFound()

    belongs_to_user = upload["user_pk"] == get_pk(user)
    belongs_to_instance = upload["instance_pk"] == get_pk(instance)
    if not belongs_to_user or not belongs_to_instance:
        raise NotFound()
    return upload


def get_pk(model_object):
    if model_object is None or model_object.pk is None:
        return None
    return str(model_object.pk)

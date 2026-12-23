import copy
import io

from rest_framework import serializers, status
from rest_framework.exceptions import NotFound
from rest_framework.response import Response

from drf_chunk_upload import temp_storage
from drf_chunk_upload.exceptions import LengthRequired
from drf_chunk_upload.serializers import StartUploadSerializer
from drf_chunk_upload.upload_id import (
    InvalidUploadId,
    create_upload_id,
    read_upload_id,
)


def handle_start(view, instance=None):
    request = view.request
    start_serializer = StartUploadSerializer(data=request.data)
    start_serializer.is_valid(raise_exception=True)
    field = start_serializer.validated_data["field"]
    filename = start_serializer.validated_data["filename"]
    size = start_serializer.validated_data["size"]
    serializer = get_target_serializer(view, instance)
    check_upload_field(serializer, field)
    check_filename_length(filename, serializer.fields[field].max_length)
    check_upload_size(size, view.get_max_upload_size())

    temp_id = temp_storage.create_temp_file()
    upload_id = create_upload_id(
        temp_id, field, filename, size, request.user, get_instance_pk(instance)
    )
    return Response(
        {"upload_id": upload_id, "offset": 0},
        status=status.HTTP_201_CREATED,
    )


def handle_chunk(view, upload_id, instance=None):
    request = view.request
    upload = get_upload(request, upload_id, instance)
    new_offset = temp_storage.append_chunk(
        upload["temp_id"],
        get_chunk_stream(request),
        get_upload_offset(request),
        get_chunk_size(request),
        upload["size"],
    )
    return Response({"offset": new_offset})


def handle_complete(view, upload_id, instance=None):
    request = view.request
    upload = get_upload(request, upload_id, instance)
    temp_id = upload["temp_id"]
    field = upload["field"]

    with temp_storage.open_assembled_file(
        temp_id, upload["filename"], upload["size"]
    ) as assembled_file:
        data = copy_data_with_file(request.data, field, assembled_file)
        serializer = get_target_serializer(view, instance, data=data)
        check_upload_field(serializer, field)
        serializer.is_valid(raise_exception=True)
        if instance is None:
            view.perform_create(serializer)
        else:
            view.perform_update(serializer)
        temp_storage.delete_temp_file(temp_id)

    if instance is None:
        return Response(
            serializer.data,
            status=status.HTTP_201_CREATED,
            headers=view.get_success_headers(serializer.data),
        )

    clear_prefetched_objects(instance)
    return Response(serializer.data)


def get_target_serializer(view, instance, **kwargs):
    if instance is None:
        return view.get_serializer(**kwargs)
    return view.get_serializer(instance, partial=True, **kwargs)


def get_instance_pk(instance):
    if instance is None:
        return None
    return str(instance.pk)


def clear_prefetched_objects(instance):
    if getattr(instance, "_prefetched_objects_cache", None):
        instance._prefetched_objects_cache = {}


def get_upload(request, upload_id, instance):
    try:
        upload = read_upload_id(upload_id, request.user)
    except InvalidUploadId:
        raise NotFound()

    if upload["instance_pk"] != get_instance_pk(instance):
        raise NotFound()
    return upload


def get_upload_offset(request):
    header = request.headers.get("Upload-Offset", "")
    try:
        offset = int(header)
    except ValueError:
        offset = None

    if offset is None or offset < 0:
        raise serializers.ValidationError(
            {"detail": "The Upload-Offset header must be a non-negative integer."}
        )
    return offset


def get_chunk_size(request):
    header = request.headers.get("Content-Length")
    if not header:
        raise LengthRequired()
    return int(header)


def get_chunk_stream(request):
    body_is_empty = request.stream is None
    if body_is_empty:
        return io.BytesIO()
    return request.data


def copy_data_with_file(request_data, field_name, assembled_file):
    if not isinstance(request_data, dict):
        raise serializers.ValidationError(
            {"detail": "The request body must be an object."}
        )

    data = copy.copy(request_data)
    data[field_name] = assembled_file
    return data


def check_filename_length(filename, max_length):
    if max_length is not None and len(filename) > max_length:
        raise serializers.ValidationError(
            {"filename": [f"The filename must have at most {max_length} characters."]}
        )


def check_upload_size(size, max_size):
    if max_size is not None and size > max_size:
        raise serializers.ValidationError(
            {"size": [f"The file must have at most {max_size} bytes."]}
        )


def check_upload_field(serializer, field_name):
    field = serializer.fields.get(field_name)
    is_writable_file_field = (
        isinstance(field, serializers.FileField) and not field.read_only
    )
    if not is_writable_file_field:
        raise serializers.ValidationError(
            {"field": ["This is not a writable file field."]}
        )

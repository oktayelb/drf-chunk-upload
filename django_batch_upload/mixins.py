import copy
import io

from rest_framework import serializers, status
from rest_framework.decorators import action
from rest_framework.exceptions import APIException, NotFound
from rest_framework.request import clone_request
from rest_framework.response import Response

from django_batch_upload import temp_storage
from django_batch_upload.parsers import OctetStreamParser
from django_batch_upload.serializers import StartUploadSerializer
from django_batch_upload.upload_id import (
    InvalidUploadId,
    create_upload_id,
    read_upload_id,
)
from django_batch_upload.upload_settings import get_max_size


UPLOAD_ACTIONS = ["start_upload", "upload_chunk", "complete_upload"]


class LengthRequired(APIException):
    status_code = status.HTTP_411_LENGTH_REQUIRED
    default_detail = "The Content-Length header is required."
    default_code = "length_required"


class UploadInUse(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = "Another request is using this upload."
    default_code = "upload_in_use"


class ChunkedUploadMixin:
    chunk_throttle_classes = []
    max_upload_size = None
    is_chunked_upload = False
    is_chunk_request = False

    def initialize_request(self, request, *args, **kwargs):
        request = super().initialize_request(request, *args, **kwargs)
        if self.action in UPLOAD_ACTIONS:
            self.is_chunked_upload = True
            self.is_chunk_request = self.action == "upload_chunk"
            self.action = "create"
        return request

    def check_permissions(self, request):
        if self.is_chunked_upload and request.method != "POST":
            request = clone_request(request, "POST")
        super().check_permissions(request)

    def get_throttles(self):
        if self.is_chunk_request:
            return [throttle_class() for throttle_class in self.chunk_throttle_classes]
        return super().get_throttles()

    def get_max_upload_size(self):
        if self.max_upload_size is not None:
            return self.max_upload_size
        return get_max_size()

    @action(detail=False, methods=["post"], url_path="upload", url_name="upload")
    def start_upload(self, request, *args, **kwargs):
        start_serializer = StartUploadSerializer(data=request.data)
        start_serializer.is_valid(raise_exception=True)
        field = start_serializer.validated_data["field"]
        filename = start_serializer.validated_data["filename"]
        size = start_serializer.validated_data.get("size")
        serializer = self.get_serializer()
        check_upload_field(serializer, field)
        check_filename_length(filename, serializer.fields[field].max_length)
        check_upload_size(size, self.get_max_upload_size())

        temp_id = temp_storage.create_temp_file()
        upload_id = create_upload_id(temp_id, field, filename, size, request.user)
        return Response(
            {"upload_id": upload_id, "offset": 0},
            status=status.HTTP_201_CREATED,
        )

    @action(
        detail=False,
        methods=["put"],
        url_path="upload/(?P<upload_id>[^/.]+)",
        url_name="upload-chunk",
        parser_classes=[OctetStreamParser],
        metadata_class=None,
    )
    def upload_chunk(self, request, upload_id, *args, **kwargs):
        upload = get_upload(request, upload_id)
        expected_offset = get_upload_offset(request)
        chunk_size = get_chunk_size(request)
        chunk = get_chunk_stream(request)
        size_limit = upload["size"]
        if size_limit is None:
            size_limit = self.get_max_upload_size()

        try:
            new_offset = temp_storage.append_chunk(
                upload["temp_id"],
                chunk,
                expected_offset,
                chunk_size,
                size_limit,
            )
        except temp_storage.TempFileMissing:
            raise NotFound()
        except temp_storage.UploadLocked:
            raise UploadInUse()
        except temp_storage.OffsetMismatch as error:
            return create_offset_conflict_response(str(error), error.current_offset)
        except temp_storage.ChunkTooLarge:
            raise serializers.ValidationError(
                {"detail": "The chunk goes past the allowed file size."}
            )

        return Response({"offset": new_offset})

    @action(
        detail=False,
        methods=["post"],
        url_path="upload/(?P<upload_id>[^/.]+)/complete",
        url_name="upload-complete",
    )
    def complete_upload(self, request, upload_id, *args, **kwargs):
        upload = get_upload(request, upload_id)
        temp_id = upload["temp_id"]
        field = upload["field"]

        try:
            with temp_storage.open_assembled_file(
                temp_id, upload["filename"], upload["size"]
            ) as assembled_file:
                data = copy_data_with_file(request.data, field, assembled_file)
                serializer = self.get_serializer(data=data)
                check_upload_field(serializer, field)
                serializer.is_valid(raise_exception=True)
                self.perform_create(serializer)
                temp_storage.delete_temp_file(temp_id)
        except temp_storage.TempFileMissing:
            raise NotFound()
        except temp_storage.UploadLocked:
            raise UploadInUse()
        except temp_storage.IncompleteUpload as error:
            return create_offset_conflict_response(
                "The upload is not complete.", error.current_offset
            )

        headers = self.get_success_headers(serializer.data)
        return Response(
            serializer.data,
            status=status.HTTP_201_CREATED,
            headers=headers,
        )


def get_upload(request, upload_id):
    try:
        return read_upload_id(upload_id, request.user)
    except InvalidUploadId:
        raise NotFound()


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


def create_offset_conflict_response(detail, current_offset):
    return Response(
        {"detail": detail, "offset": current_offset},
        status=status.HTTP_409_CONFLICT,
    )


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
    if size is not None and max_size is not None and size > max_size:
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

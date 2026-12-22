import io

from rest_framework import serializers, status
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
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


UPLOAD_ACTIONS = ["start_upload", "upload_chunk"]


class ChunkedUploadMixin:
    upload_action = None

    def initialize_request(self, request, *args, **kwargs):
        request = super().initialize_request(request, *args, **kwargs)
        if self.action in UPLOAD_ACTIONS:
            self.upload_action = self.action
            self.action = "create"
        return request

    def check_permissions(self, request):
        if self.upload_action is not None and request.method != "POST":
            request = clone_request(request, "POST")
        super().check_permissions(request)

    @action(detail=False, methods=["post"], url_path="upload", url_name="upload")
    def start_upload(self, request, *args, **kwargs):
        start_serializer = StartUploadSerializer(data=request.data)
        start_serializer.is_valid(raise_exception=True)
        field = start_serializer.validated_data["field"]
        filename = start_serializer.validated_data["filename"]
        self.check_upload_field(field)

        temp_id = temp_storage.create_temp_file()
        upload_id = create_upload_id(temp_id, field, filename, request.user)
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
        upload = self.get_upload(upload_id)
        expected_offset = self.get_upload_offset()
        chunk = self.get_chunk_stream()

        try:
            new_offset = temp_storage.append_chunk(
                upload["temp_id"], chunk, expected_offset
            )
        except FileNotFoundError:
            raise NotFound()
        except temp_storage.UploadLocked:
            return Response(
                {"detail": "Another request is using this upload."},
                status=status.HTTP_409_CONFLICT,
            )
        except temp_storage.OffsetMismatch as error:
            return Response(
                {"detail": str(error), "offset": error.current_offset},
                status=status.HTTP_409_CONFLICT,
            )

        return Response({"offset": new_offset})

    def get_upload(self, upload_id):
        try:
            return read_upload_id(upload_id, self.request.user)
        except InvalidUploadId:
            raise NotFound()

    def get_upload_offset(self):
        header = self.request.headers.get("Upload-Offset", "")
        try:
            offset = int(header)
        except ValueError:
            offset = None

        if offset is None or offset < 0:
            raise serializers.ValidationError(
                {"detail": "The Upload-Offset header must be a non-negative integer."}
            )
        return offset

    def get_chunk_stream(self):
        body_is_empty = self.request.stream is None
        if body_is_empty:
            return io.BytesIO()
        return self.request.data

    def check_upload_field(self, field_name):
        field = self.get_serializer().fields.get(field_name)
        is_writable_file_field = (
            isinstance(field, serializers.FileField) and not field.read_only
        )
        if not is_writable_file_field:
            raise serializers.ValidationError(
                {"field": ["This is not a writable file field."]}
            )

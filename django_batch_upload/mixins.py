from rest_framework import serializers, status
from rest_framework.decorators import action
from rest_framework.response import Response

from django_batch_upload import temp_storage
from django_batch_upload.serializers import StartUploadSerializer
from django_batch_upload.upload_id import create_upload_id


class ChunkedUploadMixin:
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

    def check_upload_field(self, field_name):
        field = self.get_serializer().fields.get(field_name)
        is_writable_file_field = (
            isinstance(field, serializers.FileField) and not field.read_only
        )
        if not is_writable_file_field:
            raise serializers.ValidationError(
                {"field": ["This is not a writable file field."]}
            )

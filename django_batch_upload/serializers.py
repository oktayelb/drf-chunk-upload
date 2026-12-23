from django.core.exceptions import SuspiciousFileOperation
from django.utils.text import get_valid_filename
from rest_framework import serializers

from django_batch_upload.upload_settings import is_size_required

FILESYSTEM_NAME_LIMIT = 255
SPACE_FOR_STORAGE_SUFFIX = 15
MAX_FILENAME_BYTES = FILESYSTEM_NAME_LIMIT - SPACE_FOR_STORAGE_SUFFIX


class StartUploadSerializer(serializers.Serializer):
    field = serializers.CharField()
    filename = serializers.CharField()
    size = serializers.IntegerField(min_value=0, required=False)

    def validate(self, data):
        if is_size_required() and "size" not in data:
            raise serializers.ValidationError({"size": ["This field is required."]})
        return data

    def validate_filename(self, filename):
        filename_without_directories = filename.replace("\\", "/").split("/")[-1]
        try:
            valid_filename = get_valid_filename(filename_without_directories)
        except SuspiciousFileOperation:
            raise serializers.ValidationError("The filename is not valid.")

        if len(valid_filename.encode()) > MAX_FILENAME_BYTES:
            raise serializers.ValidationError(
                f"The filename must have at most {MAX_FILENAME_BYTES} bytes."
            )
        return valid_filename

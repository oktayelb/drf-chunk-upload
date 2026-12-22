from django.core.exceptions import SuspiciousFileOperation
from django.utils.text import get_valid_filename
from rest_framework import serializers

MAX_FILENAME_LENGTH = 255


class StartUploadSerializer(serializers.Serializer):
    field = serializers.CharField()
    filename = serializers.CharField(max_length=MAX_FILENAME_LENGTH)

    def validate_filename(self, filename):
        filename_without_directories = filename.replace("\\", "/").split("/")[-1]
        try:
            return get_valid_filename(filename_without_directories)
        except SuspiciousFileOperation:
            raise serializers.ValidationError("The filename is not valid.")

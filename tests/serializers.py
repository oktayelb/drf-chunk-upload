from rest_framework import serializers

from tests.models import Document


class DocumentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Document
        fields = ["id", "title", "file"]


class ReadOnlyFileSerializer(serializers.ModelSerializer):
    class Meta:
        model = Document
        fields = ["id", "title", "file"]
        read_only_fields = ["file"]


class TitleOnlySerializer(serializers.ModelSerializer):
    class Meta:
        model = Document
        fields = ["id", "title"]


class UnlimitedFilenameSerializer(serializers.ModelSerializer):
    file = serializers.FileField(max_length=None)

    class Meta:
        model = Document
        fields = ["id", "title", "file"]

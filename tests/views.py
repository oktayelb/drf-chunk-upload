from rest_framework.viewsets import ModelViewSet

from tests.models import Document
from tests.serializers import DocumentSerializer


class DocumentViewSet(ModelViewSet):
    queryset = Document.objects.all()
    serializer_class = DocumentSerializer

from rest_framework.permissions import AllowAny, DjangoModelPermissions, IsAdminUser
from rest_framework.throttling import AnonRateThrottle
from rest_framework.viewsets import ModelViewSet

from django_batch_upload import ChunkedUploadMixin
from tests.models import Document
from tests.serializers import (
    DocumentSerializer,
    ReadOnlyFileSerializer,
    TitleOnlySerializer,
    UnlimitedFilenameSerializer,
)


class DocumentViewSet(ChunkedUploadMixin, ModelViewSet):
    queryset = Document.objects.all()
    serializer_class = DocumentSerializer


class ReadOnlyFileViewSet(ChunkedUploadMixin, ModelViewSet):
    queryset = Document.objects.all()
    serializer_class = ReadOnlyFileSerializer


class ActionBranchingViewSet(ChunkedUploadMixin, ModelViewSet):
    queryset = Document.objects.all()

    def get_permissions(self):
        if self.action == "create":
            return [IsAdminUser()]
        return [AllowAny()]

    def get_serializer_class(self):
        if self.action == "create":
            return DocumentSerializer
        return TitleOnlySerializer


class ModelPermissionsViewSet(ChunkedUploadMixin, ModelViewSet):
    queryset = Document.objects.all()
    serializer_class = DocumentSerializer
    permission_classes = [DjangoModelPermissions]


class OwnedDocumentViewSet(ChunkedUploadMixin, ModelViewSet):
    queryset = Document.objects.all()
    serializer_class = DocumentSerializer

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)


class SmallUploadViewSet(ChunkedUploadMixin, ModelViewSet):
    queryset = Document.objects.all()
    serializer_class = DocumentSerializer
    max_upload_size = 5


class TwoRequestsThrottle(AnonRateThrottle):
    scope = "requests"
    rate = "2/day"


class ThreeChunksThrottle(AnonRateThrottle):
    scope = "chunks"
    rate = "3/day"


class ThrottledViewSet(ChunkedUploadMixin, ModelViewSet):
    queryset = Document.objects.all()
    serializer_class = DocumentSerializer
    throttle_classes = [TwoRequestsThrottle]


class ThrottledChunksViewSet(ThrottledViewSet):
    chunk_throttle_classes = [ThreeChunksThrottle]


class UnlimitedFilenameViewSet(ChunkedUploadMixin, ModelViewSet):
    queryset = Document.objects.all()
    serializer_class = UnlimitedFilenameSerializer

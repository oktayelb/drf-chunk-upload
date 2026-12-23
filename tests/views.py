from rest_framework.mixins import CreateModelMixin
from rest_framework.permissions import (
    AllowAny,
    BasePermission,
    DjangoModelPermissions,
    IsAdminUser,
)
from rest_framework.throttling import AnonRateThrottle
from rest_framework.viewsets import GenericViewSet, ModelViewSet, ReadOnlyModelViewSet

from drf_chunk_upload import ChunkedUploadMixin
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


class OwnerCanPatch(BasePermission):
    def has_object_permission(self, request, view, document):
        return request.method == "PATCH" and document.owner == request.user


class OwnerOnlyViewSet(ChunkedUploadMixin, ModelViewSet):
    queryset = Document.objects.all()
    serializer_class = DocumentSerializer
    permission_classes = [OwnerCanPatch]


class CreateOnlyViewSet(ChunkedUploadMixin, CreateModelMixin, GenericViewSet):
    queryset = Document.objects.all()
    serializer_class = DocumentSerializer


class ReadOnlyViewSet(ChunkedUploadMixin, ReadOnlyModelViewSet):
    queryset = Document.objects.all()
    serializer_class = DocumentSerializer


class WithoutPatchViewSet(ChunkedUploadMixin, ModelViewSet):
    queryset = Document.objects.all()
    serializer_class = DocumentSerializer
    http_method_names = ["get", "post", "put"]


class UnlimitedFilenameViewSet(ChunkedUploadMixin, ModelViewSet):
    queryset = Document.objects.all()
    serializer_class = UnlimitedFilenameSerializer

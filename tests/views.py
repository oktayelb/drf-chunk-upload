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


class ReadOnlyFileViewSet(DocumentViewSet):
    serializer_class = ReadOnlyFileSerializer


class ActionBranchingViewSet(DocumentViewSet):
    def get_permissions(self):
        if self.action == "create":
            return [IsAdminUser()]
        return [AllowAny()]

    def get_serializer_class(self):
        if self.action == "create":
            return DocumentSerializer
        return TitleOnlySerializer


class ModelPermissionsViewSet(DocumentViewSet):
    permission_classes = [DjangoModelPermissions]


class OwnedDocumentViewSet(DocumentViewSet):
    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)


class SmallUploadViewSet(DocumentViewSet):
    def get_max_upload_size(self):
        return 5


class TwoRequestsThrottle(AnonRateThrottle):
    scope = "requests"
    rate = "2/day"


class ThrottledViewSet(DocumentViewSet):
    throttle_classes = [TwoRequestsThrottle]


class OwnerCanPatch(BasePermission):
    def has_object_permission(self, request, view, document):
        return request.method == "PATCH" and document.owner == request.user


class OwnerOnlyViewSet(DocumentViewSet):
    permission_classes = [OwnerCanPatch]


class CreateOnlyViewSet(ChunkedUploadMixin, CreateModelMixin, GenericViewSet):
    queryset = Document.objects.all()
    serializer_class = DocumentSerializer


class ReadOnlyViewSet(ChunkedUploadMixin, ReadOnlyModelViewSet):
    queryset = Document.objects.all()
    serializer_class = DocumentSerializer


class WithoutPatchViewSet(DocumentViewSet):
    http_method_names = ["get", "post", "put"]


class UnlimitedFilenameViewSet(DocumentViewSet):
    serializer_class = UnlimitedFilenameSerializer

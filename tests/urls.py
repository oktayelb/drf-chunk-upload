from rest_framework.routers import DefaultRouter

from tests import views

router = DefaultRouter()
router.register("documents", views.DocumentViewSet, basename="document")
router.register("read-only-file", views.ReadOnlyFileViewSet, basename="read-only-file")
router.register(
    "action-branching", views.ActionBranchingViewSet, basename="action-branching"
)
router.register(
    "model-permissions", views.ModelPermissionsViewSet, basename="model-permissions"
)
router.register(
    "owned-documents", views.OwnedDocumentViewSet, basename="owned-document"
)
router.register(
    "unlimited-filename", views.UnlimitedFilenameViewSet, basename="unlimited-filename"
)

urlpatterns = router.urls

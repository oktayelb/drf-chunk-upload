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
router.register("throttled", views.ThrottledViewSet, basename="throttled")
router.register(
    "throttled-chunks", views.ThrottledChunksViewSet, basename="throttled-chunks"
)
router.register("small-upload", views.SmallUploadViewSet, basename="small-upload")

urlpatterns = router.urls

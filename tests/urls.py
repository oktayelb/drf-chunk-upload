from rest_framework.routers import DefaultRouter

from tests.views import DocumentViewSet

router = DefaultRouter()
router.register("documents", DocumentViewSet)

urlpatterns = router.urls

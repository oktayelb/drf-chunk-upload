from rest_framework.decorators import action
from rest_framework.request import clone_request

from drf_chunk_upload.handlers import handle_chunk, handle_complete, handle_start
from drf_chunk_upload.parsers import OctetStreamParser
from drf_chunk_upload.upload_settings import get_max_size

CREATE_UPLOAD_ACTIONS = ["start_upload", "upload_chunk", "complete_upload"]
UPDATE_UPLOAD_ACTIONS = [
    "start_update_upload",
    "update_upload_chunk",
    "complete_update_upload",
]
CHUNK_ACTIONS = ["upload_chunk", "update_upload_chunk"]

START_PATH = "upload"
CHUNK_PATH = "upload/(?P<upload_id>[^/.]+)"
COMPLETE_PATH = "upload/(?P<upload_id>[^/.]+)/complete"


class ChunkedUploadMixin:
    chunk_throttle_classes = []
    max_upload_size = None
    is_chunk_request = False
    chunked_upload_permission_method = None

    @classmethod
    def get_extra_actions(cls):
        hidden_actions = []
        if not supports_action(cls, "create", "post"):
            hidden_actions += CREATE_UPLOAD_ACTIONS
        if not supports_action(cls, "partial_update", "patch"):
            hidden_actions += UPDATE_UPLOAD_ACTIONS

        return [
            extra_action
            for extra_action in super().get_extra_actions()
            if extra_action.__name__ not in hidden_actions
        ]

    def initialize_request(self, request, *args, **kwargs):
        request = super().initialize_request(request, *args, **kwargs)
        self.is_chunk_request = self.action in CHUNK_ACTIONS
        if self.action in CREATE_UPLOAD_ACTIONS:
            self.action = "create"
            self.chunked_upload_permission_method = "POST"
        elif self.action in UPDATE_UPLOAD_ACTIONS:
            self.action = "partial_update"
            self.chunked_upload_permission_method = "PATCH"
        return request

    def check_permissions(self, request):
        super().check_permissions(
            use_method(request, self.chunked_upload_permission_method)
        )

    def check_object_permissions(self, request, obj):
        super().check_object_permissions(
            use_method(request, self.chunked_upload_permission_method), obj
        )

    def get_throttles(self):
        if self.is_chunk_request:
            return [throttle_class() for throttle_class in self.chunk_throttle_classes]
        return super().get_throttles()

    def get_max_upload_size(self):
        if self.max_upload_size is not None:
            return self.max_upload_size
        return get_max_size()

    @action(detail=False, methods=["post"], url_path=START_PATH, url_name="upload")
    def start_upload(self, request, *args, **kwargs):
        return handle_start(self)

    @action(
        detail=False,
        methods=["put"],
        url_path=CHUNK_PATH,
        url_name="upload-chunk",
        parser_classes=[OctetStreamParser],
        metadata_class=None,
    )
    def upload_chunk(self, request, upload_id, *args, **kwargs):
        return handle_chunk(self, upload_id)

    @action(
        detail=False,
        methods=["post"],
        url_path=COMPLETE_PATH,
        url_name="upload-complete",
    )
    def complete_upload(self, request, upload_id, *args, **kwargs):
        return handle_complete(self, upload_id)

    @action(
        detail=True, methods=["post"], url_path=START_PATH, url_name="update-upload"
    )
    def start_update_upload(self, request, *args, **kwargs):
        return handle_start(self, self.get_object())

    @action(
        detail=True,
        methods=["put"],
        url_path=CHUNK_PATH,
        url_name="update-upload-chunk",
        parser_classes=[OctetStreamParser],
        metadata_class=None,
    )
    def update_upload_chunk(self, request, upload_id, *args, **kwargs):
        return handle_chunk(self, upload_id, self.get_object())

    @action(
        detail=True,
        methods=["post"],
        url_path=COMPLETE_PATH,
        url_name="update-upload-complete",
    )
    def complete_update_upload(self, request, upload_id, *args, **kwargs):
        return handle_complete(self, upload_id, self.get_object())


def supports_action(viewset_class, action_name, method):
    has_action = getattr(viewset_class, action_name, None) is not None
    return has_action and method in viewset_class.http_method_names


def use_method(request, method):
    if method is None or request.method == method:
        return request
    return clone_request(request, method)

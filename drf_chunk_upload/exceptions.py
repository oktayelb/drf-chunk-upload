from rest_framework import status
from rest_framework.exceptions import APIException


class LengthRequired(APIException):
    status_code = status.HTTP_411_LENGTH_REQUIRED
    default_detail = "The Content-Length header is required."
    default_code = "length_required"


class UploadInUse(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = "Another request is using this upload."
    default_code = "upload_in_use"


class OffsetConflict(APIException):
    status_code = status.HTTP_409_CONFLICT

    def __init__(self, message, current_offset):
        self.detail = {"detail": message, "offset": current_offset}

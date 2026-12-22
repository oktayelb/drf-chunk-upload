# django-batch-upload

A simple Django REST Framework addition that lets users upload big files chunk by chunk. It works with `FileField`s only and needs no changes to your models.

## Install

The package is not published. Install it from a local checkout:

```
pip install -e /path/to/django-batch-upload
```

## Usage

Add the mixin to your viewset, before the DRF base class:

```python
from django_batch_upload import ChunkedUploadMixin

class DocumentViewSet(ChunkedUploadMixin, ModelViewSet):
    queryset = Document.objects.all()
    serializer_class = DocumentSerializer
```

A DRF router adds the endpoints automatically. They use the same permissions as `create`.

### 1. Start

```http
POST /documents/upload/
Content-Type: application/json

{"field": "file", "filename": "video.mp4"}
```

`201 Created`

```json
{"upload_id": "...", "offset": 0}
```

### 2. Send chunks

Repeat with the returned offset until the whole file is sent. The body is the raw bytes of the chunk.

```http
PUT /documents/upload/{upload_id}/
Content-Type: application/octet-stream
Content-Length: 5
Upload-Offset: 0

hello
```

`200 OK`

```json
{"offset": 5}
```

If `Upload-Offset` is wrong, nothing is written and the response is `409 Conflict` with the current offset:

```json
{"detail": "The current offset is 5.", "offset": 5}
```

A `409` without an offset means another request is using the upload. Try again later.

### 3. Complete

Send the remaining serializer fields:

```http
POST /documents/upload/{upload_id}/complete/
Content-Type: application/json

{"title": "My video"}
```

The response is `201 Created` with the normal serializer output. After a validation error (`400`), fix the fields and send this request again.

## Settings

`BATCH_UPLOAD_TEMP_DIR`: where unfinished uploads are kept. Defaults to `django_batch_upload` in the system temp directory. Use a private directory, ideally on the same filesystem as `MEDIA_ROOT`. If you run several servers, they must share it.

## Notes

- Always continue from the returned offset, also after a `409`. The server does not know the total size, so compare the final offset with the file size before completing.
- Chunks need a `Content-Length` header, otherwise the response is `411`. To ask for the current offset, send an empty chunk with `Content-Length: 0` and any `Upload-Offset`. The offset comes back in a `200` or a `409`.
- Complete calls `perform_create`, not a custom `create()`.
- If your viewset restricts `http_method_names`, it must allow `put`.
- Start and complete accept the formats your viewset's parsers accept.
- If saving fails after the file was moved to storage, the upload must be restarted.
- Abandoned uploads are not cleaned up.
- Anonymous uploads are not tied to a user: any anonymous client with the upload id can use it.

## Tests

From the project root, with the package installed:

```
python -m django test --settings=tests.settings
```

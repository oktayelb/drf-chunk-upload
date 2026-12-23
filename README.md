# drf-chunk-upload

Upload big files in chunks with Django REST Framework.

Add one mixin to your viewset. Your models stay the same. It works with `FileField`s only.

## Install

```
pip install git+https://github.com/oktayelb/drf-chunk-upload.git
```

Requires Python 3.10+, Django 4.2+ and DRF 3.14+.

## Setup

Put the mixin before the DRF base class:

```python
from drf_chunk_upload import ChunkedUploadMixin
from rest_framework.viewsets import ModelViewSet

class DocumentViewSet(ChunkedUploadMixin, ModelViewSet):
    queryset = Document.objects.all()
    serializer_class = DocumentSerializer
```

A DRF router adds the upload endpoints. Uploading a new file uses the same permissions as `create`.

## Uploading a file

| Step | Request | Send | Get back |
|---|---|---|---|
| 1. Start | `POST /documents/upload/` | `field`, `filename` and `size` in bytes | `upload_id` and `offset` |
| 2. Send a chunk | `PUT /documents/upload/{upload_id}/` | raw bytes | the new `offset` |
| 3. Complete | `POST /documents/upload/{upload_id}/complete/` | the other fields | the created object |

Repeat step 2 until the whole file is sent. Each chunk needs these headers:

- `Content-Type: application/octet-stream`
- `Content-Length`: the size of the chunk
- `Upload-Offset`: the last `offset` you got back

Example client:

```python
import os
import requests

url = "https://example.com/documents/upload/"
path = "video.mp4"
chunk_size = 5 * 1024 * 1024

session = requests.Session()
session.headers["Authorization"] = "Token ..."

size = os.path.getsize(path)
response = session.post(url, json={"field": "file", "filename": path, "size": size})
response.raise_for_status()
upload = response.json()
upload_url = f"{url}{upload['upload_id']}/"
offset = upload["offset"]

with open(path, "rb") as file:
    while offset < size:
        file.seek(offset)
        response = session.put(
            upload_url,
            data=file.read(chunk_size),
            headers={
                "Content-Type": "application/octet-stream",
                "Upload-Offset": str(offset),
            },
        )
        response.raise_for_status()
        offset = response.json()["offset"]

response = session.post(f"{upload_url}complete/", json={"title": "My video"})
response.raise_for_status()
```

### Replacing a file

To replace the file of an existing object, use the same three steps under its URL:

- `POST /documents/{id}/upload/`
- `PUT /documents/{id}/upload/{upload_id}/`
- `POST /documents/{id}/upload/{upload_id}/complete/`

This works like a normal `PATCH`: it uses the same permissions, and fields you do not send keep their values. The old file stays in use until the last step, and Django does not delete it from storage afterwards.

These URLs exist only if your viewset supports `PATCH`.

### Resuming

If `Upload-Offset` is wrong, nothing is written. You get a `409` with the correct `offset`, so continue from there.

A `409` without an `offset` means another request is using the upload. Try again later.

If the file is incomplete, step 3 returns a `409` with the current `offset`. Send the rest and try again.

If step 3 returns a `400`, fix the fields and send it again. The file is kept.

To resume after a pause, keep the `upload_id`. Send an empty chunk with `Content-Length: 0` and `Upload-Offset: 0` to get the current `offset`, in a `200` or a `409`.

## Settings

All settings are optional. They go in your Django settings file.

| Setting | Default | Meaning |
|---|---|---|
| `CHUNK_UPLOAD_TEMP_DIR` | `drf_chunk_upload` in the system temp folder | Folder for unfinished uploads |
| `CHUNK_UPLOAD_MAX_SIZE` | `None` (no limit) | Largest allowed file, in bytes |
| `CHUNK_UPLOAD_REQUIRE_SIZE` | `True` | Whether clients must send `size` at start |
| `CHUNK_UPLOAD_EXPIRE_SECONDS` | `604800` (7 days) | Idle time after which the cleanup command deletes an upload |

In production, use a private temp folder and set a maximum size. If you run several servers, they must share the folder.

Set `CHUNK_UPLOAD_REQUIRE_SIZE = False` only if clients send data of unknown size, such as a live recording. Without `size`, the server cannot tell if a file is incomplete.

### Limits per viewset

`max_upload_size` replaces `CHUNK_UPLOAD_MAX_SIZE` for one viewset. For a limit that depends on the user, override `get_max_upload_size()`.

```python
class AvatarViewSet(ChunkedUploadMixin, ModelViewSet):
    max_upload_size = 5 * 1024 * 1024
```

### Cleaning up

Add `"drf_chunk_upload"` to `INSTALLED_APPS` and run this command regularly, for example with cron:

```
python manage.py clean_chunk_uploads
```

### Throttling

Chunks do not count towards the throttles of your viewset. Starting and completing do. To limit chunks separately, set `chunk_throttle_classes`:

```python
class DocumentViewSet(ChunkedUploadMixin, ModelViewSet):
    chunk_throttle_classes = [ChunkRateThrottle]
```

Give that throttle its own `scope`, so chunks are counted separately.

## Limits

- If the response to step 3 is lost, the object may already exist. Sending step 3 again then returns a `404`.
- The system may clean its temp folder and delete paused uploads. Set `CHUNK_UPLOAD_TEMP_DIR` to avoid this.
- Abandoned uploads stay on disk until you run the cleanup command.
- Completing calls `perform_create` or `perform_update`, not a custom `create()` or `update()`.
- If saving fails after the file has moved to storage, start the upload again.
- If your viewset sets `http_method_names`, include `put`.
- Anyone who has the id of an anonymous upload can use it, unless they are logged in.

## More

- [Changelog](CHANGELOG.md)
- [Contributing](CONTRIBUTING.md)
- [License](LICENSE) (MIT)

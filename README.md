# django-batch-upload

Upload big files in chunks with Django REST Framework.

Add one mixin to your viewset. Your models stay the same. It works with `FileField`s only.

## Install

```
pip install git+https://github.com/oktayelb/drf-chunk-upoad.git
```

Requires Python 3.10+, Django 4.2+ and DRF 3.14+.

## Setup

Put the mixin before the DRF base class:

```python
from django_batch_upload import ChunkedUploadMixin
from rest_framework.viewsets import ModelViewSet

class DocumentViewSet(ChunkedUploadMixin, ModelViewSet):
    queryset = Document.objects.all()
    serializer_class = DocumentSerializer
```

A DRF router adds the upload endpoints. They use the same permissions as `create`.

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

### Resuming

If `Upload-Offset` is wrong, nothing is written. You get a `409` with the correct `offset`, so continue from there.

A `409` without an `offset` means another request is using the upload. Try again later.

If the file is incomplete, step 3 returns a `409` with the current `offset`. Send the rest and try again.

If step 3 returns a `400`, fix the fields and send it again. The file is kept.

To resume after a pause, keep the `upload_id`. Send an empty chunk with `Content-Length: 0` and `Upload-Offset: 0` to get the current `offset`, in a `200` or a `409`.

## Settings

`BATCH_UPLOAD_TEMP_DIR` is the folder for unfinished uploads. The default is `django_batch_upload` in the system temp folder.

In production, use a private folder. If you run several servers, they must share it.

### Throttling

Chunks do not count towards the throttles of your viewset. Starting and completing do. To limit chunks separately, set `chunk_throttle_classes`:

```python
class DocumentViewSet(ChunkedUploadMixin, ModelViewSet):
    chunk_throttle_classes = [ChunkRateThrottle]
```

Give that throttle its own `scope`, so chunks are counted separately.

## Limits

- There is no maximum upload size.
- If the response to step 3 is lost, the object may already exist. Sending step 3 again then returns a `404`.
- The system may clean its temp folder and delete paused uploads. Set `BATCH_UPLOAD_TEMP_DIR` to avoid this.
- Abandoned uploads are not deleted.
- Completing calls `perform_create`, not a custom `create()`.
- If saving fails after the file has moved to storage, start the upload again.
- If your viewset sets `http_method_names`, include `put`.
- Anyone who has the id of an anonymous upload can use it, unless they are logged in.

## More

- [Changelog](CHANGELOG.md)
- [Contributing](CONTRIBUTING.md)
- [License](LICENSE) (MIT)

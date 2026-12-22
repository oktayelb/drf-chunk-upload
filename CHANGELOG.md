# Changelog

## 0.1.0 - 2026-12-22

First version.

- `ChunkedUploadMixin` with endpoints to start an upload, send chunks and complete it.
- Uploads can be resumed from the last offset.
- Upload ids are signed and tied to the user who started the upload.
- `BATCH_UPLOAD_TEMP_DIR` setting for unfinished uploads.

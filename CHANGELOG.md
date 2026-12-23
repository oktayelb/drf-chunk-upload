# Changelog

## Unreleased

First version.

- `ChunkedUploadMixin` to upload a file in chunks, for new and existing objects.
- Uploads can be paused and resumed.
- Upload ids are signed and tied to the user and the object.
- Chunks do not count towards the throttles of the viewset.
- Settings: `CHUNK_UPLOAD_TEMP_DIR`, `CHUNK_UPLOAD_MAX_SIZE` and `CHUNK_UPLOAD_REQUIRE_SIZE`.

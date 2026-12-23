# Changelog

## Unreleased

- Added: chunked uploads can replace the file of an existing object.
- Changed: the package is now `drf-chunk-upload`, imported as `drf_chunk_upload`. Settings start with `CHUNK_UPLOAD_` instead of `BATCH_UPLOAD_`.
- Added: `CHUNK_UPLOAD_MAX_SIZE` setting and `max_upload_size` on viewsets.
- Added: `CHUNK_UPLOAD_REQUIRE_SIZE` setting to accept uploads of unknown size.
- Added: `clean_chunk_uploads` command and `CHUNK_UPLOAD_EXPIRE_SECONDS` setting.
- Changed: starting an upload now requires `size`. Incomplete files can no longer be completed.
- Changed: chunks no longer count towards the throttles of the viewset. Use `chunk_throttle_classes` to limit them.
- Fixed: simultaneous complete requests could create duplicate objects when the storage closes the file while saving.
- Fixed: filenames too long for the filesystem are now refused at start. The limit is 240 bytes.

## 0.1.0 - 2026-12-22

First version.

- `ChunkedUploadMixin` with endpoints to start an upload, send chunks and complete it.
- Uploads can be resumed from the last offset.
- Upload ids are signed and tied to the user who started the upload.
- `BATCH_UPLOAD_TEMP_DIR` setting for unfinished uploads.

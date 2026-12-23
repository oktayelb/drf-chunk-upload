from django.contrib.auth.models import Permission, User
from django.core.files.base import ContentFile
from django.urls import NoReverseMatch

from tests.models import Document
from tests.upload_api import UploadAPITestCase


class UpdateUploadTestCase(UploadAPITestCase):
    def create_document(self, owner=None):
        return Document.objects.create(
            title="Original", file=ContentFile(b"old", name="old.txt"), owner=owner
        )

    def start_update(self, document, size=5):
        return self.client.post(
            self.get_url("update-upload", pk=document.pk),
            {"field": "file", "filename": "new.txt", "size": size},
            format="json",
        )

    def send_update_chunk(self, document, upload_id, content, offset):
        return self.client.put(
            self.get_url("update-upload-chunk", pk=document.pk, upload_id=upload_id),
            content,
            content_type="application/octet-stream",
            HTTP_UPLOAD_OFFSET=str(offset),
        )

    def complete_update(self, document, upload_id, data):
        return self.client.post(
            self.get_url("update-upload-complete", pk=document.pk, upload_id=upload_id),
            data,
            format="json",
        )

    def upload_update(self, document, content=b"hello"):
        started = self.start_update(document, size=len(content))
        self.assertEqual(started.status_code, 201, started.data)
        upload_id = started.data["upload_id"]
        sent = self.send_update_chunk(document, upload_id, content, 0)
        self.assertEqual(sent.status_code, 200, sent.data)
        return upload_id

    def assert_file_content(self, document, content):
        document.refresh_from_db()
        with document.file.open() as stored_file:
            self.assertEqual(stored_file.read(), content)


class UpdateUploadTests(UpdateUploadTestCase):
    def setUp(self):
        super().setUp()
        self.document = self.create_document()

    def test_file_is_replaced_and_other_fields_are_kept(self):
        upload_id = self.upload_update(self.document)
        self.assert_file_content(self.document, b"old")

        response = self.complete_update(self.document, upload_id, {})

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["title"], "Original")
        self.assert_file_content(self.document, b"hello")
        self.assertEqual(Document.objects.count(), 1)
        self.assertEqual(list(self.upload_directory.iterdir()), [])

    def test_other_fields_can_be_changed_too(self):
        upload_id = self.upload_update(self.document)

        self.complete_update(self.document, upload_id, {"title": "Changed"})

        self.document.refresh_from_db()
        self.assertEqual(self.document.title, "Changed")

    def test_validation_error_keeps_the_object_and_the_upload(self):
        upload_id = self.upload_update(self.document)

        refused = self.complete_update(self.document, upload_id, {"title": ""})

        self.assertEqual(refused.status_code, 400)
        self.assert_file_content(self.document, b"old")
        accepted = self.complete_update(self.document, upload_id, {})
        self.assertEqual(accepted.status_code, 200)

    def test_incomplete_upload_is_refused(self):
        upload_id = self.start_update(self.document, size=9).data["upload_id"]
        self.send_update_chunk(self.document, upload_id, b"hello", 0)

        response = self.complete_update(self.document, upload_id, {})

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data["offset"], 5)
        self.assert_file_content(self.document, b"old")

    def test_id_works_only_for_its_own_object(self):
        upload_id = self.upload_update(self.document)
        other_document = self.create_document()

        chunk = self.send_update_chunk(other_document, upload_id, b"", 5)
        update = self.complete_update(other_document, upload_id, {})
        create = self.complete(upload_id, {"title": "Film"})

        self.assertEqual(chunk.status_code, 404)
        self.assertEqual(update.status_code, 404)
        self.assertEqual(create.status_code, 404)
        self.assert_file_content(other_document, b"old")

    def test_id_of_a_new_upload_cannot_update_an_object(self):
        upload_id = self.upload(b"hello")

        response = self.complete_update(self.document, upload_id, {})

        self.assertEqual(response.status_code, 404)
        self.assert_file_content(self.document, b"old")

    def test_missing_object_is_not_found(self):
        upload_id = self.upload_update(self.document)
        deleted_document = Document(pk=self.document.pk)
        self.document.delete()

        self.assertEqual(self.start_update(deleted_document).status_code, 404)
        response = self.complete_update(deleted_document, upload_id, {})
        self.assertEqual(response.status_code, 404)


class UpdatePermissionTests(UpdateUploadTestCase):
    def test_model_permissions_require_change_instead_of_add(self):
        self.basename = "model-permissions"
        document = self.create_document()
        for codename, expected_status in [
            ("add_document", 403),
            ("change_document", 201),
        ]:
            with self.subTest(codename=codename):
                user = User.objects.create_user(codename)
                user.user_permissions.add(Permission.objects.get(codename=codename))
                self.client.force_authenticate(user)

                response = self.start_update(document)

                self.assertEqual(response.status_code, expected_status)

    def test_object_permissions_are_checked_as_patch_in_every_step(self):
        self.basename = "owner-only"
        owner = User.objects.create_user("owner")
        document = self.create_document(owner)
        self.client.force_authenticate(owner)
        upload_id = self.upload_update(document)
        document.owner = User.objects.create_user("new owner")
        document.save()

        started = self.start_update(document)
        chunk = self.send_update_chunk(document, upload_id, b"a", 5)
        completed = self.complete_update(document, upload_id, {})

        self.assertEqual(started.status_code, 403)
        self.assertEqual(chunk.status_code, 403)
        self.assertEqual(completed.status_code, 403)
        self.assert_file_content(document, b"old")


class UpdateThrottleTests(UpdateUploadTestCase):
    basename = "throttled"

    def test_update_chunks_do_not_count_as_requests(self):
        document = self.create_document()
        upload_id = self.start_update(document).data["upload_id"]

        for offset in range(5):
            response = self.send_update_chunk(document, upload_id, b"a", offset)
            self.assertEqual(response.status_code, 200)


class AvailableEndpointsTests(UpdateUploadTestCase):
    def has_url(self, basename, name, **kwargs):
        self.basename = basename
        try:
            self.get_url(name, **kwargs)
        except NoReverseMatch:
            return False
        return True

    def test_endpoints_follow_what_the_viewset_supports(self):
        for basename, can_create, can_update in [
            ("document", True, True),
            ("create-only", True, False),
            ("read-only", False, False),
            ("without-patch", True, False),
        ]:
            with self.subTest(basename=basename):
                self.assertEqual(self.has_url(basename, "upload"), can_create)
                self.assertEqual(
                    self.has_url(basename, "update-upload", pk=1), can_update
                )

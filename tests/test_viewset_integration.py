from django.contrib.auth.models import Permission, User
from django.core.files.base import ContentFile

from tests.models import Document
from tests.upload_api import UploadAPITestCase


class OrdinaryCreateTests(UploadAPITestCase):
    def test_multipart_create_still_works(self):
        response = self.client.post(
            self.get_url("list"),
            {"title": "Notes", "file": ContentFile(b"hello", name="notes.txt")},
            format="multipart",
        )

        self.assertEqual(response.status_code, 201)
        document = Document.objects.get()
        self.assertEqual(document.title, "Notes")
        self.assertEqual(document.file.name, "documents/notes.txt")
        stored_file = self.media_directory / document.file.name
        self.assertEqual(stored_file.read_bytes(), b"hello")


class ActionBranchingTests(UploadAPITestCase):
    basename = "action-branching"

    def setUp(self):
        super().setUp()
        self.admin = User.objects.create_user("admin", is_staff=True)

    def test_upload_requests_use_the_create_permissions_and_serializer(self):
        self.client.force_authenticate(self.admin)

        upload_id = self.upload(b"hello")
        response = self.complete(upload_id, {"title": "Film"})

        self.assertEqual(response.status_code, 201)
        self.assertEqual(set(response.data), {"id", "title", "file"})

    def test_user_denied_create_cannot_start(self):
        response = self.start()

        self.assertEqual(response.status_code, 403)
        self.assertFalse(self.upload_directory.exists())

    def test_user_denied_create_cannot_send_a_chunk(self):
        self.client.force_authenticate(self.admin)
        upload_id = self.start_and_get_id()
        self.admin.is_staff = False

        response = self.send_chunk(upload_id, b"hello", 0)

        self.assertEqual(response.status_code, 403)
        temp_path = self.get_temp_path(upload_id, self.admin)
        self.assertEqual(temp_path.read_bytes(), b"")

    def test_user_denied_create_cannot_complete(self):
        self.client.force_authenticate(self.admin)
        upload_id = self.upload(b"hello")
        self.admin.is_staff = False

        response = self.complete(upload_id, {"title": "Film"})

        self.assertEqual(response.status_code, 403)
        self.assertFalse(Document.objects.exists())

    def test_ordinary_actions_keep_their_own_action(self):
        document = Document.objects.create(title="Notes", file="documents/notes.txt")
        detail_url = self.get_url("detail", pk=document.pk)
        expected = {"id": document.pk, "title": "Notes"}

        listed = self.client.get(self.get_url("list"))
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(listed.data, [expected])

        retrieved = self.client.get(detail_url)
        self.assertEqual(retrieved.status_code, 200)
        self.assertEqual(retrieved.data, expected)

        updated = self.client.put(detail_url, {"title": "Changed"}, format="json")
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.data, {"id": document.pk, "title": "Changed"})

        deleted = self.client.delete(detail_url)
        self.assertEqual(deleted.status_code, 204)
        self.assertFalse(Document.objects.exists())


class ModelPermissionsTests(UploadAPITestCase):
    basename = "model-permissions"

    def create_user_with_permissions(self, *codenames):
        user = User.objects.create_user("_".join(codenames) or "without_permissions")
        permissions = Permission.objects.filter(
            codename__in=codenames, content_type__app_label="tests"
        )
        self.assertEqual(permissions.count(), len(codenames))
        user.user_permissions.set(permissions)
        return user

    def put_document(self, document):
        return self.client.put(
            self.get_url("detail", pk=document.pk),
            {"title": "Changed", "file": ContentFile(b"new", name="new.txt")},
            format="multipart",
        )

    def delete_document(self, document):
        return self.client.delete(self.get_url("detail", pk=document.pk))

    def test_user_with_only_add_can_use_the_full_flow(self):
        self.client.force_authenticate(
            self.create_user_with_permissions("add_document")
        )

        upload_id = self.upload(b"hello")
        response = self.complete(upload_id, {"title": "Film"})

        self.assertEqual(response.status_code, 201)
        self.assertEqual(Document.objects.count(), 1)

    def test_user_without_add_cannot_use_any_upload_endpoint(self):
        user = self.create_user_with_permissions("change_document", "delete_document")
        self.client.force_authenticate(user)

        self.assertEqual(self.start().status_code, 403)
        self.assertEqual(self.send_chunk("any-id", b"hello", 0).status_code, 403)
        self.assertEqual(self.complete("any-id", {}).status_code, 403)

    def test_ordinary_put_and_delete_are_refused_with_only_add(self):
        document = Document.objects.create(title="Notes", file="documents/notes.txt")
        self.client.force_authenticate(
            self.create_user_with_permissions("add_document")
        )

        self.assertEqual(self.put_document(document).status_code, 403)
        self.assertEqual(self.delete_document(document).status_code, 403)
        document.refresh_from_db()
        self.assertEqual(document.title, "Notes")

    def test_ordinary_put_and_delete_work_with_their_own_permissions(self):
        document = Document.objects.create(title="Notes", file="documents/notes.txt")

        self.client.force_authenticate(
            self.create_user_with_permissions("change_document")
        )
        self.assertEqual(self.put_document(document).status_code, 200)

        self.client.force_authenticate(
            self.create_user_with_permissions("delete_document")
        )
        self.assertEqual(self.delete_document(document).status_code, 204)


class OptionsTests(UploadAPITestCase):
    def test_options_on_upload_urls_does_not_fail(self):
        admin = User.objects.create_superuser("admin")
        for basename in ["document", "action-branching", "model-permissions"]:
            self.basename = basename
            for user in [admin, None]:
                with self.subTest(basename=basename, user=user):
                    self.client.force_authenticate(user)

                    start = self.client.options(self.get_url("upload"))
                    chunk = self.client.options(
                        self.get_url("upload-chunk", upload_id="any-id")
                    )
                    complete = self.client.options(
                        self.get_url("upload-complete", upload_id="any-id")
                    )

                    self.assertLess(start.status_code, 500)
                    self.assertLess(chunk.status_code, 500)
                    self.assertLess(complete.status_code, 500)

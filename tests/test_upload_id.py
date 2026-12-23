from django.contrib.auth.models import AnonymousUser, User
from django.core import signing
from django.test import SimpleTestCase
from rest_framework.exceptions import NotFound

from drf_chunk_upload.upload_id import create_upload_id, read_upload_id
from tests.models import Document


class UploadIdTests(SimpleTestCase):
    def setUp(self):
        self.user = User(pk=1)
        self.other_user = User(pk=2)

    def create_for(self, user):
        return create_upload_id("abc123", "file", "video.mp4", 5, user)

    def assert_invalid(self, upload_id, user):
        with self.assertRaises(NotFound):
            read_upload_id(upload_id, user)

    def test_round_trip(self):
        for user in [self.user, AnonymousUser(), None]:
            with self.subTest(user=repr(user)):
                upload = read_upload_id(self.create_for(user), user)

                self.assertEqual(upload["temp_id"], "abc123")
                self.assertEqual(upload["field"], "file")
                self.assertEqual(upload["filename"], "video.mp4")
                self.assertEqual(upload["size"], 5)

    def test_changed_payload_is_refused(self):
        original = self.create_for(self.user)
        other = create_upload_id("other", "file", "video.mp4", 5, self.user)
        original_signature = original.split(":", 1)[1]
        other_payload = other.split(":", 1)[0]

        self.assert_invalid(f"{other_payload}:{original_signature}", self.user)

    def test_unsigned_text_is_refused(self):
        for upload_id in ["", "abc123", "a:b:c"]:
            with self.subTest(upload_id=upload_id):
                self.assert_invalid(upload_id, self.user)

    def test_value_signed_for_another_purpose_is_refused(self):
        upload = read_upload_id(self.create_for(self.user), self.user)

        self.assert_invalid(signing.dumps(upload), self.user)

    def test_other_user_is_refused(self):
        self.assert_invalid(self.create_for(self.user), self.other_user)

    def test_anonymous_cannot_use_the_id_of_a_logged_in_user(self):
        self.assert_invalid(self.create_for(self.user), AnonymousUser())

    def test_logged_in_user_cannot_use_an_anonymous_id(self):
        self.assert_invalid(self.create_for(AnonymousUser()), self.user)

    def test_id_works_only_for_its_own_object(self):
        document = Document(pk=1)
        upload_id = create_upload_id(
            "abc123", "file", "video.mp4", 5, self.user, document
        )

        upload = read_upload_id(upload_id, self.user, document)

        self.assertEqual(upload["temp_id"], "abc123")
        for other_instance in [Document(pk=2), None]:
            with self.subTest(other_instance=other_instance):
                with self.assertRaises(NotFound):
                    read_upload_id(upload_id, self.user, other_instance)

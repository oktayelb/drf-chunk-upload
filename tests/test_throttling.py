from django.core.cache import cache

from tests.upload_api import UploadAPITestCase


class ThrottlingTestCase(UploadAPITestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        self.addCleanup(cache.clear)

    def send_single_byte_chunks(self, upload_id, count):
        return [
            self.send_chunk(upload_id, b"a", offset).status_code
            for offset in range(count)
        ]


class ViewSetThrottleTests(ThrottlingTestCase):
    basename = "throttled"

    def test_chunks_do_not_count_as_requests(self):
        upload_id = self.start_and_get_id()

        statuses = self.send_single_byte_chunks(upload_id, 5)

        self.assertEqual(statuses, [200] * 5)
        self.assertEqual(self.start().status_code, 201)

    def test_start_and_complete_are_still_throttled(self):
        upload_id = self.start_and_get_id()
        self.start()

        self.assertEqual(self.start().status_code, 429)
        self.assertEqual(self.complete(upload_id, {}).status_code, 429)


class ChunkThrottleTests(ThrottlingTestCase):
    basename = "throttled-chunks"

    def test_chunks_have_their_own_limit(self):
        upload_id = self.start_and_get_id()

        statuses = self.send_single_byte_chunks(upload_id, 4)

        self.assertEqual(statuses, [200, 200, 200, 429])
        self.assertEqual(self.start().status_code, 201)

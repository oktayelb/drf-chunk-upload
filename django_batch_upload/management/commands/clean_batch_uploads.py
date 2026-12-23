from django.core.management.base import BaseCommand

from django_batch_upload import temp_storage
from django_batch_upload.upload_settings import get_expire_seconds


class Command(BaseCommand):
    help = "Delete unfinished uploads that received no data for a while."

    def handle(self, *args, **options):
        deleted_count = temp_storage.delete_expired_temp_files(get_expire_seconds())
        self.stdout.write(f"Deleted {deleted_count} unfinished uploads.")

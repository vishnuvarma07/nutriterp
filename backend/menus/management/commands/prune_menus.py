from datetime import datetime
from zoneinfo import ZoneInfo

from django.core.management.base import BaseCommand

from menus.models import MenuEntry


class Command(BaseCommand):
    help = "Delete menu entries dated before today"

    def handle(self, *args, **options):
        today = datetime.now(ZoneInfo("America/New_York")).date()
        deleted, _ = MenuEntry.objects.filter(date__lt=today).delete()
        self.stdout.write(f"Deleted {deleted} old menu entries.")

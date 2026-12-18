from datetime import datetime
from urllib.parse import parse_qs, urlparse
from zoneinfo import ZoneInfo

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from menus.models import MenuEntry
from menus.scraper import scrape_menu

class Command(BaseCommand):
    help = "Scrape menu entries from the specified URL"

    def add_arguments(self, parser):
        parser.add_argument("menu_url")
        parser.add_argument("--hall", required = True)

    def handle(self, *args, **options):
        menu_url = options["menu_url"]
        hall = options["hall"]
        query = parse_qs(urlparse(menu_url).query)

        try:
            menu_date = datetime.strptime(query["dtdate"][0], "%m/%d/%Y").date()
            meal = query["mealName"][0].strip().lower()
        except (KeyError, ValueError) as error:
            raise CommandError("Invalid menu URL: missing required query parameters")

        today = datetime.now(ZoneInfo("America/New_York")).date()
        if menu_date != today:
            raise CommandError("Menu date does not match today's date")

        foods = scrape_menu(menu_url)
        if not foods:
            raise CommandError("No food items found in the menu")

        entries = [
            MenuEntry(
                dining_hall = hall,
                meal = meal,
                date = menu_date,
                name = food["name"],
                station = food["station"],
                serving_size = food["serving_size"],
                label_url = food["label_url"],
                **food["nutrition"]
            )
            for food in foods
        ]

        with transaction.atomic():
            MenuEntry.objects.filter(
                dining_hall = hall,
                date = menu_date,
                meal = meal
            ).delete()
            MenuEntry.objects.bulk_create(entries)

        self.stdout.write(f"Saved {len(entries)} foods for {hall} {meal}.")        

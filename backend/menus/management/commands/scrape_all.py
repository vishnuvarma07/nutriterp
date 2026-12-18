from datetime import datetime
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

import requests
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

BASE_URL = "https://nutrition.umd.edu/longmenu.aspx"

# Dining hall name as stored in the database -> location number on the site
HALLS = {
    "Yahentamitsi": 19,
    "South": 16,
    "251 North": 51,
}
MEALS = ["Breakfast", "Lunch", "Dinner"]


class Command(BaseCommand):
    help = "Scrape today's breakfast, lunch and dinner for every dining hall"

    def handle(self, *args, **options):
        today = datetime.now(ZoneInfo("America/New_York")).date()
        failures = []

        for hall, location in HALLS.items():
            for meal in MEALS:
                query = urlencode({
                    "locationNum": location,
                    "dtdate": f"{today:%m/%d/%Y}",
                    "mealName": meal,
                })
                url = f"{BASE_URL}?{query}"
                try:
                    call_command("scrape_menu", url, hall=hall, stdout=self.stdout)
                except (CommandError, requests.RequestException) as error:
                    # Keep going so one bad page doesn't skip the rest
                    failures.append(f"{hall} {meal}: {error}")

        if failures:
            raise CommandError(
                f"{len(failures)} scrape(s) failed:\n" + "\n".join(failures)
            )

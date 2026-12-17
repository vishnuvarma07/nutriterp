from datetime import datetime
from io import StringIO
from unittest.mock import patch
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from menus.models import MenuEntry
from menus.scraper import scrape_menu


class MenuListViewTests(TestCase):
    def setUp(self):
        self.today = datetime.now(ZoneInfo("America/New_York")).date()
        for hall, meal, name in [
            ("South", "lunch", "Rice"),
            ("North", "lunch", "Beans"),
            ("South", "dinner", "Soup"),
        ]:
            MenuEntry.objects.create(
                dining_hall=hall, meal=meal, date=self.today,
                name=name, label_url="https://example.com/label",
            )

    def test_filters_by_dining_hall(self):
        response = self.client.get("/menu/", {"hall": "South"})
        self.assertEqual(response.status_code, 200)
        names = sorted(f["name"] for f in response.json()["foods"])
        self.assertEqual(names, ["Rice", "Soup"])

    def test_filters_by_hall_and_meal(self):
        response = self.client.get("/menu/", {"hall": "South", "meal": "lunch"})
        names = [f["name"] for f in response.json()["foods"]]
        self.assertEqual(names, ["Rice"])


class ScrapeMenuTests(TestCase):
    def setUp(self):
        today = datetime.now(ZoneInfo("America/New_York")).date()
        self.url = f"https://example.com/menu?dtdate={today:%m/%d/%Y}&mealName=Lunch"

    @patch("menus.scraper.fetch_page")
    def test_command_saves_scraper_output_and_replaces_previous_entries(self, fetch_page):
        menu = BeautifulSoup('<a href="label.aspx?id=1">Rice</a>', "html.parser")
        label = BeautifulSoup(
            "Serving Size 1 cup (approx 150g) Calories per serving 200 "
            "Protein 4 g Total Carbohydrate 45 g Total Fat 1 g",
            "html.parser",
        )
        fetch_page.side_effect = [menu, label, menu, label]

        for _ in range(2):
            call_command("scrape_menu", self.url, hall="South", stdout=StringIO())

        entry = MenuEntry.objects.get()
        self.assertEqual(entry.name, "Rice")
        self.assertEqual(entry.meal, "lunch")
        self.assertEqual(entry.label_url, "https://example.com/label.aspx?id=1")
        self.assertEqual(entry.serving_size, "1 cup (approx 150g)")
        self.assertEqual(
            (entry.calories, entry.protein, entry.carbs, entry.fat), (200, 4, 45, 1)
        )

    @patch("menus.scraper.fetch_page")
    def test_empty_menu_reports_command_error(self, fetch_page):
        fetch_page.return_value = BeautifulSoup("<p>No menu available</p>", "html.parser")
        self.assertEqual(scrape_menu(self.url), [])
        with self.assertRaisesMessage(CommandError, "No food items found"):
            call_command("scrape_menu", self.url, hall="South", stdout=StringIO())

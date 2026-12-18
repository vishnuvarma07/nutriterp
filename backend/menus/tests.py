from datetime import datetime, timedelta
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


class ScrapeAllTests(TestCase):
    @patch("menus.management.commands.scrape_all.call_command")
    def test_scrapes_every_hall_and_meal_for_today(self, call_command_mock):
        call_command("scrape_all", stdout=StringIO())

        self.assertEqual(call_command_mock.call_count, 9)
        calls = [(c.args[1], c.kwargs["hall"]) for c in call_command_mock.call_args_list]
        halls = {hall for _, hall in calls}
        self.assertEqual(halls, {"Yahentamitsi", "South", "251 North"})
        for url, _ in calls:
            self.assertIn("dtdate=", url)
        self.assertIn("locationNum=19", calls[0][0])

    @patch("menus.management.commands.scrape_all.call_command")
    def test_one_failure_does_not_stop_other_scrapes(self, call_command_mock):
        call_command_mock.side_effect = [CommandError("boom")] + [None] * 8

        with self.assertRaisesMessage(CommandError, "1 scrape(s) failed"):
            call_command("scrape_all", stdout=StringIO())
        self.assertEqual(call_command_mock.call_count, 9)


class PruneMenusTests(TestCase):
    def test_deletes_only_entries_before_today(self):
        today = datetime.now(ZoneInfo("America/New_York")).date()
        yesterday = today - timedelta(days=1)
        for day in (yesterday, today):
            MenuEntry.objects.create(
                dining_hall="South", meal="lunch", date=day,
                name=f"Item {day}", label_url="https://example.com/label",
            )

        call_command("prune_menus", stdout=StringIO())

        self.assertEqual(list(MenuEntry.objects.values_list("date", flat=True)), [today])

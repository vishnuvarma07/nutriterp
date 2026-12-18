import base64
import json
import os
from datetime import datetime, timedelta
from io import StringIO
from types import SimpleNamespace
from unittest.mock import patch
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from menus.estimate import EstimateError, estimate_portions
from menus.models import MenuEntry
from menus.scraper import scrape_menu


def make_photo(content_type="image/jpeg"):
    return SimpleUploadedFile("plate.jpg", b"fake image bytes", content_type=content_type)


class EstimateMealTests(TestCase):
    def setUp(self):
        today = datetime.now(ZoneInfo("America/New_York")).date()
        self.chicken = MenuEntry.objects.create(
            dining_hall="South", meal="lunch", date=today, name="Chicken",
            label_url="https://example.com/1", serving_size="4 oz",
            calories=200, protein=30, carbs=0, fat=8,
        )
        self.rice = MenuEntry.objects.create(
            dining_hall="South", meal="lunch", date=today, name="Rice",
            label_url="https://example.com/2", serving_size="1 cup",
            calories=150, protein=3, carbs=33, fat=None,
        )

    def post(self, item_ids=None, **overrides):
        if item_ids is None:
            item_ids = [self.chicken.id, self.rice.id]
        data = {"photo": make_photo(), "hall": "South", "meal": "Lunch", "item_ids": item_ids}
        data.update(overrides)
        return self.client.post("/api/estimate/", data)

    @patch("menus.views.estimate_portions")
    def test_totals_come_from_menu_data_scaled_by_portion(self, estimate):
        estimate.return_value = [
            {"menu_id": self.chicken.id, "portion": 1.5},
            {"menu_id": self.rice.id, "portion": 0.5},
        ]

        response = self.post()

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["totals"], {
            "calories": 375.0, "protein": 46.5, "carbs": 16.5, "fat": 12.0,
        })
        self.assertEqual([i["name"] for i in body["items"]], ["Chicken", "Rice"])
        self.assertTrue(all(i["from_photo"] for i in body["items"]))
        self.assertTrue(body["items"][1]["missing_nutrition"])
        # Gemini is only sent the items the user picked
        sent = estimate.call_args.args[2]
        self.assertEqual({e.id for e in sent}, {self.chicken.id, self.rice.id})

    @patch("menus.views.estimate_portions")
    def test_only_picked_items_are_sent(self, estimate):
        estimate.return_value = []

        self.post(item_ids=[self.rice.id])

        self.assertEqual([e.id for e in estimate.call_args.args[2]], [self.rice.id])

    @patch("menus.views.estimate_portions")
    def test_skipped_or_bad_portions_default_to_one_serving(self, estimate):
        estimate.return_value = [
            {"menu_id": 99999, "portion": 2},
            {"menu_id": self.chicken.id, "portion": 50},
            {"menu_id": self.rice.id, "portion": "lots"},
            "not a dict",
        ]

        body = self.post().json()

        self.assertEqual(
            [(i["name"], i["portion"], i["from_photo"]) for i in body["items"]],
            [("Chicken", 1.0, False), ("Rice", 1.0, False)],
        )
        self.assertEqual(body["totals"]["calories"], 350.0)

    def test_missing_fields_are_rejected(self):
        response = self.client.post("/api/estimate/", {"hall": "South", "meal": "lunch"})
        self.assertEqual(response.status_code, 400)

    def test_no_items_picked_is_rejected(self):
        response = self.post(item_ids=[])
        self.assertEqual(response.status_code, 400)

    def test_non_numeric_item_ids_are_rejected(self):
        response = self.post(item_ids=["abc"])
        self.assertEqual(response.status_code, 400)

    def test_too_many_items_are_rejected(self):
        response = self.post(item_ids=list(range(1, 30)))
        self.assertEqual(response.status_code, 400)

    def test_non_image_upload_is_rejected(self):
        response = self.post(photo=make_photo("application/pdf"))
        self.assertEqual(response.status_code, 400)

    def test_items_from_another_hall_return_404(self):
        response = self.post(hall="251 North")
        self.assertEqual(response.status_code, 404)

    @patch("menus.views.estimate_portions", side_effect=EstimateError("503 unavailable"))
    def test_gemini_failure_returns_502(self, estimate):
        response = self.post()
        self.assertEqual(response.status_code, 502)
        self.assertIn("503 unavailable", response.json()["error"])

    def test_get_is_not_allowed(self):
        self.assertEqual(self.client.get("/api/estimate/").status_code, 405)


class EstimatePortionsTests(TestCase):
    def setUp(self):
        today = datetime.now(ZoneInfo("America/New_York")).date()
        self.items = [MenuEntry.objects.create(
            dining_hall="South", meal="lunch", date=today, name="Rice",
            label_url="https://example.com/2", serving_size="1 cup",
        )]

    @patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"})
    @patch("google.genai.Client")
    def test_sends_image_and_items_and_parses_json(self, client_class):
        create = client_class.return_value.interactions.create
        create.return_value = SimpleNamespace(
            output_text=json.dumps({"items": [{"menu_id": self.items[0].id, "portion": 1}]})
        )

        portions = estimate_portions(b"jpeg bytes", "image/jpeg", self.items)

        self.assertEqual(portions, [{"menu_id": self.items[0].id, "portion": 1}])
        client_kwargs = client_class.call_args.kwargs
        self.assertEqual(client_kwargs["api_key"], "test-key")
        self.assertEqual(client_kwargs["http_options"].timeout, 30000)
        kwargs = create.call_args.kwargs
        self.assertEqual(kwargs["timeout"], 30)
        text_part, image_part = kwargs["input"]
        self.assertIn(f"id={self.items[0].id}: Rice (one serving = 1 cup)", text_part["text"])
        self.assertEqual(image_part["mime_type"], "image/jpeg")
        self.assertEqual(base64.b64decode(image_part["data"]), b"jpeg bytes")
        self.assertEqual(kwargs["response_format"]["mime_type"], "application/json")

    @patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"})
    @patch("google.genai.Client")
    def test_invalid_json_raises_estimate_error(self, client_class):
        client_class.return_value.interactions.create.return_value = SimpleNamespace(
            output_text="not json"
        )
        with self.assertRaises(EstimateError):
            estimate_portions(b"x", "image/jpeg", self.items)

    @patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"})
    @patch("google.genai.Client")
    def test_sdk_errors_become_estimate_errors(self, client_class):
        client_class.return_value.interactions.create.side_effect = RuntimeError("503")
        with self.assertRaisesMessage(EstimateError, "503"):
            estimate_portions(b"x", "image/jpeg", self.items)

    def test_missing_api_key_raises_estimate_error(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesMessage(EstimateError, "GEMINI_API_KEY"):
                estimate_portions(b"x", "image/jpeg", self.items)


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


STATION_MENU_HTML = """
<table>
  <tr><th>Station / Item Name</th><th>Qty</th><th>Portion</th></tr>
  <tr><td>Grill</td><td></td><td></td></tr>
  <tr><td><a href="label.aspx?id=1">Burger</a></td><td></td><td>1 each</td></tr>
  <tr><td>Sides</td><td></td><td></td></tr>
  <tr><td><a href="label.aspx?id=2">Fries</a></td><td></td><td>4 oz</td></tr>
  <tr><td>Late  Night&nbsp;Grill</td><td></td><td></td></tr>
  <tr><td><a href="label.aspx?id=1">Burger</a></td><td></td><td>1 each</td></tr>
</table>
"""


class StationTests(TestCase):
    @patch("menus.scraper.fetch_page")
    def test_scraper_records_station_and_fetches_each_label_once(self, fetch_page):
        def fake_fetch(url):
            if "label.aspx" in url:
                return BeautifulSoup("Calories per serving 100", "html.parser")
            return BeautifulSoup(STATION_MENU_HTML, "html.parser")

        fetch_page.side_effect = fake_fetch

        foods = scrape_menu("https://example.com/menu")

        self.assertEqual(
            [(f["station"], f["name"]) for f in foods],
            [("Grill", "Burger"), ("Sides", "Fries"), ("Late Night Grill", "Burger")],
        )
        # One menu page plus two distinct labels; the repeated burger is cached
        self.assertEqual(fetch_page.call_count, 3)

    def test_menu_api_returns_station_in_page_order(self):
        today = datetime.now(ZoneInfo("America/New_York")).date()
        for station, name in [("Grill", "Zucchini"), ("Grill", "Apple"), ("Sides", "Fries")]:
            MenuEntry.objects.create(
                dining_hall="South", meal="lunch", date=today, station=station,
                name=name, label_url=f"https://example.com/{name}",
            )

        foods = self.client.get("/menu/", {"hall": "South"}).json()["foods"]

        self.assertEqual(
            [(f["station"], f["name"]) for f in foods],
            [("Grill", "Zucchini"), ("Grill", "Apple"), ("Sides", "Fries")],
        )

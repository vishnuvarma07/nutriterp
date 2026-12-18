"""Estimate a meal's nutrition from a photo.

Gemini only decides which of today's menu items are on the plate and how
many servings of each. The nutrition numbers always come from the menu
data, so the model never invents calorie counts.
"""

import base64
import json
import os
from datetime import datetime
from zoneinfo import ZoneInfo

from .models import MenuEntry

# gemini-4-hydrogen is free of charge on the Gemini API's standard tier.
# Set GEMINI_MODEL to try a different model without changing code.
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-4-hydrogen")

NUTRIENTS = ("calories", "protein", "carbs", "fat")

# Largest portion we accept for one item, in servings
MAX_PORTION = 10

RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "menu_id": {"type": "integer"},
                    "portion": {"type": "number"},
                },
                "required": ["menu_id", "portion"],
            },
        },
    },
    "required": ["items"],
}


class EstimateError(Exception):
    """Gemini could not be reached or returned something unusable."""


def todays_menu(hall, meal):
    """Today's items for a hall and meal, one entry per nutrition label.

    The dining site lists a food under every station that serves it, so the
    same label can appear several times. Gemini only needs each food once.
    Items that share a name but have different labels are kept apart.
    """
    today = datetime.now(ZoneInfo("America/New_York")).date()
    entries = MenuEntry.objects.filter(
        dining_hall=hall, meal=meal, date=today
    ).order_by("name", "id")

    unique = {}
    for entry in entries:
        unique.setdefault(entry.label_url, entry)
    return list(unique.values())


def build_prompt(menu):
    options = "\n".join(
        f"id={entry.id}: {entry.name}"
        + (f" (one serving = {entry.serving_size})" if entry.serving_size else "")
        for entry in menu
    )
    return (
        "This photo shows a plate of food from a university dining hall.\n"
        "These are the only items served at this meal today:\n"
        f"{options}\n\n"
        "List the items you can see on the plate. For each one give its id from "
        "the list above and your estimate of how many servings are on the plate "
        "(1 means one serving as described, 0.5 means half a serving). "
        "Use only ids from the list. Leave out anything that is not on the list. "
        "If nothing on the plate matches, return an empty list."
    )


def identify_items(image_bytes, mime_type, menu):
    """Ask Gemini which menu items are in the photo.

    Returns a list of {"menu_id": int, "portion": float} dicts.
    """
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise EstimateError("GEMINI_API_KEY is not set on the server")

    from google import genai

    client = genai.Client(api_key=api_key)
    try:
        interaction = client.interactions.create(
            model=GEMINI_MODEL,
            input=[
                {"type": "text", "text": build_prompt(menu)},
                {
                    "type": "image",
                    "data": base64.b64encode(image_bytes).decode("utf-8"),
                    "mime_type": mime_type,
                },
            ],
            response_format={
                "type": "text",
                "mime_type": "application/json",
                "schema": RESPONSE_SCHEMA,
            },
        )
    except Exception as error:  # network, quota or API errors from the SDK
        raise EstimateError(f"Gemini request failed: {error}") from error

    text = getattr(interaction, "output_text", None)
    if not text:
        raise EstimateError("Gemini returned no output")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as error:
        raise EstimateError("Gemini returned invalid JSON") from error

    items = data.get("items") if isinstance(data, dict) else None
    if not isinstance(items, list):
        raise EstimateError("Gemini response is missing the items list")
    return items


def build_estimate(picks, menu):
    """Turn Gemini's picks into items and totals using the menu's nutrition.

    Picks with unknown ids or unusable portions are dropped, so the model
    can't add foods that aren't on today's menu.
    """
    by_id = {entry.id: entry for entry in menu}
    items = []
    totals = dict.fromkeys(NUTRIENTS, 0.0)

    for pick in picks:
        if not isinstance(pick, dict):
            continue
        entry = by_id.get(pick.get("menu_id"))
        portion = pick.get("portion")
        if entry is None or not isinstance(portion, (int, float)):
            continue
        if not 0 < portion <= MAX_PORTION:
            continue

        per_serving = {field: getattr(entry, field) for field in NUTRIENTS}
        for field, value in per_serving.items():
            if value is not None:
                totals[field] += value * portion

        items.append({
            "menu_id": entry.id,
            "name": entry.name,
            "serving_size": entry.serving_size,
            "portion": portion,
            "per_serving": per_serving,
            "missing_nutrition": any(v is None for v in per_serving.values()),
        })

    return {
        "items": items,
        "totals": {field: round(value, 1) for field, value in totals.items()},
        "estimate": True,
    }

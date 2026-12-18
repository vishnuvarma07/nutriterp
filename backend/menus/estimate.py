"""Estimate how many servings of each picked item are in a meal photo.

The user picks the foods they took from today's menu. Gemini only judges
how much of each is on the plate. The nutrition numbers always come from the
menu data, so the model never invents calorie counts.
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

# Give up on Gemini after this long, so an outage fails fast instead of hanging
GEMINI_TIMEOUT_SECONDS = 30
GEMINI_RETRY_ATTEMPTS = 2

NUTRIENTS = ("calories", "protein", "carbs", "fat")

# Largest portion we accept for one item, in servings
MAX_PORTION = 10

# Most items a user can send in one estimate
MAX_ITEMS = 20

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


def picked_items(hall, meal, item_ids):
    """The picked items that are on today's menu for this hall and meal."""
    today = datetime.now(ZoneInfo("America/New_York")).date()
    return list(
        MenuEntry.objects.filter(
            dining_hall=hall, meal=meal, date=today, id__in=item_ids
        ).order_by("id")
    )


def build_prompt(items):
    listed = "\n".join(
        f"id={entry.id}: {entry.name}"
        + (f" (one serving = {entry.serving_size})" if entry.serving_size else "")
        for entry in items
    )
    return (
        "This photo shows a plate of food from a university dining hall.\n"
        "The person says these items are on the plate:\n"
        f"{listed}\n\n"
        "For each item, estimate how many servings are on the plate, where 1 means "
        "one serving as described and 0.5 means half a serving. Return one entry "
        "per id above and use only those ids."
    )


def estimate_portions(image_bytes, mime_type, items):
    """Ask Gemini how many servings of each picked item are in the photo.

    Returns a list of {"menu_id": int, "portion": float} dicts.
    """
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise EstimateError("GEMINI_API_KEY is not set on the server")

    from google import genai
    from google.genai import types

    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(
            timeout=GEMINI_TIMEOUT_SECONDS * 1000,
            retry_options=types.HttpRetryOptions(attempts=GEMINI_RETRY_ATTEMPTS),
        ),
    )
    try:
        interaction = client.interactions.create(
            model=GEMINI_MODEL,
            input=[
                {"type": "text", "text": build_prompt(items)},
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
            timeout=GEMINI_TIMEOUT_SECONDS,
        )
    except Exception as error:  # network, quota, timeout or API errors from the SDK
        raise EstimateError(f"Gemini request failed: {error}") from error

    text = getattr(interaction, "output_text", None)
    if not text:
        raise EstimateError("Gemini returned no output")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as error:
        raise EstimateError("Gemini returned invalid JSON") from error

    portions = data.get("items") if isinstance(data, dict) else None
    if not isinstance(portions, list):
        raise EstimateError("Gemini response is missing the items list")
    return portions


def build_estimate(portions, items):
    """Combine Gemini's portions with the picked items' nutrition.

    Every picked item is kept, because the user says they took it. If Gemini
    skips an item or gives an unusable portion, it defaults to one serving.
    Portions for ids that weren't picked are ignored.
    """
    estimated = {}
    for pick in portions:
        if not isinstance(pick, dict):
            continue
        portion = pick.get("portion")
        if isinstance(portion, (int, float)) and 0 < portion <= MAX_PORTION:
            estimated[pick.get("menu_id")] = portion

    results = []
    totals = dict.fromkeys(NUTRIENTS, 0.0)
    for entry in items:
        portion = estimated.get(entry.id, 1.0)
        per_serving = {field: getattr(entry, field) for field in NUTRIENTS}
        for field, value in per_serving.items():
            if value is not None:
                totals[field] += value * portion

        results.append({
            "menu_id": entry.id,
            "name": entry.name,
            "serving_size": entry.serving_size,
            "portion": portion,
            "from_photo": entry.id in estimated,
            "per_serving": per_serving,
            "missing_nutrition": any(v is None for v in per_serving.values()),
        })

    return {
        "items": results,
        "totals": {field: round(value, 1) for field, value in totals.items()},
        "estimate": True,
    }

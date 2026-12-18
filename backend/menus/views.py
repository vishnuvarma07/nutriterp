from django.shortcuts import render

# Create your views here.
from datetime import datetime
from zoneinfo import ZoneInfo

from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST


from .estimate import (
    MAX_ITEMS,
    EstimateError,
    build_estimate,
    estimate_portions,
    picked_items,
)
from .models import MenuEntry

ALLOWED_IMAGE_TYPES = {
    "image/jpeg", "image/png", "image/webp", "image/heic", "image/heif",
}
MAX_PHOTO_BYTES = 15 * 1024 * 1024

@require_GET
def menu_list(request):
    today = datetime.now(ZoneInfo("America/New_York")).date()
    entries = MenuEntry.objects.filter(date=today)

    hall = request.GET.get("hall", "").strip()
    meal = request.GET.get("meal", "").strip()

    if hall:
        entries = entries.filter(dining_hall=hall)
    if meal:
        entries = entries.filter(meal=meal)

    # Each scrape inserts a hall's meal in page order, so ordering by id keeps
    # stations and their items in the same order as the dining site.
    foods = list(
        entries.order_by("id").values(
            "id", "dining_hall", "meal", "station", "name", "label_url",
            "serving_size", "calories", "protein", "carbs", "fat"
        )
    )
    return JsonResponse({"date": today.isoformat(), "foods": foods})


# No logins or session cookies exist yet, so there is nothing for CSRF to
# protect. Revisit this if user accounts are added.
@csrf_exempt
@require_POST
def estimate_meal(request):
    photo = request.FILES.get("photo")
    hall = request.POST.get("hall", "").strip()
    meal = request.POST.get("meal", "").strip().lower()

    if not photo or not hall or not meal:
        return JsonResponse({"error": "photo, hall and meal are required"}, status=400)
    if photo.content_type not in ALLOWED_IMAGE_TYPES:
        return JsonResponse(
            {"error": "photo must be a JPEG, PNG, WebP or HEIC image"}, status=400
        )
    if photo.size > MAX_PHOTO_BYTES:
        return JsonResponse({"error": "photo must be 15 MB or smaller"}, status=400)

    try:
        item_ids = [int(value) for value in request.POST.getlist("item_ids")]
    except ValueError:
        return JsonResponse({"error": "item_ids must be numbers"}, status=400)
    if not item_ids:
        return JsonResponse({"error": "pick at least one item"}, status=400)
    if len(item_ids) > MAX_ITEMS:
        return JsonResponse(
            {"error": f"pick at most {MAX_ITEMS} items"}, status=400
        )

    items = picked_items(hall, meal, item_ids)
    if not items:
        return JsonResponse(
            {"error": f"none of those items are on today's {meal} menu at {hall}"},
            status=404,
        )

    try:
        portions = estimate_portions(photo.read(), photo.content_type, items)
    except EstimateError as error:
        return JsonResponse({"error": str(error)}, status=502)

    return JsonResponse(build_estimate(portions, items))
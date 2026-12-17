from django.shortcuts import render

# Create your views here.
from datetime import datetime
from zoneinfo import ZoneInfo

from django.http import JsonResponse
from django.views.decorators.http import require_GET


from .models import MenuEntry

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

    foods = list(
        entries.order_by("name").values(
            "id", "dining_hall", "meal", "name", "label_url",
            "serving_size", "calories", "protein", "carbs", "fat"
        )
    )
    return JsonResponse({"date": today.isoformat(), "foods": foods})
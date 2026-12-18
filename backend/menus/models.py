from django.db import models

# Create your models here.
class MenuEntry(models.Model):
    dining_hall = models.CharField(max_length=127)
    date = models.DateField()
    meal = models.CharField(max_length=20)
    name = models.CharField(max_length=255)
    # Where in the hall the item is served, e.g. "Breakfast Sides"
    station = models.CharField(max_length=127, blank=True)
    label_url = models.URLField()

    serving_size = models.CharField(max_length=100, blank=True)
    calories = models.FloatField(null=True, blank=True)
    protein = models.FloatField(null=True, blank=True)
    carbs = models.FloatField(null=True, blank=True)
    fat = models.FloatField(null=True, blank=True)

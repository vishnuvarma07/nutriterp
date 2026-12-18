import argparse
import json
import re
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

def fetch_page(url):
    response = requests.get(url, timeout=20)
    response.raise_for_status()
    return BeautifulSoup(response.text, 'html.parser')

def read_number(text, pattern):
    match = re.search(pattern, text, re.IGNORECASE)
    return float(match.group(1)) if match else None

def read_text(text, pattern):
    match = re.search(pattern, text, re.IGNORECASE)
    return match.group(1).strip() if match else ""

LABEL_LINK = 'a[href*="label.aspx"]'

def menu_items(menu):
    """Yield (station, link) for each food on the menu page, in page order.

    The menu is a table where a row without a food link (e.g. "Breakfast
    Sides") starts a new station, and the food rows below belong to it.
    The same food can be listed under several stations.
    """
    rows = menu.find_all("tr")
    if not rows:
        for link in menu.select(LABEL_LINK):
            yield "", link
        return

    station = ""
    for row in rows:
        link = row.select_one(LABEL_LINK)
        if link:
            yield station, link
        elif row.find("td"):  # column headers use <th>, station rows use <td>
            text = " ".join(row.get_text(" ", strip=True).split())
            if text:
                station = text

def scrape_menu(menu_url):
    menu = fetch_page(menu_url)

    foods = []
    label_texts = {}  # foods listed at several stations share one label
    for station, link in menu_items(menu):
        label_url = urljoin(menu_url, link['href'])
        if label_url not in label_texts:
            label = fetch_page(label_url)
            label_texts[label_url] = label.get_text(" ", strip=True)
        text = label_texts[label_url]

        foods.append({
            "name": link.get_text(" ", strip=True),
            "station": station,
            "label_url": label_url,
            "serving_size": read_text(
                text,
                r"Serving Size\s*(.+?)\s*(?=Calories|Amount Per Serving|Servings Per|$)",
            ),
            "nutrition": {
                "calories": read_number(text, r"Calories per serving\s*(\d+(?:\.\d+)?)"),
                "protein": read_number(text, r"\bProtein\s*(\d+(?:\.\d+)?)\s*g"),
                "carbs": read_number(text, r"Total Carbohydrates?\.?\s*(\d+(?:\.\d+)?)\s*g"),
                "fat": read_number(text, r"Total Fat\s*(\d+(?:\.\d+)?)\s*g")
            },
        })

    return foods

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("menu_url")
    args = parser.parse_args()

    food = scrape_menu(args.menu_url)
    print(json.dumps(food, indent=2))
    


    

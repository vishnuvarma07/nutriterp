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

def scrape_menu(menu_url):
    menu = fetch_page(menu_url)
    food_link = menu.select('a[href*="label.aspx"]')

    foods = []
    for link in food_link:
        label_url = urljoin(menu_url, link['href'])
        label = fetch_page(label_url)
        text = label.get_text(" ", strip = True)

        foods.append({
            "name": link.get_text(" ", strip=True),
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
    


    

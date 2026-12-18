# NutriTerp

NutriTerp helps University of Maryland students estimate the calories, protein, carbs, and fat on their dining hall plates. Pick foods from today's menu, then enter servings yourself or use a photo to estimate portions.

**Gemini estimates serving sizes. UMD Dining supplies the nutrition values.** You can review and adjust every portion before using the totals.

## Build a meal

1. Choose **Yahentamitsi**, **South**, or **251 North**. NutriTerp remembers your last hall and selects breakfast, lunch, or dinner based on Maryland time.
2. Browse by station or search for a dish. Add the foods on your plate to the meal builder.
3. Adjust the servings to see your totals update. For example, if the menu lists rice in 3 oz servings and you took 6 oz, enter **2** servings.

Photo estimates are optional. If the request fails, your selections stay in the meal builder so you can finish manually.

## Quick start

You'll need Docker with Compose v2 and internet access to fetch menus. See the [Docker setup guide](DOCKER.md) for installation and troubleshooting.

From the repository root, start the app and load today's menus:

```sh
docker compose up --build -d --wait
docker compose exec backend python manage.py scrape_all
```

Open [NutriTerp](http://127.0.0.1:5173) or inspect the [menu JSON](http://127.0.0.1:8000/menu/). The local PostgreSQL database starts empty. Repeat the second command each day you want fresh menus.

**Optional photo setup** — Set `GEMINI_API_KEY` in a git-ignored `.env` at the repository root and rerun the first command. Requesting an estimate sends the photo and selected foods to Gemini. Manual entry works without a key.

## How it works

| Component | Responsibility |
| --- | --- |
| [Menu scraper](backend/menus/scraper.py) | Python, Requests, and Beautiful Soup collect menus and nutrition labels. A per-scrape cache avoids fetching the same label twice. |
| [Daily workflow](.github/workflows/scrape-menus.yml) | GitHub Actions runs the scraper for three meals at each of three halls, then removes older menus from the configured database. Local Compose data stays separate. |
| [Django API](backend/menus/views.py) | Serves today's menu at `GET /menu/` and validates photo uploads and food selections at `POST /api/estimate/`. |
| [Portion estimator](backend/menus/estimate.py) | Limits Gemini requests with timeouts and capped retries, then scales nutrition values by the estimated servings. |
| [React frontend](frontend/src/MealBuilder.jsx) | Lets users search foods, edit portions, and recalculate totals in the browser. Vite proxies API requests to Django during development. |

## Development

With the services running, run the [Django tests](backend/menus/tests.py), lint the frontend, and check the production build:

```sh
docker compose exec backend python manage.py test
docker compose exec frontend npm run lint
docker compose exec frontend npm run build
```

Run `docker compose down` to stop the stack and keep the local database. See [DOCKER.md](DOCKER.md) for environment variables, logs, and live reload.

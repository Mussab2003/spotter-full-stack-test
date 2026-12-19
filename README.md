# Haulcast

Weather-aware truck routing. Enter an origin, destination, departure time and load weight, and Haulcast compares up to three routes, checks the forecast at the time the truck will reach each checkpoint, and recommends the safest one.

![A live Reno to Sacramento trip. Both routes are clear at departure, and the heatmap shows a storm over the mountains 12 hours later.](docs/screenshot.png)

- **Up to three routes** with ETAs, miles at each risk level, and the reason for the recommendation
- **Weather every 10, 25 or 50 miles**, matched to the truck's arrival time at each checkpoint
- **Risk rules** for wind, rain and snow, adjusted for load weight
- **Corridor heatmap** with a 0 to 48 hour slider that makes no requests while you drag it

## Run it

Backend (Python 3.13):

```sh
cd backend
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
python manage.py runserver        # http://127.0.0.1:8000/api/docs
```

Frontend (Node 24), in a second terminal:

```sh
cd frontend
npm install
npm run dev                       # http://localhost:5173
```

No API keys are needed. A free TomTom key in `backend/.env` is optional; with one, TomTom is tried first for truck routes.

The first search for a trip usually takes 2 to 15 seconds. Repeating it is faster, because forecasts are cached.

`npm run dev:sample` shows a stormy sample trip without the backend.

## How a trip is planned

1. Place names become coordinates, and the departure is read as local time at the origin.
2. The first routing provider that answers supplies the routes. If there are fewer than three, more are requested through highways on either side.
3. Checkpoints are placed along each route, with ETAs from the router's own times for each road section.
4. Each checkpoint gets the forecast for its ETA, from Open-Meteo or a backup service, and a risk level from Low to No Travel.
5. Routes are ranked by fewest No Travel, Severe, then High miles, then lowest average risk, then shortest time.

The brief leaves some cases open, such as shared boundaries between risk levels and what to do when a forecast is missing. [backend/README.md](backend/README.md) lists each decision and the known limits.

## Design

| Part | Role |
| --- | --- |
| `backend/core` | Geometry, risk and ranking. Pure Python, no network |
| `backend/providers` | Clients for routing, weather and geocoding, each with backups it switches to on failure |
| `backend/trips` | The REST API |
| `frontend/src/lib` | Pure functions, including the heatmap surface |
| `frontend/src/components` | The interface. Only the `map` folder touches the map library |

The server owns every risk and ranking decision; the frontend only displays them.

## Build phases

| Phase | Goal | Result |
| --- | --- | --- |
| 1 | Project setup, configuration, logging and health check | Both apps start |
| 2 | Geometry, ETAs, risk rules and ranking | Tested logic with no network |
| 3 | Routing providers with backups and shared caching | Up to three distinct routes |
| 4 | Geocoding, time zones and forecasts, with two backup weather services | Weather at any place and time |
| 5 | REST API with validation, limits and documentation | Plan and heatmap endpoints |
| 6 | Form, route cards and checkpoint table | Usable without a map |
| 7 | Map, heatmap and forecast slider | Complete interface on phones, tablets and desktops |
| 8 | Docker, production server and CI | Ready to deploy |
| 9 | End-to-end check with live services, in a browser | Both halves work together |
| 10 | Documentation | This file and the two linked READMEs |

## Hosting

1. **API:** deploy `backend/Dockerfile` with a Redis service. Set `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `REDIS_URL`, `TRUSTED_PROXIES`, `CORS_ALLOWED_ORIGINS` (the frontend's address), `WEATHER_CONTACT` and, if you have one, `TOMTOM_API_KEY`.
2. **Frontend:** build `frontend` with `VITE_API_BASE_URL` set to the API's address, and host `dist/` on any static host.

Allow requests to the API up to 120 seconds. Most finish in under 15, but a trip planned while a service is down can take over 30.

## Tests

```sh
cd backend && pytest && ruff check .
cd frontend && npm test && npm run lint && npm run test:e2e
```

The browser tests need `npx playwright install chromium` once. Tests never call the routing or weather services. GitHub Actions runs them on every push, and also starts the Docker stack.

See [backend/README.md](backend/README.md) for the API and production settings, and [frontend/README.md](frontend/README.md) for the interface.

# Weather-Aware Truck Routing

Enter an origin, destination, departure time and load weight, and the app compares up to three routes, checks the forecast at the time the truck will reach each checkpoint, and recommends the safest one.

![A live trip from Cheyenne to Rock Springs. The app recommends the longer Route B, which has 12 severe miles instead of 62, and the heatmap shows strong wind around Cheyenne and Laramie.](frontend/docs/screenshot.png)

- **Place suggestions** while typing the origin and destination
- **Up to three routes** with ETAs, miles at each risk level, and the reason for the recommendation
- **Weather every 10, 25 or 50 miles**, matched to the truck's arrival time at each checkpoint
- **Risk rules** for wind, rain and snow, adjusted for load weight
- **Corridor heatmap** with a 0 to 48 hour slider that makes no requests while you drag it

## Project setup

You need [Docker](https://docs.docker.com/get-docker/) for the backend and [Node 24](https://nodejs.org) for the frontend. No API keys are required.

```sh
git clone <repository-url>
cd spotter-full-stack-test
```

### 1. Backend (Docker)

```sh
cd backend
docker compose up --build -d
```

This starts the API on port 8000, and Redis for its cache. Check it at http://localhost:8000/health, or try the endpoints at http://localhost:8000/api/docs.

| To | Run in `backend/` |
| --- | --- |
| Follow the logs | `docker compose logs -f api` |
| Apply a code or `.env` change | `docker compose up --build -d` |
| Stop | `docker compose down` |

**Optional TomTom key:** copy `.env.example` to `.env`, set `TOMTOM_API_KEY`, and run the start command again. TomTom is then tried first for truck routes, and is the backup for place search. Without a key, the app uses free public servers.

### 2. Frontend

In a second terminal, from the project folder:

```sh
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. The dev server passes API calls to the backend on port 8000.

To see the interface without the backend, run `npm run dev:sample`. It shows a stormy sample trip.

The first search for a trip usually takes 3 to 7 seconds. Repeating it is faster, because forecasts are cached.

## How a trip is planned

1. Place names become coordinates, and the departure is read as local time at the origin.
2. The first routing provider that answers supplies the routes. If there are fewer than three, more are requested through highways on either side. With TomTom, both happen at once to save time.
3. Checkpoints are placed along each route, with ETAs from the router's own times for each road section.
4. Each checkpoint gets the forecast for its ETA, from Open-Meteo or a backup service, and a risk level from Low to No Travel.
5. Routes are ranked by fewest No Travel, Severe, then High miles, then lowest average risk, then shortest time.

The brief leaves some cases open, such as shared boundaries between risk levels and what to do when a forecast is missing. [backend/README.md](backend/README.md) lists each decision and the known limits.

## Design

| Part | Role |
| --- | --- |
| `backend/core` | Geometry, risk and ranking. No Django or network |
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

Allow requests to the API up to 120 seconds. Most finish in under 10, but a trip planned while a service is down can take over 30.

## Tests

```sh
cd backend && pytest && ruff check .
cd frontend && npm test && npm run lint && npm run test:e2e
```

The backend tests need the Python environment described in [backend/README.md](backend/README.md#tests). The browser tests need `npx playwright install chromium` once. Tests never call the routing or weather services. GitHub Actions runs them on every push, and also starts the Docker stack.

See [backend/README.md](backend/README.md) for the API and production settings, and [frontend/README.md](frontend/README.md) for the interface.

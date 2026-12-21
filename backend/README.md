# Backend API

Plans up to three truck routes, checks the forecast at each checkpoint for the time the truck will be there, scores the risk, and recommends a route. Django REST Framework, Python 3.13.

## Run it

With Docker, which starts the API on the production server together with Redis:

```sh
docker compose up --build -d    # http://localhost:8000/api/docs
docker compose logs -f api      # follow the logs
docker compose down             # stop
```

The code is copied into the image, so run the first command again after any change. No `.env` file is needed. To use TomTom, copy `.env.example` to `.env` and set `TOMTOM_API_KEY` before starting. Compose reads only that key, `DJANGO_SECRET_KEY` and `LOG_LEVEL` from the file.

## Tests

The image has no test tools, so the checks run in a local Python 3.13 environment. None of them touch the network.

```sh
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env            # turns on development mode
pytest
ruff check . && ruff format --check .
```

The same environment can run the API with automatic reloading: `python manage.py runserver`.

## Endpoints

| Address | Purpose |
| --- | --- |
| `POST /api/v1/trips/plan` | Routes, checkpoints, risk and the recommendation, best route first |
| `GET /api/v1/trips/places?q=dal` | Up to five place names for what has been typed so far |
| `POST /api/v1/trips/heatmap` | 49 hourly values (hour 0 is departure) for points along the corridor |
| `GET /api/docs`, `GET /api/schema` | Interactive documentation, and the OpenAPI file |
| `GET /health` | For load balancers. It checks this app only, not third parties |

`plan` takes the trip:

```json
{
  "origin": "Dallas, TX",
  "destination": "Denver, CO",
  "departure": "2027-01-15T06:00",
  "load_lb": 38000,
  "checkpoint_miles": 25
}
```

`heatmap` takes values from that answer, so it needs no routes of its own and reuses the cached forecasts: `{"points": heatmap_points, "departure": departure.time, "load_lb": load_lb}`.

`places` suggests addresses, streets and cities in North America. A suggested name used as `origin` or `destination` means exactly that place, because the server remembers it for a day (TomTom's are looked up again, as its terms forbid storing them). It has its own limit of 120 requests a minute, so typing never uses up the searches.

`origin` and `destination` can also be coordinates, such as `{"lat": 39.739, "lon": -104.99}`. `departure` is local time at the origin unless it has a UTC offset. `checkpoint_miles` is 10, 25 (default) or 50.

`can_travel` is false if any part of the route is No Travel, and null if missing weather leaves that undecided. True does not mean safe: the route can still have Severe miles.

Every error has the same form: `{"error": {"code", "message", "field"}}`.

| Status | Code | Meaning |
| --- | --- | --- |
| 400 | `invalid_input`, `parse_error` | Bad input. `field` names the part to fix |
| 413 | `body_too_large` | The body is over 20 KB |
| 422 | `no_route` | No road connects the places |
| 429 | `rate_limited` | Too many requests. See the `Retry-After` header |
| 502 | `service_unavailable` | Every map service failed |
| 500 | `internal_error` | A bug. Find it in the logs by the `X-Request-ID` header |

A weather outage is not an error: the routes still come back, with the missing parts marked Unknown.

## How it works

1. **Routes:** from the first routing provider that works (see below). If fewer than three come back, more are requested through highways on either side of the trip. TomTom takes 7 to 28 seconds to find alternatives on a long trip but about 2 for one route, so it is asked for the direct route and the detours at the same time. Near-duplicates and long detours are dropped.
2. **Checkpoints:** the start, every 10/25/50 miles, and the destination. ETAs use the router's time for each road section, not an average speed.
3. **Weather:** from Open-Meteo, with two backups (see below). Wind is interpolated to the ETA; rain and snow use the hour containing it.
4. **Risk:** the worst of wind, rain and snow, including the load rules.
5. **Miles:** each checkpoint stands for half the distance to each neighbour, so the miles add up to the route.
6. **Ranking:** fewest No Travel, Severe, then High miles, then lowest average risk, then shortest time.

## Routing providers

Each company is a class that extends the abstract `RoutingProvider` (`providers/routing/base.py`) and implements `fetch`. `RouteFinder` tries them in order:

1. **TomTom:** truck routes at any distance, with traffic for the departure time. Skipped without a key.
2. **Valhalla:** truck routes up to 1,500 km, no key.
3. **OSRM:** any distance, no key, but car routes. The response warns when it is used.

Any error moves the trip to the next provider: an outage, a timeout, a bad reply, a rejected key or a used-up quota. A provider that is down or over its limit is moved to the back of the line for a minute, then tried first again. One trip never mixes providers, because their travel times are not comparable. "No road connects these places" is an answer, not an error, so it is final.

Routes from Valhalla and OSRM are cached for an hour. TomTom routes are never stored, because [its terms](https://developer.tomtom.com/terms-and-conditions) (clause 11.4) forbid it, so repeating a TomTom trip uses new requests: usually 4 or 5 per search, and up to 9 when routes are hard to find. A provider sets this with `may_be_cached`.

TomTom's free plan refuses more than 5 requests a second, which is about one search. Requests are spread out to stay within it, so searches made at the same moment take a few seconds longer instead of losing routes.

To add a company, write a subclass and add it to the list in `providers/routing/__init__.py`.

## Place search

[Photon](https://photon.komoot.io) finds places without a key. If it fails, TomTom takes over for 5 minutes, using the same key as its routes. Without a key there is no backup, so set `TOMTOM_API_KEY` when hosting the app. Each company is a class in `providers/geocoders.py`.

## Weather providers

Weather follows the same pattern: each service extends the abstract `WeatherProvider` (`providers/weather/base.py`), and `ForecastFinder` tries them in order.

1. **Open-Meteo:** hourly for 16 days, 100 places per request.
2. **MET Norway:** worldwide for 9 days. Hourly for the first 2.5 days, then 6-hour steps. Snow depth is estimated from the water amount.
3. **US National Weather Service:** the official US forecast for 7 days. Rain and snow are mostly 6-hour totals.

There is one difference from routing. Forecasts can be mixed in one trip, because they measure the same things in the same units, so a backup is asked only for the places still missing. A 6-hour total spread evenly can hide a short burst, so the response warns whenever a backup was used. Backup forecasts are kept for 5 minutes instead of 30, so the better one returns soon.

None needs a key. When you host the app, set `WEATHER_CONTACT`, because both backups ask who is calling and may block apps that don't say.

Weather data by [Open-Meteo](https://open-meteo.com) and [MET Norway](https://api.met.no), both CC BY 4.0, and the US National Weather Service.

## Where the brief left room

- **Shared boundaries** (0.25 in/hr is in both Moderate and High) take the higher level. Exactly 1.00 in/hr of rain or 3.0 of snow is Severe, because No Travel is "greater than".
- **No Travel miles rank first.** The brief's list starts at Severe, but a closed route should never beat an open one.
- **Wind** means sustained wind. Gusts are returned for information only.
- **Missing forecasts** are Unknown, never Low, and rank below complete ones.

## Known limits

- ETAs are driving time only, without rest breaks or the legal 11-hour driving limit.
- Some trips have fewer than three real routes, such as a coast with one road. The API says so instead of padding the list.
- The free services are shared: Open-Meteo allows 600 locations a minute, and the public routing servers promise no uptime.
- Routing assumes a standard tractor with a 53 ft trailer. Its weight is the load plus 35,000 lb, up to the 80,000 lb US limit.

## Running it in production

Settings come from environment variables; `.env.example` lists them all. The defaults are the safe choice, so the app will not start without a secret key and redirects HTTP to HTTPS.

- **Set `REDIS_URL`.** Without it the cache and rate limits are lost at every restart, and each worker process has its own. If Redis goes down, the app keeps working without a cache or rate limits.
- **Prefer threads to processes.** The server runs one process with 16 threads (`WEB_THREADS`). TomTom requests are counted per process, so raising `WEB_CONCURRENCY` can go over its limit when the app is busy.
- **Keep Redis private.** Cached values are Python pickles, so anyone who can write to it could run code in the app.
- **Set `TRUSTED_PROXIES`** to the number of proxies in front of the app, usually 1. If it is too low, all users share one rate limit and HTTPS redirects can loop. If it is too high, users can fake their address.
- **Set `CORS_ALLOWED_ORIGINS`** to the frontend's address if it is on another domain.
- **Allow 120 seconds** in any proxy in front. A first plan usually takes 3 to 7 seconds, but can take over 30 while backup services fill in.

## Layout

- `core/`: geometry, risk, scoring and ranking. No Django or network.
- `providers/`: one client per outside service. `providers/routing/` and `providers/weather/` each hold their providers and the fallback.
- `trips/`: the API. `serializers.py` checks input, `services.py`, `corridor.py` and `heatmap.py` do the work, `presenters.py` builds the JSON, `views.py` connects them.
- `common/`: error format, limits, shared cache, request IDs and logging.
- `config/`: settings and addresses.

There is no database because the API stores nothing. Add one when there is something to keep, such as accounts or saved trips.

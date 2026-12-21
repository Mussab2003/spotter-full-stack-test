# Frontend

React, TypeScript and Vite, with MapLibre GL and free OpenFreeMap tiles. There are no API keys in the browser.

## Run it

```sh
npm install
npm run dev          # http://localhost:5173, needs the backend on port 8000
npm run dev:sample   # built-in stormy trip, no backend
```

Start the backend first with `docker compose up --build -d` in `backend/`.

The dev server passes `/api` to Django; set `API_URL` to change the target. For a hosted build on a different address from the API, set `VITE_API_BASE_URL` when building, and allow the frontend's address on the API with `CORS_ALLOWED_ORIGINS`.

## Checks

```sh
npm run lint && npm run format:check
npm test                          # logic and components
npx playwright install chromium   # once
npm run test:e2e                  # the production build in a real browser
npm run build                     # type check, then output in dist/
```

The browser tests cover eight screen sizes from a 320 px phone to a laptop, turning the screen, accessibility, the keyboard, and the map and slider. They use fixed API answers, so they need no network.

## How it is organised

| Path | Role |
| --- | --- |
| `src/api/client.ts` | The requests: `plan` and `heatmap`, with their timeout and errors, and `places` |
| `src/api/mapping.ts` | Turns the server's JSON into the app's types. An API change stops here |
| `src/hooks/useTripPlan.ts` | Loads the routes, then the heatmap. A new search cancels the old one |
| `src/hooks/usePlaceSuggestions.ts` | Suggests places after a pause in typing |
| `src/lib/` | Pure functions: form checks, formatting, risk colours, the heatmap surface |
| `src/components/` | The screen |
| `src/components/map/` | Everything that uses MapLibre, with one hook per concern |
| `src/styles/` | Plain CSS, one file per area |
| `e2e/` | Browser tests |

## Decisions

- **The server owns the risk rules and ranking.** The frontend only displays them.
- **Routes appear before the heatmap.** The map layer never holds up the answer, and if it fails it can be retried alone.
- **The slider makes no requests.** All 49 hours (0 to 48) arrive at once.
- **The heatmap averages risk.** MapLibre's own heatmap shows how dense points are, so many Low points would look worse than one Severe point. Which points affect which pixel is worked out once per trip, and each hour only recolours a small canvas.
- **The map loads separately**, because it is about 80% of the code. The form is usable first.
- **The checkpoint table is not virtualized.** A 2,800-mile route at 10 miles is 281 rows, which switch in about 20 ms, and a complete table works with screen readers and page search.
- **On small screens the map controls sit around the map**, so they never cover a route, and the risk column stays in view.
- **Hour 0 is the departure time.** ETAs are in the local time of each checkpoint.
- **Missing forecasts show as Unknown**, never as Low, and leave a gap in the heatmap.

## When something fails

| Problem | What the user sees |
| --- | --- |
| Bad input | A message beside the field, which takes focus |
| No road between the places | The reason, without a retry button |
| Server error, lost connection or timeout (125 s) | The reason and "Try again" |
| Place suggestions fail | Nothing. Any place can still be typed |
| Heatmap fails | The routes stay, and the heatmap can be retried |
| Background map fails | The routes on a plain background |
| No WebGL, or the map code fails to load | A note. The cards and table still work |

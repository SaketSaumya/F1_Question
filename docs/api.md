# API

The pages use these routes; there is no sign-in. All return JSON. FastAPI also lists them at `/docs` while the server runs.

| Route | Returns |
|---|---|
| `GET /api/season?year=` | One season: headline, races, points after each race, team totals. Latest season if `year` is left out |
| `GET /api/races/{rnd}?year=` | One race weekend: positions, results, qualifying, stints and packed lap traces |
| `GET /api/history` | Champions, and every driver's and team's record |
| `GET /api/history/{year}` | One season since 1950: races with results, standings, names |
| `GET /api/tracks` | Track layouts with laps from at least two races |
| `GET /api/tracks/{layout}` | One layout's outline, drivers and races |
| `GET /api/tracks/{layout}/{year}/{rnd}` | One race weekend's laps, lined up with the other years |
| `GET /api/ask` | `{"ready": true}` once a Gemini key is set |
| `POST /api/ask` | The answer to a question |

The first two cover 2018 onwards, the seasons with lap data.

## Asking a question

```json
{
  "question": "Who has won Monaco most often?",
  "earlier": [{"question": "…", "answer": "…"}]
}
```

`question` takes up to 500 characters. `earlier` is optional and takes up to four turns.

```json
{
  "answer": "Ayrton Senna, with 6 wins.",
  "model": "gemini-helium",
  "steps": [
    {"kind": "query", "sql": "select …", "columns": ["driver", "wins"], "rows": [["Ayrton Senna", 6]], "more": false},
    {"kind": "rules", "words": "pit lane speed limit", "found": [{"season": 2026, "document": "2026 Sporting Regulations", "article": "B1.6.3", "title": "…", "url": "…", "page": 14}]}
  ]
}
```

`kind` is `query`, `rules` or `decisions`. `article` is empty for decisions and rulings. `more` is true when a query had over 100 rows. A failed query has `error` instead of rows.

## Lap traces

A lap is `[lap, milliseconds, tyre, trace index]`, plus a fifth value, `1`, if it was deleted. `trace` holds every lap's data as base64 of unsigned 16-bit integers: `n` speeds in km/h, then `n` time steps in milliseconds. `decode` and `trace` in `static/shared.js` read it.

## Errors

Errors have the form `{"detail": "message"}`, with a message the page can show.

| Status | Meaning |
|---|---|
| 404 | No data for that season, race or track |
| 422 | The request is not valid, such as a question that is too long |
| 503 | The database can't be read, or Gemini can't answer now |

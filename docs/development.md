# Development

Set up the project with the [quick start](../README.md#quick-start). The commands below run from the project folder.

## Everyday commands

| Task | Command |
|---|---|
| Run the site | `uv run uvicorn app:app` |
| Run it and reload on changes | `uv run uvicorn app:app --reload` |
| Refresh all data after a race | `uv run python ingest.py` |
| Refresh one part | `uv run python ingest.py f1db` (or `lab`, `rules`) |
| Load stewards' decisions, one to two hours a season | `uv run python ingest.py decisions 2025` |
| Open the database | `/opt/homebrew/opt/postgresql@18/bin/psql f1` |

Changes in `static/` only need a page refresh. Changes to Python files need a restart, unless you use `--reload`.

Results are downloaded in full each time, about 20 MB; lap files and FIA documents only when they are new. FIA documents are fetched 10 seconds apart, as fia.com asks, so the first load of the rules takes about 45 minutes. A stopped load carries on where it left off. Lap files and FIA documents are kept in `data/`, about 1.3 GB with the embedding model, which Git ignores.

## Tests

```bash
uv run pytest
```

The tests need the loaded database, but no network (after the embedding model has been downloaded once) or Gemini key.

| File | Checks |
|---|---|
| `test_data.py` | Loaded data against known results |
| `test_season.py` | Season, History and track comparison data, and the server |
| `test_ask.py` | The question loop with a stand-in for Gemini, read-only access and the rules search |

`check_ask.py` scores the real Gemini on 34 questions with known answers. It uses about 100 requests of the free limit, so pass numbers to ask only some. Read the answers too: the score checks key facts, not every remark.

```bash
uv run python check_ask.py 3 17
```

## Changing things

- **How documents are split, or the embedding model:** drop the tables so that every document is read again: `DROP SCHEMA fia CASCADE`, then `ingest.py rules` and `ingest.py decisions` for the seasons wanted. Downloaded files are used again.
- **Tables that Ask can use:** update `ask_guide.md`, Gemini's only description of the database. A test checks its columns against the database.
- **A new team:** add its colour to `TEAM` in `static/shared.js`. Without one, it is grey.
- **A race with bad position data:** add it to `LEFT_OUT` in `tracks.py` to leave it out of year comparisons.

## Troubleshooting

| Message | Fix |
|---|---|
| "Can't read the race data" | Start PostgreSQL with `brew services start postgresql@18`, then run `ingest.py` if the database is new |
| "Ask needs a free Gemini key" | Put `GEMINI_API_KEY=your-key` in `.env`; no restart needed |
| "Gemini is busy or today's free questions are used up" | Try again in a minute. Daily limits reset at midnight Pacific time |
| "Laps are available from 2018" | Open earlier seasons in History |

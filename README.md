# F1 Question

A personal website about Formula 1 that runs on your own computer, on a local copy of every result since 1950 and every lap since 2018.

- **Season:** the title fight, and each race lap by lap, with a comparison of up to four laps by speed, gap and place on track.
- **History:** all 77 seasons, records, careers, and laps from different years at the same track.
- **Ask:** questions in plain English, answered from the database and the FIA's rules, with the source under every answer.

## Quick start

You need [uv](https://docs.astral.sh/uv/), [Homebrew](https://brew.sh) and about 10 GB of free disk space.

```bash
uv sync
brew install postgresql@18
brew services start postgresql@18
/opt/homebrew/opt/postgresql@18/bin/createdb f1
uv run python ingest.py
uv run uvicorn app:app
```

Then open http://127.0.0.1:8000. Loading the data takes about 7 minutes.

Ask also needs a free [Gemini key](https://aistudio.google.com/api-keys): copy `.env.example` to `.env` and fill it in.

## Documentation

- [Architecture](docs/architecture.md): the parts, and how data moves through them
- [Database](docs/database.md): schemas, main tables, access and known gaps
- [API](docs/api.md): the routes the pages use
- [Development](docs/development.md): setup, tests, refreshing data and troubleshooting

## Data and licences

The code is under the [MIT licence](LICENSE). The data is not included and has its own terms:

- [F1DB](https://github.com/f1db/f1db): results and circuit drawings, CC BY 4.0
- [F1 Lab Data](https://huggingface.co/datasets/Igor-Moreira/f1-lab-data): laps and telemetry, non-commercial, attribution required
- [FIA regulations](https://www.fia.com/regulation/category/110): © Fédération Internationale de l'Automobile

Unofficial, for personal use, and not affiliated with Formula 1.

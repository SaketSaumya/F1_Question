# Database

PostgreSQL 18, database `f1`, about 8.5 GB. Set `DATABASE_URL` to use another database.

| Schema | Content | Source | Size |
|---|---|---|---|
| `f1db` | Results, standings, drivers, teams and circuits since 1950 | F1DB | 67 MB |
| `lab` | Laps, stints, weather, race control and telemetry since 2018 | F1 Lab Data | 8.3 GB |
| `fia` | Rulebooks since 1982, the Sporting Code, stewards' decisions and court rulings | FIA | about 100 MB |

A load replaces whole tables, except in `fia`, where it adds new documents and removes replaced issues. Don't edit them by hand.

## Results: f1db

F1DB defines this schema; the diagram shows the tables the site uses most.

```mermaid
erDiagram
    season ||--o{ race : has
    grand_prix ||--o{ race : names
    circuit ||--o{ circuit_layout : has
    circuit_layout ||--o{ race : hosts
    circuit_layout ||--|| circuit_drawing : "drawn as"
    race ||--o{ race_result : has
    race ||--o{ race_driver_standing : "standings after"
    driver ||--o{ race_result : scores
    constructor ||--o{ race_result : enters
    driver ||--o{ season_driver_standing : finishes
    season ||--o{ season_driver_standing : has
    race {
        int id PK
        int year FK
        int round
        date date
        text circuit_layout_id FK
    }
    race_result {
        int race_id FK
        int position_number
        text position_text
        text driver_id FK
        text constructor_id FK
        numeric points
    }
    driver {
        text id PK
        text name
        text abbreviation
        int total_race_wins
    }
    circuit_drawing {
        text circuit_layout_id PK
        text path
    }
```

- `race_result`, `qualifying_result`, `fastest_lap`, `pit_stop` and similar are views over one table, `race_data`.
- `position_number` is empty for unclassified cars; `position_text` then says why, such as `DNF` or `DSQ`.
- `circuit_drawing` is added by `ingest.py`. Each path fits a 500 × 500 box.

## Laps: lab

The source has no foreign keys. Tables join on `session_id`: year, two-digit round and session type, such as `2026-05-R`. `dim_sessions` links a session to `f1db.race` through `year` and `round`.

| Table | One row per | Rows |
|---|---|---|
| `dim_sessions` | Session: `R`, `Q`, `S`, `SQ`, `FP1` to `FP3` | 971 |
| `drivers` | Driver in a session | 19,545 |
| `laps` | Lap, with sectors, tyre and position | 536,968 |
| `stints` | Set of tyres | 74,828 |
| `pit` | Pit stop | 62,599 |
| `race_control` | Message from race control | 47,363 |
| `weather` | Weather reading | 95,615 |
| `telemetry` | Car sample: speed, throttle, brake and position | 100,450,800 |

`laps` and `telemetry` are indexed on `(session_id, driver, lap)`. **Always filter `telemetry` by `session_id`**, or the query reads 100 million rows. The `history_*` tables repeat F1DB, so use `f1db` for results.

## Documents: fia

| Table | One row per | Columns |
|---|---|---|
| `document` | PDF | `url`, `kind`, `season`, `section`, `title` |
| `passage` | Part of a PDF, about 2,000 characters at most | `id`, `url`, `article`, `title`, `page`, `body`, `words` (word index), `embedding` (384 numbers) |

| `kind` | What it holds | Seasons |
|---|---|---|
| `regulations` | The last issue of each season's rules, in English | Technical 1982 to 2000 and 2006 on, sporting 2007 on, financial 2021 on |
| `code` | International Sporting Code and its Appendix L on licences and driving conduct | 2020 on, Appendix L from 2019 |
| `guidelines` | Penalty and driving standards guidelines for stewards | 2025 and 2026 |
| `judgment` | International Court of Appeal rulings on Formula 1 | 29 rulings, 1994 to 2026 |
| `decision` | Stewards' decisions, without deleted lap times and summonses | 2024 to 2026; 2019 on can be loaded |

`section` files every rulebook under the FIA's letters since 2026: A general, B sporting, C technical, D team finances, E power unit makers' finances, F operations.

## Access

| Login | Used by | Rights |
|---|---|---|
| Your own | Loading, Season and History | Owner |
| `f1_reader` | Ask | `SELECT` only, without `lab.telemetry` |

`ingest.py` creates `f1_reader` and grants its rights again after every load, because replacing tables removes them. The login has no password and relies on Homebrew's default of trusting local connections.

## Known gaps

- **Rules:** the technical rules of 2001 to 2005 and the sporting rules before 2007 were not found on any FIA site. Those up to 2000 are scans with some misread characters.
- **Rulings:** four from 1997 and two from 2008 are scans without text, so they can't be searched or checked for Formula 1.
- **No laps:** 2018 Australia, and 2025 Azerbaijan qualifying.
- **No telemetry:** the 2018 Bahrain and 2021 Belgium races.
- **Wrong positions on track:** the 2019 France and 2026 Hungary races.
- **Deleted laps:** `deleted_by_stewards` misses many. A lap quicker than the driver's official best in `f1db` was deleted.
- **Distance:** `telemetry.d_m` can be hundreds of metres out within a lap. Place samples by `x` and `y`.
- **Comparing years:** compare within one `circuit_layout_id`. Qatar 2021 had a different start line.

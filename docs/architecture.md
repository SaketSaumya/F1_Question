# Architecture

One Python server reads a local PostgreSQL database and serves three plain web pages. Only Ask uses an outside service while the site runs.

```mermaid
flowchart LR
    subgraph sources [Downloads]
        F1DB[F1DB results and drawings]
        LAB[F1 Lab Data laps and telemetry]
        FIA[FIA rulebooks, decisions and rulings PDFs]
    end
    subgraph computer [Your computer]
        INGEST[ingest.py and rules.py]
        DB[(PostgreSQL f1)]
        APP[FastAPI server app.py]
        PAGES[Season, History and Ask pages]
    end
    GEMINI[Gemini API]
    F1DB --> INGEST
    LAB --> INGEST
    FIA --> INGEST
    INGEST --> DB
    DB --> APP
    APP <--> PAGES
    APP <-->|Ask only| GEMINI
```

## Modules

| File | Purpose |
|---|---|
| `ingest.py` | Downloads the data, loads it and restores the read-only permissions |
| `rules.py` | Finds the FIA's documents, splits the PDFs into passages and turns each into a vector |
| `older_rules.txt` | Addresses of FIA documents that no current page on fia.com lists |
| `app.py` | Routes, caching and error messages |
| `season.py` | One season, and one race weekend with its laps and telemetry |
| `history.py` | All seasons, records and careers |
| `tracks.py` | Lines up laps from different years at one track |
| `ask.py` | Answers questions with Gemini and three lookup tools |
| `ask_guide.md` | Gemini's instructions, including the tables it may use |
| `static/shared.js` | Charts, colours, the banner and lap comparison, shared by the pages |
| `static/season.js`, `history.js`, `ask.js` | One script per page, with no build step |

## Requests and caching

`season.py`, `history.py` and `tracks.py` take a function that runs a query, and return plain Python data that the server sends as JSON. The server keeps the last 64 results in memory. Part of the cache key is the internal id of two tables that every full load recreates, so a refresh takes effect without a restart.

## Telemetry

Raw positions drift along the lap, so distance alone can't be trusted.

1. `season.py` places every sample on a reference lap by its coordinates.
2. It resamples each lap to 300 points and scales it to the official lap time.
3. It drops laps that disagree with the official sector times.
4. Traces travel as one block of 16-bit numbers in base64, which keeps a race near 1.4 MB.

To compare years, `tracks.py` also corrects shifted coordinates and the delay between the position and speed feeds.

## Ask

Gemini chooses the lookups, and the server runs them. Gemini never connects to the database.

```mermaid
sequenceDiagram
    actor User
    participant Page as Ask page
    participant Server as ask.py
    participant Gemini
    participant DB as PostgreSQL
    User->>Page: Question
    Page->>Server: Question and up to 4 earlier turns
    loop Up to 4 rounds
        Server->>Gemini: Guide, conversation and results so far
        Gemini-->>Server: SQL query or document search
        Server->>DB: Run it as f1_reader
        DB-->>Server: Rows or passages
    end
    Gemini-->>Server: Answer in words
    Server-->>Page: Answer and every lookup
    Page-->>User: Answer, table or rule link
```

- **Models:** `gemini-helium` answers first. If it reaches its limit, is overloaded or takes over 30 seconds, `gemini-3.5-flash-lite` starts the question again, and Helium rests for 10 minutes.
- **Last round:** if the lookups run out, the server sends the question and results without tools, so the model has to answer.
- **Document search:** two searches run together. Full-text search finds passages that share the words, and pgvector finds those closest in meaning, so "How heavy must the car be?" finds "Minimum mass". A passage's places in both lists decide its rank, with meaning counted double, and Gemini reads the best 8. Of 34 test searches, that put the right article among the 8 in 32, against 25 for full-text search alone.
- **Embeddings:** `granite-embedding-small-english-r2` runs on this computer, about 100 passages a second. Every search compares all vectors, which is fast enough at this size and misses nothing, so there is no vector index.
- **Two document tools:** `rules` searches one season's rulebooks, so that old rules never pass for current ones. `decisions` searches the stewards' decisions and court rulings.

## Security

- The server listens on this computer only and has no accounts.
- Queries written by Gemini run as `f1_reader`, a login that can only read. Each is a single statement, limited to 8 seconds and 100 rows.
- The page adds answers and query results as text, never as HTML.
- The Gemini key stays in `.env`, which Git ignores. The browser never receives it.
- Questions, recent conversation and lookup results go to Google. On the free tier, Google may use them to improve its products, and people may review them.

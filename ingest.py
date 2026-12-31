"""Download the F1 datasets and the FIA's rules and load them into PostgreSQL. Safe to re-run after each race.

Loads everything, or only the parts you name: `uv run python ingest.py rules`. The stewards' decisions load only when named, with
the seasons wanted or for the latest one: `uv run python ingest.py decisions 2025 2026`
"""

import io
import os
import re
import sys
import urllib.request
import zipfile
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import adbc_driver_postgresql.dbapi as adbc
import psycopg
import pyarrow as pa
import pyarrow.parquet as pq
from huggingface_hub import snapshot_download

from rules import load_decisions, load_rules

DB = os.environ.get("DATABASE_URL", "postgresql:///f1")
LAB = Path(__file__).parent / "data" / "f1-lab-data"
F1DB_URL = "https://github.com/f1db/f1db/releases/latest/download/f1db-sql-postgresql.zip"
DRAWINGS_URL = "https://github.com/f1db/f1db/archive/refs/heads/main.zip"  # circuit drawings are not in the release


def fetch_zip(url):
    with urllib.request.urlopen(url, timeout=60) as r:
        return zipfile.ZipFile(io.BytesIO(r.read()))


def load_f1db():
    sql = fetch_zip(F1DB_URL).read("f1db-sql-postgresql.sql")
    repo = fetch_zip(DRAWINGS_URL)
    # One SVG path in a 500 x 500 box for every layout raced: .../circuits/white/spa-francorchamps-1.svg
    drawings = [(Path(name).stem, re.search(r'\sd="([^"]+)"', repo.read(name).decode())[1])
                for name in repo.namelist() if name.endswith(".svg") and "/circuits/white/" in name]
    # One transaction: a failed load leaves the previous data in place.
    with psycopg.connect(DB) as conn:
        conn.execute("CREATE SCHEMA IF NOT EXISTS f1db")
        conn.execute("SET LOCAL search_path TO f1db")
        conn.execute(sql)
        conn.execute("DROP TABLE IF EXISTS circuit_drawing")
        conn.execute("CREATE TABLE circuit_drawing (circuit_layout_id text PRIMARY KEY, path text NOT NULL)")
        with conn.cursor() as cur:
            cur.executemany("INSERT INTO circuit_drawing VALUES (%s, %s)", drawings)
    print("f1db loaded")


def copy(table, data):
    with adbc.connect(DB) as conn, conn.cursor() as cur:
        cur.adbc_ingest(table, data, mode="create_append", db_schema_name="lab_new")
        conn.commit()


def load_lab():
    # news/ is publishers' content we have no licence for; hot/ is that site's page cache.
    snapshot_download("Igor-Moreira/f1-lab-data", repo_type="dataset", local_dir=LAB,
                      ignore_patterns=["news/*", "hot/*"])
    with psycopg.connect(DB) as conn:
        conn.execute("DROP SCHEMA IF EXISTS lab_new CASCADE")
        conn.execute("CREATE SCHEMA lab_new")
        conn.execute("CREATE TABLE lab_new.json_files (path text PRIMARY KEY, doc jsonb NOT NULL)")
        for p in [*LAB.glob("*/*.json"), LAB / "dictionary.json"]:
            conn.execute("INSERT INTO lab_new.json_files VALUES (%s, %s)",
                         (p.relative_to(LAB).as_posix(), p.read_text()))

    # dim/races.parquet -> dim_races; sessions/laps/<year>.parquet -> laps
    tables = defaultdict(list)
    for p in sorted(LAB.glob("*/*.parquet")):
        tables[f"{p.parent.name}_{p.stem}"].append(p)
    for p in sorted(LAB.glob("sessions/*/*.parquet")):
        tables[p.parent.name].append(p)
    for name, files in tables.items():
        copy(name, pa.concat_tables([pq.ParquetFile(f).read() for f in files], promote_options="permissive"))

    # Telemetry files do not name their session; dim/sessions maps path -> session_id.
    sessions = pq.ParquetFile(LAB / "dim/sessions.parquet").read(["telemetry_path", "session_id"]).to_pylist()
    ids = {s["telemetry_path"]: s["session_id"] for s in sessions if s["telemetry_path"]}
    files = sorted(LAB.glob("telemetry/*/*/*.parquet"))
    schema = pa.unify_schemas([pq.read_schema(f) for f in files], promote_options="permissive")

    def telemetry(f):
        t = pq.ParquetFile(f).read().cast(schema)
        return t.add_column(0, "session_id", pa.repeat(ids[f.relative_to(LAB).as_posix()], len(t)))

    copy("telemetry", telemetry(files[0]))  # creates the table before the parallel copies
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(lambda f: copy("telemetry", telemetry(f)), files[1:]))

    with psycopg.connect(DB) as conn:
        conn.execute("SET LOCAL maintenance_work_mem = '1GB'")
        conn.execute("CREATE UNIQUE INDEX ON lab_new.dim_sessions (session_id)")
        conn.execute("CREATE INDEX ON lab_new.laps (session_id, driver, lap)")
        conn.execute("CREATE INDEX ON lab_new.telemetry (session_id, driver, lap)")
        conn.execute("DROP SCHEMA IF EXISTS lab CASCADE")
        conn.execute("ALTER SCHEMA lab_new RENAME TO lab")
    print("lab loaded")


def let_ask_read():
    """The Ask tab runs queries written by an AI model, so it signs in as a user that can only read."""
    with psycopg.connect(DB) as conn:
        if not conn.execute("SELECT 1 FROM pg_roles WHERE rolname = 'f1_reader'").fetchone():
            conn.execute("CREATE ROLE f1_reader LOGIN")
        for schema in ("f1db", "lab", "fia"):
            if conn.execute("SELECT to_regnamespace(%s)", (schema,)).fetchone()[0]:
                conn.execute(f"GRANT USAGE ON SCHEMA {schema} TO f1_reader")
                conn.execute(f"GRANT SELECT ON ALL TABLES IN SCHEMA {schema} TO f1_reader")
        if conn.execute("SELECT to_regclass('lab.telemetry')").fetchone()[0]:
            conn.execute("REVOKE ALL ON lab.telemetry FROM f1_reader")  # 100M rows: too slow for a query nobody has checked


if __name__ == "__main__":
    jobs = {"f1db": load_f1db, "lab": load_lab, "rules": lambda: load_rules(DB)}
    if sys.argv[1:2] == ["decisions"]:
        seasons = [int(y) for y in sys.argv[2:]]
        jobs, sys.argv = {"decisions": lambda: load_decisions(DB, *seasons)}, sys.argv[:2]
    if unknown := set(sys.argv[1:]) - set(jobs):
        sys.exit(f"Unknown part: {', '.join(unknown)}. Choose from {', '.join(jobs)}.")
    try:
        with ThreadPoolExecutor(3) as pool:
            for job in [pool.submit(jobs[name]) for name in sys.argv[1:] or jobs]:
                job.result()
    finally:  # a reload drops the old permissions, so restore them even if another part failed
        let_ask_read()
    with psycopg.connect(DB, autocommit=True) as conn:
        conn.execute("ANALYZE")

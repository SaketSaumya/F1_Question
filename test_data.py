"""Checks the loaded database against known F1 results. Run `uv run python ingest.py` first."""

import psycopg
import pytest

from ingest import DB


@pytest.fixture(scope="module")
def db():
    with psycopg.connect(DB) as conn:
        yield conn


@pytest.mark.parametrize("year, driver, points", [
    (1950, "nino-farina", 30),
    (2008, "lewis-hamilton", 98),
    (2021, "max-verstappen", 395.5),
    (2023, "max-verstappen", 575),
    (2026, "kimi-antonelli", 442),  # matches the Jolpica API, checked 2026-12-30
])
def test_champions(db, year, driver, points):
    row = db.execute("SELECT driver_id, points FROM f1db.season_driver_standing "
                     "WHERE year = %s AND position_number = 1", (year,)).fetchone()
    assert (row[0], float(row[1])) == (driver, points)


def test_every_race_has_a_drawing(db):
    assert db.execute("SELECT count(*) FROM f1db.race LEFT JOIN f1db.circuit_drawing d USING (circuit_layout_id) "
                      "WHERE d.path IS NULL").fetchone()[0] == 0


def test_schumacher_wins(db):
    assert db.execute("SELECT count(*) FROM f1db.race_result WHERE driver_id = 'michael-schumacher' "
                      "AND position_number = 1").fetchone()[0] == 91


def test_fastest_lap_matches_across_datasets(db):
    # Bahrain 2024: Verstappen, 1:32.608
    assert db.execute("SELECT driver, lap_ms FROM lab.laps WHERE session_id = '2024-01-R' "
                      "ORDER BY lap_ms LIMIT 1").fetchone() == ("VER", 92608)
    assert db.execute("SELECT f.driver_id, f.time_millis FROM f1db.fastest_lap f JOIN f1db.race r ON r.id = f.race_id "
                      "WHERE r.year = 2024 AND r.round = 1 AND f.position_number = 1"
                      ).fetchone() == ("max-verstappen", 92608)


def test_every_modern_season_has_laps_and_telemetry(db):
    seasons = {str(y) for y in range(2018, 2027)}
    for table in ("laps", "telemetry"):
        # EXISTS per session uses the index; a DISTINCT would scan 100M telemetry rows.
        found = db.execute(f"SELECT DISTINCT left(session_id, 4) FROM lab.dim_sessions s WHERE EXISTS "
                           f"(SELECT 1 FROM lab.{table} t WHERE t.session_id = s.session_id)").fetchall()
        assert {y for (y,) in found} == seasons

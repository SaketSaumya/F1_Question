"""Checks the pages' data and server against the loaded database."""

import base64
import math

import psycopg
import pytest
from fastapi.testclient import TestClient

import app
from season import N, clock_at, crossing, headline, lap_ends, lap_trace, true_places

client = TestClient(app.app, raise_server_exceptions=False)


@pytest.mark.parametrize("points, left, title, text", [
    (([25, 43], [18, 43]), [(50, 2), (25, 1)], "Ann and Bob are level on points", "Ann won 1 of the 2 races so far. 1 race to go."),
    (([18, 43], [25, 40]), [(50, 2), (25, 1)], "Ann leads Bob by 3 points", "Ann has led since B. Ann won 1 of the 2 races so far. 1 race to go."),
    (([25, 50], [0, 24]), [(50, 2), (25, 1)], "Ann won the 2026 title", "Ann has led since A. Ann won 1 of the 2 races so far. The title was settled in B with 1 race to go."),
    (([25, 50], [18, 49]), [(25, 1), (0, 0)], "Ann won the 2026 title by 1 point", "Ann took the lead for good in A. Ann won 1 of the 2 races."),
])
def test_headline(points, left, title, text):
    drivers = [dict(id=n, last=n, pts=p) for n, p in zip(("Ann", "Bob"), points)]
    assert headline(2026, [dict(gp="A", win="Ann"), dict(gp="B", win="Bob")], drivers, left) == (title, text)


def test_lap_helpers():
    speed, clock = lap_trace([100, 1100, 2100], [200, 100, 200], 2050)
    assert (clock[0], clock[-1], speed[0], min(speed)) == (0, 2050, 200, 100)
    assert lap_ends([(0, 90), (95, 100), (9000, 100), (None, None)]) == [95, 195, 295]
    assert lap_ends([(0, 9000), (3000, 100), (3100, 100)]) == [3000, 3100, 3200]
    assert lap_ends([(0, 90), (None, None), (200, 90), (290, None)]) == [90, 200, 290]
    ring = [(1000 * math.cos(i / 50), 1000 * math.sin(i / 50)) for i in range(314)]
    late = true_places([x for x, _ in ring[6:] + ring[:6]], [y for _, y in ring[6:] + ring[:6]], ring)
    assert all(abs(p - i - 6) < 0.1 for i, p in enumerate(late))
    assert lap_trace([0, 10, 20, 30, 40], [50] * 5, 40, [1, 2, 3, 4, 5])[1][-1] == 40
    even = [10 * i for i in range(N)]
    assert crossing(even, 1234) == 123.4 and abs(clock_at(even, 123.4) - 1234) < 0.01


def test_season():
    data = client.get("/api/season").json()
    assert data["races"] and data["drivers"] and data["teams"]
    assert all(len(d["pts"]) == len(data["races"]) for d in data["drivers"])


def test_sprint_weekend():
    with psycopg.connect(app.DB) as conn:
        q = lambda sql, *args: conn.execute(sql, args).fetchall()
        race = app.season.race(q, 2026, 17)
    assert race["result"][0]["id"] and race["sprint"]["result"][0]["id"] == "VER"
    assert race["sprint"]["total"] == 20  # the race table says 21
    steps = memoryview(base64.b64decode(race["trace"])).cast("H")
    for laps in race["laps"].values():
        for lap, ms, tyre, i, *_ in sum(laps.values(), []):
            assert sum(steps[(2 * i + 1) * race["n"]:(2 * i + 2) * race["n"]]) == ms


def test_deleted_laps():
    race = client.get("/api/races/18?year=2026").json()
    norris = race["laps"]["Q"]["NOR"]
    official = min(ms for d in race["quali"] if d["id"] == "NOR" for ms in d["q"] if ms)
    assert min(lap[1] for lap in norris) < official  # lab doesn't mark this lap as deleted
    assert min(lap[1] for lap in norris if len(lap) == 4) == official


def test_past_season():
    data = client.get("/api/season?year=2021").json()
    assert data["past"] and data["title"] == "Verstappen won the 2021 title by 8 points"
    assert [r["r"] for r in data["races"] if r["sprint"]] == [10, 14, 19]
    race = client.get("/api/races/10?year=2021").json()
    assert race["sprint"]["result"] and race["laps"]["S"]
    assert client.get("/api/season?year=2017").status_code == 404


def test_history():
    data = client.get("/api/history").json()
    assert len(data["champions"]) >= 77 and data["champions"][0][2] == "Nino Farina"
    schumacher = next(d for d in data["drivers"] if d["name"] == "Michael Schumacher")
    runs = [int(c, 16) for c in schumacher["run"]]
    assert (schumacher["titles"], sum(r & 1 for r in runs), sum(r >> 2 for r in runs)) == (7, 91, 68)
    season = client.get("/api/history/1984").json()
    assert season["drivers"][0]["pts"][-1] - season["drivers"][1]["pts"][-1] == 0.5  # Lauda and Prost
    assert client.get("/api/history/1949").status_code == 404


def test_years_line_up():
    layouts = {t["id"]: t["races"] for t in client.get("/api/tracks").json()}
    assert [2021, 20, "Qatar"] not in layouts["lusail-1"]  # its start line was elsewhere
    page = client.get("/api/tracks/montreal-6").json()
    found = [client.get(f"/api/tracks/montreal-6/{r['y']}/{r['r']}").json() for r in page["races"][::4]]
    # The sector lines aren't used to line the years up, so they show whether it worked.
    for i in (0, 1):
        lines = [f["lines"][i] * page["length"] / (page["n"] - 1) for f in found]
        assert max(lines) - min(lines) < 25
    assert client.get("/api/tracks/montreal-6/2021/20").status_code == client.get("/api/tracks/nowhere").status_code == 404


def test_race_without_laps():
    with psycopg.connect(app.DB) as conn:
        race = app.season.race(lambda sql, *args: conn.execute(sql, args).fetchall(), 2018, 1)
    assert race["result"] and race["quali"] and not race["laps"]


def test_errors(monkeypatch):
    assert client.get("/api/races/99").status_code == 404
    monkeypatch.setattr(app, "DB", "postgresql:///no_such_database")
    reply = client.get("/api/season")
    assert reply.status_code == 503 and "PostgreSQL" in reply.json()["detail"]


def test_page():
    assert "season.js" in client.get("/").text and "history.js" in client.get("/history.html").text

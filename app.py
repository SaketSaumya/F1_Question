"""The website: `uv run uvicorn app:app`, then open http://127.0.0.1:8000"""

import json
from functools import lru_cache

import psycopg
from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import ask
import history
import season
import tracks
from ingest import DB

app = FastAPI()


def no_data(request, error):
    return JSONResponse({"detail": "Can't read the race data. Check that PostgreSQL is running and that ingest.py has been run."}, 503)


for problem in (psycopg.OperationalError, psycopg.errors.UndefinedTable, psycopg.errors.InvalidSchemaName, psycopg.errors.InsufficientPrivilege):
    app.add_exception_handler(problem, no_data)


@lru_cache(maxsize=64)
def build(loaded, work, *args):
    with psycopg.connect(DB) as conn:
        return work(lambda sql, *values: conn.execute(sql, values).fetchall(), *args)


def current():
    """ingest.py replaces these tables, so their ids tell when cached answers are out of date."""
    with psycopg.connect(DB) as conn:
        return conn.execute("select 'f1db.race'::regclass::oid, 'lab.telemetry'::regclass::oid").fetchone()


def reply(data):
    if data is None:
        raise HTTPException(404, "There is no data for that.")
    return Response(json.dumps(data, separators=(",", ":"), default=float), media_type="application/json")


def seasons_with_laps(year):
    if year is not None and year < 2018:
        raise HTTPException(404, "Laps are available from 2018.")


@app.get("/api/season")
def get_season(year: int | None = None):
    seasons_with_laps(year)
    loaded = current()
    return reply(build(loaded, season.season, year or build(loaded, season.current_year)))


@app.get("/api/races/{rnd}")
def get_race(rnd: int, year: int | None = None):
    seasons_with_laps(year)
    loaded = current()
    return reply(build(loaded, season.race, year or build(loaded, season.current_year), rnd))


@app.get("/api/history")
def get_history():
    return reply(build(current(), history.overview))


@app.get("/api/history/{year}")
def get_past_season(year: int):
    return reply(build(current(), history.season, year))


@app.get("/api/tracks")
def get_tracks():
    return reply(build(current(), tracks.layouts))


@app.get("/api/tracks/{layout}")
def get_track(layout: str):
    place = build(current(), tracks.layout, layout)
    return reply(place and place["page"])


def track_laps(q, loaded, layout, year, rnd):
    return tracks.laps(q, build(loaded, tracks.layout, layout), year, rnd)


@app.get("/api/tracks/{layout}/{year}/{rnd}")
def get_track_laps(layout: str, year: int, rnd: int):
    loaded = current()
    return reply(build(loaded, track_laps, loaded, layout, year, rnd))


class Turn(BaseModel):
    question: str = Field(max_length=500)
    answer: str = Field(max_length=5000)


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    earlier: list[Turn] = Field([], max_length=4)


@app.get("/api/ask")
def can_ask():
    return {"ready": bool(ask.key())}


@app.post("/api/ask")
def post_question(asked: Question):
    try:
        return reply(ask.answer(asked.question, [(t.question, t.answer) for t in asked.earlier]))
    except ask.Unavailable as why:
        raise HTTPException(503, str(why)) from why


app.mount("/", StaticFiles(directory="static", html=True))

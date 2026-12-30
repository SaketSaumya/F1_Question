"""Answers questions with Gemini's free tier: it looks facts up in the database and the FIA's rules, then writes the answer."""

import json
import os
import time
import urllib.error
import urllib.request
from datetime import date
from decimal import Decimal
from pathlib import Path

import psycopg

from ingest import DB

HERE = Path(__file__).parent
URL = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
MODELS = "gemini-helium", "gemini-3.5-flash-lite"  # the second has its own free limit and takes over when the first is used up
TURNS, ROWS, PARTS = 4, 100, 8
WAIT, LAST_WAIT, REST = 30, 75, 600  # seconds: for one reply, for one from the last model, and before trying a model again after it stalled or hit its limit
resting = {}  # model: when to try it again

TOOLS = [{"type": "function", "function": {"name": name, "description": text, "parameters": {
    "type": "object", "properties": fields, "required": needed}}} for name, text, fields, needed in (
    ("query", "Run one PostgreSQL SELECT and get its rows.", {"sql": {"type": "string"}}, ["sql"]),
    ("rules", "Search the FIA Formula 1 regulations.", {
        "words": {"type": "string", "description": "Words the rulebook would use"},
        "season": {"type": "integer", "description": "Season of the rules; leave out for the current one"},
        "section": {"type": "string", "enum": list("ABCDEF"), "description": "Leave out to search all sections"}}, ["words"]))]


class Unavailable(Exception):
    """Gemini can't answer now; the message is for the reader."""


def key():
    if found := os.environ.get("GEMINI_API_KEY"):
        return found
    try:
        lines = (HERE / ".env").read_text().splitlines()
    except FileNotFoundError:
        return None
    pairs = (line.removeprefix("export ").partition("=") for line in lines)
    return next((value.strip().strip("\"'") for name, _, value in pairs if name.strip() == "GEMINI_API_KEY"), None) or None


def reader():
    return psycopg.connect(DB, user="f1_reader", options="-c default_transaction_read_only=on -c statement_timeout=8000")


def query(sql):
    """The first ROWS rows. f1_reader has no right to change anything, whatever the query says."""
    with reader() as conn:
        # prepare=True refuses more than one statement
        rows = conn.execute(f"SELECT * FROM (\n{sql.strip().rstrip(';')}\n) answer LIMIT {ROWS + 1}", prepare=True)
        columns = [c.name for c in rows.description]
        rows = [[v if v is None or isinstance(v, (int, float, str)) else float(v) if isinstance(v, Decimal) else str(v) for v in row] for row in rows]
    return {"columns": columns, "rows": rows[:ROWS], "more": len(rows) > ROWS}


def rules(words, season=None, section=None):
    with reader() as conn:
        rows = conn.execute("""
            WITH wanted AS (SELECT replace(plainto_tsquery('english', %(words)s)::text, '&', '|')::tsquery AS q),
                 chosen AS (SELECT coalesce(%(season)s::int, (SELECT max(year) FROM f1db.race WHERE date <= current_date)) AS season)
            SELECT r.season, r.article, r.title, r.url, r.page, r.body FROM fia.rule r, wanted, chosen
            WHERE r.words @@ q AND r.season = chosen.season AND (%(section)s::text IS NULL OR r.section = %(section)s)
            ORDER BY ts_rank_cd(r.words, q, 1) + ts_rank(r.words, q) DESC LIMIT %(parts)s""",
            {"words": words, "season": season, "section": section, "parts": PARTS}).fetchall()
    return [dict(zip(("season", "article", "title", "url", "page", "text"), row)) for row in rows]


def run(name, arguments):
    """Do one lookup: (what the model reads, what the page shows)."""
    step = None
    try:
        given = json.loads(arguments)
        if name == "query":
            step = {"kind": "query", "sql": given["sql"]}
            step |= query(given["sql"])
            return {k: step[k] for k in ("columns", "rows", "more")}, step
        if name == "rules":
            found = rules(given["words"], given.get("season"), given.get("section"))
            shown = [{k: r[k] for k in ("season", "article", "title", "url", "page")} for r in found]
            read = [{k: r[k] for k in ("season", "article", "title", "text")} for r in found]
            return read or "Nothing found. Try other words.", {"kind": "rules", "words": given["words"], "found": shown}
        return f"There is no tool called {name}.", None
    except psycopg.OperationalError as error:
        if not step or not isinstance(error, psycopg.errors.QueryCanceled):
            raise  # the database is down
        return "That query took more than 8 seconds. Filter by session or season.", step | {"error": "Took too long"}
    except psycopg.Error as error:
        return f"Error: {error}", step and step | {"error": str(error).splitlines()[0]}
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        return f"The arguments were not valid: {error}", None


def call(model, messages, tools):
    """One request to Gemini: its message, or None when its free limit is used up or it is overloaded."""
    body = {"model": model, "messages": messages, "reasoning_effort": "medium"} | ({"tools": TOOLS} if tools else {})
    request = urllib.request.Request(URL, json.dumps(body).encode(), {
        "Content-Type": "application/json", "Authorization": f"Bearer {key()}"})
    wait = LAST_WAIT if model == MODELS[-1] else WAIT
    try:
        with urllib.request.urlopen(request, timeout=wait) as r:
            return json.load(r)["choices"][0]["message"]
    except urllib.error.HTTPError as error:
        why = error.read().decode("utf-8", "replace")
        if error.code == 429 or error.code >= 500:
            print(f"{model} can't answer now ({error.code}): {' '.join(why.split())[:400]}")
            return None
        if error.code in (401, 403) or "API key" in why or "API_KEY" in why:
            raise Unavailable("Google didn't accept the key in .env. Check that it was copied in full.") from None
        print(f"Gemini refused a request ({error.code}): {why[:500]}")
        raise Unavailable("Gemini couldn't handle that question. The server's terminal window shows why.") from None
    except (OSError, ValueError, KeyError, IndexError) as error:  # URLError and timeouts are OSErrors
        if isinstance(error, TimeoutError) or isinstance(getattr(error, "reason", None), TimeoutError):
            print(f"{model} took more than {wait} seconds")
            return None
        raise Unavailable("Couldn't get an answer from Gemini. Check your internet connection and try again.") from error


def instructions():
    with reader() as conn:
        year, rnd, name = conn.execute("""SELECT r.year, r.round, g.full_name FROM f1db.race r JOIN f1db.grand_prix g ON g.id = r.grand_prix_id
            WHERE EXISTS (SELECT FROM f1db.race_result WHERE race_id = r.id) ORDER BY r.date DESC LIMIT 1""").fetchone()
        seasons = [s for s, in conn.execute("SELECT DISTINCT season FROM fia.rule ORDER BY 1")]
    return (f"{(HERE / 'ask_guide.md').read_text()}\n## Now\n\nToday is {date.today():%d %B %Y}. The latest race in the database is round {rnd} of {year}, the {name}. "
            f"Rules are loaded for {' and '.join(map(str, seasons))}.")


def answer(question, earlier=()):
    """`earlier` is the conversation so far, as (question, answer) pairs."""
    if not key():
        raise Unavailable("Ask needs a free Gemini key. Put it in the .env file as GEMINI_API_KEY=your-key.")
    start = [{"role": "system", "content": instructions()}]
    for asked, answered in earlier:
        start += {"role": "user", "content": asked}, {"role": "assistant", "content": answered}
    start.append({"role": "user", "content": question})
    # A model that stops half-way hands over from the beginning. The last one never rests: there is nothing to replace it.
    for model in [m for m in MODELS if m == MODELS[-1] or resting.get(m, 0) < time.time()]:
        messages, steps, found = start[:], [], []
        for turn in range(TURNS + 1):
            if turn == TURNS:  # a fresh start, because Flash-Lite goes on asking for lookups if it sees its earlier ones
                messages = start[:-1] + [{"role": "user", "content": f"{question}\n\nThese lookups were made for this question:\n\n" + "\n\n".join(found)
                                          + "\n\nNo more lookups are possible. Answer in words from these results alone."}]
            message = call(model, messages, tools=turn < TURNS)
            if message is None:
                resting[model] = time.time() + REST
                break
            calls = message.get("tool_calls") or []
            if not calls or turn == TURNS:
                text = (message.get("content") or "").replace("**", "").strip()
                return {"answer": text or "I couldn't find an answer to that. Try asking it another way.", "steps": steps, "model": model}
            messages.append(message)  # whole, because it carries signatures Gemini needs back
            for c in calls:
                read, step = run(c["function"]["name"], c["function"]["arguments"])
                if step:
                    steps.append(step)
                messages.append({"role": "tool", "tool_call_id": c["id"], "content": json.dumps(read, ensure_ascii=False)})
                found.append(f"{c['function']['arguments']}\n{messages[-1]['content']}")
    raise Unavailable("Gemini is busy or today's free questions are used up. Try again in a minute; the daily limit resets at midnight Pacific time.")

"""Checks the Ask tab against the loaded database, with a stand-in for Gemini. `check_ask.py` scores the real one."""

import json
import re
import urllib.error

import psycopg
import pytest
from fastapi.testclient import TestClient

import app
import ask
from ingest import DB
from rules import articles, newest

client = TestClient(app.app, raise_server_exceptions=False)


def lookup(name, **arguments):
    return {"role": "assistant", "content": None, "tool_calls": [
        {"id": "1", "type": "function", "function": {"name": name, "arguments": json.dumps(arguments)}, "extra_content": {"google": {"thought_signature": "s"}}}]}


def gemini(monkeypatch, *replies):
    """Gemini gives these replies in order; returns what it was sent."""
    sent, left = [], list(replies)

    def call(model, messages, tools):
        sent.append((model, messages[:], tools))
        return left.pop(0)

    monkeypatch.setattr(ask, "key", lambda: "test")
    monkeypatch.setattr(ask, "call", call)
    monkeypatch.setattr(ask, "resting", {})
    return sent


def test_answers_from_a_query(monkeypatch):
    sent = gemini(monkeypatch, lookup("query", sql="select name, total_race_wins as wins from f1db.driver where id = 'ayrton-senna';"),
                  {"content": "**Senna** won 41 races."})
    got = client.post("/api/ask", json={"question": "How many did Senna win?", "earlier": [{"question": "Hi", "answer": "Hello"}]}).json()
    assert got["answer"] == "Senna won 41 races." and got["model"] == ask.MODELS[0]
    assert got["steps"][0]["columns"] == ["name", "wins"] and got["steps"][0]["rows"] == [["Ayrton Senna", 41]]
    assert [m["role"] for m in sent[1][1]] == ["system", "user", "assistant", "user", "assistant", "tool"]
    assert sent[1][1][4]["tool_calls"][0]["extra_content"] and "Ayrton Senna" in sent[1][1][5]["content"]


def test_mistakes_go_back_to_gemini(monkeypatch):
    sent = gemini(monkeypatch, lookup("query", sql="select nme from f1db.driver"), lookup("query"), lookup("other"), {"content": "Sorry."})
    steps = ask.answer("?")["steps"]
    assert [s["error"] for s in steps] == ['column "nme" does not exist']
    assert ["does not exist" in sent[1][1][-1]["content"], "not valid" in sent[2][1][-1]["content"], "no tool" in sent[3][1][-1]["content"]] == [True] * 3


def test_turns_and_limits(monkeypatch):
    sent = gemini(monkeypatch, *[lookup("query", sql="select 1 as a")] * ask.TURNS, {"content": "One."})
    assert ask.answer("?")["answer"] == "One." and [s[2] for s in sent] == [True] * ask.TURNS + [False]
    assert [m["role"] for m in sent[-1][1]] == ["system", "user"] and sent[-1][1][1]["content"].count('"rows": [[1]]') == ask.TURNS
    sent = gemini(monkeypatch, lookup("query", sql="select 1 as a"), None, {"content": "Two."})
    assert ask.answer("?") == {"answer": "Two.", "steps": [], "model": ask.MODELS[1]} and len(sent[2][1]) == 2
    # the model that stopped is left to rest
    monkeypatch.setattr(ask, "call", lambda model, *_, **__: {"content": model})
    assert ask.answer("?")["answer"] == ask.MODELS[1]
    gemini(monkeypatch, None, None)
    ask.resting[ask.MODELS[1]] = float("inf")  # must still be tried
    r = client.post("/api/ask", json={"question": "?"})
    assert r.status_code == 503 and "used up" in r.json()["detail"]
    monkeypatch.setattr(ask, "key", lambda: None)
    assert "GEMINI_API_KEY" in client.post("/api/ask", json={"question": "?"}).json()["detail"]
    assert client.get("/api/ask").json() == {"ready": False}
    assert client.post("/api/ask", json={"question": "x" * 501}).status_code == 422


def test_slow_gemini_hands_over(monkeypatch):
    monkeypatch.setattr(ask, "key", lambda: "test")
    for error, expected in ((TimeoutError(), None), (urllib.error.URLError(TimeoutError()), None), (urllib.error.URLError("no network"), ask.Unavailable)):
        def fail(*_, **__):
            raise error
        monkeypatch.setattr(ask.urllib.request, "urlopen", fail)
        if expected:
            with pytest.raises(expected, match="connection"):
                ask.call("m", [], True)
        else:
            assert ask.call("m", [], True) is None


def test_key_file(monkeypatch, tmp_path):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(ask, "HERE", tmp_path)
    assert ask.key() is None
    for line, found in (("GEMINI_API_KEY=", None), ("GEMINI_API_KEY=abc", "abc"), ('# note\nexport GEMINI_API_KEY = "a=b"\n', "a=b")):
        (tmp_path / ".env").write_text(line)
        assert ask.key() == found


@pytest.mark.parametrize("sql", ["delete from f1db.driver", "select 1; drop table f1db.driver", "select 1) a; drop table f1db.driver; select * from (select 1",
                                 "select * from lab.telemetry", "select pg_read_file('/etc/passwd')", "select set_config('transaction_read_only', 'off', false)"])
def test_queries_only_read(sql):
    with pytest.raises(psycopg.Error):
        ask.query(sql)


def test_reader_has_no_rights():
    with psycopg.connect(DB) as conn:
        assert conn.execute("""SELECT count(*) FROM information_schema.role_table_grants
            WHERE grantee IN ('f1_reader', 'PUBLIC') AND table_schema IN ('f1db', 'lab', 'fia') AND privilege_type <> 'SELECT'""").fetchone() == (0,)
        assert conn.execute("SELECT rolsuper OR rolcreatedb OR rolcreaterole FROM pg_roles WHERE rolname = 'f1_reader'").fetchone() == (False,)


def test_rows_are_capped():
    got = ask.query("select id from f1db.driver")
    assert len(got["rows"]) == ask.ROWS and got["more"]


def test_guide_matches_the_database():
    tables = re.findall(r"^- ((?:f1db|lab)\.\w+)\((.+)\)$", (ask.HERE / "ask_guide.md").read_text(), re.M)
    assert len(tables) == 23
    for table, columns in tables:
        ask.query(f"select {columns} from {table} limit 0")


@pytest.mark.parametrize("words, article", [
    ("points shortened race suspended distance percentage", "A2.2.1"), ("pit lane speed limit", "B1.6.3"),
    ("safety car lapped cars overtake", "B5.13.4"), ("mandatory tyre specifications dry race two different", "B6.3.6"),
    ("cost cap amount US Dollars", "D4.1.2"), ("minimum mass car", "C4.1"), ("Power Unit elements number penalty grid", "B8.2.8"),
])
def test_rules_search(words, article):
    assert article in [r["article"] for r in ask.rules(words, 2026)]


def test_rules_reading():
    site = "/system/files/documents/fia_2026_f1_regulations_-_section_"
    html = "".join(f'<a href="{site}{f}">' for f in ("b_sporting_-_iss01_-_2024-10-17.pdf", "b_sporting_-_iss_08_-_2026-08-05_7.pdf", "b_sporting_-_iss_06_-_2026-04-28.pdf"))
    assert newest(html) == {(2026, "B"): f"https://www.fia.com{site}b_sporting_-_iss_08_-_2026-08-05_7.pdf"}
    head, long = "SECTION B\nIssue 09\n", "Cars must be driven with care at all times. " * 3
    got = articles([f"{head}ARTICLE B1: GENERAL\nB1.1 Conduct\nB1.1.1 Drivers\n{long}", f"{head}{long}\nAPPENDIX B5: APPROVED CHANGES TO SECTION B\nB1.1.1 Drivers\n{long}"], "B")
    assert [(a, page) for a, _, page, _ in got] == [("B1.1.1", 1), ("B1.1.1", 2)]
    assert got[0][1] == "ARTICLE B1: GENERAL › B1.1 Conduct › B1.1.1 Drivers"

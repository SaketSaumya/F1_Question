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
import rules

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


@pytest.mark.parametrize("words, season, article", [  # everyday words that the articles do not use, and older rulebooks
    ("How heavy must the car be?", 2026, "C4.1"), ("When do lapped cars get to unlap themselves?", 2026, "B5.13.4"),
    ("Is the driver's salary part of the budget cap?", 2026, "D5.1.1"), ("minimum weight of the car", 2009, "4.1"),
])
def test_rules_search_by_meaning(words, season, article):
    assert article in [r["article"] for r in ask.rules(words, season)]


def test_rules_keep_to_their_season():
    assert {r["season"] for r in ask.rules("safety car", 2012)} == {2012}
    assert {r["season"] for r in ask.rules("safety car")} == {max(r["season"] for r in ask.rules("safety car"))}
    assert ask.rules("safety car", 1960) == []


def test_court_rulings():
    found = ask.decisions("McLaren confidential Ferrari information", 2007)
    assert found and all(r["document"].startswith("International Court of Appeal") for r in found)


def test_rules_reading():
    site = "/system/files/documents/fia_2026_f1_regulations_-_section_"
    html = "".join(f'<a href="{site}{f}">' for f in ("b_sporting_-_iss01_-_2024-10-17.pdf", "b_sporting_-_iss_08_-_2026-08-05_7.pdf", "b_sporting_-_iss_06_-_2026-04-28.pdf"))
    assert rules.newest(html) == {(2026, "B"): f"https://www.fia.com{site}b_sporting_-_iss_08_-_2026-08-05_7.pdf"}
    head, long = "SECTION B\nIssue 09\n", "Cars must be driven with care at all times. " * 3
    got = rules.articles([f"{head}ARTICLE B1: GENERAL\nB1.1 Conduct\nB1.1.1 Drivers\n{long}", f"{head}{long}\nAPPENDIX B5: APPROVED CHANGES TO SECTION B\nB1.1.1 Drivers\n{long}"], "B")
    assert [(a, page) for a, _, page, _ in got] == [("B1.1.1", 1), ("B1.1.1", 2)]
    assert got[0][1] == "ARTICLE B1: GENERAL › B1.1 Conduct › B1.1.1 Drivers"


def test_older_rules_reading():
    def text(n):
        who = "the driver named " + "abcdefg"[n - 1] * 3
        return (f"2007 F1 Sporting Regulations {n} of 39\n{n}) \xa0INCIDENTS {who.upper()}\n{n}.1 Duties of {who}\n" + f"Every car must be driven with care by {who}. " * 3
                + f"\n{n}.2 Les pilotes et {who}\n" + "La voiture et les pilotes sont dans la zone pour une course. " * 3)
    got = rules.articles([text(n) for n in range(1, 8)])
    assert [a for a, *_ in got] == [f"{n}.1" for n in range(1, 8)] and "F1 Sporting" not in got[0][3]
    assert got[2][1] == "3) INCIDENTS THE DRIVER NAMED CCC › 3.1 Duties of the driver named ccc"
    # numbers that begin again in each article
    long = "All fuel tanks must be rubber bladders. " * 3
    assert [a for a, *_ in rules.articles([f"ARTICLE 6 : FUEL TANKS\n4.1. All fuel\n{long}\nAppendix 3 of these rules\n4.2) The tank\n{long}"])] == ["6.4.1", "6.4.2"]


def test_document_lists(monkeypatch):
    decision = '<a href="/a/{0}.pdf"><b>{0}</b> Published on 01.12.19</a>'
    got = rules.decisions("".join(decision.format(t) for t in ("Doc 5 - Infringement - Car 6 - Unsafe act", "Pirelli Preview", "Infringement - Race deleted lap times", "Summons - Car 6")), 2026, "Qatar Grand Prix")
    assert [d.title for d in got] == ["2026 Qatar Grand Prix: Doc 5 - Infringement - Car 6 - Unsafe act"]
    assert [d.url for d in rules.decisions(decision.format("Decision - within 107%"), 2024, "Dutch Grand Prix")] == ["https://www.fia.com/a/Decision - within 107%25.pdf"]
    item = '<div class="list-item"><div class="title">{}</div><span class="date-display-single">30.08.{}</span><a href="/j/{}.pdf">Download file</a></div>'
    got = rules.judgments(item.format("Hearing of Tuesday 30 August 1994", "94", "a") + item.format("Hearing - 2025 GT Cup", "25", "b") + item.format("ICA decision - 2025 GT Cup", "25", "c"))
    assert [(d.season, d.url[-5:]) for d in got] == [(1994, "a.pdf"), (2025, "b.pdf")]
    listed = rules.regulations("")
    assert len({(d.season, d.section) for d in listed if d.kind == "regulations"}) == 43 and {d.season for d in listed} >= {1982, 2000, 2006, 2017}
    # the list of rulings is read until a page holds nothing new
    lists = [item.format("Hearing of 2026", "26", "d"), item.format("Hearing of 2025", "25", "e"), "<p>No more</p>"]
    monkeypatch.setattr(rules, "page", lambda url: lists[int(url.split("=")[1])])
    assert [len(rules.rulings(known)) for known in ((), {"https://www.fia.com/j/d.pdf"})] == [2, 1]

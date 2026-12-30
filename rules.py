"""Download the FIA's current Formula 1 regulations and load them as searchable articles."""

import logging
import re
import time
import urllib.request
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from urllib.parse import urljoin

import psycopg
from pypdf import PdfReader

PAGE = "https://www.fia.com/regulation/category/110"
FOLDER = Path(__file__).parent / "data" / "fia"
PIECE = 2000  # characters in one search result


def newest(html):
    """The latest issue of each section for each season: {(2026, "B"): url}. Seasons before 2026 used other names."""
    found = {}
    for link in re.findall(r'href="([^"]+\.pdf)"', html):
        m = re.search(r"/fia_(\d{4})_f1_regulations_-_section_([a-f])_.*_(\d{4}-\d\d-\d\d)(?:_\d+)?\.pdf$", link)
        if m:
            key = int(m[1]), m[2].upper()
            found[key] = max(found.get(key, ("",)), (m[3], urljoin(PAGE, link)))
    return {key: url for key, (_, url) in found.items()}


def fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=60) as r:
        return r.read()


def articles(pages, section):
    """Split a section's pages into (article, title, page, body)."""
    heading = re.compile(rf"^(?:ARTICLE ({section}\d+):|(APPENDIX {section}\d+\w*)\b:?|({section}\d+\.\d+(?:\.\d+)?) +(?=[A-Z“\"]))(.*)")
    out, names, code, top, dropped = [], {}, section, "", False
    for number, text in enumerate(pages, 1):
        text = re.sub(r"\A.{0,600}?Issue \d+\s*", "", text, count=1, flags=re.S)
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        if sum(bool(re.search(r"\D \d{1,3}$", line)) for line in lines) > len(lines) / 2:
            continue  # contents page
        fresh = True
        for line in lines:
            m = heading.match(line)
            if m:
                code = m[1] or m[2] or m[3]
                if not m[3]:
                    names, top = {}, line
                    # These appendices repeat articles as they will read in later seasons.
                    dropped = "APPROVED CHANGES" in line.upper()
                elif code.count(".") == 1:
                    names = {code: line[:90]}
            if dropped:
                continue
            if m or fresh or len(out[-1][3]) + len(line) > PIECE:
                parent = names.get(code.rsplit(".", 1)[0], "") if code.count(".") == 2 else ""
                out.append([code, " › ".join(filter(None, [top[:90], parent, line[:90] if m else code])), number, ""])
            out[-1][3] += line + "\n"
            fresh = False
    return [tuple(a) for a in out if len(a[3]) > 60]


def read(path, section):
    logging.getLogger("pypdf").setLevel(logging.ERROR)  # it reports harmless flaws in these files
    return articles([p.extract_text() for p in PdfReader(path).pages], section)


def load_rules(db):
    FOLDER.mkdir(parents=True, exist_ok=True)
    wanted = newest(fetch(PAGE).decode("utf-8", "replace"))
    if not wanted:
        raise RuntimeError(f"No regulations found at {PAGE}. The page may have changed.")
    with ProcessPoolExecutor(4) as pool:
        jobs = {}
        for (season, section), url in wanted.items():
            path = FOLDER / url.rsplit("/", 1)[1]
            if not path.exists():
                time.sleep(10)  # fia.com/robots.txt asks for this
                part = path.with_suffix(".part")
                part.write_bytes(fetch(url))
                part.rename(path)
            jobs[season, section, url] = pool.submit(read, path, section)
        rows = [(*key, *a) for key, job in jobs.items() for a in job.result()]
    with psycopg.connect(db) as conn:
        conn.execute("DROP SCHEMA IF EXISTS fia CASCADE")
        conn.execute("CREATE SCHEMA fia")
        conn.execute("""CREATE TABLE fia.rule (season int, section text, url text, article text, title text, page int, body text,
            words tsvector GENERATED ALWAYS AS (setweight(to_tsvector('english', title), 'A') || to_tsvector('english', body)) STORED)""")
        with conn.cursor() as cur:
            cur.executemany("INSERT INTO fia.rule VALUES (%s, %s, %s, %s, %s, %s, %s)", rows)
    print(f"rules loaded: {len(rows)} parts from {len(jobs)} documents")

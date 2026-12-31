"""Download the FIA's Formula 1 documents and load them as passages that can be searched by word and by meaning."""

import json
import logging
import re
import time
import urllib.request
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed
from functools import cache
from html import unescape
from pathlib import Path
from typing import NamedTuple
from urllib.parse import quote, unquote, urljoin, urlsplit

import psycopg
from pypdf import PdfReader

SITE = "https://www.fia.com"
RULES, CODE, COURT = f"{SITE}/regulation/category/110", f"{SITE}/regulation/category/123", f"{SITE}/judgements-ica"
STEWARDS = f"{SITE}/documents/championships/fia-formula-one-world-championship-14"
HERE = Path(__file__).parent
FOLDER = HERE / "data" / "fia"
PIECE = 2000  # characters in one passage
PAUSE = 10  # seconds between requests to one site, as fia.com/robots.txt asks
MODEL, SIZE = "ibm-granite/granite-embedding-small-english-r2", 384  # runs on this computer; changing it means loading every document again
SECTIONS = {"A": "General", "B": "Sporting", "C": "Technical", "D": "Financial", "E": "Power Unit Financial", "F": "Operational"}


class Document(NamedTuple):
    url: str
    kind: str  # regulations, code, guidelines, decision or judgment
    season: int
    section: str  # A to F for regulations, as the FIA has named them since 2026
    title: str


def links(html):
    return [urljoin(SITE, unescape(u)) for u in re.findall(r'href="([^"]+\.pdf)"', html, re.I)]


def name(url):
    return unquote(urlsplit(url).path.rsplit("/", 1)[1])


def newest(html):
    """The last issue of each section for each season since 2018: {(2026, "B"): url}."""
    found = {}
    for url in links(html):
        file = name(url).lower()
        if not (day := re.search(r"(\d{4}-\d\d-\d\d)", file)) or "regulations" not in file:
            continue
        if m := re.match(r"fia_(\d{4})_f1_regulations_-_section_([a-f])_", file):
            key = int(m[1]), m[2].upper()
        elif kind := re.search(r"sporting|technical|financial", file):
            power_unit = re.search(r"_pu_|power_unit", file)
            section = {"sporting": "B", "technical": "C", "financial": "E" if power_unit else "D"}[kind[0]]
            season = re.search(r"(20\d\d)(?!-\d\d-)", file)  # the financial rules often name no season
            key = int(season[1] if season else day[1][:4]), section
        else:
            continue
        found[key] = max(found.get(key, ("",)), (day[1], url))
    return {key: url for key, (_, url) in found.items()}


def regulations(html):
    older, others = {}, []
    for line in (HERE / "older_rules.txt").read_text().splitlines():
        if not line.startswith("#"):
            season, what, url = line.split(maxsplit=2)
            if what in SECTIONS:
                older[int(season), what] = url
            else:
                others.append(Document(url, what, int(season), "", name(url).removesuffix(".pdf").replace("_", " ").replace(" f1 ", " F1 ")))
    return others + [Document(url, "regulations", season, section, f"{season} {SECTIONS[section]} Regulations")
                     for (season, section), url in (newest(html) | older).items()]


def code(html):
    """Each year's International Sporting Code and its appendix on licences and driving conduct, and the penalty guidelines. Newest come first."""
    found = {}
    for url in links(html):
        file = name(url).lower()
        if "mark" in file or "track_changes" in file:
            continue
        if m := re.match(r"(\d{4})_international_sporting_code", file):
            found.setdefault((m[1], "code"), Document(url, "code", int(m[1]), "", f"{m[1]} International Sporting Code"))
        elif m := re.search(r"appendix_l_(\d{4})_publie", file):
            found.setdefault((m[1], "L"), Document(url, "code", int(m[1]), "", f"{m[1]} International Sporting Code, Appendix L: licences, equipment and driving conduct"))
        elif m := re.search(r"stewards_penalty_guidelines_\d\d\.\d\d\.(\d{4})", file):
            found.setdefault("B", Document(url, "guidelines", int(m[1]), "", "International Sporting Code, Appendix B: stewards' penalty guidelines"))
    return list(found.values())


def judgments(html):
    """English rulings of the International Court of Appeal, unless the title names another championship."""
    for item in html.split('<div class="list-item">')[1:]:
        title = " ".join(unescape(re.search(r'class="title">(.*?)</div>', item, re.S)[1]).split())
        day, url = re.search(r'date-display-single">\d\d\.\d\d\.(\d\d)<', item), links(item)
        if day and url and re.search(r"formula (one|1)\b|\bf1\b|^(hearing|case)\b", title, re.I):
            yield Document(url[0], "judgment", (1900 if day[1] > "50" else 2000) + int(day[1]), "", f"International Court of Appeal: {title}")


def decisions(html, season, event):
    """The stewards' decisions among one Grand Prix's documents."""
    for url, text in re.findall(r'<a[^>]*href="([^"]+\.pdf)"[^>]*>(.*?)</a>', html, re.S | re.I):
        title = " ".join(unescape(re.sub(r"<[^>]+>", " ", text)).split()).split(" Published on")[0]
        if re.search(r"infringement|offence|decision|\breview", title, re.I) and not re.search(r"deleted|summons", title, re.I):
            url = re.sub(r"%(?![0-9A-Fa-f]{2})", "%25", unescape(url))  # names such as "107%.pdf"
            yield Document(urljoin(SITE, url), "decision", season, "", f"{season} {event}: {title}")


waited = {}


def fetch(url):
    """Not for use from several threads on one site."""
    host = urlsplit(url).netloc
    time.sleep(max(0, waited.get(host, 0) + PAUSE - time.time()))
    try:
        request = urllib.request.Request(quote(url, safe=":/?=&$%()+,;@"), headers={"User-Agent": "Mozilla/5.0", "X-Requested-With": "XMLHttpRequest"})
        with urllib.request.urlopen(request, timeout=60) as r:
            return r.read()
    finally:
        waited[host] = time.time()


def page(url):
    return fetch(url).decode("utf-8", "replace")


def file(document):
    folder = FOLDER / "decisions" / str(document.season) if document.kind == "decision" else FOLDER
    return folder / (name(document.url) if document.url.lower().endswith(".pdf") else f"{document.title}.pdf")


def download(documents):
    """Yields each document once its file is here. Different sites are read at the same time."""
    def one_site(wanted):
        for document in wanted:
            path = file(document)
            if not path.exists():
                try:
                    data = fetch(document.url)
                    if not data.startswith(b"%PDF"):
                        raise ValueError("not a PDF")
                except (OSError, ValueError) as error:
                    print(f"skipped {document.title}: {error}")
                    continue
                path.parent.mkdir(parents=True, exist_ok=True)
                part = path.with_suffix(".part")
                part.write_bytes(data)
                part.rename(path)
            yield document

    sites = {}
    for document in documents:
        sites.setdefault(urlsplit(document.url).netloc, []).append(document)
    with ThreadPoolExecutor(len(sites) or 1) as pool:
        for job in as_completed([pool.submit(lambda s=s: list(one_site(s))) for s in sites.values()]):
            yield from job.result()


def is_french(text):
    words = Counter(re.findall(r"[a-zà-ÿ]+", text.lower()))
    return sum(words[w] for w in ("le", "la", "les", "des", "du", "une", "est", "et", "dans", "pour", "sur", "par", "au", "aux", "ou")) > \
        sum(words[w] for w in ("the", "of", "and", "to", "in", "is", "be", "for", "or", "any", "shall", "must", "with", "by", "will"))


def articles(pages, section=""):
    """Split a document's pages into (article, title, page, body). `section` is the letter that article numbers begin with since 2026."""
    s = section
    heading = re.compile(rf"^(?:(?:ARTICLE|Article) ({s}\d+)\s?[:—–-]|(APPENDIX {s}\d+\w*)\b:?|({s}\d+\.\d+(?:\.\d+)?)[.)]? *(?=[A-Z“\"]))(.*)")
    plain = re.compile(r"^(\d{1,2})\) +(?=[A-Z][A-Z])")  # "16) INCIDENTS"
    # Lines such as "2007 F1 Sporting Regulations 7 of 39" are on every page.
    alike = Counter(re.sub(r"\d+", "#", " ".join(line.split())) for text in pages for line in set(text.splitlines()))
    out, names, article, main, top, dropped = [], {}, s, "", "", False
    for number, text in enumerate(pages, 1):
        if s:
            text = re.sub(r"\A.{0,600}?Issue \d+\s*", "", text, count=1, flags=re.S)
        lines = [" ".join(line.split()) for line in text.splitlines() if line.strip()]
        if sum(bool(re.search(r"\D \d{1,3}([‐-]\d+)?$|\.{5}", line)) for line in lines) > len(lines) / 2:
            continue  # contents page
        lines = [line for line in lines if len(pages) < 6 or alike[re.sub(r"\d+", "#", line)] < len(pages) * 0.6]
        fresh = True
        for line in lines:
            m = heading.match(line)
            numbered = not s and plain.match(line)
            if m or numbered:
                article = numbered[1] if numbered else m[1] or m[2] or m[3]
                if numbered or not m[3]:
                    main = "" if m and m[2] else article
                elif main and not s and article.split(".")[0] != main:
                    article = f"{main}.{article}"  # until the mid-1990s numbers began again in each article
                if numbered or not m[3]:
                    names, top = {}, line
                    # These appendices repeat articles as they will read in later seasons.
                    dropped = bool(s) and "APPROVED CHANGES" in line.upper()
                elif article.count(".") == 1:
                    names = {article: line[:90]}
            if dropped:
                continue
            if m or numbered or fresh or len(out[-1][3]) + len(line) > PIECE:
                parent = names.get(article.rsplit(".", 1)[0], "") if article.count(".") == 2 else ""
                out.append([article, " › ".join(filter(None, [top[:90], parent, line[:90] if m else article])), number, ""])
            out[-1][3] += line + "\n"
            fresh = False
    return [tuple(a) for a in out if len(a[3]) > 60 and not is_french(a[3])]


def read(document):
    logging.getLogger("pypdf").setLevel(logging.ERROR)  # it reports harmless flaws in these files
    pages = [p.extract_text().replace("\0", "") for p in PdfReader(file(document)).pages]
    if document.kind in ("decision", "judgment", "guidelines"):
        if document.kind == "judgment" and "Formula One" not in document.title and \
                len(re.findall(r"formula\s+(?:one|1)\b|\bF1\b|grands?\s+prix", " ".join(pages[:4]), re.I)) < 3:
            return []  # another sport, or a scan without text
        pieces = []
        for number, text in enumerate(pages, 1):
            lines = [""]
            for line in filter(str.strip, text.splitlines()):
                if len(lines[-1]) + len(line) > PIECE:
                    lines.append("")
                lines[-1] += line.strip() + "\n"
            pieces += [("", "", number, body) for body in lines if len(body) > 60 and not is_french(body)]
        return pieces
    return articles(pages, document.section if document.kind == "regulations" and document.season >= 2026 else "")


@cache
def model():
    from fastembed import TextEmbedding  # slow to import
    return TextEmbedding(MODEL, cache_dir=str(HERE / "data" / "models"))


def vector(numbers):
    return "[" + ",".join(f"{n:.5f}" for n in numbers) + "]"


def question_vector(text):
    return vector(next(iter(model().query_embed(text))))


def tables(conn):
    conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
    conn.execute("CREATE SCHEMA IF NOT EXISTS fia")
    conn.execute("CREATE TABLE IF NOT EXISTS fia.document (url text PRIMARY KEY, kind text NOT NULL, season int NOT NULL, section text NOT NULL, title text NOT NULL)")
    # shortcut: every search reads all vectors, about 20 ms for 40,000; add an HNSW index if there are ever millions
    conn.execute(f"""CREATE TABLE IF NOT EXISTS fia.passage (
        id int GENERATED ALWAYS AS IDENTITY PRIMARY KEY, url text NOT NULL REFERENCES fia.document ON DELETE CASCADE, article text NOT NULL, title text NOT NULL, page int NOT NULL, body text NOT NULL,
        words tsvector GENERATED ALWAYS AS (setweight(to_tsvector('english', title), 'A') || to_tsvector('english', body)) STORED,
        embedding vector({SIZE}) NOT NULL)""")
    conn.execute("CREATE INDEX IF NOT EXISTS passage_url ON fia.passage (url)")


def loaded(db):
    with psycopg.connect(db) as conn:
        tables(conn)
        return {url for url, in conn.execute("SELECT url FROM fia.document")}


def store(db, documents):
    """Read and save the documents that are not in the database yet, one at a time, so a stopped load carries on."""
    known = loaded(db)
    new = [d for d in documents if d.url not in known]
    count = 0
    with ProcessPoolExecutor(4) as pool, psycopg.connect(db) as conn:
        for document, job in [(d, pool.submit(read, d)) for d in new]:
            try:
                passages = job.result()
            except Exception as error:  # a damaged PDF can fail in many ways, and must not stop the others
                print(f"could not read {document.title}: {error}")
                continue
            vectors = model().passage_embed([f"{document.title}\n{title}\n{body}" for _, title, _, body in passages])
            conn.execute("INSERT INTO fia.document VALUES (%s, %s, %s, %s, %s)", document)
            with conn.cursor() as cur:
                cur.executemany("INSERT INTO fia.passage (url, article, title, page, body, embedding) VALUES (%s, %s, %s, %s, %s, %s)",
                                [(document.url, *p, vector(v)) for p, v in zip(passages, vectors)])
            conn.commit()
            count += len(passages)
    return len(new), count


def rulings(known):
    """The court's rulings, newest first, until a page of the list holds only known ones."""
    found = []
    for number in range(100):
        html = page(f"{COURT}?page={number}")
        new = list(judgments(html))
        found += new
        if 'class="list-item"' not in html or new and all(d.url in known for d in new):
            break
    return found


def load_rules(db):
    """The regulations, the Sporting Code, the guidelines and the court's Formula 1 rulings."""
    listed = regulations(page(RULES))
    if len(listed) < 60:
        raise RuntimeError(f"Few regulations found at {RULES}. The page may have changed.")
    listed += code(page(CODE))
    listed += rulings(loaded(db))
    # Oldest rulings first, so having the newest always means having the older ones too.
    new, passages = store(db, download(listed[::-1]))
    with psycopg.connect(db) as conn:  # an issue that a later one replaced
        conn.execute("DELETE FROM fia.document WHERE kind IN ('regulations', 'code', 'guidelines') AND url <> ALL(%s)", ([d.url for d in listed],))
    print(f"rules loaded: {passages} new passages from {new} new documents")


def load_decisions(db, *seasons):
    """The stewards' decisions of the seasons named, or of the latest one. A season takes one to two hours the first time."""
    html = page(STEWARDS)
    pages = {int(y): urljoin(SITE, u) for u, y in re.findall(r'value="([^"]+/season/season-(20\d\d)-\d+)"', html)}
    for season in seasons or [max(pages)]:
        html = page(pages[season])  # shows the documents of the latest event, and links to the others
        events = re.findall(r'event-title active">()(.*?)</div>', html, re.S) + re.findall(r'decision-document-list/nojs/(\d+)"[^>]*>(.*?)</a>', html, re.S)
        for number, event in events:
            event = " ".join(unescape(event).split())
            if number:
                answer = json.loads(page(f"{SITE}/decision-document-list/ajax/{number}"))
                html = "".join(c["data"] for c in answer if isinstance(c.get("data"), str))
            new, passages = store(db, download(decisions(html, season, event)))
            print(f"{season} {event}: {new} new decisions", flush=True)

"""Lines up laps from different years at one track, for the History tab. `q` runs a query and returns its rows.

Three things differ between years: some use shifted coordinates, the position feed can trail the speed feed by over a second,
and some races cut their laps up to 1.5 s late. So every year is laid over the newest one, and all share one start line."""
from itertools import groupby
from statistics import median

from season import N, drawn, official_bests, read_laps, resample, rotation, store, true_places, usable

# France 2019 has corners up to 40 m out, in different directions. Qatar 2021 had a different start line.
LEFT_OUT = {(2019, 8), (2021, 20)}


def fit(line, onto):
    """The shift, turn and scale that lay one lap over another, as z -> a * z + b."""
    z, w = [complex(*p) for p in line[::6]], [complex(*p) for p in onto]
    mean = lambda v: sum(v) / len(v)
    tries = []
    # Most years already share coordinates; the others need moving first.
    for a, b in ((1, 0), (1, mean(w) - mean(z))):
        for _ in range(40):
            near = [min(w, key=lambda p: abs(p - (a * v + b))) for v in z]
            mz, mw, last = mean(z), mean(near), (a, b)
            a = sum((p - mw) * (v - mz).conjugate() for v, p in zip(z, near)) / sum(abs(v - mz) ** 2 for v in z)
            b = mw - a * mz
            if last == (a, b):
                break
        miss = median(min(abs(p - (a * v + b)) for p in w) for v in z) / 10
        tries.append((miss, a, b))
        if miss < 5:
            break
    return min(tries, key=lambda t: t[0])[1:]


def delayed(times, places, late):
    """Places with the position feed moved `late` ms earlier, to match the speed feed."""
    out, k = [], 0
    for t in times:
        t += late
        while k < len(times) - 2 and times[k + 1] <= t:
            k += 1
        while k and times[k] > t:
            k -= 1
        at = places[k] + (places[k + 1] - places[k]) * (t - times[k]) / ((times[k + 1] - times[k]) or 1)
        out.append(max(at, out[-1] + 0.05) if out else at)
    return out


def likeness(a, b):
    """Correlation of two speed traces."""
    ma, mb = sum(a) / len(a), sum(b) / len(b)
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / (sum((x - ma) ** 2 for x in a) * sum((y - mb) ** 2 for y in b)) ** 0.5


def lateness(laps, model):
    """How many ms the position feed trails the speed feed, from where the cars slow down compared with `model`."""
    typical = lambda late: [median(v) for v in zip(*(resample(row[7], delayed(row[6], p, late)) for row, p in laps))]
    rough = max(range(-1500, 1501, 100), key=lambda late: likeness(typical(late), model))
    return max(range(rough - 80, rough + 81, 20), key=lambda late: likeness(typical(late), model))


def layouts(q):
    """Circuit layouts with laps from at least two races, each with its races, newest first."""
    rows = q("""select x.circuit_layout_id, case when c.name=c.place_name then c.name else c.place_name || ': ' || c.name end, x.year, x.round, gp.name
        from f1db.race x join f1db.circuit c on c.id=x.circuit_id join f1db.grand_prix gp on gp.id=x.grand_prix_id
        where exists (select 1 from lab.laps where session_id=x.year || '-' || lpad(x.round::text, 2, '0') || '-Q')
        order by 1, x.year desc, x.round desc""")
    out = [dict(id=key, name=name, races=[r[2:] for r in found if r[2:4] not in LEFT_OUT]) for (key, name), found in groupby(rows, key=lambda r: r[:2])]
    return sorted((t for t in out if len(t["races"]) > 1), key=lambda t: t["name"])


def on_track(rows, ref, a, b, late):
    """Laps with position data, each with its places on the reference lap."""
    out = []
    for row in rows:
        moved = [None if x is None or y is None else a * complex(x, y) + b for x, y in zip(*row[8:])]
        if places := true_places([None if m is None else m.real for m in moved], [None if m is None else m.imag for m in moved], ref):
            out.append((row, delayed(row[6], places, late)))
    return out


def layout(q, key):
    """How each race at a layout lines up with the newest, or None if the layout isn't listed. The page needs only `page`."""
    listed = next((t for t in layouts(q) if t["id"] == key), None)
    if not listed:
        return None
    ref, races, starts = None, {}, []
    for year, rnd, gp in listed["races"]:
        sid = f"{year}-{rnd:02}-"
        (race_id, circuit), = q("select id, circuit_id from f1db.race where year=%s and round=%s", year, rnd)
        official = official_bests(q, race_id)
        for s in "QR":
            rows = read_laps(q, sid + s, official, 30)
            whole = [row for row in rows if None not in row[8] and None not in row[9]]
            if whole:
                break
        else:
            continue
        own = list(zip(*min(whole, key=lambda row: row[2])[8:]))
        a, b = fit(own, ref) if ref else (1, 0)
        placed = on_track(rows, ref or own, a, b, 0)
        # Cars brake much earlier in the wet, so dry laps are used where there are any.
        quick = sorted([p for p in placed if p[0][3] not in ("INTERMEDIATE", "WET")] or placed, key=lambda p: p[0][2])[:7]
        if ref:
            late = lateness(quick, model)
        else:
            ref, late, turn = own, 0, rotation(q, circuit)
            model = [median(v) for v in zip(*(resample(row[7], p) for row, p in quick))]
        starts.append(median(delayed(row[6], p, late)[0] for row, p in placed))
        races[year, rnd] = (race_id, gp, a, b, late)
    names = {a: [n, l] for a, n, l in q("""select distinct d.abbreviation, d.name, d.last_name from f1db.race_result r join f1db.race x on x.id=r.race_id
        join f1db.driver d on d.id=r.driver_id where x.circuit_layout_id=%s and x.year>=2018""", key)}
    start = median(starts)
    return dict(ref=ref, start=start, races=races, page=dict(n=N, xy=drawn(ref, start), length=10 * (len(ref) - 1), rot=turn, names=names,
                races=[dict(y=y, r=r, gp=found[1]) for (y, r), found in races.items()]))


def laps(q, place, year, rnd):
    """Every usable lap of a race weekend, lined up as `place` (from `layout`) says, or None if it isn't part of it."""
    if not place or (year, rnd) not in place["races"]:
        return None
    race_id, _, *move = place["races"][year, rnd]
    official, lines, sessions, best = official_bests(q, race_id), None, {}, {}
    for (s, d), ms in official.items():
        best.setdefault(s, {})[d] = ms
    for s in ("Q", "R", "SQ", "S"):
        found = on_track(read_laps(q, f"{year}-{rnd:02}-{s}", official), place["ref"], *move)
        if found:
            sessions[s], lines = usable(*zip(*found), place["start"], lines)
    return dict(best=best, lines=lines, **store(sessions))

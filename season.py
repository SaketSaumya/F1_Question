"""Season and race data for the Season page, worked out from PostgreSQL. `q` runs a query and returns its rows."""
import base64, math
from array import array
from bisect import bisect
from statistics import median

N = 300  # every lap is resampled to N evenly spaced points, so any two laps line up


def resample(values, places=None):
    """N evenly spaced points along the lap. places says where each value was recorded, in samples; ends are extended."""
    top = len(values) - 1
    places = places or range(top + 1)
    out, k = [], 0
    for i in range(N):
        at = i * top / (N - 1)
        while k < top - 1 and places[k + 1] <= at:
            k += 1
        out.append(values[k] + (values[k + 1] - values[k]) * (at - places[k]) / (places[k + 1] - places[k]))
    return out


def true_places(xs, ys, ref):
    """Where each sample belongs on the reference lap, in samples of 10 m, from the car's position.

    The recorded distance drifts by up to several hundred metres in some sessions, so it can't be trusted on its own.
    """
    n, anchors, reach = len(ref), [], 100
    for i in range(4, len(xs) - 4, 8):
        x, y = xs[i], ys[i]
        if x is None or y is None:
            continue
        guess = i + (round(anchors[-1][1] - anchors[-1][0]) if anchors else 0)
        j = min(range(guess - reach, guess + reach + 1), key=lambda j: (ref[j % n][0] - x) ** 2 + (ref[j % n][1] - y) ** 2 + (j - guess) ** 2)
        (ax, ay), (bx, by) = ref[(j - 1) % n], ref[(j + 1) % n]
        dx, dy = bx - ax, by - ay
        along = 2 * ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy or 1)
        anchors.append((i, j - 1 + min(2, max(0, along))))
        reach = 15
    if len(anchors) < 10:
        return None  # no position data
    off = [p - i for i, p in anchors]
    off = [median(off[max(0, k - 1):k + 2]) for k in range(len(off))]
    places, k = [], 0
    for i in range(len(xs)):
        while k < len(anchors) - 2 and anchors[k + 1][0] <= i:
            k += 1
        share = min(1, max(0, (i - anchors[k][0]) / (anchors[k + 1][0] - anchors[k][0])))
        at = i + off[k] + (off[k + 1] - off[k]) * share
        places.append(max(at, places[-1] + 0.05) if places else at)
    return places


def lap_trace(times, speeds, lap_ms, places=None):
    """Speed and elapsed ms by true place on track, scaled to run from 0 to the official lap time."""
    clock = resample(times, places)
    k = lap_ms / (clock[-1] - clock[0])
    low, high = min(speeds), max(speeds)
    return [round(min(high, max(low, v))) for v in resample(speeds, places)], [round((t - clock[0]) * k) for t in clock]


def crossing(clock, ms):
    """Point on the lap, in samples, reached after ms."""
    k = min(max(bisect(clock, ms), 1), N - 1)
    return k - 1 + (ms - clock[k - 1]) / ((clock[k] - clock[k - 1]) or 1)


def clock_at(clock, point):
    k = min(int(point), N - 2)
    return clock[k] + (clock[k + 1] - clock[k]) * (point - k)


def pack(numbers):
    return array("H", numbers).tobytes()


def lap_ends(laps):
    """Race-clock ms at the end of each lap, from [(start ms or None, lap ms or None)]. Stops at the first lap without a time."""
    ends = []
    for i, (_, ms) in enumerate(laps):
        after, next_ms = laps[i + 1] if i + 1 < len(laps) else (None, None)
        later = laps[i + 2][0] if i + 2 < len(laps) else None
        end = None if ms is None else (ends[-1] if ends else 0) + ms
        # The next lap's start is the better clock, unless it is over a second out and the lap after disagrees with it too.
        steady = None not in (after, later, next_ms) and abs(later - after - next_ms) <= 1000
        if after is not None and (end is None or abs(after - end) <= 1000 or steady):
            end = after
        if end is None:
            break
        ends.append(round(end))
    return ends


def headline(year, races, drivers, left):
    """The season in a title and a sentence. left[i] is what remains after race i + 1: (points one driver could score, races)."""
    first, second = sorted(drivers, key=lambda d: -d["pts"][-1])[:2]
    a, b, done, to_go = first["last"], second["last"], len(races), left[-1][1]
    leads = [first["pts"][i] - max(d["pts"][i] for d in drivers if d is not first) for i in range(done)]
    plural = lambda n, word: f"{n:g} {word}{'' if n == 1 else 's'}"
    # F1DB marks the deciding race. Until it does, the points left tell.
    settled = next((i for i, r in enumerate(races) if r.get("decider")), None)
    if settled is None:
        settled = next((i for i in range(done) if leads[i] > left[i][0]), None)
    if settled is not None or not to_go:
        title = f"{a} won the {year} title by {plural(leads[-1], 'point')}" if leads[-1] and not to_go else f"{a} won the {year} title"
    elif leads[-1]:
        title = f"{a} leads {b} by {plural(leads[-1], 'point')}"
    else:
        title = f"{a} and {b} are level on points"
    text = []
    if leads[-1]:
        since = next(i for i in range(done) if all(x > 0 for x in leads[i:]))
        text.append(f"{a} has led since {races[since]['gp']}." if to_go else f"{a} took the lead for good in {races[since]['gp']}.")
    wins = sum(r["win"] == first["id"] for r in races)
    text.append(f"{a} won {wins} of the {plural(done, 'race')}{' so far' if to_go else ''}.")
    if settled is not None and left[settled][1]:
        text.append(f"The title was settled in {races[settled]['gp']} with {plural(left[settled][1], 'race')} to go.")
    elif to_go:
        text.append(f"{plural(to_go, 'race')} to go.")
    return title, " ".join(text)


def current_year(q):
    """The latest season with a race run."""
    return q("select max(r.year) from f1db.race r join f1db.race_result w on w.race_id=r.id and w.position_number=1")[0][0]


def season(q, year):
    calendar = q("""select r.round, r.date::text, gp.name, ci.name, (r.sprint_race_date is not null or exists (select 1 from f1db.sprint_race_result where race_id=r.id)), d.abbreviation, w.constructor_id, c.path, r.drivers_championship_decider
        from f1db.race r join f1db.grand_prix gp on gp.id=r.grand_prix_id join f1db.circuit ci on ci.id=r.circuit_id
        left join f1db.race_result w on w.race_id=r.id and w.position_number=1 left join f1db.driver d on d.id=w.driver_id
        left join f1db.circuit_drawing c on c.circuit_layout_id=r.circuit_layout_id where r.year=%s order by r.round""", year)
    # shortcut: the page treats a race's place in this list as its round, change that if a skipped round ever stays in the calendar
    races = [dict(r=r, date=d, gp=g, circuit=c, sprint=s, win=w, team=t, decider=decider, path=path) for r, d, g, c, s, w, t, path, decider in calendar if w]
    if not races:
        return None
    done = {r["r"] for r in races}
    # 25 points for a win and 8 for a sprint win, in every race not yet run at that point
    left = []
    for r in races:
        after = [c for c in calendar if c[0] > r["r"] or c[0] not in done]
        left.append((sum(25 + 8 * c[4] for c in after), len(after)))
    teams = dict(q("""select distinct on (r.driver_id) d.abbreviation, r.constructor_id from f1db.race_result r
        join f1db.driver d on d.id=r.driver_id join f1db.race x on x.id=r.race_id where x.year=%s order by r.driver_id, x.round desc""", year))
    points = {(d, r): float(p) for r, d, p in q("""select x.round, d.abbreviation, s.points from f1db.race_driver_standing s
        join f1db.race x on x.id=s.race_id join f1db.driver d on d.id=s.driver_id where x.year=%s""", year)}
    drivers = [dict(id=a, first=f, last=l, team=teams.get(a), pts=[points.get((a, r["r"]), 0) for r in races]) for a, f, l in q("""
        select d.abbreviation, d.first_name, d.last_name from f1db.season_driver_standing s
        join f1db.driver d on d.id=s.driver_id where year=%s order by position_display_order""", year)]
    title, text = headline(year, races, drivers, left)
    return dict(year=year, past=year < current_year(q), title=title, text=text, toGo=left[-1][1], races=races, drivers=drivers, teams=[
        dict(id=i, name=n, pts=float(p)) for i, n, p in q("""select s.constructor_id, k.name, s.points
        from f1db.season_constructor_standing s join f1db.constructor k on k.id=s.constructor_id
        where year=%s order by position_display_order""", year)])


def official_bests(q, race_id):
    """{(session, driver): ms}, or None for a driver who qualified without a time."""
    return {(s, d): ms for s, d, ms in q("""
        select 'Q', d.abbreviation, least(o.q1_millis, o.q2_millis, o.q3_millis, o.time_millis) from f1db.qualifying_result o join f1db.driver d on d.id=o.driver_id where o.race_id=%s
        union all select 'SQ', d.abbreviation, least(o.q1_millis, o.q2_millis, o.q3_millis, o.time_millis) from f1db.sprint_qualifying_result o join f1db.driver d on d.id=o.driver_id where o.race_id=%s
        union all select 'R', d.abbreviation, o.time_millis from f1db.fastest_lap o join f1db.driver d on d.id=o.driver_id where o.race_id=%s""", race_id, race_id, race_id)}


def read_laps(q, session, official, quickest=None):
    """Timed laps with telemetry, as (driver, lap, ms, tyre, deleted, [sector line ms], times, speeds, xs, ys). `quickest` keeps only that many."""
    s, laps = session.split("-")[2], []
    for d, lap, ms, tyre, gone, *lines in q("""select driver, lap, lap_ms, compound, coalesce(deleted_by_stewards, false), s1_ms, s1_ms + s2_ms
            from lab.laps where session_id=%s and lap_ms is not null order by 1, 2""", session):
        # The marker misses many deleted laps, but those are quicker than the driver's official best.
        best = official.get((s, d), 0)
        laps.append((d, lap, ms, tyre, gone or (ms < best if best is not None else s != "R"), lines))
    if quickest:
        laps = sorted((x for x in laps if not x[4]), key=lambda x: x[2])[:quickest]
    found = {(d, lap): trace for d, lap, *trace in q("""select driver, lap, array_agg(t_ms order by d_m), array_agg(speed_kph order by d_m), array_agg(x order by d_m), array_agg(y order by d_m)
        from lab.telemetry join unnest(%s::text[], %s::int[]) w(driver, lap) using (driver, lap) where session_id=%s group by 1, 2""", [x[0] for x in laps], [x[1] for x in laps], session)}
    # Telemetry over a second away from the official lap time was cut short.
    return [(*x, *found[x[:2]]) for x in laps if x[:2] in found and abs(found[x[:2]][0][-1] - x[2]) <= 1000]


def usable(rows, placed, start, lines=None):
    """The laps whose trace agrees with the official sector times, and where the two sector lines are.
    `placed` holds each lap's places on the reference lap, `start` is the place of the start line."""
    traced = [(row, *lap_trace(row[6], row[7], row[2], p and [v - start for v in p])) for row, p in zip(rows, placed)]
    if lines is None:
        seen = [[crossing(clock, row[5][i]) for row, _, clock in traced if row[5][i]] for i in (0, 1)]
        lines = [median(points) if points else None for points in seen]
    good = []
    for row, speed, clock in traced:
        steps = [0] + [b - a for a, b in zip(clock, clock[1:])]
        # Leave out laps that miss an official sector time by over half a second, or stood still for over a minute.
        if 0 <= min(steps) <= max(steps) <= 65535 and all(not o or line is None or abs(clock_at(clock, line) - o) <= 500 for o, line in zip(row[5], lines)):
            good.append((row, speed, steps))
    # If under half pass, the session's position data is broken and the rest only passed by luck.
    return good if len(good) >= len(traced) / 2 else [], lines


def store(sessions):
    """Laps by session and driver, as [lap, ms, tyre, trace index, 1 if deleted], with all traces in one base64 string."""
    laps, blob, count = {}, [], 0
    for s, good in sessions.items():
        for (d, lap, ms, tyre, gone, *_), speed, steps in good:
            blob += pack(speed), pack(steps)
            laps.setdefault(s, {}).setdefault(d, []).append([lap, ms, tyre, count] + [1] * gone)
            count += 1
    return dict(laps=laps, trace=base64.b64encode(b"".join(blob)).decode())


def drawn(ref, start):
    """The track's N points for drawing, from the start line round."""
    out = []
    for i in range(N):
        at = i * (len(ref) - 1) / (N - 1) + start
        (ax, ay), (bx, by) = ref[math.floor(at) % len(ref)], ref[(math.floor(at) + 1) % len(ref)]
        out.append([round(ax + (bx - ax) * (at % 1)), round(ay + (by - ay) * (at % 1))])
    return out


def rotation(q, circuit):
    return (q("select (doc->>'rotation')::float from lab.json_files where path=%s", f"tracks/{circuit}.json") or [[0]])[0][0]


def event(q, race_id, session, sprint):
    """A race with its qualifying: the Grand Prix, or the sprint."""
    kind = "sprint_" if sprint else ""
    # The winner's laps, not the race table's: that lists Singapore's 20-lap sprint as 21.
    date, total = q(f"""select {'coalesce(x.sprint_race_date, (select min(start_utc)::date from lab.laps where session_id=%s), x.date)' if sprint else 'x.date'}::text, r.laps
        from f1db.race x join f1db.{kind}race_result r on r.race_id=x.id and r.position_number=1 where x.id=%s""", *([session] if sprint else []), race_id)[0]
    out = dict(date=date, total=total, pos={})
    out["result"] = [dict(pos=p, id=a, team=c, grid=g, gridText=gt, time=t, gap=gp, laps=n, out=o, pen=float(pen or 0) or None) for p, a, c, g, gt, t, gp, n, o, pen in q(f"""
        select r.position_text, d.abbreviation, r.constructor_id, r.grid_position_number, r.grid_position_text, r.time, r.gap, r.laps, r.reason_retired, r.time_penalty
        from f1db.{kind}race_result r join f1db.driver d on d.id=r.driver_id where race_id=%s order by position_display_order""", race_id)]
    out["quali"] = [dict(pos=p, id=a, team=c, q=[x, y, z]) for p, a, c, x, y, z in q(f"""
        select q.position_text, d.abbreviation, q.constructor_id, q.q1_millis, q.q2_millis, q.q3_millis from f1db.{kind}qualifying_result q
        join f1db.driver d on d.id=q.driver_id where race_id=%s order by position_display_order""", race_id)]
    out["stints"] = q("select driver, lap_start, lap_end, compound from lab.stints where session_id=%s order by driver, stint", session)
    for d, lap, p in q("select driver, lap, position from lab.laps where session_id=%s order by driver, lap", session):
        row = out["pos"].setdefault(d, [])
        row += [None] * (lap - 1 - len(row)) + [p]
    out["best"] = dict(q("select driver, min(lap_ms) from lab.laps where session_id=%s and lap_ms is not null and not coalesce(deleted_by_stewards, false) group by 1", session))
    if not sprint:
        out["best"] |= {d: ms for (s, d), ms in official_bests(q, race_id).items() if s == "R" and ms}
    runs = {}
    for d, lap, start, ms, pit in q("""select driver, lap, 1000 * extract(epoch from start_utc::timestamptz - min(start_utc::timestamptz) over ())::float,
            lap_ms, is_pit_out from lab.laps where session_id=%s and lap <= %s order by driver, lap""", session, total):
        row = runs.setdefault(d, [])
        row += [(None, None, False)] * (lap - 1 - len(row)) + [(start, ms, pit)]
    out["ends"] = {d: lap_ends([x[:2] for x in row]) for d, row in runs.items()}
    out["pitOut"] = {d: [i + 1 for i, x in enumerate(row) if x[2]] for d, row in runs.items()}
    return out


def race(q, year, rnd):
    """Everything about one race weekend, or None if it hasn't been run. Laps are empty where there is no telemetry."""
    found = q("""select r.id, r.circuit_id, exists (select 1 from f1db.sprint_race_result where race_id=r.id and position_number=1)
        from f1db.race r join f1db.race_result w on w.race_id=r.id and w.position_number=1 where r.year=%s and r.round=%s""", year, rnd)
    if not found:
        return None
    race_id, circuit, sprint = found[0]
    sid = f"{year}-{rnd:02}-"
    out = dict(r=rnd, n=N, **event(q, race_id, sid + "R", False))
    if sprint:
        out["sprint"] = event(q, race_id, sid + "S", True)
    official, ref, lines, sessions, out["dropped"] = official_bests(q, race_id), None, None, {}, 0
    # The first session with telemetry (normally qualifying, the cleanest) sets the start and sector lines for the rest.
    for s in ("Q", "R", "SQ", "S") if sprint else ("Q", "R"):
        rows = read_laps(q, sid + s, official)
        first = ref is None
        if first:
            whole = [row for row in rows if None not in row[8] and None not in row[9]]
            if not whole:
                continue
            best = min(whole, key=lambda row: row[2])
            ref = list(zip(best[8], best[9]))
        placed = [true_places(*row[8:], ref) for row in rows]
        if first:
            start = median(p[0] for p in placed if p)  # the reference lap may itself be out of place
        sessions[s], lines = usable(rows, placed, start, lines)
        out["dropped"] += len(rows) - len(sessions[s])
    if ref:
        out |= dict(xy=drawn(ref, start), length=10 * (len(ref) - 1), rot=rotation(q, circuit))
    return out | store(sessions)

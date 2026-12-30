"""Every season and record for the History tab, worked out from PostgreSQL. `q` runs a query and returns its rows."""
from collections import defaultdict

STARTED = "r.position_text not in ('DNS', 'DNQ', 'DNPQ', 'DNP', 'EX')"


def overview(q):
    """The champions of every finished season, and each driver's and team's record."""
    champions = q("""with teams as (select x.year, r.driver_id, r.constructor_id, row_number() over (partition by x.year, r.driver_id order by count(*) desc, r.constructor_id) k
            from f1db.race_result r join f1db.race x on x.id=r.race_id group by 1, 2, 3)
        select s.year, d.id, d.name, d.last_name, d.abbreviation, c.id, c.name from f1db.season_driver_standing s
        join f1db.driver d on d.id=s.driver_id join teams t on t.year=s.year and t.driver_id=d.id and t.k=1 join f1db.constructor c on c.id=t.constructor_id
        where s.championship_won and not exists (select 1 from f1db.race x where x.year=s.year and not exists (select 1 from f1db.race_result where race_id=x.id))
        order by 1""")
    # For teams, a podium counts once per race, so that its share of starts can't pass 100%.
    teams = [dict(zip(("name", "titles", "starts", "wins", "podiums", "poles", "first", "last"), row)) for row in q(f"""
        select c.name, c.total_championship_wins, c.total_race_starts, c.total_race_wins, c.total_podium_races, c.total_pole_positions, min(x.year), max(x.year)
        from f1db.constructor c join f1db.race_result r on r.constructor_id=c.id join f1db.race x on x.id=r.race_id
        where {STARTED} group by c.id order by c.name""")]
    return dict(champions=champions, drivers=careers(q), teams=teams)


def careers(q):
    """Each driver's starts in order, one hex digit each: 1 for a win, plus 2 for a podium, plus 4 per pole.
    A pole in a race the driver then didn't start counts with the next start, or the last if there wasn't one."""
    runs = defaultdict(list)
    years = defaultdict(list)
    spare = defaultdict(int)
    for d, year, w, p, pole, started in q(f"""select r.driver_id, x.year, bool_or(r.position_number=1), bool_or(r.position_number<=3), bool_or(r.pole_position), bool_or({STARTED})
            from f1db.race_result r join f1db.race x on x.id=r.race_id group by r.driver_id, x.year, x.round
            order by x.year, x.round"""):
        if started:
            runs[d].append(bool(w) + 2 * bool(p) + 4 * (bool(pole) + spare.pop(d, 0)))
            years[d].append(year)
        else:
            spare[d] += bool(pole)
    for d, poles in spare.items():
        if d in runs:
            runs[d][-1] += 4 * poles
    return [dict(name=n, short=s, titles=t, run="".join(f"{v:x}" for v in runs[i]), first=years[i][0], last=years[i][-1])
            for i, n, s, t in q("select id, name, last_name, total_championship_wins from f1db.driver order by name") if i in runs]


def season(q, year):
    """One season's races, results and standings, or None if there wasn't one."""
    races = [dict(r=r, gp=gp, circuit=c, date=d, laps=n, decider=x, path=path, results=[]) for r, gp, c, d, n, x, path in q("""
        select x.round, gp.name, c.name, x.date::text, x.laps, x.drivers_championship_decider, w.path from f1db.race x
        join f1db.grand_prix gp on gp.id=x.grand_prix_id join f1db.circuit c on c.id=x.circuit_id
        left join f1db.circuit_drawing w on w.circuit_layout_id=x.circuit_layout_id where x.year=%s order by x.round""", year)]
    if not races:
        return None
    by_round = {r["r"]: r for r in races}
    for rnd, *row in q("""select x.round, r.position_text, r.driver_id, r.constructor_id, r.grid_position_number, coalesce(r.gap, r.time), r.reason_retired,
            r.shared_car, r.pole_position, r.fastest_lap from f1db.race_result r join f1db.race x on x.id=r.race_id
            where x.year=%s order by x.round, r.position_display_order""", year):
        by_round[rnd]["results"].append(row)
    points = {(d, r): p for r, d, p in q("""select x.round, s.driver_id, s.points from f1db.race_driver_standing s
        join f1db.race x on x.id=s.race_id where x.year=%s""", year)}
    teams = dict(q("""select distinct on (r.driver_id) r.driver_id, r.constructor_id from f1db.race_result r join f1db.race x on x.id=r.race_id
        where x.year=%s group by r.driver_id, r.constructor_id order by r.driver_id, count(*) desc""", year))
    drivers = [dict(id=d, pos=p, team=teams[d], pts=[points.get((d, r["r"]), 0) for r in races]) for d, p in q(
        "select driver_id, position_text from f1db.season_driver_standing where year=%s order by position_display_order", year)]
    names = {i: [n, l, a] for i, n, l, a in q("""select distinct d.id, d.name, d.last_name, d.abbreviation from f1db.driver d
        join f1db.race_result r on r.driver_id=d.id join f1db.race x on x.id=r.race_id where x.year=%s""", year)}
    cars = dict(q("select distinct c.id, c.name from f1db.constructor c join f1db.race_result r on r.constructor_id=c.id join f1db.race x on x.id=r.race_id where x.year=%s", year))
    makers = q("""select s.constructor_id, s.points from f1db.season_constructor_standing s where year=%s order by position_display_order""", year)
    return dict(year=year, races=races, drivers=drivers, names=names, teams=cars, makers=makers)

"""Public transport, from the GTFS timetables agencies publish.

Each timetable is read once into a small digest (the stops around the node, and how many times each line leaves each
of them in every hour of a normal Wednesday), then the zip is deleted. Every transit mode is worked out from the digests."""
import collections, csv, datetime as dt, io, math, os, re, tempfile, time, urllib.request, zipfile

import mobility_base as B
import mobility_catalogue as C

NEAR = 12000                     # metres around the node a digest keeps
FEEDS, TRIES = 8, 16             # timetables used, and tried, at most
BIGGEST = 400_000_000
FRESH, STALE = 28, 90            # days before a timetable is fetched again, and before an old digest is given up
QUICK = {0, 1, 2, 4, 5, 7, 12}   # rail and ferry: people walk 1 km to them, and 500 m to a bus
NAMES = {0: "tram", 1: "metro", 2: "train", 3: "bus", 4: "ferry", 5: "cable tram", 6: "cable car", 7: "funicular",
         11: "trolleybus", 12: "monorail", 200: "coach"}


def kind(t):
    """GTFS route types, the extended ones folded into the basic ones. Coaches keep 200."""
    try:
        t = int(t)
    except (TypeError, ValueError):
        return 3
    return t if t < 100 else {1: 2, 2: 200, 4: 1, 7: 3, 8: 11, 9: 0, 10: 4, 12: 4, 13: 6, 14: 7}.get(t // 100, 3)


# ---- one timetable -> one digest --------------------------------------------------------------------------------------

def table(z, name):
    """The rows of one file of the feed, as dicts. Nothing when the feed does not carry it."""
    inside = next((n for n in z.namelist() if n.rsplit("/", 1)[-1] == name), None)
    if not inside:
        return
    with z.open(inside) as raw:
        for row in csv.DictReader(io.TextIOWrapper(raw, "utf-8-sig", "replace", newline=""), skipinitialspace=True):
            yield {(k or "").strip(): (v or "").strip() if not isinstance(v, list) else "" for k, v in row.items()}


def seconds(t):
    m = re.fullmatch(r"(\d{1,3}):(\d\d)(?::(\d\d))?", t or "")
    return int(m[1]) * 3600 + int(m[2]) * 60 + int(m[3] or 0) if m else None


def day(s):
    return dt.datetime.strptime(s, "%Y%m%d").date()


def wednesday(z, today):
    """The services of a normal Wednesday: of the next four, the one with the most trips, so a holiday does not count.
    Also the last day the timetable covers."""
    spans, extra = [], collections.defaultdict(lambda: (set(), set()))
    last = dt.date.min
    for r in table(z, "calendar.txt"):
        a, b = day(r["start_date"]), day(r["end_date"])
        last = max(last, b)
        if r.get("wednesday") == "1":
            spans.append((a, b, r["service_id"]))
    for r in table(z, "calendar_dates.txt"):
        d = day(r["date"])
        extra[d][r["exception_type"] == "2"].add(r["service_id"])
        if r["exception_type"] == "1":
            last = max(last, d)
    if last < today:
        raise B.NothingPublished(f"the timetable ended on {last}" if last > dt.date.min else "the timetable has no calendar")
    trips = collections.Counter(r["service_id"] for r in table(z, "trips.txt"))
    first = today + dt.timedelta((2 - today.weekday()) % 7)
    best = (0, set())
    for week in range(4):
        d = first + dt.timedelta(7 * week)
        on = ({s for a, b, s in spans if a <= d <= b} | extra[d][0]) - extra[d][1]
        n = sum(trips[s] for s in on)
        if n > best[0]:
            best = n, on
    if not best[0]:
        raise B.NothingPublished("the timetable has no trips on the next four Wednesdays")
    return best[1], last


def digest(path, lat, lon, today=None):
    """{stops: {id: [lat, lon, name, station, wheelchair]}, lines: {id: [kind, name]}, leaves: {stop: {line: {hour: n}}}, until}"""
    with zipfile.ZipFile(path) as z:
        every, stops = {}, {}
        for r in table(z, "stops.txt"):
            every[r["stop_id"]] = r
        for i, r in every.items():
            try:
                at = float(r["stop_lat"]), float(r["stop_lon"])
            except (KeyError, ValueError):
                continue
            if r.get("location_type", "") in ("", "0") and B.metres((lat, lon), at) <= NEAR:
                up = every.get(r.get("parent_station", ""), {})
                step_free = r.get("wheelchair_boarding") if r.get("wheelchair_boarding") in ("1", "2") else up.get("wheelchair_boarding", "")
                stops[i] = [round(at[0], 5), round(at[1], 5), up.get("stop_name") or r.get("stop_name", ""),
                            r.get("parent_station") or i, int(step_free) if step_free in ("1", "2") else 0]
        if not stops:
            return {"stops": {}, "lines": {}, "leaves": {}, "until": ""}
        on, last = wednesday(z, today or dt.date.today())
        trips = {r["trip_id"]: r["route_id"] for r in table(z, "trips.txt") if r["service_id"] in on}
        every_so = collections.defaultdict(list)                     # trips given as "every N minutes"
        for r in table(z, "frequencies.txt"):
            a, b, step = seconds(r["start_time"]), seconds(r["end_time"]), int(r["headway_secs"] or 0)
            if r["trip_id"] in trips and None not in (a, b) and step > 0:
                every_so[r["trip_id"]].append((a, b, step))
        leaves = collections.defaultdict(lambda: collections.defaultdict(collections.Counter))
        starts, waiting, before = {}, [], (None, None)
        for r in table(z, "stop_times.txt"):
            trip = r["trip_id"]
            if trip not in trips:
                continue
            t = seconds(r.get("departure_time")) or seconds(r.get("arrival_time"))
            if t is None:                                            # an untimed stop: the time of the one before
                t = before[1] if before[0] == trip else None
            before = trip, t
            if t is None:
                continue
            if trip in every_so:
                starts[trip] = min(t, starts.get(trip, t))
            if r["stop_id"] in stops and r.get("pickup_type") != "1":
                if trip in every_so:
                    waiting.append((trip, r["stop_id"], t))
                else:
                    leaves[r["stop_id"]][trips[trip]][t // 3600 % 24] += 1
        for trip, stop, t in waiting:
            for a, b, step in every_so[trip]:
                for go in range(a, b, step):
                    leaves[stop][trips[trip]][(go + t - starts[trip]) // 3600 % 24] += 1
        used = {line for by in leaves.values() for line in by}
        lines = {r["route_id"]: [kind(r.get("route_type")), r.get("route_short_name") or r.get("route_long_name") or r["route_id"]]
                 for r in table(z, "routes.txt") if r["route_id"] in used}
        return {"stops": {s: stops[s] for s in leaves}, "lines": lines, "until": str(last),
                "leaves": {s: {n: dict(h) for n, h in by.items() if n in lines} for s, by in leaves.items()}}


def download(sources):
    """The feed's zip in a temporary file, from the first address that gives a whole one."""
    said = "no address"
    for url in sources:
        fd, tmp = tempfile.mkstemp(suffix=".zip")
        try:
            with os.fdopen(fd, "wb") as f, urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": B.UA}), timeout=90) as r:
                if int(r.headers.get("Content-Length") or 0) > BIGGEST:
                    raise ValueError(f"larger than {BIGGEST // 1_000_000} MB")
                got = 0
                while chunk := r.read(1 << 20):
                    got += len(chunk)
                    if got > BIGGEST:
                        raise ValueError(f"larger than {BIGGEST // 1_000_000} MB")
                    f.write(chunk)
            with zipfile.ZipFile(tmp) as z:                          # a cut download has no table of contents
                z.getinfo(next(n for n in z.namelist() if n.endswith("stops.txt")))
            return tmp
        except Exception as e:
            os.unlink(tmp)
            said = f"{url.split('?')[0]}: {e or type(e).__name__}"
    raise B.Unavailable(said)


# ---- the timetables of this place --------------------------------------------------------------------------------------

def digests(lat, lon):
    """[(provider, digest)] for this place, and what went wrong with the others."""
    own = B.urls("MOBILITY_GTFS_URLS")
    if own:
        listed = [("own-" + re.sub(r"\W+", "-", u.split("://")[1])[-60:], u.split("/")[2], [u]) for u in own]
    else:
        listed = C.timetables(B.country(lat, lon), lat, lon)[:TRIES]
        if not listed:
            raise B.NothingPublished("no timetable is published for this place; add one in MOBILITY_GTFS_URLS if you know it")
    today, found, said, failed = dt.date.today(), [], [], 0
    for ident, provider, sources in listed:
        if len(found) == FEEDS:
            break
        f = B.out("timetables", ident + ".json")
        d = B.load(f)
        if d and d.get("at") != [lat, lon]:
            d = None
        age = (time.time() - d["ts"]) / 86400 if d else 1e9
        ended = bool(d and d["until"] and d["until"] < str(today))
        if age > FRESH or (ended and age > 1):
            try:
                tmp = download(sources)
                try:
                    d = dict(digest(tmp, lat, lon), at=[lat, lon], ts=time.time())
                finally:
                    os.unlink(tmp)
            except B.NothingPublished as e:                          # read, and out of date: remembered for a day at a time
                d = {"stops": {}, "lines": {}, "leaves": {}, "until": "", "at": [lat, lon], "ts": time.time() - (FRESH - 1) * 86400, "why": str(e)}
                B.save(f, d)
            except Exception as e:                                   # a feed can be broken in any way; the others still count
                failed += 1
                said.append(f"{provider}: {e}")
                if not d or ended or age > STALE:
                    continue
            else:
                B.save(f, d)
        if d.get("why"):
            said.append(f"{provider}: {d['why']}")
        elif d["stops"] and not (d["until"] and d["until"] < str(today)):
            found.append((provider, d))
    if not found:
        if failed:
            raise B.Unavailable("; ".join(said))
        raise B.NothingPublished("; ".join(said) or "the timetables listed for this place have no stop near the node")
    return found, said


def merge(found):
    """One network from many digests: {places: [...], leaves: [(place, stop index, line, hours)], lines: {...}}. Stops of the
    same station, or of two feeds within 30 m, are one place. A line an earlier feed already has is counted once."""
    places, grid, lines, leaves, wheel = [], collections.defaultdict(list), {}, [], {}
    cell = lambda la, lo: (int(la / 0.0005), int(lo / 0.0005))

    def close(la, lo, m, pool):
        y, x = cell(la, lo)
        return [p for a in (-1, 0, 1) for b in (-1, 0, 1) for p in pool.get((y + a, x + b), []) if B.metres((la, lo), p[:2]) <= m]
    served = collections.defaultdict(lambda: collections.defaultdict(list))        # (kind, name) -> grid of its stops
    for n, (_, d) in enumerate(found):
        stops_of = collections.defaultdict(list)
        for s, by in d["leaves"].items():
            for line in by:
                stops_of[line].append(d["stops"][s])
        twice = set()
        for line, at in stops_of.items():
            k = (d["lines"][line][0], d["lines"][line][1].lower())
            if k in served and sum(bool(close(a[0], a[1], 60, served[k])) for a in at) >= len(at) / 2:
                twice.add(line)
        mine, new = {}, collections.defaultdict(list)
        for s, by in d["leaves"].items():
            la, lo, name, station, step_free = d["stops"][s]
            by = {line: h for line, h in by.items() if line not in twice}
            if not by:
                continue
            if station not in mine:
                same = close(la, lo, 30, grid)
                if same:
                    mine[station] = same[0][2]
                else:
                    mine[station] = len(places)
                    places.append([name, []])
                    new[cell(la, lo)].append((la, lo, mine[station]))
            p = mine[station]
            places[p][1].append((la, lo))
            wheel[p] = max(wheel.get(p, 0), {0: 0, 1: 2, 2: 1}[step_free])
            for line, hours in by.items():
                key = (n, line)
                lines[key] = tuple(d["lines"][line])
                leaves.append((p, (n, s), (la, lo), key, {int(h): c for h, c in hours.items()}))
        for c, ps in new.items():
            grid[c] += ps
        for line, at in stops_of.items():
            if line not in twice:
                g = served[(d["lines"][line][0], d["lines"][line][1].lower())]
                for a in at:
                    g[cell(a[0], a[1])].append(a)
    return {"places": places, "lines": lines, "leaves": leaves, "wheel": wheel}


# ---- the figures ---------------------------------------------------------------------------------------------------------

def covered(points, lat, lon, R, step=100):
    """The share of the circle within reach of the points, given as (lat, lon, metres), counted on a 100 m grid."""
    ky, kx = 111320.0, 111320.0 * math.cos(math.radians(lat))
    n = int(R // step)
    ground = {(i, j) for i in range(-n, n + 1) for j in range(-n, n + 1) if i * i + j * j <= n * n}
    hit = set()
    for la, lo, reach in set(points):
        x, y, k = (lo - lon) * kx / step, (la - lat) * ky / step, reach / step
        for i in range(math.ceil(x - k), math.floor(x + k) + 1):
            for j in range(math.ceil(y - k), math.floor(y + k) + 1):
                if (i - x) ** 2 + (j - y) ** 2 <= k * k and (i, j) in ground:
                    hit.add((i, j))
    return round(100 * len(hit) / len(ground), 1)


def figures(net, lat, lon, R, kinds=None, coverage=False):
    here = lat, lon
    rows = [r for r in net["leaves"] if not kinds or net["lines"][r[3]][0] in kinds]
    by_stop = collections.defaultdict(collections.Counter)
    for _, stop, _, _, hours in rows:
        by_stop[stop].update(hours)
    frequent = {s for s, h in by_stop.items() if max(h.values()) >= 3}
    if coverage:
        reach = lambda r: 1000 if net["lines"][r[3]][0] in QUICK else 500
        spots = [(r[2][0], r[2][1], reach(r), r[1]) for r in rows if B.metres(here, r[2]) <= R + 1000]
        return {"area_near_transit_pct": covered([s[:3] for s in spots], lat, lon, R),
                "area_near_frequent_transit_pct": covered([s[:3] for s in spots if s[3] in frequent], lat, lon, R),
                "area_near_rapid_transit_pct": covered([s[:3] for s in spots if s[2] == 1000], lat, lon, R)}, []
    m = {}
    if rows:                                                         # beyond the radius too, as far as a digest reaches
        m["nearest_stop_m"] = round(min(B.metres(here, r[2]) for r in rows))
    rows = [r for r in rows if B.metres(here, r[2]) <= R]
    hours = collections.Counter()
    for r in rows:
        hours.update(r[4])
    near = {r[0] for r in rows}
    m.update(stops_near=len(near), routes_near=len({net["lines"][r[3]] for r in rows}), weekday_departures_near=sum(hours.values()),
             peak_hour_departures=max(hours.values(), default=0), frequent_stops_near=len({r[0] for r in rows if r[1] in frequent}))
    said = [net["wheel"][p] for p in near if net["wheel"][p]]
    if near and len(said) >= max(5, len(near) / 2):                  # only when the feed says it for most of the stops
        m["stops_step_free_pct"] = round(100 * said.count(2) / len(said), 1)
    features = []
    for p in sorted(near):
        r = next(r for r in rows if r[0] == p)
        features.append({"type": "Feature", "properties": {"kind": NAMES.get(net["lines"][r[3]][0], "stop"), "name": net["places"][p][0]},
                         "geometry": {"type": "Point", "coordinates": [r[2][1], r[2][0]]}})
    return m, features[:400]


_net = {}


def run(mode, lat, lon, R):
    if (lat, lon) not in _net:                                       # the modes of one refresh share the network
        try:
            found, said = digests(lat, lon)
            _net[lat, lon] = merge(found), sorted({p for p, _ in found}), said
        except (B.NothingPublished, B.Unavailable) as e:
            _net[lat, lon] = e
    if isinstance(_net[lat, lon], Exception):
        raise _net[lat, lon]
    net, providers, said = _net[lat, lon]
    m, features = figures(net, lat, lon, min(R, NEAR - 1000), set(mode.get("route_types") or []), mode.get("coverage", False))
    return {"metrics": m, "features": features, "credit": "timetables: " + ", ".join(providers) + ", each under its own licence",
            "note": "left out: " + "; ".join(said) if said else ""}

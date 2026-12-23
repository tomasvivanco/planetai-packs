"""Shared bikes, scooters and cars, from the GBFS feeds the operators publish."""
import csv, time, urllib.parse

import mobility_base as B
import mobility_catalogue as C

SYSTEMS = "https://raw.githubusercontent.com/MobilityData/gbfs/master/systems.csv"
GROUPS = {"bike": {"bicycle", "cargo_bicycle"}, "car": {"car"},
          "scooter": {"scooter", "scooter_standing", "scooter_seated", "moped"}}
REACH, MOST = 5000, 80


def feeds(url):
    """{feed name: url} of a system, for GBFS 1, 2 and 3."""
    d = B.get_json(url, timeout=30).get("data") or {}
    if "feeds" not in d:
        d = d.get("en") or next((v for v in d.values() if isinstance(v, dict) and "feeds" in v), {})
    return {f["name"]: f["url"] for f in d.get("feeds", []) if "name" in f and "url" in f}


def data(f, *names):
    for n in names:
        if n in f:
            return B.get_json(f[n], timeout=30).get("data") or {}
    return {}


def where(x):
    try:
        return float(x["lat"]), float(x["lon"])
    except (KeyError, TypeError, ValueError):
        return None


def vehicles(f):
    d = data(f, "vehicle_status", "free_bike_status")
    return d.get("vehicles", d.get("bikes", []))


def candidates(lat, lon):
    """Systems that could serve this place: a believable box that holds it, or the same country when there is no such box."""
    cc, listed, seen = B.country(lat, lon), [], set()
    for r in C.rows():
        if r["data_type"] != "gbfs":
            continue
        url = r["urls.direct_download"]
        box = C.box(r)
        sane = box and C.span(box) <= C.CITY
        if sane or not C.usable(r):
            seen.add(url)                    # this list knows where it is, or that it is gone; otherwise the other list may say
        if not C.usable(r) or not url:
            continue
        if sane:
            if C.holds(box, lat, lon):
                listed.append((0, url))
        elif r["location.country_code"] == cc:
            listed.append((1, url))
    f = B.cached(B.out("catalogue", "systems.csv"), SYSTEMS, 7)
    with open(f, encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            url = r.get("Auto-Discovery URL", "")
            if r.get("Country Code") == cc and url and url not in seen and not r.get("Authentication Info URL") and not r.get("Authentication Type"):
                listed.append((2, url))
    return list(dict.fromkeys(u for _, u in sorted(listed)))[:MOST]


def discover(lat, lon):
    """The systems with a station or a vehicle near the node. Looked for once a week; more often if some did not answer."""
    own = B.urls("MOBILITY_GBFS_URLS")
    if own:
        return own
    f = B.out("catalogue", "shared-systems.json")
    known = B.load(f, {})
    if known.get("at") == [lat, lon] and time.time() - known["ts"] < known["days"] * 86400:
        return known["urls"]
    listed, near, silent = candidates(lat, lon), [], 0
    for url in listed:
        try:
            fs = feeds(url)
            at = [where(s) for s in data(fs, "station_information").get("stations", [])]
            if not any(p and B.metres((lat, lon), p) <= REACH for p in at):
                at = [where(v) for v in vehicles(fs)]
            if any(p and B.metres((lat, lon), p) <= REACH for p in at):
                near.append(url)
        except (B.Unavailable, AttributeError, TypeError):
            silent += 1
    if listed and silent > len(listed) / 2 and not near:
        raise B.Unavailable(f"{silent} of the {len(listed)} shared-vehicle systems listed for this place did not answer")
    B.save(f, {"at": [lat, lon], "ts": time.time(), "days": 1 if silent else 7, "urls": near})
    return near


def tally(url, want, here, R):
    """(stations, docked, free-floating, features) of one system inside the radius."""
    f = feeds(url)
    types = {v["vehicle_type_id"]: v.get("form_factor") for v in data(f, "vehicle_types").get("vehicle_types", [])}
    kind = lambda t: types.get(t) if types else "bicycle"           # GBFS 1 only knew bicycles
    stations = docked = free = 0
    features = []
    info = {s["station_id"]: s for s in data(f, "station_information").get("stations", [])}
    for st in data(f, "station_status").get("stations", []) if info else []:
        s = info.get(st["station_id"])
        at = where(s) if s else None
        if not at or B.metres(here, at) > R:
            continue
        by_type = st.get("vehicle_types_available")
        if by_type:
            ours = [a for a in by_type if kind(a.get("vehicle_type_id")) in want]
            serves, n = bool(ours), sum(int(a.get("count") or 0) for a in ours)
        else:                                                       # no breakdown: the station holds what the system has
            have = set(types.values()) or {"bicycle"}
            serves = have <= want or (bool(have & want) and "bicycle" in want)
            n = int(st.get("num_vehicles_available", st.get("num_bikes_available")) or 0)
        if serves:
            stations, docked = stations + 1, docked + n
            features.append(point(at, "station", s.get("name")))
    for v in vehicles(f):
        at = where(v)
        if at and not (v.get("station_id") or v.get("is_disabled") or v.get("is_reserved")) \
                and kind(v.get("vehicle_type_id")) in want and B.metres(here, at) <= R:
            free += 1
            features.append(point(at, kind(v.get("vehicle_type_id")), ""))
    return stations, docked, free, features


def point(at, kind, name):
    if isinstance(name, list):                                      # GBFS 3: one name per language
        name = name[0].get("text", "") if name else ""
    return {"type": "Feature", "properties": {"kind": kind, "name": name or ""},
            "geometry": {"type": "Point", "coordinates": [at[1], at[0]]}}


def run(mode, lat, lon, R):
    want, systems = GROUPS[mode["vehicles"]], discover(lat, lon)
    if not systems:
        return {"metrics": {"operators_near": 0}, "features": [], "credit": "the MobilityData list of GBFS systems, CC0",
                "note": "no operator publishes a GBFS feed for this place"}
    stations = docked = free = 0
    names, features, failed = set(), [], []
    for url in systems:
        try:
            s, d, f, fs = tally(url, want, (lat, lon), R)
        except (B.Unavailable, KeyError, AttributeError, TypeError, ValueError) as e:
            failed.append(str(e))
            continue
        stations, docked, free = stations + s, docked + d, free + f
        features += fs
        if s or f:
            names.add(urllib.parse.urlsplit(url).netloc + urllib.parse.urlsplit(url).path)
    if failed:                                                      # a total without one operator would read as a drop
        raise B.Unavailable(f"{len(failed)} of {len(systems)} operators did not answer: {failed[0]}")
    return {"metrics": {"operators_near": len(names), "stations_near": stations, "vehicles_docked_now": docked,
                        "vehicles_free_floating_now": free, "vehicles_available_now": docked + free},
            "features": features[:400], "credit": "the operators' GBFS feeds, each under its own licence"}

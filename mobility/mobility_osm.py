"""OpenStreetMap: one Overpass question per mode, with the lengths and areas cut at the radius."""
import json, math, os, re, time, urllib.parse

import mobility_base as B

# Servers that hold the whole world. A regional one answers "nothing here" for every place outside its region.
SERVERS = ["https://overpass-api.de/api/interpreter", "https://overpass.private.coffee/api/interpreter"]
CREDIT = "© OpenStreetMap contributors, ODbL"


def question(items, lat, lon, R):
    """The Overpass query. It starts by counting the streets inside the radius, which tells an empty place from a
    server that does not hold this part of the world."""
    def near(sel, r):
        return re.sub(r"^(\w+)", rf"\1(around:{r},{lat},{lon})", sel.strip())
    q = ["[out:json][timeout:120];", f"way[highway](around:{R},{lat},{lon});out count;"]
    for it in items:
        sels = it["select"] if isinstance(it["select"], list) else [it["select"]]
        if it.get("pre"):
            q.append(near(it["pre"], R + 300) + ";")
        how = "out tags geom;" if it["measure"] in ("length_km", "area_ha") else "out tags center;"
        q += [f'make sep key="{it["key"]}";out;', "(" + "".join(near(s, R) + ";" for s in sels) + ");" + how]
    return "\n".join(q)


def answer(text):
    """{key: elements} and the number of streets, or Unavailable when the server gave up halfway."""
    try:
        doc = json.loads(text)
    except ValueError as e:
        raise B.Unavailable("Overpass answered with something that is not JSON") from e
    if "error" in str(doc.get("remark", "")).lower():
        raise B.Unavailable(f"Overpass: {doc['remark'][:120]}")
    groups, cur, streets = {}, None, None
    for e in doc.get("elements", []):
        if e["type"] == "sep":
            cur = groups.setdefault(e["tags"]["key"], [])
        elif cur is None and e["type"] == "count":
            streets = int(e["tags"]["total"])
        elif cur is not None:
            cur.append(e)
    if streets is None:
        raise B.Unavailable("Overpass did not answer the whole question")
    return groups, streets


def ask(items, lat, lon, R):
    body = urllib.parse.urlencode({"data": question(items, lat, lon, R)}).encode()
    own = B.urls("MOBILITY_OVERPASS")
    said, empty = [], None                                           # empty: the server that knows no street here
    servers = own or SERVERS
    for i, server in enumerate(servers * 4):                         # a full server asks for 15, 30, 60 seconds of patience
        if i:
            time.sleep(3 if i % len(servers) else 15 * 2 ** (i // len(servers) - 1))
        try:
            groups, streets = answer(B.get(server, data=body, timeout=150))
            if set(groups) != {it["key"] for it in items}:
                raise B.Unavailable("Overpass did not answer the whole question")
        except B.Unavailable as e:
            said.append(str(e))
            continue
        if streets:
            return groups
        if own or empty not in (None, server):                       # another server says so too
            return groups
        empty = server
    raise B.Unavailable("; ".join(dict.fromkeys(said)) or "one server knows no street here and no other could confirm it")


# ---- measuring, in metres on a plane centred on the node -------------------------------------------------------------

def plane(lat, lon):
    ky = 111320.0
    kx = ky * math.cos(math.radians(lat))
    return lambda p: ((p["lon"] - lon) * kx, (p["lat"] - lat) * ky)


def length_inside(points, R):
    """Length of the part of a line that is inside the circle."""
    total = 0.0
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        dx, dy = x2 - x1, y2 - y1
        a = dx * dx + dy * dy
        if not a:
            continue
        b, c = x1 * dx + y1 * dy, x1 * x1 + y1 * y1 - R * R
        d = b * b - a * c
        if d <= 0:
            continue
        t0, t1 = max(0.0, (-b - math.sqrt(d)) / a), min(1.0, (-b + math.sqrt(d)) / a)
        total += max(0.0, t1 - t0) * math.sqrt(a)
    return total


def area_inside(ring, R, sides=72):
    """Area of the part of a ring that is inside the circle, taken as a 72-sided polygon of the same area."""
    r = R * math.sqrt(2 * math.pi / (sides * math.sin(2 * math.pi / sides)))
    circle = [(r * math.cos(2 * math.pi * i / sides), r * math.sin(2 * math.pi * i / sides)) for i in range(sides)]
    poly = ring[:-1] if ring[0] == ring[-1] else ring
    for (ax, ay), (bx, by) in zip(circle, circle[1:] + circle[:1]):
        side = lambda p: (bx - ax) * (p[1] - ay) - (by - ay) * (p[0] - ax)
        cut = []
        for p, q in zip(poly, poly[1:] + poly[:1]):
            sp, sq = side(p), side(q)
            if sp >= 0:
                cut.append(p)
            if (sp >= 0) != (sq >= 0):
                t = sp / (sp - sq)
                cut.append((p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])))
        poly = cut
        if len(poly) < 3:
            return 0.0
    return abs(sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(poly, poly[1:] + poly[:1]))) / 2


def rings(parts):
    """Join the ways of a multipolygon into closed rings. A ring that does not close is left out."""
    parts, done = [list(p) for p in parts if len(p) > 1], []
    while parts:
        ring = parts.pop()
        while ring[0] != ring[-1]:
            i = next((i for i, p in enumerate(parts) if ring[-1] in (p[0], p[-1])), None)
            if i is None:
                break
            p = parts.pop(i)
            ring += p[1:] if p[0] == ring[-1] else p[-2::-1]
        if ring[0] == ring[-1] and len(ring) > 3:
            done.append(ring)
    return done


def shape_area(e, xy, R):
    def line(g):
        return [xy(p) for p in g or [] if p]
    if e["type"] == "relation":
        role = lambda want: rings([line(m.get("geometry")) for m in e.get("members", [])
                                   if m["type"] == "way" and (m.get("role") == "inner") == want])
        return max(0.0, sum(area_inside(r, R) for r in role(False)) - sum(area_inside(r, R) for r in role(True)))
    return sum(area_inside(r, R) for r in rings([line(e.get("geometry"))]))


def whole_number(text):
    return int(text) if re.fullmatch(r"\d{1,5}", text or "") else 0


def measure(items, groups, lat, lon, R):
    xy, m, features = plane(lat, lon), {}, []
    for it in items:
        els, how, key = groups[it["key"]], it["measure"], it["key"]
        if how == "count":
            m[key] = len(els)
        elif how == "length_km":
            m[key] = round(sum(length_inside([xy(p) for p in e.get("geometry", []) if p], R) for e in els) / 1000, 2)
        elif how == "area_ha":
            m[key] = round(sum(shape_area(e, xy, R) for e in els) / 1e4, 1)
        else:                                                       # sum:<tag>
            m[key] = sum(whole_number(e.get("tags", {}).get(how[4:])) for e in els)
        if it.get("draw"):
            for e in els:
                props = {"kind": it["label"], "name": e.get("tags", {}).get("name", "")}
                c = e.get("center") or (e if "lat" in e else None)
                line = [[p["lon"], p["lat"]] for p in e.get("geometry", []) if p]
                if len(line) > 1:
                    features.append({"type": "Feature", "properties": props, "geometry": {"type": "LineString", "coordinates": line}})
                elif c:
                    features.append({"type": "Feature", "properties": props, "geometry": {"type": "Point", "coordinates": [c["lon"], c["lat"]]}})
    return m, features


def derive(rules, m, R):
    values = dict(m, area_km2=math.pi * (R / 1000) ** 2)
    for d in rules:
        if any((values.get(k) or 0) < least for k, least in d.get("needs", {}).items()):
            continue
        v = B.work_out(d["expr"], values)
        if v is not None:
            v = round(min(v, 100) if d["key"].endswith("_pct") else v, d["dp"])
            values[d["key"]] = m[d["key"]] = v
    return m


def run(mode, lat, lon, R):
    items = mode["osm"]
    m, features = measure(items, ask(items, lat, lon, R), lat, lon, R)
    return {"metrics": derive(mode.get("derived", []), m, R), "features": features, "credit": CREDIT}

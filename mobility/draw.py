"""Draw what the pack found in Place, Your maps: one map per mode.

refresh.py calls auto() after each fetch, so the maps keep up with the data by themselves. By hand:

    planetai run mobility draw                    every mode with something to draw
    planetai run mobility draw cycling rail       these modes
    planetai run mobility draw --remove           take the maps of this pack away, and keep them away

Drawing a mode again replaces its map. Only maps this script made are ever removed. A map somebody deleted on the
screen stays deleted until the mode is drawn by hand.
"""
import fcntl, hashlib, json, math, os, sys, urllib.error, urllib.parse, urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mobility_base as B  # noqa: E402

NODE, ACTOR, MOST = os.getenv("MOBILITY_NODE_URL", "http://localhost:8080"), "mobility-pack", 400


def call(method, path, body=None):
    req = urllib.request.Request(NODE + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"authorization": f"Bearer {os.environ['ADMIN_TOKEN']}", "content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read() or b"{}")


def ribbon(line, width=5.0, most=60):
    """A line as a thin polygon. The node writes a length beside every leg of a line, and a street has hundreds."""
    if len(line) > most:
        line = line[::math.ceil(len(line) / most)] + [line[-1]]
    ky = 111320.0
    kx = ky * math.cos(math.radians(line[0][1]))
    left, right = [], []
    for i, (x, y) in enumerate(line):
        a, b = line[max(0, i - 1)], line[min(len(line) - 1, i + 1)]
        dx, dy = (b[0] - a[0]) * kx, (b[1] - a[1]) * ky
        n = math.hypot(dx, dy) or 1.0
        ox, oy = -dy / n * width / 2 / kx, dx / n * width / 2 / ky
        left.append([round(x + ox, 6), round(y + oy, 6)])
        right.append([round(x - ox, 6), round(y - oy, 6)])
    return {"type": "Polygon", "coordinates": [[*left, *right[::-1], left[0]]]}


def marks(features, colours, first=0):
    """The pack's features as the node's marks: one colour for each kind, counting from the mode's own colour."""
    kinds = sorted({f["properties"].get("kind", "") for f in features})
    for f in sorted(features, key=lambda f: -len(f["geometry"]["coordinates"]))[:MOST]:      # the longest lines first
        g, p = f["geometry"], f["properties"]
        what = {"Point": "marker"}.get(g["type"], "area")
        if g["type"] == "LineString":
            if len(g["coordinates"]) < 2:
                continue
            g = ribbon(g["coordinates"])
        note = " · ".join(str(x) for x in (p.get("kind", "").replace("_", " "), p.get("name")) if x)[:480]
        yield {"type": "Feature", "geometry": g,
               "properties": {"kind": what, "note": note, "colour": colours[(first + kinds.index(p.get("kind", ""))) % len(colours)]}}


def remove(there, ident, name):
    """Delete a map by the id this script wrote down, if it is still there under the same name."""
    if there.get(ident) == name:
        call("DELETE", f"/place/maps/{ident}?" + urllib.parse.urlencode({"confirm": name, "actor": ACTOR}))
        del there[ident]


def post(ident, todo):
    """Put the marks on a map. The node may refuse one, a street that crosses itself for example; the rest go on."""
    refused = 0
    for mark in todo:
        try:
            call("POST", f"/place/maps/{ident}/marks", {**mark, "actor": ACTOR})
        except urllib.error.HTTPError as e:
            if e.code != 422:
                raise
            refused += 1
    return refused


def draw(names, by_hand):
    """Bring the maps of these modes up to date, and say what changed.

    drawn.json holds for each mode the map's id, its name and a fingerprint of what is on it. `half` is a map that was
    being drawn: one found there later was never finished, and goes."""
    book, modes = B.out("drawn.json"), B.modes()
    B.out().mkdir(parents=True, exist_ok=True)
    with open(B.out(".draw.lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        drawn, got = B.load(book, {}), call("GET", "/place/maps")
        there, colours = {m["id"]: m["name"] for m in got["maps"]}, sorted(int(k) for k in got["palette"])
        for name in names:
            old, title = drawn.get(name, {}), f"Mobility · {modes[name]['title']['en']}"
            if not by_hand and old and old.get("id") not in there:
                continue                                             # somebody took it away
            at = [*B.place(), B.radius(name, modes[name])]
            held = [p for p in B.load(B.out("state", f"{name}.json"), {}).values() if p.get("at") == at]
            if at[2] and not held:
                if by_hand:
                    print(f"{name:<17}not fetched yet")
                continue                                             # what is drawn stays until there is something newer
            todo = list(marks([f for p in held for f in p.get("features", [])], colours, list(modes).index(name))) if at[2] else []
            if not todo:
                if old.get("id") in there:
                    remove(there, old["id"], old["name"])
                    print(f"{name:<17}map taken away, nothing to draw")
                elif by_hand:
                    print(f"{name:<17}nothing to draw")
                drawn.pop(name, None)
                B.save(book, drawn)
                continue
            mark = hashlib.sha256(json.dumps([title, todo], sort_keys=True).encode()).hexdigest()[:16]
            if not by_hand and old.get("mark") == mark:
                continue
            if old.get("half"):
                remove(there, old["half"], title)
            new = call("POST", "/place/maps", {"name": title, "actor": ACTOR})["map"]["id"]
            drawn[name] = {**old, "id": old.get("id", new), "name": old.get("name", title), "half": new}
            B.save(book, drawn)
            refused = post(new, todo)
            drawn[name] = {"id": new, "name": title, "mark": mark}
            B.save(book, drawn)
            if old:
                remove(there, old["id"], old["name"])
            print(f"{name:<17}{len(todo) - refused} marks drawn" + (f", {refused} refused by the node" if refused else ""), flush=True)


def auto(names=None):
    """After a fetch. A map that can't be drawn now is drawn after the next one, and never stops the figures."""
    if not os.getenv("ADMIN_TOKEN"):
        return
    try:
        draw(names or list(B.modes()), by_hand=False)
    except Exception as e:
        print(f"the maps were not drawn: {e!r}", flush=True)


def take_away():
    """Every mode gets a line with no map behind it, which auto() reads as: somebody took it away."""
    with open(B.out(".draw.lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        drawn, there = B.load(B.out("drawn.json"), {}), {m["id"]: m["name"] for m in call("GET", "/place/maps")["maps"]}
        for known in drawn.values():
            remove(there, known.get("id"), known.get("name"))
            remove(there, known.get("half"), known.get("name"))
        B.save(B.out("drawn.json"), {name: {"id": None, "name": ""} for name in B.modes()})


def main(args):
    if args == ["--remove"]:
        take_away()
        return print("the maps of this pack are gone; `planetai run mobility draw` brings them back")
    modes = B.modes()
    wrong = [a for a in args if a not in modes]
    if wrong:
        sys.exit(f"no such mode: {', '.join(wrong)}. The modes are: {', '.join(modes)}")
    draw(args or list(modes), by_hand=True)


if __name__ == "__main__":
    main(sys.argv[1:])

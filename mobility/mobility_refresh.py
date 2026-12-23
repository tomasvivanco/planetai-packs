"""Which figures are due, and fetching them: every part of every mode has its own age, and a failure costs only that part."""
import fcntl, os, sys, time

import draw
import mobility_base as B
import mobility_osm, mobility_points, mobility_shared, mobility_transit  # noqa: E401

ENGINES = {"osm": mobility_osm.run, "transit": mobility_transit.run, "shared": mobility_shared.run,
           "airports": mobility_points.airports, "air": mobility_points.air, "traces": mobility_points.traces}
HOUR = 3600
EVERY = {"osm": 168 * HOUR, "transit": 168 * HOUR, "shared": HOUR, "air": 3 * HOUR, "airports": 720 * HOUR, "traces": 720 * HOUR}


def parts(mode):
    """A mode has the figures of its own source, and what OpenStreetMap holds on the same subject."""
    return [mode["engine"]] + (["osm"] if mode.get("osm") and mode["engine"] != "osm" else [])


def state(name):
    return B.out("state", f"{name}.json")


def here(name, mode):
    return [*B.place(), B.radius(name, mode)]


def due(part, at, now):
    """Is it time to fetch this part? After a failure it waits 1, 2, 4 ... hours, 24 at the most."""
    if not part or part.get("tried_at") != at:
        return True
    if part.get("failures"):
        return now - part["tried"] >= min(24, 2 ** (part["failures"] - 1)) * HOUR
    return now - part["tried"] >= EVERY[part["engine"]]


def all_due(now=None):
    """[(mode, part)] to fetch now, the quick sources first."""
    now, todo = now or time.time(), []
    for name, mode in B.modes().items():
        if B.radius(name, mode):
            held = B.load(state(name), {})
            todo += [(name, p) for p in parts(mode) if due(held.get(p), here(name, mode), now)]
    return sorted(todo, key=lambda x: EVERY[x[1]])


def fetch(name, engine):
    """Fetch one part of one mode. A source that fails leaves the last good figures where they are."""
    mode = B.modes()[name]
    at, now = here(name, mode), int(time.time())
    held = B.load(state(name), {})
    part = held.get(engine) or {}
    try:
        got = ENGINES[engine](mode, *at)
        part = {"ts": now, "at": at, "failures": 0, "note": "", **got}
    except B.NothingPublished as e:
        part = {"ts": now, "at": at, "failures": 0, "note": str(e), "metrics": {}, "features": []}
    except Exception as e:  # one mode must never stop the others; the reason is kept and `status` prints it
        same = part.get("tried_at") == at
        part.update(failures=(part.get("failures", 0) if same else 0) + 1, error=f"{e}" if isinstance(e, B.Unavailable) else repr(e))
    part.update(engine=engine, tried=now, tried_at=at)
    if not part["failures"]:
        part.pop("error", None)
    held = B.load(state(name), {})
    held[engine] = part
    B.save(state(name), held)
    return part


def line(name, engine, part):
    n = len(part.get("metrics", {}))
    said = f"failed: {part['error']}" if part.get("failures") else f"{n} figures"
    return f"{name:<17}{engine:<10}{said}" + (f" ({part['note']})" if part.get("note") else "")


def status():
    now = time.time()
    for name, mode in B.modes().items():
        if not B.radius(name, mode):
            print(f"{name:<17}off ({B.setting(name, mode)}=0)")
            continue
        held = B.load(state(name), {})
        for p in parts(mode):
            part = held.get(p)
            if not part:
                print(f"{name:<17}{p:<10}not fetched yet")
                continue
            age = f", {(now - part['ts']) / HOUR:.0f} h old" if part.get("ts") else ""
            elsewhere = ", for another place or radius" if part.get("ts") and part["at"] != here(name, mode) else ""
            print(line(name, p, part) + age + elsewhere)


def main(args):
    if args == ["status"]:
        return status()
    known = B.modes()
    quiet = args == ["--due"]
    wrong = [a for a in args if a not in known] if not quiet else []
    if wrong:
        sys.exit(f"no such mode: {', '.join(wrong)}. The modes are: {', '.join(known)}")
    B.out().mkdir(parents=True, exist_ok=True)
    with open(B.out(".lock"), "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            sys.exit(0 if quiet else "a refresh is already running; `planetai run mobility refresh status` shows how far it is")
        os.nice(10)
        todo = all_due() if quiet or not args else [(a, p) for a in args if B.radius(a, known[a]) for p in parts(known[a])]
        for name, engine in todo:
            print(line(name, engine, fetch(name, engine)), flush=True)
            draw.auto([name])
            if engine == "osm":
                time.sleep(2)                                        # Overpass is a shared, free service
        if not todo:
            print("nothing is due")
        draw.auto()                                                  # a mode switched off, or one that couldn't be drawn before


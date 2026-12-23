"""How people move around this node: 25 modes, each with its own radius. See README.md.

The node calls fetch() every few minutes. It only reads what refresh.py left in out/mobility/, and starts refresh.py
in the background when something is due: a city's timetable can take minutes to read.
"""
import datetime as dt
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import mobility_base as B  # noqa: E402
import mobility_refresh as refresh  # noqa: E402

CADENCE = {"osm": "P7D", "transit": "P7D", "shared": "PT1H", "air": "PT3H", "airports": "P30D", "traces": "P30D"}
_running = None


def start():
    """One refresh at a time, in a process of its own."""
    global _running
    if _running and _running.poll() is None:
        return
    B.out().mkdir(parents=True, exist_ok=True)
    with open(B.out("refresh.log"), "w") as log:
        _running = subprocess.Popen([sys.executable, str(HERE / "refresh.py"), "--due"], stdout=log, stderr=log,
                                    stdin=subprocess.DEVNULL, env=dict(os.environ))


def fetch(hc):
    lat, lon = B.place()
    sensors, readings = [], []
    for name, mode in B.modes().items():
        if not B.radius(name, mode):
            continue
        at = refresh.here(name, mode)
        held = [p for p in B.load(refresh.state(name), {}).values() if p.get("at") == at and p.get("metrics")]
        if not held:
            continue
        sid = f"mobility-{name}"
        sensors.append({
            "sensor_id": sid, "source": "mobility", "name": f"Mobility · {mode['title']['en']}", "lat": lat, "lon": lon,
            "indoor": False, "local": False, "kind": "model", "scale": "community", "cadence": CADENCE[mode["engine"]],
            "meta": {"attribution": "; ".join(dict.fromkeys(p["credit"] for p in held)),
                     "licence": next((p["licence"] for p in held if p.get("licence")), "open"),
                     "radius_m": B.radius(name, mode) if mode["radius"] else None}})
        for p in held:
            ts = dt.datetime.fromtimestamp(p["ts"], dt.timezone.utc)
            readings += [(ts, sid, k, float(v)) for k, v in p["metrics"].items() if v is not None]
    if refresh.all_due():
        start()
    return sensors, readings

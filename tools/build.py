"""Write mobility/pack.yaml and mobility/channels.yml from mobility/modes.yml.

    python3 tools/build.py            write both
    python3 tools/build.py --check    fail if they are not what modes.yml says
"""
import json, sys
from pathlib import Path

import yaml

PACK = Path(__file__).resolve().parent.parent / "mobility"
BANDS = {
    "active": {"en": "Walking, cycling and running", "es": "Caminar, pedalear y correr", "id": "Jalan kaki, bersepeda, dan berlari"},
    "transit": {"en": "Public transport", "es": "Transporte público", "id": "Transportasi umum"},
    "shared": {"en": "Shared vehicles and taxis", "es": "Vehículos compartidos y taxis", "id": "Kendaraan berbagi dan taksi"},
    "roads": {"en": "Roads, parking and freight", "es": "Calles, estacionamiento y carga", "id": "Jalan, parkir, dan logistik"},
    "safety": {"en": "Safe streets for everyone", "es": "Calles seguras para todas las personas", "id": "Jalan aman untuk semua"},
    "air": {"en": "Air from traffic", "es": "Aire y tráfico", "id": "Udara dan lalu lintas"},
}
UNITS = (("_km_per_km2", "km/km²"), ("_per_km2", "per km²"), ("_pct", "%"), ("_ugm3", "µg/m³"), ("_km", "km"), ("_ha", "ha"), ("_m", "m"))

# What a count counts. The node leaves out a whole group when one figure on it has no unit.
COUNTS = {
    "bike_parking_capacity": "spaces", "gps_points": "points", "schools": "schools", "crossings_per_school": "crossings",
    "osm_stops_near": "stops", "weekday_departures_near": "departures", "osm_bus_stops": "stops", "frequent_stops_near": "stops",
    "osm_stations": "stations", "osm_ferry_terminals": "terminals", "osm_bus_terminals": "terminals", "osm_train_routes": "routes",
    "bike_parking_at_stations": "sites", "park_and_ride": "sites", "operators_near": "operators", "vehicles_available_now": "vehicles",
    "osm_car_sharing_points": "points", "taxi_stands": "stands", "traffic_signals": "signals", "car_parks": "sites",
    "charging_sites": "sites", "parcel_lockers": "lockers", "traffic_calming": "features", "tactile_paving": "places",
    "no2_days_over_who": "days",
}


def unit(metric):
    return COUNTS.get(metric) or next((u for end, u in UNITS if metric.endswith(end)), "")


def setting(name, mode):
    return "MOBILITY_" + name.upper().replace("-", "_") + ("_M" if mode["radius"] else "")


def metrics(doc, mode):
    """Every figure this mode can give."""
    own = "coverage" if mode.get("coverage") else mode["engine"]
    return [i["key"] for i in mode.get("osm", [])] + [d["key"] for d in mode.get("derived", [])] + doc["engines"].get(own, [])


def build():
    doc = yaml.safe_load((PACK / "modes.yml").read_text(encoding="utf-8"))
    modes, q = doc["modes"], lambda x: json.dumps(x, ensure_ascii=False)
    names = list(dict.fromkeys(m for mode in modes.values() for m in metrics(doc, mode)))
    env, sections = [], []
    for name, mode in modes.items():
        what = f"{mode['title']['en']}: radius in metres, 0 turns it off" if mode["radius"] else f"{mode['title']['en']}: 1 is on, 0 turns it off"
        env += [f"# {what}", f"{setting(name, mode)}={mode['radius'] or 1}"]
        for r in mode["readouts"]:
            if r["metric"] not in metrics(doc, mode):
                sys.exit(f"{name}: the readout {r['metric']} is not one of its figures")
            if not unit(r["metric"]):
                sys.exit(f"{name}: the readout {r['metric']} needs a unit, add it to COUNTS in tools/build.py")
    env += ["# Mobility: GTFS timetables of your own city (zip addresses, comma separated). Blank looks them up in the Mobility Database",
            "MOBILITY_GTFS_URLS=",
            "# Mobility: GBFS feeds of your own shared vehicles (gbfs.json addresses, comma separated). Blank looks them up in the MobilityData list",
            "MOBILITY_GBFS_URLS=",
            "# Mobility: your own Overpass server, for a node that asks a lot. Blank uses the public ones",
            "MOBILITY_OVERPASS="]
    for n, (band, title) in enumerate(BANDS.items()):
        sections.append(f"  - id: mobility-{band}\n    stage: observe\n    order: {60 + n}\n    wall: false\n    title: {q(title)}\n    readouts:")
        for name, mode in modes.items():
            for r in mode["readouts"] if mode["band"] == band else []:
                label = {k: f"{mode['title'][k]} · {r[k]}" for k in ("en", "es", "id")}
                sections.append(f"      - {{ metric: {r['metric']}, sensor_id: mobility-{name}, unit: {q(unit(r['metric']))}, dp: {r['dp']}, label: {q(label)} }}")
    pack = f"""# Written by tools/build.py from modes.yml. Change modes.yml and run it again.
id: mobility
name: Mobility
description: "How people move around this node: {len(modes)} modes, on foot, by bike, by public transport, shared and by car, each with its own radius."
kind: code
version: 1.0.0
requires: {{ node: ">=0.94.0" }}
author: planetai-packs (Tomas, Fab City)
domain: mobility
scales: [community]
metrics: [{', '.join(names)}]
needs: "PACKS_ALLOW_CODE=1; network to Overpass, OpenStreetMap, the Mobility Database, the GTFS and GBFS feeds of the city, OurAirports and Open-Meteo. No key"
attribution: "© OpenStreetMap contributors, ODbL; Mobility Database, CC0; each operator's GTFS and GBFS under its own licence; OurAirports, public domain; CAMS via Open-Meteo.com, CC BY 4.0, free service for non-commercial use"
agent_scripts: [refresh]
env:
""" + "".join(f"  - {q(e)}\n" for e in env) + "sections:\n" + "\n".join(sections) + "\n"
    channels = ("# Written by tools/build.py from modes.yml. Counts and models of a neighbourhood: never comparable with an instrument.\n" +
                "".join(f"- {{ source: mobility, metric: {m}, role: derived, comparable: false, unit: {q(unit(m))} }}\n" for m in names))
    return {"pack.yaml": pack, "channels.yml": channels}


if __name__ == "__main__":
    for file, text in build().items():
        if "--check" not in sys.argv:
            (PACK / file).write_text(text, encoding="utf-8")
        elif (PACK / file).read_text(encoding="utf-8") != text:
            sys.exit(f"mobility/{file} is not what modes.yml says: run python3 tools/build.py")

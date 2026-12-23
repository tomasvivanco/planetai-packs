"""The three small sources: airports, air and the GPS traces people upload to OpenStreetMap."""
import collections, csv, datetime as dt, time, xml.etree.ElementTree as ET

import mobility_base as B

AIRPORTS = "https://davidmegginson.github.io/ourairports-data/airports.csv"
KINDS = {"large_airport", "medium_airport", "small_airport", "heliport", "seaplane_base"}


def airports(mode, lat, lon, R):
    near = []
    f = B.cached(B.out("catalogue", "airports.csv"), AIRPORTS, 30)
    with open(f, encoding="utf-8", newline="") as fh:
        rows = csv.DictReader(fh)
        if "latitude_deg" not in (rows.fieldnames or []):
            f.unlink()
            raise B.Unavailable("OurAirports sent something that is not its list")
        for a in rows:
            if a["type"] not in KINDS:
                continue
            try:
                at = float(a["latitude_deg"]), float(a["longitude_deg"])
            except ValueError:
                continue
            d = B.metres((lat, lon), at)
            if d <= R:
                near.append((d, at, a))
    near.sort(key=lambda x: x[0])
    flights = [x for x in near if x[2]["scheduled_service"] == "yes"]
    kind = lambda k: sum(x[2]["type"] == k for x in near)
    m = {"airports_with_scheduled_flights": len(flights), "large_airports": kind("large_airport"),
         "heliports": kind("heliport"), "all_airfields_and_heliports": len(near)}
    if flights:
        m["nearest_scheduled_airport_km"] = round(flights[0][0] / 1000, 1)
    return {"metrics": m, "credit": "OurAirports, public domain", "features": [
        {"type": "Feature", "properties": {"kind": a["type"], "name": a["name"]},
         "geometry": {"type": "Point", "coordinates": [at[1], at[0]]}} for _, at, a in near[:200]]}


# WHO air quality guideline, 2021: a 24-hour mean of 25 µg/m³ of NO₂.
WHO_NO2_24H = 25


def air(mode, lat, lon, R):
    h = B.get_json(f"https://air-quality-api.open-meteo.com/v1/air-quality?latitude={lat}&longitude={lon}"
                   "&hourly=nitrogen_dioxide,pm2_5,pm10,carbon_monoxide&past_days=7&forecast_days=1&timezone=UTC").get("hourly") or {}
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M")
    n = sum(t <= now for t in h.get("time", []))                     # the hours that have already happened
    last = lambda k: h.get(k, [])[:n][-168:]
    m = {}
    for name, k in (("no2", "nitrogen_dioxide"), ("pm25", "pm2_5"), ("pm10", "pm10"), ("co", "carbon_monoxide")):
        v = [x for x in last(k) if x is not None]
        if len(v) >= 126:                                            # three quarters of the week
            m[f"{name}_7d_mean_ugm3"] = round(sum(v) / len(v), 1)
    no2 = last("nitrogen_dioxide")
    if no2 and no2[-1] is not None:
        m["no2_now_ugm3"] = no2[-1]
    days = [[x for x in no2[i:i + 24] if x is not None] for i in range(0, len(no2), 24)]
    if len(no2) == 168 and all(len(d) >= 18 for d in days):
        m["no2_days_over_who"] = sum(sum(d) / len(d) > WHO_NO2_24H for d in days)
    if not m:
        raise B.Unavailable("Open-Meteo sent no hours")
    return {"metrics": m, "features": [], "licence": "non-commercial",
            "credit": "CAMS via Open-Meteo.com, CC BY 4.0; Open-Meteo's free service is for non-commercial use"}


PAGE, PAGES, CELL = 5000, 40, 0.0005          # the API's page, the most pages asked for, about 50 m


def traces(mode, lat, lon, R):
    w, s, e, n = B.box_around(lat, lon, R)
    if (e - w) * (n - s) > 0.25:
        raise B.Unavailable("the GPS radius is larger than OpenStreetMap allows, about 25 km")
    points = tracks = 0
    cells = collections.Counter()
    for page in range(PAGES):
        if page:
            time.sleep(1)
        body = B.get(f"https://api.openstreetmap.org/api/0.6/trackpoints?bbox={w:.4f},{s:.4f},{e:.4f},{n:.4f}&page={page}", timeout=90)
        try:
            root = ET.fromstring(body)
        except ET.ParseError as err:
            raise B.Unavailable("the OpenStreetMap API sent something that is not GPX") from err
        got = 0
        for el in root.iter():
            tag = el.tag.rsplit("}", 1)[-1]
            tracks += tag == "trk"
            if tag == "trkpt":
                got += 1
                cells[round(float(el.get("lat")) / CELL), round(float(el.get("lon")) / CELL)] += 1
        points += got
        if got < PAGE:
            break
    half, features = CELL / 2, []
    for (y, x), k in cells.most_common(400):
        la, lo = y * CELL, x * CELL
        ring = [[lo - half, la - half], [lo + half, la - half], [lo + half, la + half], [lo - half, la + half], [lo - half, la - half]]
        features.append({"type": "Feature", "properties": {"kind": "gps", "name": f"{k} GPS points", "points": k},
                         "geometry": {"type": "Polygon", "coordinates": [[[round(a, 5), round(b, 5)] for a, b in ring]]}})
    return {"metrics": {"gps_points": points, "gps_traces": tracks, "gps_points_per_km2": round(points / (2 * R / 1000) ** 2, 1)},
            "features": features, "credit": "GPS traces © OpenStreetMap contributors, ODbL",
            "note": f"there are more: it stops at {PAGE * PAGES:,} points" if got == PAGE else ""}

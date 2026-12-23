"""The Mobility Database's list of timetables and shared-vehicle feeds, and which of them are about this place."""
import csv

import mobility_base as B

LIST = "https://files.mobilitydatabase.org/feeds_v2.csv"
CITY = 3.0            # degrees: a box wider than this is not one city's, and many of those are simply wrong


def rows():
    f = B.cached(B.out("catalogue", "feeds_v2.csv"), LIST, 7)
    with open(f, encoding="utf-8", newline="") as fh:
        r = csv.DictReader(fh)
        if "location.bounding_box.minimum_latitude" not in (r.fieldnames or []):
            f.unlink()
            raise B.Unavailable("the Mobility Database sent something that is not its list")
        return list(r)


def box(r):
    """(south, north, west, east), or None."""
    try:
        return tuple(float(r["location.bounding_box." + k]) for k in
                     ("minimum_latitude", "maximum_latitude", "minimum_longitude", "maximum_longitude"))
    except ValueError:
        return None


def span(b):
    return max(b[1] - b[0], b[3] - b[2])


def holds(b, lat, lon):
    return b[0] <= lat <= b[1] and b[2] <= lon <= b[3]


def usable(r):
    return r["status"] not in ("deprecated", "future") and not r["redirect.id"] \
        and r["urls.authentication_type"] in ("", "0")


def timetables(cc, lat, lon):
    """GTFS feeds whose box holds this place, the most local first. A wide box from another country is left out."""
    found = []
    for r in rows():
        b = box(r)
        if r["data_type"] == "gtfs" and usable(r) and b and holds(b, lat, lon) \
                and (r["location.country_code"] == cc or span(b) <= CITY):
            found.append((span(b), r["id"], r["provider"], [u for u in (r["urls.latest"], r["urls.direct_download"]) if u]))
    return [f[1:] for f in sorted(found)]

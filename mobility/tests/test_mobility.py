"""The figures this pack must never get wrong. No network: every source is a small made-up one."""
import datetime as dt
import importlib.util
import json
import sys
import time
import zipfile
from pathlib import Path

import pytest

PACK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACK))
import draw as D  # noqa: E402
import mobility_base as B  # noqa: E402
import mobility_catalogue as C  # noqa: E402
import mobility_osm as O  # noqa: E402
import mobility_refresh as F  # noqa: E402
import mobility_shared as G  # noqa: E402
import mobility_transit as T  # noqa: E402

LAT, LON = -33.437, -70.651


@pytest.fixture(autouse=True)
def node(monkeypatch, tmp_path):
    monkeypatch.setenv("PACK_OUT", str(tmp_path))
    monkeypatch.setenv("NODE_LAT", str(LAT))
    monkeypatch.setenv("NODE_LON", str(LON))
    for name, mode in B.modes().items():
        monkeypatch.delenv(B.setting(name, mode), raising=False)
    monkeypatch.setattr(B, "get", lambda url, **kw: pytest.fail(f"a test went to the network: {url}"))
    monkeypatch.setattr(O.time, "sleep", lambda s: None)
    monkeypatch.delenv("ADMIN_TOKEN", raising=False)
    T._net.clear()


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ---- the pack -------------------------------------------------------------------------------------------------------

def test_there_are_25_modes_each_with_a_setting():
    modes = B.modes()
    assert len(modes) == 25
    assert len({B.setting(n, m) for n, m in modes.items()}) == 25


def test_pack_yaml_says_what_modes_yml_says():
    tool = PACK.parent / "tools" / "build.py"
    if not tool.exists():
        pytest.skip("only in the repository: a node holds the pack folder alone")
    for file, text in load(tool, "mobility_build").build().items():
        assert (PACK / file).read_text(encoding="utf-8") == text, "run python3 tools/build.py"


def test_every_figure_on_the_page_has_a_unit_and_every_group_a_title():
    import yaml
    sections = yaml.safe_load((PACK / "pack.yaml").read_text(encoding="utf-8"))["sections"]
    assert len({s["id"] for s in sections}) == len(sections) == 6
    for s in sections:
        assert s["readouts"] and all(s["title"].get(k) for k in ("en", "es", "id"))
        for r in s["readouts"]:
            assert r["unit"] and all(r["label"].get(k) for k in ("en", "es", "id")), r["metric"]


def test_a_radius_can_be_changed_switched_off_or_mistyped(monkeypatch):
    mode = B.modes()["walking"]
    for typed, metres in (("", 1500), ("800", 800), ("0", 0), ("far", 1500), ("inf", 1500), ("-5", 0)):
        monkeypatch.setenv("MOBILITY_WALKING_M", typed)
        assert B.radius("walking", mode) == metres


# ---- OpenStreetMap --------------------------------------------------------------------------------------------------

ITEMS = [{"key": "lanes_km", "select": 'way["highway"="cycleway"]', "measure": "length_km"},
         {"key": "racks", "select": 'node["amenity"="bicycle_parking"]', "measure": "count"}]


def reply(*rest, streets=9):
    return json.dumps({"elements": [{"type": "count", "tags": {"total": str(streets)}}, *rest]}).encode()


def sep(key):
    return {"type": "sep", "tags": {"key": key}}


def test_only_the_part_of_a_street_inside_the_radius_counts():
    far = {"type": "way", "tags": {}, "geometry": [{"lat": LAT, "lon": LON}, {"lat": LAT + 0.1, "lon": LON}]}
    m, _ = O.measure(ITEMS[:1], {"lanes_km": [far]}, LAT, LON, 1000)
    assert m["lanes_km"] == pytest.approx(1.0, abs=0.02)


def test_a_server_that_gives_up_is_not_a_zero(monkeypatch):
    gave_up = json.dumps({"elements": [], "remark": "runtime error: Query timed out"}).encode()
    monkeypatch.setattr(B, "get", lambda url, **kw: gave_up)
    with pytest.raises(B.Unavailable):
        O.ask(ITEMS, LAT, LON, 1000)


def test_a_half_answer_is_not_a_zero(monkeypatch):
    monkeypatch.setattr(B, "get", lambda url, **kw: reply(sep("lanes_km")))
    with pytest.raises(B.Unavailable):
        O.ask(ITEMS, LAT, LON, 1000)


def test_a_server_without_this_part_of_the_world_is_passed_over(monkeypatch):
    rack = {"type": "node", "lat": LAT, "lon": LON, "tags": {}}
    empty, full = reply(sep("lanes_km"), sep("racks"), streets=0), reply(sep("lanes_km"), sep("racks"), rack)
    monkeypatch.setattr(B, "get", lambda url, **kw: empty if url == O.SERVERS[0] else full)
    assert len(O.ask(ITEMS, LAT, LON, 1000)["racks"]) == 1


def test_one_server_cannot_confirm_its_own_empty_answer(monkeypatch):
    def get(url, **kw):
        if url == O.SERVERS[1]:
            raise B.Unavailable("down")
        return reply(sep("lanes_km"), sep("racks"), streets=0)
    monkeypatch.setattr(B, "get", get)
    with pytest.raises(B.Unavailable):
        O.ask(ITEMS, LAT, LON, 1000)


def test_a_true_zero_stays_a_zero(monkeypatch):
    monkeypatch.setattr(B, "get", lambda url, **kw: reply(sep("lanes_km"), sep("racks")))
    assert O.run({"osm": ITEMS}, LAT, LON, 1000)["metrics"] == {"lanes_km": 0, "racks": 0}


# ---- timetables -----------------------------------------------------------------------------------------------------

def feed(path, end="20301231", frequencies=""):
    week = "monday,tuesday,wednesday,thursday,friday,saturday,sunday"
    files = {
        "stops.txt": f"stop_id,stop_name,stop_lat,stop_lon\nA,Near,{LAT},{LON}\nB,Far,{LAT + 0.5},{LON}\n",
        "routes.txt": "route_id,route_short_name,route_type\nR,1,3\n",
        "trips.txt": "route_id,service_id,trip_id\n" + "".join(f"R,W,t{i}\n" for i in range(4)),
        "calendar.txt": f"service_id,{week},start_date,end_date\nW,1,1,1,1,1,0,0,20200101,{end}\n",
        "stop_times.txt": "trip_id,arrival_time,departure_time,stop_id,stop_sequence\n"
                          + "".join(f"t{i},08:{i}0:00,08:{i}0:00,A,1\nt{i},09:{i}0:00,09:{i}0:00,B,2\n" for i in range(4))}
    if frequencies:
        files["frequencies.txt"] = "trip_id,start_time,end_time,headway_secs\n" + frequencies
    with zipfile.ZipFile(path, "w") as z:
        for name, text in files.items():
            z.writestr(name, text)
    return path


def test_departures_of_a_working_day(tmp_path):
    d = T.digest(feed(tmp_path / "f.zip"), LAT, LON)
    m, _ = T.figures(T.merge([("Operator", d)]), LAT, LON, 800)
    assert (m["stops_near"], m["routes_near"], m["weekday_departures_near"], m["nearest_stop_m"]) == (1, 1, 4, 0)


def test_a_trip_that_repeats_is_counted_as_often_as_it_leaves(tmp_path):
    d = T.digest(feed(tmp_path / "f.zip", frequencies="t0,06:00:00,08:00:00,600\n"), LAT, LON)
    m, _ = T.figures(T.merge([("Operator", d)]), LAT, LON, 800)
    assert m["weekday_departures_near"] == 12 + 3


def test_an_old_timetable_gives_a_reason_and_no_figures(monkeypatch, tmp_path):
    f = feed(tmp_path / "old.zip", end="20211231")
    monkeypatch.setattr(T, "download", lambda sources: _copy(f, tmp_path))
    monkeypatch.setenv("MOBILITY_GTFS_URLS", "https://example.org/gtfs.zip")
    with pytest.raises(B.NothingPublished, match="2021-12-31"):
        T.run(B.modes()["bus"], LAT, LON, 800)


def _copy(f, folder):
    new = folder / f"copy{time.time_ns()}.zip"
    new.write_bytes(f.read_bytes())
    return str(new)


def row(ident, cc, box, kind="gtfs", url="https://example.org/a"):
    keys = ("minimum_latitude", "maximum_latitude", "minimum_longitude", "maximum_longitude")
    return {"id": ident, "data_type": kind, "status": "active", "redirect.id": "", "urls.authentication_type": "", "provider": ident,
            "urls.latest": url, "urls.direct_download": url, "location.country_code": cc,
            **{"location.bounding_box." + k: str(v) for k, v in zip(keys, box)}}


def test_a_timetable_of_another_country_is_not_used(monkeypatch):
    monkeypatch.setattr(C, "rows", lambda: [row("world", "AU", (-60, 60, -170, 170)), row("city", "CL", (-34, -33, -71, -70)),
                                            row("elsewhere", "CL", (-21, -20, -71, -70))])
    assert [t[0] for t in C.timetables("CL", LAT, LON)] == ["city"]


# ---- shared vehicles ------------------------------------------------------------------------------------------------

def test_a_system_filed_under_the_wrong_country_is_found_in_the_other_list(monkeypatch, tmp_path):
    url = "https://example.org/santiago/gbfs.json"
    monkeypatch.setattr(C, "rows", lambda: [row("bikes", "BR", (-33, 40, -70, -3), "gbfs", url)])
    monkeypatch.setattr(B, "country", lambda lat, lon: "CL")
    listed = tmp_path / "systems.csv"
    listed.write_text(f"Country Code,Auto-Discovery URL,Authentication Info URL,Authentication Type\nCL,{url},,\n")
    monkeypatch.setattr(B, "cached", lambda *a, **kw: listed)
    assert G.candidates(LAT, LON) == [url]


# ---- refreshing, and what the node reads ----------------------------------------------------------------------------

def test_a_failure_keeps_the_last_figures_and_waits_longer_each_time(monkeypatch):
    monkeypatch.setitem(F.ENGINES, "osm", lambda *a: {"metrics": {"crossings": 7}, "features": [], "credit": "x"})
    first = F.fetch("walking", "osm")

    def down(*a):
        raise B.Unavailable("busy")
    monkeypatch.setitem(F.ENGINES, "osm", down)
    F.fetch("walking", "osm")
    part = F.fetch("walking", "osm")
    assert part["metrics"] == {"crossings": 7} and part["ts"] == first["ts"]
    assert part["failures"] == 2 and part["error"] == "busy"
    at = part["tried_at"]
    assert not F.due(part, at, part["tried"] + 1.9 * F.HOUR) and F.due(part, at, part["tried"] + 2 * F.HOUR)


def test_a_new_radius_is_fetched_at_once(monkeypatch):
    monkeypatch.setitem(F.ENGINES, "osm", lambda *a: {"metrics": {}, "features": [], "credit": "x"})
    F.fetch("walking", "osm")
    assert ("walking", "osm") not in F.all_due()
    monkeypatch.setenv("MOBILITY_WALKING_M", "500")
    assert ("walking", "osm") in F.all_due()


def test_the_node_reads_only_what_was_fetched_for_this_place_and_radius(monkeypatch):
    adapter = load(PACK / "adapter.py", "mobility_adapter")
    monkeypatch.setattr(adapter, "start", lambda: None)
    assert adapter.fetch(None) == ([], [])
    monkeypatch.setitem(F.ENGINES, "osm", lambda *a: {"metrics": {"crossings": 0}, "features": [], "credit": "© OpenStreetMap"})
    ts = F.fetch("walking", "osm")["ts"]
    sensors, readings = adapter.fetch(None)
    assert [s["sensor_id"] for s in sensors] == ["mobility-walking"]
    assert readings == [(dt.datetime.fromtimestamp(ts, dt.timezone.utc), "mobility-walking", "crossings", 0.0)]
    monkeypatch.setenv("MOBILITY_WALKING_M", "500")
    assert adapter.fetch(None) == ([], [])


def test_a_mode_switched_off_is_not_fetched(monkeypatch):
    monkeypatch.setenv("MOBILITY_AIR", "0")
    monkeypatch.setenv("MOBILITY_WALKING_M", "0")
    assert not {"air", "walking"} & {name for name, _ in F.all_due()}


# ---- the maps in Place ----------------------------------------------------------------------------------------------

class Maps:
    """The node's /place/maps, in memory."""
    def __init__(self):
        self.maps, self.last, self.down = {}, 0, False

    def __call__(self, method, path, body=None):
        if method == "GET":
            return {"maps": [{"id": i, "name": m["name"]} for i, m in self.maps.items()], "palette": {str(i): "" for i in range(1, 7)}}
        if path == "/place/maps":
            self.last += 1
            self.maps[self.last] = {"name": body["name"], "marks": []}
            return {"map": {"id": self.last}}
        ident = int(path.split("/")[3].split("?")[0])
        if method == "DELETE":
            return self.maps.pop(ident)
        if self.down:
            raise OSError("the node went away")
        self.maps[ident]["marks"].append(body)


@pytest.fixture
def maps(monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", "x")
    monkeypatch.setattr(D, "call", Maps())
    return D.call


def found(name, *xs):
    at = F.here(name, B.modes()[name])
    B.save(F.state(name), {"osm": {"at": at, "features": [
        {"geometry": {"type": "Point", "coordinates": [LON + x, LAT]}, "properties": {"kind": "a"}} for x in xs]}})


def test_a_fetch_draws_its_map_and_only_a_change_draws_it_again(maps, monkeypatch):
    monkeypatch.setitem(F.ENGINES, "osm", lambda mode, *at: {"metrics": {}, "features": [
        {"geometry": {"type": "Point", "coordinates": [LON, LAT]}, "properties": {"kind": "a"}}]})
    monkeypatch.setattr(F.time, "sleep", lambda s: None)
    F.main(["cycling"])
    assert [m["name"] for m in maps.maps.values()] == ["Mobility · Cycling"]
    F.main(["cycling"])
    assert list(maps.maps) == [1]
    found("cycling", 0, 0.001)
    D.auto()
    assert list(maps.maps) == [2] and len(maps.maps[2]["marks"]) == 2


def test_modes_do_not_all_start_with_the_same_colour(maps):
    for name in ("walking", "running", "cycling"):
        found(name, 0)
    D.auto()
    assert len({m["marks"][0]["properties"]["colour"] for m in maps.maps.values()}) == 3


def test_a_map_taken_away_stays_away_until_it_is_drawn_by_hand(maps):
    found("cycling", 0)
    D.auto()
    maps.maps.clear()
    found("cycling", 0.001)
    D.auto()
    assert not maps.maps
    D.main(["cycling"])
    assert len(maps.maps) == 1
    D.main(["--remove"])
    found("cycling", 0.002)
    found("rail", 0)
    D.auto()
    assert not maps.maps


def test_a_mode_switched_off_or_with_nothing_left_loses_its_map(maps, monkeypatch):
    found("cycling", 0)
    found("rail", 0)
    D.auto()
    found("rail")
    monkeypatch.setenv(B.setting("cycling", B.modes()["cycling"]), "0")
    D.auto()
    assert not maps.maps


def test_a_map_cut_short_keeps_the_old_one_and_leaves_nothing_behind(maps):
    maps.maps[99] = {"name": "Mobility · Cycling", "marks": []}      # somebody's own map, of the same name
    maps.last = 99
    found("cycling", 0)
    D.auto()
    maps.down = True
    found("cycling", 0.001)
    D.auto()
    assert 100 in maps.maps
    maps.down = False
    D.auto()
    assert list(maps.maps) == [99, 102]


def test_a_first_map_cut_short_is_drawn_later(maps, capsys):
    maps.down = True
    found("cycling", 0)
    D.auto()
    maps.down = False
    capsys.readouterr()
    D.auto()
    assert "not drawn" not in capsys.readouterr().out
    assert [len(m["marks"]) for m in maps.maps.values()] == [1]

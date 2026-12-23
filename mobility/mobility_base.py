"""What every part of the mobility pack shares: settings, place, files, fetching and geometry. Standard library and PyYAML."""
import ast, functools, json, math, operator, os, re, tempfile, time, urllib.error, urllib.request
from pathlib import Path

import yaml

UA = "planetai-packs-mobility/1.0 (+https://github.com/tomasvivanco/planetai-packs)"
HERE = Path(__file__).resolve().parent


class Unavailable(Exception):
    """The source did not answer, or answered with something that cannot be trusted. The last good figures stay."""


class NothingPublished(Exception):
    """The source answered and has nothing for this place. The message is what `status` prints."""


# ---- settings -------------------------------------------------------------------------------------------------------

@functools.lru_cache(maxsize=1)
def modes():
    """modes.yml with its aliases filled in."""
    doc = yaml.safe_load((HERE / "modes.yml").read_text(encoding="utf-8"))
    alias = doc["aliases"]

    def fill(v):
        if isinstance(v, str):
            return re.sub(r"\$\{(\w+)\}", lambda m: alias[m.group(1)], v)
        return [fill(x) for x in v] if isinstance(v, list) else v
    for mode in doc["modes"].values():
        for item in mode.get("osm", []):
            item.update({k: fill(item[k]) for k in ("select", "pre") if k in item})
    return doc["modes"]


def setting(name, mode):
    """The name of the mode's one setting."""
    key = "MOBILITY_" + name.upper().replace("-", "_")
    return key + "_M" if mode["radius"] else key


def radius(name, mode):
    """The mode's radius in metres (1 for a mode without one), or 0 when it is switched off. A typing mistake means the default."""
    default = mode["radius"] or 1
    try:
        return max(0, int(float(os.getenv(setting(name, mode), "").strip() or default)))
    except (ValueError, OverflowError):
        return default


def urls(name):
    return [u for u in re.split(r"[,\s]+", os.getenv(name, "")) if u.startswith(("http://", "https://"))]


def place():
    """The node's position, rounded to about 100 m: nothing more exact leaves the machine."""
    return round(float(os.environ["NODE_LAT"]), 3), round(float(os.environ["NODE_LON"]), 3)


# ---- files ----------------------------------------------------------------------------------------------------------

def out(*parts):
    return Path(os.getenv("PACK_OUT", "/app/out")).joinpath("mobility", *parts)


def load(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def save(path, obj):
    """Write next to the file, then swap: a run that is cut leaves the old file whole."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False))
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


# ---- fetching -------------------------------------------------------------------------------------------------------

def get(url, data=None, timeout=60, cap=60_000_000):
    """The body of a URL, or Unavailable."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data, headers={"User-Agent": UA}), timeout=timeout) as r:
            body = r.read(cap + 1)
    except Exception as e:  # urllib, ssl and socket raise a dozen kinds; they all mean the same here
        raise Unavailable(f"{url.split('?')[0]}: {e}") from e
    if len(body) > cap:
        raise Unavailable(f"{url.split('?')[0]}: larger than {cap // 1_000_000} MB")
    return body


def get_json(url, **kw):
    try:
        return json.loads(get(url, **kw))
    except ValueError as e:
        raise Unavailable(f"{url.split('?')[0]}: not JSON") from e


def cached(path, url, days, **kw):
    """A downloaded text file, fetched again after `days`. When the source is down, the copy already here."""
    path = Path(path)
    if path.exists() and time.time() - path.stat().st_mtime < days * 86400:
        return path
    try:
        save(path, get(url, **kw).decode("utf-8-sig", "replace"))
    except Unavailable:
        if not path.exists():
            raise
    return path


def country(lat, lon):
    """The ISO code of the country, asked with the position rounded to about 10 km and remembered once it is known."""
    lat, lon = round(lat, 1), round(lon, 1)
    f = out("catalogue", "country.json")
    known = load(f, {})
    if known.get("at") != [lat, lon]:
        r = get_json(f"https://nominatim.openstreetmap.org/reverse?format=jsonv2&zoom=3&lat={lat}&lon={lon}")
        cc = (r.get("address") or {}).get("country_code", "").upper()
        if not cc:
            raise Unavailable("the country of this place could not be read")
        known = {"at": [lat, lon], "code": cc}
        save(f, known)
    return known["code"]


# ---- geometry -------------------------------------------------------------------------------------------------------

def metres(a, b):
    """Great-circle distance between two (lat, lon)."""
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 12742000 * math.asin(min(1, math.sqrt(h)))


def box_around(lat, lon, m):
    """(west, south, east, north) of the square `m` metres each way."""
    dy = m / 111320
    dx = dy / max(0.01, math.cos(math.radians(lat)))
    return lon - dx, lat - dy, lon + dx, lat + dy


# ---- arithmetic -----------------------------------------------------------------------------------------------------

_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}


def work_out(expr, values):
    """`expr` with + - * / over the names in `values`. None when a name is missing or it divides by zero."""
    def go(n):
        if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](go(n.left), go(n.right))
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, ast.Name):
            return values[n.id]
        raise ValueError(f"not allowed in an expression: {expr}")
    try:
        return go(ast.parse(expr, mode="eval").body)
    except (KeyError, ZeroDivisionError):
        return None

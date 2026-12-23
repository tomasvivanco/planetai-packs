# planetai-packs

Thematic packs for [PLANETAI](https://planetai.fab.city) nodes (Fab City). Each pack fetches free, open data about the place where the node stands and shows it on the node's dashboard: a band in **Now → Also read here** and a map in **Place → Map → Your maps**.

They work in any city, because they read worldwide sources that need no key (OpenStreetMap, Mobility Database/GTFS, GBFS, OurAirports, Open-Meteo). Timetables and shared vehicles depend on what each operator publishes, and a city can add its own feeds.

## Categories

| Category | Status | What it holds |
|---|---|---|
| [mobility](mobility/) | ✅ available | one pack with 25 settings: walking, running, cycling, GPS traces, school journeys, public transport by mode, access to it, airports, changing between modes, shared bikes/scooters/cars, taxis, roads, parking, EV charging, freight, road safety, universal access, car-free streets, air |
| [green-areas](green-areas/) | 🔜 coming soon | |
| [economy](economy/) | 🔜 coming soon | |
| [education](education/) | 🔜 coming soon | |
| [industry](industry/) | 🔜 coming soon | |

## Install

You need a PLANETAI node v0.94 or newer (`planetai version`). On the node's own machine:

```bash
planetai packs add tomasvivanco/planetai-packs/mobility
```

On Windows, run it in Ubuntu (WSL). PowerShell won't find the command.

The pack contains code, so the node only loads it with `PACKS_ALLOW_CODE=1`. Once it is running it fetches its own data in the background and keeps it fresh. Settings, feeds and commands are in [mobility/README.md](mobility/README.md).

## Anatomy of the mobility pack

```
mobility/
  modes.yml              the 25 modes: what each one counts, its radius, its labels
  pack.yaml              node manifest, written by tools/build.py
  channels.yml           the figures and their units, written by tools/build.py
  adapter.py             hands the numbers to the node on every cycle (no network)
  refresh.py             fetches the data: `planetai run mobility refresh`
  draw.py                draws the layers in Your maps after each fetch, or by hand with `planetai run mobility draw`
  mobility_*.py          one file per source, and the parts they share
  tests/
tools/build.py           writes the two files above from modes.yml
```

To add a mode or change what one counts, edit `modes.yml` and run `python3 tools/build.py`. `python3 tools/build.py --check` fails when the written files are out of step.

`draw.py` uses the node's own `ADMIN_TOKEN`, which never leaves the machine. Labels come in English, Spanish and Indonesian, and the node shows them in its own language.

## Sources

The full catalogue of data sources, including those that need a key and those left out, is in [docs/mobility-sources.md](docs/mobility-sources.md).

## Licence

Code under Apache-2.0, like PLANETAI. Each data source keeps its own licence; the attribution travels with every number.

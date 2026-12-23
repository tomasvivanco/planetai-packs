# Mobility data sources

Catalogue reviewed in December 2026. Status:

- **✅ In the mobility pack**: the pack uses it automatically. The names in brackets are its modes.
- **🔑 Free key**: usable if the user adds a free key of their own.
- **📥 Manual**: open download, but no stable API. Left for a future version or for manual loading.
- **⛔ Excluded**: not free, not open, or its terms forbid this use.

Some Chilean URLs (datos.gob.cl, geoportal.cl, ArcGIS) could not be opened during the review and should be checked before automating them.

## Cycling and running

| Source | Coverage | What it gives | Format / access | Licence | Status |
|---|---|---|---|---|---|
| OpenStreetMap via the Overpass API | Global | Bike lanes (`highway=cycleway`, `cycleway=*`), bike parking, `route=bicycle` routes; trails, footways, parks, tracks (`leisure=track`), `route=foot/hiking/running` routes | JSON, query by radius or bbox | ODbL | ✅ In the mobility pack (walking, running, cycling) |
| OSM public GPS traces (`/api/0.6/trackpoints`) | Global | Real activity GPS points, sport not separated | GPX, 5,000 points per page, bbox ≤ 0.25° | ODbL | ✅ In the mobility pack (gps-traces). OSM has announced it will soon require an account |
| GBFS (catalogue `MobilityData/gbfs/systems.csv`) | Global, about 1,300 systems | Stations and vehicles available in real time (not trips) | JSON | Per system | ✅ In the mobility pack (bike-share, scooter-share, car-share). Discovered automatically by country and city, or set with `MOBILITY_GBFS_URLS` |
| Bike Itaú Santiago (GBFS) | Santiago | Stations, availability, zones | `santiago.publicbikesystem.net/customer/gbfs/v3.0/gbfs.json` | Not stated | ✅ In the mobility pack (bike-share), found through the systems list |
| Telraam | Global, where sensors exist | Hourly counts of bikes, pedestrians and cars | JSON API | Open | 🔑 Free key. Few or no sensors in Santiago |
| National bike-lane layer (SECTRA, as of May 2024) | Chile | Existing, under-construction and planned bike lanes | SHP on AmeriGEOSS / geoportal.cl | CC BY | 📥 Manual |
| MINVU bike lanes and counters | Chile | ArcGIS dashboards and Eco-Counter counters | ArcGIS / Power BI | Not stated | 📥 Manual |
| Origin–Destination Survey 2012 (SECTRA) and Mobility Survey 2024 (CEDEUS) | Santiago | Trips by mode (bike, walking), by zone | Microdata | Public (to be confirmed) | 📥 Manual |
| Strava (API, Global Heatmap, Metro) | Global | Activity split by sport | — | API policy from 1 June 2026: forbids aggregating data and showing it to other users; Segments Explore needs approved access; the heatmap cannot be extracted | ⛔ Excluded. Strava Metro is free for approved organisations (Fab City could apply) and would be loaded by hand |
| Komoot, Garmin, Wikiloc, OpenRunner | Global | User routes | No open API | Proprietary | ⛔ Excluded |

## Public transport

| Source | Coverage | What it gives | Format / access | Licence | Status |
|---|---|---|---|---|---|
| Mobility Database, catalogue `files.mobilitydatabase.org/feeds_v2.csv` | Global | List of GTFS and GTFS-RT feeds with bbox and download URL | CSV, no key | Catalogue Apache-2.0; each feed its own | ✅ In the mobility pack (public-transport, bus, rail, ferry, intercity, transit-access) to pick the GTFS by location |
| Mobility Database API | Global | The same, with bbox search and validation | JSON | Apache-2.0 | 🔑 Free key (refresh token) |
| DTPM current GTFS | Santiago | Red buses, Metro, EFE and the airport bus | Zip linked from `dtpm.cl/index.php/gtfs-vigente` (the file name changes with each version) | Not stated | ✅ Through the Mobility Database, or put the address of the current zip in `MOBILITY_GTFS_URLS` |
| OpenStreetMap (stops, stations, routes) | Global | `public_transport=*`, `railway=station`, `route=bus/subway/train` relations | Overpass | ODbL | ✅ In the mobility pack |
| Transitland v2 | Global | Feeds, stops, departures | JSON API | Per feed | 🔑 Free key, 5,000 queries a month, non-commercial use |
| DTPM trips, stages, boardings per stop and OD matrices | Santiago | Real demand from the bip! card (one week per semester) | CSV / XLSX | Not stated | 📥 Manual |
| SDG 11.2.1 access to public transport (UN-Habitat / SEDAC; OWID) | Global, about 5,700 cities | % of population within walking distance of transit | SHP / CSV | Open | 📥 Manual. The transit-access setting computes an area-based version with the node's GTFS |
| Bus arrival prediction (Red "¿Cuándo llega?") | Santiago | Real time | Web only; no public API | Red's terms restrict reuse | ⛔ Excluded. Santiago does not publish GTFS-Realtime |
| Google Maps, Apple Maps, Moovit, Transit, Citymapper | Global | Timetables and real time | Proprietary | — | ⛔ Excluded |

## Private transport

| Source | Coverage | What it gives | Format / access | Licence | Status |
|---|---|---|---|---|---|
| OpenStreetMap via Overpass | Global | Road network by class, speed limits, car parks, fuel stations, EV chargers, traffic signals, speed cameras | JSON | ODbL | ✅ In the mobility pack (roads, parking, ev-charging, road-safety, freight) |
| Open Charge Map | Global | EV chargers with connectors and power | JSON API | CC BY 4.0 | 🔑 Free key. Future: to complement ev-charging |
| Overture Maps, transportation theme | Global | Road segments with class and speed limits | GeoParquet by bbox | ODbL | 📥 Future (heavy for a node) |
| GRIP4 (PBL) | Global | Road network and road density | SHP / raster | CC0 | 📥 Manual |
| EDGAR 2025 (JRC) and CAMS | Global | Gridded transport emissions | NetCDF | CC BY (CAMS needs a free account) | 📥 Future |
| WHO Global Health Observatory and World Bank | Per country | Road-crash deaths per 100,000 inhabitants | JSON API | Open | 📥 Future (national figure) |
| CONASET geolocated crashes | Chile | Traffic crashes by location, 2014–2025 | ArcGIS Hub (SHP, FeatureServer) | Public, not stated | 📥 Future: a good candidate for a road-safety extension |
| INE vehicle permits | Chile, per municipality | Vehicle fleet by type and fuel (motorisation rate) | Yearly XLSX | Public | 📥 Manual |
| CNE Bencina en Línea | Chile | Fuel prices per station | API with token (2026 status uncertain) | — | 🔑 To be verified |
| Urban motorway flows (MOP Concesiones) | Santiago | Aggregate flows per motorway | Quarterly PDF | Public | 📥 Manual |
| TomTom, HERE, Google, Waze for Cities, UOCT | — | Real-time congestion | Proprietary or by agreement only | — | ⛔ Excluded. There is no open source of real-time congestion |

## Shared mobility, airports and air

| Source | Coverage | What it gives | Format / access | Licence | Status |
|---|---|---|---|---|---|
| GBFS v2/v3 from scooter and moped operators (Lime, Bird, Dott, Voi, Bolt, Cooltra…) | Where the operator publishes it | Vehicles available now, with type (`form_factor`) | JSON | Per operator | ✅ In the mobility pack (scooter-share) |
| OpenStreetMap: `amenity=bicycle_rental`, `kick-scooter_rental`, `car_sharing`, `car_rental`, `taxi` | Global | Fixed shared-mobility points and taxi stands | Overpass | ODbL | ✅ In the mobility pack (bike-share, scooter-share, car-share, taxi, intermodality) |
| MDS (Mobility Data Specification) | Cities with an agreement | Scooter and bike trips | Private API for the city | — | ⛔ Excluded: authorities only |
| Taxi and ride-hailing trips (NYC TLC, Chicago) | A few cities | Individual trips | CSV / Parquet | Open | ⛔ Not global |
| OurAirports `airports.csv` | Global | Airports, airfields, heliports, scheduled service yes/no | CSV, no key | Public domain | ✅ In the mobility pack (airports) |
| Open-Meteo Air Quality (CAMS model) | Global | Hourly NO₂, PM2.5, PM10, CO | JSON, no key | CC BY 4.0, non-commercial use | ✅ In the mobility pack (air) |
| OpenAQ | Global, where stations exist | Real air-quality measurements | API | Open | 🔑 Free key. Future |
| Strategic noise maps (EEA) | European Union | Exposure to traffic noise | SHP | Open | 📥 EU only |

## Operating notes

- **Overpass**: the public servers are often overloaded. The pack asks `overpass-api.de` and then `overpass.private.coffee`, in four rounds with longer waits each time, and tries the mode again later if none of them answers. Both hold the whole world. A server that covers one region answers "nothing here" for everywhere else, so keep that in mind when you set your own in `MOBILITY_OVERPASS`.
- **GBFS**: the pack asks Nominatim which country the node is in, takes the systems of that country from `systems.csv` and tests which ones have stations or vehicles nearby. The list is kept for 7 days, or 1 day if some systems did not answer.
- **GTFS**: the pack takes the feeds of the node's country that cover the area from the Mobility Database and merges them. Expired timetables are left out and named in the mode's status. `MOBILITY_GTFS_URLS` replaces the search.
- **Attribution**: it is stored with the sensor of each mode in the node.

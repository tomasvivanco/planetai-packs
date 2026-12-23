# Mobility

One pack for a PLANETAI node, with 25 settings. Each setting is a way of moving, or something that shapes it: walking, buses, shared bikes, parking, the trip to school. The number is the radius in metres around the node, and 0 turns that mode off.

```bash
planetai packs add tomasvivanco/planetai-packs/mobility
```

The pack reads worldwide sources that need no key. What a node gets depends on what is published for its city: OpenStreetMap, airports and air cover the whole world, while timetables and shared vehicles only exist where an operator publishes them.

## Settings

Change them in the node's settings page or in `.env`.

| Group | Mode | Setting and default | What it measures | Source |
|---|---|---|---|---|
| Walking, cycling and running | Walking | `MOBILITY_WALKING_M=1500` | pavements, footpaths, pedestrian streets, crossings, benches | OpenStreetMap |
| Walking, cycling and running | Running | `MOBILITY_RUNNING_M=3000` | trails, parks, running tracks, outdoor fitness, walking routes | OpenStreetMap |
| Walking, cycling and running | Cycling | `MOBILITY_CYCLING_M=3000` | cycle tracks and lanes, bike parking, signed routes, repair stations | OpenStreetMap |
| Walking, cycling and running | GPS traces | `MOBILITY_GPS_TRACES_M=3000` | public GPS points and traces, every sport together | OpenStreetMap GPS traces |
| Walking, cycling and running | Getting to school | `MOBILITY_SCHOOLS_M=2000` | schools, with crossings, slow streets and bike parking near them | OpenStreetMap |
| Public transport | Public transport | `MOBILITY_PUBLIC_TRANSPORT_M=800` | nearest stop, stops, routes, weekday and peak-hour departures, step-free stops | GTFS, OpenStreetMap |
| Public transport | Buses | `MOBILITY_BUS_M=800` | the same, for buses | GTFS, OpenStreetMap |
| Public transport | Metro, rail and tram | `MOBILITY_RAIL_M=1500` | the same, for rail, with stations and entrances | GTFS, OpenStreetMap |
| Public transport | Ferries | `MOBILITY_FERRY_M=5000` | the same, for ferries, with terminals | GTFS, OpenStreetMap |
| Public transport | Intercity coaches and trains | `MOBILITY_INTERCITY_M=10000` | the same, for long distance, with coach terminals | GTFS, OpenStreetMap |
| Public transport | Access to public transport | `MOBILITY_TRANSIT_ACCESS_M=1500` | share of the area within walking distance of any stop, a frequent one, and rapid transit | GTFS |
| Public transport | Airports | `MOBILITY_AIRPORTS_M=100000` | nearest airport with scheduled flights, large airports, heliports | OurAirports |
| Public transport | Changing between modes | `MOBILITY_INTERMODALITY_M=2000` | stations with bike parking, shared bikes, taxis, car sharing or park and ride | OpenStreetMap |
| Shared vehicles and taxis | Shared bikes | `MOBILITY_BIKE_SHARE_M=1000` | operators, stations, bikes available now | GBFS, OpenStreetMap |
| Shared vehicles and taxis | Shared scooters and mopeds | `MOBILITY_SCOOTER_SHARE_M=1000` | operators, vehicles available now | GBFS, OpenStreetMap |
| Shared vehicles and taxis | Shared and rental cars | `MOBILITY_CAR_SHARE_M=2000` | operators, cars available now, rental points | GBFS, OpenStreetMap |
| Shared vehicles and taxis | Taxi stands | `MOBILITY_TAXI_M=2000` | taxi stands | OpenStreetMap |
| Roads, parking and freight | Roads and traffic signals | `MOBILITY_ROADS_M=2000` | km of road by class, road density, signals, roundabouts | OpenStreetMap |
| Roads, parking and freight | Car parking | `MOBILITY_PARKING_M=2000` | car parks, spaces, disabled spaces, surface parking in hectares | OpenStreetMap |
| Roads, parking and freight | EV charging | `MOBILITY_EV_CHARGING_M=3000` | charging sites and points, next to the number of fuel stations | OpenStreetMap |
| Roads, parking and freight | Freight and parcels | `MOBILITY_FREIGHT_M=3000` | parcel lockers, post offices, warehouses, loading docks, streets closed to trucks | OpenStreetMap |
| Safe streets for everyone | Road safety | `MOBILITY_ROAD_SAFETY_M=2000` | slow streets, mapped speed limits, traffic calming, crossings, speed cameras | OpenStreetMap |
| Safe streets for everyone | Universal access | `MOBILITY_UNIVERSAL_ACCESS_M=1500` | places and stops rated for wheelchairs, lowered kerbs, tactile paving, lifts | OpenStreetMap |
| Safe streets for everyone | Car-free streets | `MOBILITY_STREET_SPACE_M=2000` | pedestrian areas and streets, living streets, squares, low-emission zones | OpenStreetMap |
| Air from traffic | Air pollution from traffic | `MOBILITY_AIR=1` | NO₂ now and over 7 days, days over the WHO guideline, PM2.5, PM10, CO | CAMS via Open-Meteo |

Air has no radius: the model behind it works in cells several kilometres wide, so the setting is on (1) or off (0).

## Feeds for your city

| Setting | What it takes | Left blank |
|---|---|---|
| `MOBILITY_GTFS_URLS` | addresses of timetable zips, separated by commas | the pack looks for your area in the Mobility Database |
| `MOBILITY_GBFS_URLS` | addresses of `gbfs.json` files, separated by commas | the pack looks for your area in the MobilityData list of systems |
| `MOBILITY_OVERPASS` | address of your own Overpass server | the pack uses the public ones |

When nothing is published for a place, the mode says so and shows no figure. The same happens with a timetable that has expired or comes from another country. A city can fill the gap by putting its own feed in these settings.

## Fetching and drawing

The pack refreshes itself in the background, each mode when it is due. The free map server is often busy, so on a new node some modes can take hours to arrive, and the pack keeps trying. To run it by hand:

```bash
planetai run mobility refresh
planetai run mobility refresh cycling rail
planetai run mobility refresh status
```

The first line fetches what is due, the second fetches the modes you name, and the third tells you how each one is doing.

Each mode with something to show gets its own map in Place → Map → Your maps. The node has six colours, so with many modes on, some share one. The pack draws it after the first fetch and draws it again when the data changes, so there is nothing to run or schedule. You see these maps on a screen that is unlocked in Set up. If you delete one there, the pack leaves it deleted. Your own drawings are better on a map of your own, because a new drawing replaces the whole map.

To draw them by hand, or take them all away and keep them away:

```bash
planetai run mobility draw
planetai run mobility draw cycling rail
planetai run mobility draw --remove
```

## Where the list comes from

The subcategories bring together what international urban-mobility frameworks and city dashboards with a good breakdown measure:

- **Indicators**: SUMI (Sustainable Urban Mobility Indicators, European Commission), the TEN-T Urban Mobility Indicators, the SUMP topic guides, ISO 37120 / 37122 (sustainable and smart cities), SDG 11.2.1 (access to public transport).
- **Organisations**: ITDP, ITF/OECD (new mobility), NUMO (shared mobility), Copenhagenize (cycling), Walk Score.
- **Cities**: London, Paris, Barcelona, Bogotá, Helsinki, Singapore and Santiago.

## Subcategories without a setting (no global open data)

| Subcategory | What is missing | Where it exists |
|---|---|---|
| Taxi and ride-hailing trips (Uber, Cabify, DiDi) | trips, times, fares | only a few cities (New York TLC, Chicago) |
| Congestion and traffic speed | real-time speed | proprietary only (TomTom, HERE, Google, Waze) |
| Travel demand and modal split | trips by mode | each city's origin–destination survey (Santiago: SECTRA 2012, CEDEUS 2024) |
| Equity and affordability | fare vs income | fares in GTFS only in some feeds; incomes in national censuses |
| Motorisation and vehicle fleet | cars per inhabitant | national registries (Chile: INE vehicle permits) |
| Geolocated crashes | crashes by location | per country or city (Chile: CONASET) |
| Traffic noise | noise maps | EU only (Environmental Noise Directive) |
| Freight flows | tonnes, truck trips | national surveys |

Each source in detail, with licences and those left out (Strava, among others), is in [docs/mobility-sources.md](../docs/mobility-sources.md).

## Notes

- Cycling and running are separated by infrastructure (how each way is tagged in OpenStreetMap). Activity split by sport only exists in Strava, and its 2026 API policy forbids using it this way.
- The OpenStreetMap modes measure what is mapped: in poorly mapped neighbourhoods the numbers come out low. Safety and accessibility percentages are computed over what is mapped, and road safety also shows what share of streets has a mapped speed limit.
- Each mode draws its own map, named like the mode.

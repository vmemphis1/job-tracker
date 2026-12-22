"""Collect the smaller Australian places that the app's world list of cities leaves out.

Run with `python backend/scripts/build_places.py` in the backend environment.
"""
import json
from pathlib import Path

from geonamescache import GeonamesCache

STATES = {"01": "ACT", "02": "NSW", "03": "NT", "04": "QLD", "05": "SA", "06": "TAS", "07": "VIC", "08": "WA"}

# Workplaces with few residents and regions that job ads use as a location. GeoNames gives them
# no population, so each one is placed at a nearby town.
AREAS = {
    ("NSW", "Sydney"): "Barangaroo, Camellia, Darling Harbour, Martin Place, Port Botany, Sydney Airport",
    ("NSW", "Parramatta"): "Greater Western Sydney, Hills District, The Hills Shire, Western Sydney",
    ("NSW", "Bankstown"): "Bankstown Aerodrome, Bankstown Airport, Chullora",
    ("NSW", "Blacktown"): "Arndell Park, Huntingwood",
    ("NSW", "Brookvale"): "Northern Beaches, Warringah Mall",
    ("NSW", "Castle Hill"): "Norwest, Norwest Business Park",
    ("NSW", "Miranda"): "Sutherland Shire",
    ("NSW", "Penrith"): "Badgerys Creek, Kingswood",
    ("NSW", "Newcastle"): "Hunter Region, Hunter Valley, Kooragang, Tomago",
    ("NSW", "Wollongong"): "Illawarra",
    ("NSW", "Bowral"): "Southern Highlands",
    ("NSW", "Wagga Wagga"): "Riverina",
    ("NSW", "Lismore"): "Northern Rivers",
    ("NSW", "Port Macquarie"): "Mid North Coast",
    ("VIC", "Melbourne"): "Fishermans Bend, Fishermens Bend",
    ("VIC", "Coburg"): "Pentridge",
    ("VIC", "Dandenong"): "Braeside, Dandenong South",
    ("VIC", "Altona"): "Laverton North",
    ("VIC", "Craigieburn"): "Somerton",
    ("VIC", "Mornington"): "Mornington Peninsula",
    ("VIC", "Lilydale"): "Yarra Valley",
    ("VIC", "Traralgon"): "Gippsland, Latrobe Valley",
    ("VIC", "Geelong"): "Bellarine, Bellarine Peninsula",
    ("VIC", "Gisborne"): "Macedon Ranges",
    ("QLD", "Brisbane"): "Brisbane Airport, Bulwer Island, Eagle Farm, Gardens Point, Lytton, Pinkenba, Port of Brisbane, "
                         "St Lucia",
    ("QLD", "Ipswich"): "Carole Park, Springfield Central",
    ("QLD", "Logan City"): "Logan",
    ("QLD", "Beenleigh"): "Stapylton",
    ("QLD", "Caboolture"): "Moreton Bay",
    ("QLD", "Cleveland"): "Redland City, Redlands",
    ("QLD", "Maroochydore"): "Sunshine Plaza",
    ("QLD", "Noosaville"): "Noosa",
    ("QLD", "Toowoomba"): "Darling Downs",
    ("QLD", "Bundaberg"): "Wide Bay",
    ("QLD", "Rockhampton"): "Central Queensland",
    ("QLD", "Moranbah"): "Bowen Basin",
    ("QLD", "Roma"): "Surat Basin",
    ("QLD", "Townsville"): "North Queensland",
    ("QLD", "Cairns"): "Far North Queensland",
    ("WA", "Perth"): "Perth Airport, Welshpool",
    ("WA", "Balcatta"): "Malaga, Wangara",
    ("WA", "Rockingham"): "Henderson, Kwinana Beach, Naval Base",
    ("WA", "Karratha"): "Pilbara",
    ("WA", "Broome"): "Kimberley",
    ("WA", "Kalgoorlie"): "Goldfields, Kalgoorlie-Boulder",
    ("WA", "Northam"): "Wheatbelt",
    ("SA", "Adelaide"): "Adelaide Airport, Export Park, Gillman, Regency Park, Tonsley, Wingfield",
    ("SA", "Elizabeth"): "Edinburgh, Edinburgh Parks",
    ("SA", "Mawson Lakes"): "Parafield, Technology Park",
    ("SA", "Christie Downs"): "Lonsdale",
    ("SA", "Nuriootpa"): "Barossa, Barossa Valley",
    ("SA", "Victor Harbor"): "Fleurieu Peninsula",
    ("SA", "Mount Gambier"): "Limestone Coast",
    ("SA", "Roxby Downs"): "Olympic Dam",
    ("SA", "Berri"): "Riverland",
    ("SA", "Port Lincoln"): "Eyre Peninsula",
    ("TAS", "George Town"): "Bell Bay",
    ("ACT", "Canberra"): "Canberra Airport, Fyshwick, Majura, Woden",
    ("NT", "Darwin"): "East Arm",
}

towns = [
    (city["name"], STATES[city["admin1code"]], round(city["latitude"], 3), round(city["longitude"], 3), city["population"])
    for city in GeonamesCache(min_city_population=500).get_cities().values()
    if city["countrycode"] == "AU"
]
largest = {}
for name, state, latitude, longitude, population in sorted(towns, key=lambda town: town[4]):
    largest[state, name] = latitude, longitude
known = {(name, state) for name, state, *_ in towns}
places = [town for town in towns if town[4] < 5000]
for (state, town), names in AREAS.items():
    for name in names.split(", "):
        assert (name, state) not in known, name
        places.append((name, state, *largest[state, town], 0))

target = Path(__file__).resolve().parents[1] / "app" / "australian_places.json"
target.write_text("[\n" + ",\n".join(json.dumps(place, ensure_ascii=False) for place in sorted(places)) + "\n]\n", encoding="utf-8")
print(f"{len(places):,} places")

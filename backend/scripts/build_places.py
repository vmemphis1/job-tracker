"""Collect the smaller Australian places that the app's world list of cities leaves out.

Run with `python backend/scripts/build_places.py` in the backend environment.
"""
import json
from pathlib import Path

from geonamescache import GeonamesCache

STATES = {"01": "ACT", "02": "NSW", "03": "NT", "04": "QLD", "05": "SA", "06": "TAS", "07": "VIC", "08": "WA"}

# Workplaces with few residents and regions that job ads use as a location. GeoNames gives them
# no population, so each one is placed at a nearby town. A region is placed at each of its main towns.
AREAS = {
    ("NSW", "Sydney"): "Barangaroo, Camellia, Darling Harbour, Martin Place, Moore Park, Port Botany, Sydney Airport",
    ("NSW", "Ashfield, Leichhardt"): "Inner West",
    ("NSW", "Rockdale, Mascot"): "Bayside",
    ("NSW", "Chatswood, North Sydney, Hornsby"): "Lower North Shore, North Shore, Upper North Shore",
    ("NSW", "Richmond, Windsor"): "Hawkesbury",
    ("NSW", "Parramatta"): "Hills District, The Hills Shire",
    ("NSW", "Parramatta, Blacktown, Penrith, Liverpool"): "Greater Western Sydney, Western Sydney",
    ("NSW", "Liverpool, Campbelltown, Bankstown"): "South West Sydney, South Western Sydney",
    ("NSW", "Bankstown"): "Bankstown Aerodrome, Bankstown Airport, Chullora",
    ("NSW", "Blacktown"): "Arndell Park, Huntingwood",
    ("NSW", "Brookvale"): "Northern Beaches, Warringah Mall",
    ("NSW", "Castle Hill"): "Norwest, Norwest Business Park",
    ("NSW", "Miranda"): "Sutherland Shire",
    ("NSW", "Penrith"): "Badgerys Creek, Kingswood",
    ("NSW", "Newcastle"): "Kooragang, Tomago",
    ("NSW", "Newcastle, Maitland, Cessnock, Singleton, Muswellbrook"): "Hunter Region, Hunter Valley, The Hunter",
    ("NSW", "Newcastle, Maitland, Singleton, Tamworth, Armidale, Taree, Moree"): "Hunter New England",
    ("NSW", "Wollongong, Shellharbour, Kiama"): "Illawarra",
    ("NSW", "Wollongong, Shellharbour, Kiama, Nowra, Ulladulla"): "Illawarra Shoalhaven",
    ("NSW", "Nowra, Ulladulla"): "Shoalhaven",
    ("NSW", "Nowra, Ulladulla, Batemans Bay, Bega"): "NSW South Coast, South Coast NSW",
    ("NSW", "Cooma, Jindabyne"): "Snowy Monaro, Snowy Mountains",
    ("NSW", "Bowral, Mittagong"): "Southern Highlands",
    ("NSW", "Queanbeyan, Goulburn, Cooma, Bega"): "Southern NSW",
    ("NSW", "Wagga Wagga, Griffith, Leeton"): "Murrumbidgee, Riverina",
    ("NSW", "Orange, Bathurst, Parkes, Forbes"): "Central West NSW",
    ("NSW", "Dubbo, Orange, Bathurst, Parkes"): "Western NSW",
    ("NSW", "Dubbo, Orange, Parkes, Forbes"): "Central NSW",
    ("NSW", "Broken Hill"): "Far West NSW",
    ("NSW", "Bourke, Cobar, Walgett, Nyngan"): "North Central NSW",
    ("NSW", "Tamworth, Gunnedah, Narrabri, Moree, Inverell"): "North West NSW",
    ("NSW", "Lismore, Ballina, Byron Bay, Casino, Tweed Heads"): "Northern Rivers",
    ("NSW", "Lismore, Ballina, Byron Bay, Tweed Heads, Grafton, Coffs Harbour, Port Macquarie"): "North Coast NSW, Northern NSW",
    ("NSW", "Port Macquarie, Coffs Harbour, Taree, Kempsey"): "Mid North Coast",
    ("VIC", "Melbourne"): "Fishermans Bend, Fishermens Bend",
    ("VIC", "Coburg"): "Pentridge",
    ("VIC", "Brighton, Sandringham"): "Bayside",
    ("VIC", "Dandenong"): "Braeside, Dandenong South",
    ("VIC", "Altona"): "Laverton North",
    ("VIC", "Craigieburn"): "Somerton",
    ("VIC", "Mornington, Rosebud, Hastings"): "Mornington Peninsula",
    ("VIC", "Lilydale"): "Yarra Ranges",
    ("VIC", "Lilydale, Healesville"): "Yarra Valley",
    ("VIC", "Traralgon, Morwell, Moe"): "Latrobe Valley",
    ("VIC", "Traralgon, Morwell, Sale, Bairnsdale, Warragul, Wonthaggi, Leongatha"): "Gippsland",
    ("VIC", "Bairnsdale, Sale, Lakes Entrance"): "East Gippsland",
    ("VIC", "Leongatha, Wonthaggi"): "South Gippsland",
    ("VIC", "Warragul"): "West Gippsland",
    ("VIC", "Geelong, Ocean Grove"): "Bellarine, Bellarine Peninsula",
    ("VIC", "Geelong, Colac, Torquay"): "Barwon",
    ("VIC", "Geelong, Colac, Torquay, Warrnambool, Hamilton, Portland"): "Barwon South West",
    ("VIC", "Torquay"): "Surf Coast",
    ("VIC", "Warrnambool, Hamilton, Portland"): "South West Coast VIC, South West Victoria",
    ("VIC", "Wonthaggi, Cowes"): "Bass Coast",
    ("VIC", "Ballarat, Horsham, Ararat, Stawell"): "Grampians",
    ("VIC", "Horsham"): "Wimmera",
    ("VIC", "Bendigo, Mildura, Swan Hill, Echuca"): "Loddon Mallee",
    ("VIC", "Mildura"): "Sunraysia",
    ("VIC", "Shepparton"): "Goulburn Valley",
    ("VIC", "Shepparton, Wangaratta, Wodonga, Seymour, Benalla"): "Hume Region",
    ("VIC", "Wangaratta, Wodonga"): "North East VIC, North East Victoria",
    ("VIC", "Gisborne, Kyneton"): "Macedon Ranges",
    ("QLD", "Brisbane"): "Brisbane Airport, Bulwer Island, Eagle Farm, Gardens Point, Lytton, Northgate, Pinkenba, "
                         "Port of Brisbane, St Lucia, Willawong",
    ("QLD", "Wynnum, Cleveland"): "Bayside",
    ("QLD", "Ipswich"): "Carole Park, Springfield Central",
    ("QLD", "Logan City"): "Browns Plains, Logan",
    ("QLD", "Beenleigh"): "Stapylton",
    ("QLD", "Beaudesert, Boonah"): "Scenic Rim",
    ("QLD", "Caboolture, North Lakes"): "Moreton Bay",
    ("QLD", "Cleveland"): "Redland City, Redlands",
    ("QLD", "Maroochydore"): "Sunshine Plaza",
    ("QLD", "Noosaville"): "Noosa",
    ("QLD", "Gatton"): "Lockyer Valley",
    ("QLD", "Toowoomba, Warwick, Dalby, Chinchilla, Goondiwindi, Stanthorpe"): "Darling Downs",
    ("QLD", "Dalby, Chinchilla"): "Western Downs",
    ("QLD", "Roma"): "Maranoa, Surat Basin",
    ("QLD", "Roma, Charleville, Cunnamulla, St George"): "South West Qld, South West Queensland",
    ("QLD", "Kingaroy"): "South Burnett",
    ("QLD", "Hervey Bay, Maryborough"): "Fraser Coast",
    ("QLD", "Bundaberg, Hervey Bay, Maryborough, Gympie"): "Wide Bay",
    ("QLD", "Bundaberg, Hervey Bay, Maryborough, Gympie, Kingaroy"): "Wide Bay Burnett",
    ("QLD", "Yeppoon"): "Capricorn Coast",
    ("QLD", "Rockhampton, Gladstone, Emerald, Yeppoon"): "Central Qld, Central Queensland",
    ("QLD", "Moranbah"): "Bowen Basin",
    ("QLD", "Longreach, Barcaldine, Blackall, Winton"): "Central West Qld, Central West Queensland",
    ("QLD", "Townsville, Ayr, Ingham, Charters Towers, Bowen"): "North Qld, North Queensland",
    ("QLD", "Townsville"): "Bohle",
    ("QLD", "Townsville, Ayr, Ingham, Charters Towers, Bowen, Mackay, Cairns"): "Northern Qld, Northern Queensland",
    ("QLD", "Mount Isa, Cloncurry"): "North West Qld, North West Queensland",
    ("QLD", "Mount Isa, Cloncurry, Longreach, Charleville, Roma"): "Western Qld, Western Queensland",
    ("QLD", "Cairns"): "Portsmith",
    ("QLD", "Cairns, Innisfail, Mareeba, Atherton, Cooktown, Weipa, Thursday Island"): "Far North Qld, Far North Queensland",
    ("QLD", "Weipa, Cooktown"): "Cape York",
    ("QLD", "Thursday Island"): "Torres Strait",
    ("WA", "Perth"): "Perth Airport, Welshpool",
    ("WA", "Balcatta"): "Malaga, Wangara",
    ("WA", "Rockingham"): "Henderson, Kwinana Beach, Naval Base",
    ("WA", "Bunbury, Busselton, Margaret River, Manjimup, Collie"): "South West WA, South West Western Australia",
    ("WA", "Albany, Katanning"): "Great Southern",
    ("WA", "Northam, Merredin, Narrogin"): "Wheatbelt",
    ("WA", "Kalgoorlie"): "Kalgoorlie-Boulder, West Kalgoorlie",
    ("WA", "Collie"): "Worsley",
    ("WA", "Mandurah"): "Peel",
    ("WA", "Kalgoorlie, Esperance"): "Goldfields, Goldfields-Esperance",
    ("WA", "Geraldton"): "Mid West WA",
    ("WA", "Carnarvon, Exmouth"): "Gascoyne",
    ("WA", "Karratha, Port Hedland, Newman, Tom Price"): "Pilbara",
    ("WA", "Broome, Derby, Kununurra"): "Kimberley, The Kimberley",
    ("SA", "Adelaide"): "Adelaide Airport, Export Park, Gillman, Regency Park, Tonsley, Wingfield",
    ("SA", "Elizabeth"): "Edinburgh, Edinburgh Parks",
    ("SA", "Mawson Lakes"): "Parafield, Technology Park",
    ("SA", "Christie Downs"): "Lonsdale, Noarlunga",
    ("SA", "Nuriootpa"): "Barossa, Barossa Valley",
    ("SA", "Victor Harbor, Goolwa, Strathalbyn"): "Fleurieu Peninsula",
    ("SA", "Kingscote"): "Kangaroo Island",
    ("SA", "Clare"): "Clare Valley",
    ("SA", "Kadina, Moonta, Maitland"): "Yorke Peninsula",
    ("SA", "Port Pirie, Kadina, Clare, Peterborough, Maitland"): "Yorke and Mid North",
    ("SA", "Mount Gambier, Naracoorte, Millicent, Bordertown"): "Limestone Coast, South East SA",
    ("SA", "Berri, Renmark, Loxton, Waikerie"): "Riverland",
    ("SA", "Murray Bridge, Mannum"): "Murraylands",
    ("SA", "Murray Bridge, Mannum, Berri, Renmark, Loxton, Waikerie"): "Murray and Mallee",
    ("SA", "Port Lincoln, Whyalla, Ceduna"): "Eyre Peninsula, Eyre and Western",
    ("SA", "Port Augusta, Roxby Downs, Coober Pedy"): "Far North SA",
    ("SA", "Roxby Downs"): "Olympic Dam",
    ("TAS", "Hobart, Kingston, Sorell, Huonville, New Norfolk"): "Southern Tasmania",
    ("TAS", "Launceston, George Town, Scottsdale, Deloraine"): "Northern Tasmania",
    ("TAS", "Burnie, Devonport, Ulverstone, Wynyard, Smithton"): "North West Tasmania",
    ("TAS", "George Town"): "Bell Bay",
    ("TAS", "Burnie"): "North West Regional Hospital",
    ("TAS", "Latrobe"): "Mersey Community Hospital",
    ("TAS", "Huonville"): "Huon Valley",
    ("TAS", "New Norfolk"): "Derwent Valley",
    ("TAS", "Oatlands"): "Midlands Multi Purpose Center, Midlands Multi Purpose Health Centre",
    ("TAS", "Currie"): "King Island",
    ("ACT", "Canberra"): "Canberra Airport, Fyshwick, Majura, Mitchell, Woden",
    ("NT", "Darwin"): "East Arm",
    ("NT", "Darwin, Katherine"): "Northern Australia, Top End",
    ("NT", "Nhulunbuy"): "Arnhem Land, East Arnhem, Gove",
    ("NT", "Tennant Creek"): "Barkly Region",
    ("NT", "Alice Springs"): "Central Australia",
}
# Places without a town of 500 people nearby.
REMOTE = [
    ("Flinders Island", "TAS", -40.121, 148.016, 0), ("Port Arthur", "TAS", -43.147, 147.851, 0),
    ("Kambalda", "WA", -31.204, 121.665, 0), ("Moomba", "SA", -28.111, 140.202, 0),
]

towns = [
    (city["name"], STATES[city["admin1code"]], round(city["latitude"], 3), round(city["longitude"], 3), city["population"])
    for city in GeonamesCache(min_city_population=500).get_cities().values()
    if city["countrycode"] == "AU"
]
largest = {}
for name, state, latitude, longitude, population in sorted(towns, key=lambda town: town[4]):
    largest[state, name] = latitude, longitude
known = {(name, state) for name, state, *_ in towns}
places = [town for town in towns if town[4] < 5000] + REMOTE
for (state, main_towns), names in AREAS.items():
    for name in names.split(", "):
        assert (name, state) not in known, name
        places.extend((name, state, *largest[state, town], 0) for town in main_towns.split(", "))

target = Path(__file__).resolve().parents[1] / "app" / "australian_places.json"
target.write_text("[\n" + ",\n".join(json.dumps(place, ensure_ascii=False) for place in sorted(places)) + "\n]\n", encoding="utf-8")
print(f"{len(places):,} places")

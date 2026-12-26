"""Step 1. Find where every block is.

The sales files give a street NAME ("ANG MO KIO AVE 3"). The official map gives a street CODE ("ANA05P").
No public table links the two, so this script works it out. A name and a code belong together when:
  1. the map has all of the street's block numbers under that code,
  2. the first two letters agree, and
  3. the code sits in the right town.
Every street is matched to a different code, choosing the set of pairs that scores best overall.
"""
import json
import re
import numpy as np
import pandas as pd
from scipy.optimize import linear_sum_assignment

KM_LAT, KM_LON = 110.57, 111.29          # kilometres in one degree, near Singapore
FULL_WORD = {"BT": "BUKIT", "TG": "TANJONG", "UPP": "UPPER", "C'WEALTH": "COMMONWEALTH"}


def first_letters(street):
    """First two letters of the main word. "LOR 1 TOA PAYOH" gives "TO"."""
    words = street.split()
    if words[0] in ("LOR", "JLN", "KG"):
        words = words[1:]
        if re.fullmatch(r"\d+A?", words[0]):
            words = words[1:]
    word = FULL_WORD.get(words[0], words[0])
    return re.sub("[^A-Z]", "", word)[:2]


def centre(ring):
    """Middle point of a building outline."""
    p = np.array([q[:2] for q in ring], dtype=float)
    shift = p.mean(0)
    x, y = (p - shift).T
    cross = x[:-1] * y[1:] - x[1:] * y[:-1]
    area = cross.sum() / 2
    return (shift[1] + ((y[:-1] + y[1:]) * cross).sum() / (6 * area),
            shift[0] + ((x[:-1] + x[1:]) * cross).sum() / (6 * area))


def read_buildings(path):
    rows = []
    for f in json.load(open(path))["features"]:
        shape, info = f["geometry"], f["properties"]
        ring = shape["coordinates"][0] if shape["type"] == "Polygon" else max((p[0] for p in shape["coordinates"]), key=len)
        lat, lon = centre(ring)
        rows.append((str(info["BLK_NO"]).strip(), info["ST_COD"], lat, lon))
    return pd.DataFrame(rows, columns=["block", "code", "lat", "lon"])


def match_streets(sales_blocks, buildings):
    """sales_blocks: one row per town, street_name, block."""
    wanted = sales_blocks.groupby("street_name").block.agg(set)
    town = sales_blocks.groupby("street_name").town.first()
    on_map = buildings.groupby("code").block.agg(set)
    where = buildings.groupby("code")[["lat", "lon"]].median()
    names, codes = list(wanted.index), list(on_map.index)

    shared = np.array([[len(wanted[n] & on_map[c]) for c in codes] for n in names], dtype=float)
    share_of_street = shared / np.array([len(wanted[n]) for n in names])[:, None]
    share_of_code = shared / np.array([len(on_map[c]) for c in codes])[None, :]
    letters = np.array([[c[:2] == first_letters(n) for c in codes] for n in names])

    # Round 1 uses block numbers only, just to learn roughly where each town is.
    score = share_of_street + 0.3 * share_of_code
    r, c = linear_sum_assignment(-score)
    rough = pd.DataFrame({"town": town[names].values[r], "lat": where.lat.values[c], "lon": where.lon.values[c]})
    town_centre = rough.groupby("town")[["lat", "lon"]].median()

    # Round 2 adds the letters, and takes points off for being far from the town.
    t = town_centre.loc[town[names].values]
    far = np.hypot((where.lat.values - t.lat.values[:, None]) * KM_LAT, (where.lon.values - t.lon.values[:, None]) * KM_LON)
    score = np.where(shared > 0, score + 0.5 * letters - 0.08 * np.maximum(0, far - 2), 0)
    r, c = linear_sum_assignment(-score)
    return pd.DataFrame({"street_name": np.array(names)[r], "code": np.array(codes)[c],
                         "blocks": [len(wanted[names[i]]) for i in r], "share_found": share_of_street[r, c],
                         "letters_agree": letters[r, c], "km_from_town": far[r, c]})


def locate(recent_sales, all_sales, geojson):
    buildings = read_buildings(geojson)
    streets = match_streets(recent_sales[["town", "street_name", "block"]].drop_duplicates(), buildings)
    blocks = all_sales[["street_name", "block"]].drop_duplicates().merge(streets[["street_name", "code"]], how="left")
    blocks = blocks.merge(buildings.drop_duplicates(["code", "block"]), on=["code", "block"], how="left")
    return blocks.drop(columns="code").round(6), streets

"""Step 2. Turn about half a million sales into one fair price line per neighbourhood.

Run from the project folder:  python src/build_index.py
It needs the raw files in raw/ (see README). It writes data/block_locations.csv and data/neighbourhood_index.csv.
"""
import duckdb
import numpy as np
import pandas as pd
from locate_blocks import locate, KM_LAT, KM_LON

START, PERIODS = 2006, 42                # half-years from the first half of 2006 to the second half of 2026
WALK = 0.6                               # "near" means within 600 metres of a station exit, in a straight line
HAD_STATION = 0.8                        # a flat within 800 metres of an older station already had one

PLACES = {  # new stations that gave flats their first nearby station
    "Woodlands": ["WOODLANDS NORTH", "WOODLANDS SOUTH"],
    "Ang Mo Kio": ["MAYFLOWER", "LENTOR"],
    "Bishan and Thomson": ["BRIGHT HILL", "UPPER THOMSON"],
    "Marine Parade": ["MARINE PARADE", "MARINE TERRACE"],
}


def km(lat1, lon1, lat2, lon2):
    return np.hypot((lat1 - lat2) * KM_LAT, (lon1 - lon2) * KM_LON)


def nearest(blocks, exits):
    return km(blocks.lat.values[:, None], blocks.lon.values[:, None], exits.lat.values, exits.lon.values).min(1)


def number(*columns):
    """Give each group a number: 0, 1, 2 ..."""
    return pd.factorize(pd.MultiIndex.from_arrays(columns) if len(columns) > 1 else columns[0])[0]


def take_out_averages(values, groups, tolerance=1e-7):
    """Remove the average of every group, again and again, until nothing is left to remove.
    This gives the same answer as a regression with thousands of yes/no columns, but fast."""
    v = values.copy()
    sizes = [np.bincount(g) for g in groups]
    for _ in range(3000):
        biggest = 0
        for g, n in zip(groups, sizes):
            mean = np.bincount(g, v) / n
            v -= mean[g]
            biggest = max(biggest, np.abs(mean).max())
        if biggest < tolerance:
            break
    return v


def adjust_prices(s):
    """What is left of each price after size, floor, flat type, lease age, block and month are accounted for."""
    groups = [number(s.block_id), number(s.year * 12 + s.month), number(s.flat_type, s.year),
              number(s.lease_start // 10, s.year), number(s.floor_level, s.year)]
    price = take_out_averages(np.log(s.price.values), groups)
    size = take_out_averages(s.floor_area_sqm.values, groups)
    return price - size * (price @ size) / (size @ size)


def price_line(s):
    """One neighbourhood's price level in each half-year, comparing each block only with itself."""
    n, half, block = len(s), s.half.values, number(s.block_id)
    size = np.bincount(block)
    y = s.left_over.values - (np.bincount(block, s.left_over.values) / size)[block]
    X = np.zeros((n, PERIODS))
    X[np.arange(n), half] = 1
    X -= np.stack([np.bincount(block, X[:, j]) / size for j in range(PERIODS)], 1)[block]
    line = np.linalg.pinv(X.T @ X, rcond=1e-8) @ X.T @ y
    sales = np.bincount(half, minlength=PERIODS)
    return line - np.average(line, weights=np.maximum(sales, 1e-9)), sales


def main():
    db = duckdb.connect()
    db.execute(open("sql/combine_sales.sql").read())
    sales = db.execute("SELECT * FROM sales ORDER BY year, month, town, street_name, block").df()
    print(f"{len(sales):,} sales from {sales.year.min()} to {sales.year.max()}")

    locations, streets = locate(sales[sales.year >= 2017], sales, "raw/HDBExistingBuilding.geojson")
    found = locations.dropna()
    found.to_csv("data/block_locations.csv", index=False)
    print(f"{len(streets)} streets matched; {len(found):,} of {len(locations):,} blocks located (the rest no longer exist)")

    s = sales[sales.year >= START].merge(found, on=["street_name", "block"])
    print(f"{len(s):,} located sales from {START} on, {len(s) / (sales.year >= START).sum():.1%} of all")
    s["half"] = (s.year - START) * 2 + (s.month > 6)
    s["block_id"] = number(s.street_name, s.block)
    s["left_over"] = adjust_prices(s)

    stations = pd.read_csv("data/stations.csv")
    b = s.groupby(["lat", "lon"], as_index=False).agg(town=("town", "first"), n=("price", "size"))
    for group in ("older", "new_other_line", "new_this_line"):
        b[group] = nearest(b, stations[stations.group == group])
    s = s.merge(b[["lat", "lon"]].assign(place_id=b.index), on=["lat", "lon"])

    out = []

    def add(name, kind, chosen):
        q = s[s.place_id.isin(b.index[chosen])]
        line, count = price_line(q)
        blocks = q.block_id.nunique()
        if kind != "new station" and (blocks < 10 or count.min() < 8):
            return False
        out.append(pd.DataFrame({"neighbourhood": name, "kind": kind, "lat": b.lat[chosen].mean(), "lon": b.lon[chosen].mean(),
                                 "blocks": blocks, "half": range(PERIODS), "sales": count, "price_line": line}))
        return True

    for name, names in PLACES.items():
        e = stations[stations.station.isin(names)]
        add(name, "new station", (nearest(b, e) <= WALK) & (b.older > HAD_STATION) & (b.new_other_line > HAD_STATION))

    # Comparison neighbourhoods: same-size circles where train access did not change at all from 2006 to 2026.
    centres = []
    for kind, far in (("never had a station", True), ("always had a station", False)):
        same = (b.older > HAD_STATION) if far else True
        usable = same & (b.new_other_line > HAD_STATION) & (b.new_this_line > 1)
        start = b[(b.older > HAD_STATION if far else b.older <= HAD_STATION) & (b.new_other_line > 1) & (b.new_this_line > 1.2)].copy()
        start["around"] = [b.n[usable & (km(b.lat, b.lon, p.lat, p.lon) <= WALK)].sum() for p in start.itertuples()]
        for p in start.sort_values("around", ascending=False).itertuples():       # busiest first, at least 1 km apart
            if all(km(p.lat, p.lon, *c) >= 1 for c in centres):
                if add(f"{p.town.title()} {len(centres) + 1}", kind, usable & (km(b.lat, b.lon, p.lat, p.lon) <= WALK)):
                    centres.append((p.lat, p.lon))

    table = pd.concat(out, ignore_index=True)
    table.round({"lat": 5, "lon": 5, "price_line": 6}).to_csv("data/neighbourhood_index.csv", index=False)
    print(table.groupby("kind").agg(neighbourhoods=("neighbourhood", "nunique"), sales=("sales", "sum")))
    s.drop(columns=["block_id"]).to_parquet("raw/adjusted_sales.parquet")


if __name__ == "__main__":
    main()

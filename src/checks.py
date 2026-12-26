"""Step 4. Try to break the result.

Run after build_index.py (checks 1 and 2 need the sales it saves). Writes small tables to data/.
  1. simple_test   : the usual before-and-after comparison, tried on places where nothing opened
  2. distance      : is the effect strongest closest to the station?
  3. methods       : which method is fooled least by fake stations?
  4. other_choices : does the answer survive different settings?
  5. fake_date     : does the method "find" something two years before the announcement?
"""
import numpy as np
import pandas as pd
import build_index as bi
import compare as cp


def before_after(s, near, opened):
    """Usual method: did near flats rise more than flats 1 to 3 km away? Returns the effect and its usual margin of error."""
    t = s.year.values * 12 + s.month.values
    keep = t != opened
    s, near, t = s[keep], near[keep], t[keep]
    after = t > opened
    if s.block_id[near].nunique() < 10 or min((near & ~after).sum(), (near & after).sum()) < 60 or s.block_id[~near].nunique() < 50:
        return None
    groups = [bi.number(s.block_id), bi.number(t), bi.number(s.flat_type, s.year)]
    clean = lambda v: bi.take_out_averages(np.asarray(v, float), groups, 1e-6)
    y, X = clean(np.log(s.price)), np.column_stack([clean(near & after), clean(s.floor_area_sqm), clean(s.floor_level)])
    inv = np.linalg.inv(X.T @ X)
    b = inv @ X.T @ y
    block = groups[0]
    score = np.zeros((block.max() + 1, 3))
    np.add.at(score, block, X * (y - X @ b)[:, None])     # sales in the same block are not independent, so add them up by block
    n = len(score)
    return b[0], np.sqrt((inv @ score.T @ score @ inv)[0, 0] * n / (n - 1))


def simple_test(s, stations):
    s = s[s.year >= 2017].reset_index(drop=True)
    quiet = (s.new_this_line > 1) & (s.new_other_line > 1)
    rows = []
    for name, stops in bi.PLACES.items():
        d = bi.nearest(s, stations[stations.station.isin(stops)])
        near = (d <= bi.WALK) & (s.older > bi.HAD_STATION) & (s.new_other_line > bi.HAD_STATION)
        far = (d > 1) & (d <= 3) & quiet
        year, month = map(int, cp.EVENTS[name][1].split("-")[:2])
        q = s[near | far]
        rows.append((name, "real", name, *before_after(q, near[near | far].values, year * 12 + month)))
    s = s[quiet].reset_index(drop=True)
    centres = s[(s.older > bi.HAD_STATION) & (s.new_this_line > 1.6) & (s.new_other_line > 1.6)].drop_duplicates(["lat", "lon"])
    square = (centres.lat * bi.KM_LAT / 0.4).astype(int).astype(str) + "_" + (centres.lon * bi.KM_LON / 0.4).astype(int).astype(str)
    centres = centres[~square.sample(frac=1, random_state=2027).duplicated().reindex(centres.index)]     # one per 400 m square
    for p in centres.itertuples():
        d = bi.km(s.lat.values, s.lon.values, p.lat, p.lon)
        near = (d <= bi.WALK) & (s.older.values > bi.HAD_STATION)
        both = near | ((d > 1) & (d <= 3))
        for name in ("Woodlands", "Ang Mo Kio", "Marine Parade"):
            year, month = map(int, cp.EVENTS[name][1].split("-")[:2])
            r = before_after(s[both], near[both], year * 12 + month)
            if r:
                rows.append((f"{p.lat:.5f},{p.lon:.5f}", "fake", name, *r))
    t = pd.DataFrame(rows, columns=["place", "kind", "opening_date_of", "effect", "margin"])
    t["looks_real"] = t.effect.abs() > 1.96 * t.margin
    return t


def distance(s, stations):
    b = s.groupby(["lat", "lon"], as_index=False)[["older", "new_other_line", "new_this_line"]].first()
    s = s.merge(b[["lat", "lon"]].assign(row=b.index), on=["lat", "lon"])
    study, rows = cp.Study(), []
    for name, stops in bi.PLACES.items():
        d = bi.nearest(b, stations[stations.station.isin(stops)])
        for low, high in ((0, .35), (.35, .6), (.6, 1), (1, 1.5)):
            ring = (d > low) & (d <= high) & (b.older > bi.HAD_STATION) & (b.new_other_line > bi.HAD_STATION)
            ring &= b.new_this_line >= d - 1e-9          # leave out blocks that are closer to a different new station
            if ring.sum() < 10:
                continue
            q = s[s.row.isin(b.index[ring])]
            line, sales = bi.price_line(q)
            i = study.names.index(name)
            study.line[i], study.sales[i] = np.where(sales > 0, line, 0), sales
            rows.append((name, f"{int(low * 1000)} to {int(high * 1000)} m", int(ring.sum()), int(sales.sum()), *(np.expm1(v) * 100 for v in study.effects(name, *cp.EVENTS[name]).values())))
    return pd.DataFrame(rows, columns=["place", "distance", "blocks", "sales", *cp.QUESTIONS])


SETTINGS = {
    "Main: mix of places": {},
    "Mix, spread wider (penalty 1)": {"penalty": 1},
    "Mix, spread wider still (penalty 5)": {"penalty": 5},
    "Plain average of all places": {"method": "average"},
    "Five nearest places": {"method": "nearest five"},
    "Mix, only places that never had a station": {"pool": ("never had a station",)},
    "Mix, only places that always had a station": {"pool": ("always had a station",)},
}


def other_choices():
    fooled_rows, rows = [], []
    for label, setting in SETTINGS.items():
        study = cp.Study(**setting)
        t, fake = study.run()
        fooled_rows.append((label, *(np.sqrt(np.mean(np.concatenate([f[q].values for f in fake.values()]) ** 2)) * 100 for q in cp.QUESTIONS)))
        rows.append(t.assign(setting=label))
    # leave out one place at a time
    t, fake = cp.Study().run()
    rng, wide = np.random.default_rng(3), np.log1p(t.pivot(index="place", columns="question", values="effect") / 100)
    left = []
    for out in cp.EVENTS:
        keep = [n for n in cp.EVENTS if n != out]
        picks = np.array([rng.choice(37, 3, replace=False) for _ in range(20000)])
        for q in cp.QUESTIONS:
            f = np.mean([fake[n][q].values[picks[:, k]] for k, n in enumerate(keep)], axis=0)
            m = wide.loc[keep, q].mean()
            left.append((out, q, np.expm1(m) * 100, (np.abs(f) >= abs(m)).mean()))
    return (pd.DataFrame(fooled_rows, columns=["setting", *cp.QUESTIONS]), pd.concat(rows),
            pd.DataFrame(left, columns=["left_out", "question", "effect", "chance"]))


def fake_date():
    """Build each twin from 2006 to 2009 only, then look at 2010 up to the real announcement. It should find nothing."""
    study, rows = cp.Study(), []
    for n, (announced, _) in cp.EVENTS.items():
        a = cp.half_year(announced)
        def move(name):
            g, _ = study.gap(name, 8)
            return np.average(g[8:a], weights=study.sales[study.names.index(name), 8:a])
        r, f = move(n), np.array([move(k) for k in study.fakes])
        rows.append((n, np.expm1(r) * 100, (1 + (np.abs(f) >= abs(r)).sum()) / (1 + len(f))))
    return pd.DataFrame(rows, columns=["place", "effect", "chance"])


def main():
    s = pd.read_parquet("raw/adjusted_sales.parquet")
    stations = pd.read_csv("data/stations.csv")
    b = s.drop_duplicates(["lat", "lon"])[["lat", "lon"]].copy()
    for g in ("older", "new_other_line", "new_this_line"):
        b[g] = bi.nearest(b, stations[stations.group == g])
    s = s.merge(b, on=["lat", "lon"])
    s["block_id"] = bi.number(s.street_name, s.block)
    d = distance(s, stations)
    d.round(2).to_csv("data/check_distance.csv", index=False)
    print(d.round(1).to_string(index=False))
    f, o, l = other_choices()
    f.round(2).to_csv("data/check_methods.csv", index=False)
    o.round(4).to_csv("data/check_other_choices.csv", index=False)
    l.round(4).to_csv("data/check_leave_one_out.csv", index=False)
    print(f.round(2).to_string(index=False), "\n", l.round(3).to_string(index=False))
    k = fake_date()
    k.round(3).to_csv("data/check_fake_date.csv", index=False)
    print(k.round(2).to_string(index=False))
    t = simple_test(s, stations)
    t.round(5).to_csv("data/check_simple_test.csv", index=False)
    print(t[t.kind == "real"].round(4).to_string(index=False))
    z = t[t.kind == "fake"]
    print(f"{z.place.nunique()} fake spots, {len(z)} tests, {z.looks_real.mean():.0%} look real; average {z.effect.mean():.2%}")


if __name__ == "__main__":
    main()

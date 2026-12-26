# Did a new train line raise home prices in Singapore?

**Yes on average, but years before the trains came.** Prices of public housing flats near the new Thomson-East Coast Line stations pulled ahead by about **5%** between the announcement and the opening. Once the trains were running, there was no clear extra jump.

**[Open the interactive page](https://derrickk7.github.io/new-train-line-home-prices/)** or read the [step-by-step notebook](analysis.ipynb).

![Four small charts. In each one, the price gap near the new stations is flat until the announcement and then rises, compared with 37 fake stations](charts/four_places.png)

## What this means

- **If you plan to buy near a future station:** in these four areas, most of the average rise came before opening. Waiting for opening day may mean paying more. It isn't guaranteed: Marine Parade gained, then lost it again.
- **If you want to measure what a new station does:** start counting from the announcement. Starting from opening day misses most of the change.
- **If you use before-and-after comparisons at work:** try the same test where nothing happened first. If it still "finds" something, don't trust it yet.

## Why this is harder than it looks

The usual method compares flats near a new station with flats a little further away, before and after it opens. I tried it first, and it reported "clear" effects in all four areas.

Then I ran the same method in 204 places where **no station opened**. It still reported a "clear" effect in **64%** of the 583 tests. A good method should do that about 5% of the time.

![Bar chart of the effects found by the usual method in places where nothing opened](charts/simple_method_fooled.png)

So I used a different method, and judged every result against these fake stations.

## What I found

| Average of four areas | Change in price | Where 90% of fake stations landed |
|---|---|---|
| Announcement to opening | **+4.9%** | -2.2% to +1.9% |
| Extra change after opening | +2.3% | -1.6% to +2.1% |
| Announcement to today | **+7.1%** | -2.7% to +3.2% |

- **The average rise after the announcement is hard to explain by luck.** Fewer than 1 in 1,000 random sets of four fakes matched it. It stays if any one area is left out, though without Bishan and Thomson it is smaller, about 3%.
- **The effect of the opening itself is not settled.** The average is right at the edge of luck, and one reasonable setting makes it vanish.
- **Areas differ a lot.** Marine Parade gained until 2019 and then lost it. I do not know why.

<details>
<summary><b>See the results for each area</b></summary>

| Area | Announcement to opening | Extra change after opening | Announcement to today |
|---|---|---|---|
| **Average of four** | **+4.9%** (fakes: -2.2% to +1.9%) | +2.3% (fakes: -1.6% to +2.1%) | **+7.1%** (fakes: -2.7% to +3.2%) |
| Woodlands | +4.4% (-3.5% to +3.5%) | +5.1% (-3.0% to +4.3%) | +7.3% (-5.1% to +4.8%) |
| Ang Mo Kio | +2.7% (-3.6% to +3.7%) | +1.5% (-3.7% to +4.1%) | +4.0% (-5.7% to +5.5%) |
| Bishan and Thomson | +10.7% (-3.6% to +3.7%) | +3.9% (-3.7% to +4.1%) | +19.6% (-5.7% to +5.5%) |
| Marine Parade | +2.2% (-3.5% to +4.6%) | -1.2% (-2.8% to +3.0%) | -1.6% (-5.9% to +6.0%) |

The brackets show where 90% of the fake stations landed.

</details>

## How it works

1. **Combine the data.** Five official files, 993,897 flat sales from 1990 to 2026, joined with SQL (`sql/combine_sales.sql`).
2. **Find every block on the map.** Sales use street names, but the official map uses street codes, and I found no public table that links them. I matched all 581 streets by comparing block numbers, letters and town (`src/locate_blocks.py`).
3. **Make prices fair to compare.** Take out the effect of size, floor, flat type, lease age, block and month (`src/build_index.py`).
4. **Build a twin for each area.** Mix other neighbourhoods until the mix moved the same way before the announcement. The gap after that is the effect. This is called **synthetic control** (`src/compare.py`).
5. **Compare with 37 fake stations**, places where train access never changed.

I picked the main method by checking which one was fooled least by fake stations, before looking at its results for the real ones.

## Checks

| Check | Result |
|---|---|
| Seven different settings | The rise after the announcement is 3.4% to 5.4% in all of them |
| Leave out one area at a time | Still 3.1% to 5.9% |
| Pretend the announcement came in 2010 | Finds nothing, as it should |
| Is it stronger closer to the station? | Yes in the three areas where I could test it. In Ang Mo Kio it is 4.3% within 350 m and 0.7% from 350 to 600 m |

The tables are in `data/check_*.csv` and the code is in `src/checks.py`.

## Limits

- Only four areas had enough sales and no earlier station nearby. One unusual area can move the average.
- Something else may have changed in the same places. For example, Bright Hill was named as a stop on a second new line, the Cross Island Line, in January 2019.
- The first idea of the line was public in January 2008. I count from the announcement of station locations (29 August 2012 and 15 August 2014), so any earlier rise is missed.
- Distances are straight lines. Only resale public housing is covered.
- The distance check leaves out rings with fewer than 10 blocks and blocks closer to a different new station. I added the second rule after seeing that some rings overlapped.

## Run it yourself

The main result needs only the small tables in `data/`:

```bash
pip install -r requirements.txt
python src/compare.py
```

To rebuild everything from the start, download two datasets from data.gov.sg into a folder called `raw/`: [Resale Flat Prices](https://data.gov.sg/collections/189/view) (all five files) and [HDB Existing Building](https://data.gov.sg/datasets/d_16b157c52ed637edd6ba1232e026258d/view), saved as `HDBExistingBuilding.geojson`. Then run:

```bash
python src/build_index.py
python src/checks.py
python src/charts.py
```

Station exits come from [LTA MRT Station Exit](https://data.gov.sg/datasets/d_b39d3a0871985372d7e1637193335da5/view), rounded to about 11 metres, in `data/stations.csv`. I grouped the stations by opening date myself.

## Sources

- Announcement of station locations: [Thomson Line, 2012](https://sla.gov.sg/articles/press-releases/2012/22-stations-for-30-km-thomson-line) and [eastern part, 2014](https://sla.gov.sg/articles/highlights/2014/thomson-east-coast-line-new-mrt-links-in-the-east)
- [Opening dates, Land Transport Authority](https://www.lta.gov.sg/content/ltagov/en/upcoming_projects/rail_expansion/thomson_east_coast_line.html)
- [First plan for the line, January 2008](https://www.nas.gov.sg/archivesonline/data/pdfdoc/20080125985.htm)
- [Cross Island Line stop at Bright Hill, January 2019](https://www.lta.gov.sg/content/ltagov/en/newsroom/2019/1/2/joint-news-release-by-the-land-transport-authority-lta-sla---cross-island-line-1-new-links-by-2029.html)

Contains information from HDB Resale Flat Prices, HDB Existing Building and LTA MRT Station Exit, accessed on 26 and 27 December 2026 from data.gov.sg, made available under the terms of the [Open Data Licence version 1.0](https://data.gov.sg/open-data-licence).

Made by Derrick Harlison Yeo, Business Analytics student at the National University of Singapore. Built with Claude, an artificial intelligence assistant.

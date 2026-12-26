"""Step 5. Draw the charts, and save the numbers that the web page uses."""
import json
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import compare as cp

LINE, INK, SOFT, FAKE = "#9D5B25", "#1c1c1c", "#666666", "#c9ccd1"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "text.color": INK, "axes.labelcolor": SOFT, "xtick.color": SOFT,
                     "ytick.color": SOFT, "axes.edgecolor": "#d9d9d9", "axes.spines.top": False, "axes.spines.right": False, "savefig.dpi": 170})
YEARS = cp.START + np.arange(cp.PERIODS) / 2 + 0.25


def when(date):
    y, m, d = map(int, date.split("-"))
    return y + (m - 1) / 12 + d / 365


def smooth(g):
    """Average each half-year with the one before it, so small samples jump about less. For drawing only."""
    return np.r_[g[0], (g[1:] + g[:-1]) / 2]


def main():
    study = cp.Study()
    table, _ = study.run()
    table.round(4).to_csv("data/results.csv", index=False)
    page = {"years": YEARS.tolist(), "places": {}, "results": table.round(3).to_dict("records")}

    fig, axes = plt.subplots(2, 2, figsize=(10, 7), sharex=True, sharey=True)
    for ax, (name, (announced, opened)) in zip(axes.flat, cp.EVENTS.items()):
        a = cp.half_year(announced)
        pc = lambda n: np.expm1(study.gap(n, a)[0]) * 100
        fakes = np.array([pc(f) for f in study.fakes])
        real, mix = pc(name), study.gap(name, a)[1]
        low, high = np.percentile([smooth(f) for f in fakes], [5, 95], axis=0)
        for f in fakes:
            ax.plot(YEARS, smooth(f), color=FAKE, lw=0.7, alpha=0.8, zorder=1)
        ax.axhline(0, color="#999999", lw=0.8, zorder=2)
        ax.plot(YEARS, smooth(real), color=LINE, lw=2.4, zorder=4, solid_capstyle="round")
        for d, word in ((announced, "announced"), (opened, "opened")):
            ax.axvline(when(d), color=SOFT, lw=1.2, ls=(0, (5, 3)), zorder=3)
            ax.text(when(d) - 0.2, 24.5, word, ha="right", va="top", color=SOFT, fontsize=9)
        ax.set_title(name, loc="left", fontweight="bold", fontsize=11)
        ax.set_ylim(-15, 25)
        ax.set_xlim(2006, 2027)
        ax.set_xticks([2006, 2010, 2014, 2018, 2022, 2026])
        ax.yaxis.set_major_formatter(lambda v, _: f"{v:+.0f}%" if v else "0%")
        ax.grid(axis="y", color="#eeeeee", lw=0.8)
        ax.set_axisbelow(True)
        i = study.names.index(name)
        page["places"][name] = {"announced": when(announced), "opened": when(opened), "real": real.round(2).tolist(), "fakes": fakes.round(1).tolist(),
                                "low": low.round(2).tolist(), "high": high.round(2).tolist(), "sales": int(study.sales[i].sum()), "blocks": int(study.info.blocks.iloc[i]),
                                "mix": [[k, round(v, 3)] for k, v in mix.items() if v > 0.03], "lat": study.info.lat.iloc[i], "lon": study.info.lon.iloc[i]}
    fig.suptitle("Prices near the new stations pulled ahead years before the trains came", x=0.01, ha="left", fontweight="bold", fontsize=13)
    fig.text(0.01, 0.927, "Price gap between each new-station area and its twin, a mix of similar places", color=SOFT, fontsize=9.5)
    fig.legend(handles=[plt.Line2D([], [], color=LINE, lw=2.4, label="Near a new station"), plt.Line2D([], [], color=FAKE, lw=1.5, label="37 fake stations, where nothing opened")],
               loc="upper right", bbox_to_anchor=(0.995, 0.955), ncol=2, columnspacing=1.2, handlelength=1.4, frameon=False, fontsize=9)
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    fig.savefig("charts/four_places.png")

    fig, axes = plt.subplots(1, 3, figsize=(11, 3.6), sharey=True, sharex=True)
    order = ["Average of four", *cp.EVENTS]
    for ax, (q, title) in zip(axes, cp.QUESTIONS.items()):
        t = table[table.question == q].set_index("place").loc[order[::-1]]
        y = np.arange(5)
        ax.hlines(y, t.fake_low, t.fake_high, color=FAKE, lw=11, zorder=1)
        ax.axvline(0, color="#999999", lw=0.8, zorder=2)
        ax.scatter(t.effect, y, s=75, color=LINE, edgecolor="white", linewidth=1.8, zorder=3)
        for k, v in zip(y, t.effect):
            ax.text(v, k + 0.27, f"{v:+.1f}%", ha="center", fontsize=9)
        ax.set_yticks(y, t.index)
        if ax is axes[0]:
            ax.get_yticklabels()[-1].set_fontweight("bold")
        ax.tick_params(axis="y", length=0, labelcolor=INK)
        ax.set_title(title, loc="left", fontsize=10)
        ax.set_ylim(-0.6, 4.8)
        ax.xaxis.set_major_formatter(lambda v, _: f"{v:+.0f}%" if v else "0%")
        ax.spines["left"].set_visible(False)
    fig.suptitle("The clear rise came between the announcement and the opening", x=0.01, ha="left", fontweight="bold", fontsize=13)
    fig.text(0.01, 0.86, "Dot: change in price near the new stations. Grey bar: where 90% of the fake stations landed. A dot inside its bar could be luck.", color=SOFT, fontsize=9.5)
    fig.tight_layout(rect=(0, 0, 1, 0.92))
    fig.savefig("charts/results.png")

    s = pd.read_csv("data/check_simple_test.csv")
    f = s[s.kind == "fake"]
    share = f.looks_real.mean()
    fig, ax = plt.subplots(figsize=(8, 3.8))
    bins = np.arange(-8, 8.5, 0.5)
    ax.hist([f.effect[~f.looks_real] * 100, f.effect[f.looks_real] * 100], bins=bins, stacked=True, color=[FAKE, LINE], edgecolor="white", linewidth=1.5, label=["Correctly found nothing", 'Wrongly found a "real" effect'])
    ax.axvline(0, color="#999999", lw=0.8)
    ax.legend(frameon=False, loc="upper right", fontsize=9)
    ax.xaxis.set_major_formatter(lambda v, _: f"{v:+.0f}%" if v else "0%")
    ax.set_xlabel("Price effect that the simple method reports")
    ax.set_ylabel("Number of tests")
    ax.set_title(f"The usual method was fooled in {share:.0%} of {len(f)} tests where no station opened", loc="left", fontweight="bold", fontsize=12)
    fig.tight_layout()
    fig.savefig("charts/simple_method_fooled.png")
    page["simple"] = {"share": share, "tests": len(f), "spots": int(f.place.nunique()), "effects": [[round(e * 100, 2), int(k)] for e, k in zip(f.effect, f.looks_real)],
                      "real": {r.place: round(np.expm1(r.effect) * 100, 1) for r in s[s.kind == "real"].itertuples()}}
    json.dump(page, open("docs/data.json", "w"), separators=(",", ":"))


if __name__ == "__main__":
    main()

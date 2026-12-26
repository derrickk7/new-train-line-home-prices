"""Step 3. Did prices near the new stations pull ahead, and by more than luck?

Needs only data/neighbourhood_index.csv, so anyone can run it in about a minute.

The method is called "synthetic control". For each new-station neighbourhood:
  1. Mix other neighbourhoods into a "twin" whose prices moved the same way BEFORE the event.
  2. After the event, measure how far the real place moves away from its twin.
  3. Do the same for places where nothing happened ("fake stations"). If the fakes move just as far, it was luck.
"""
import numpy as np
import pandas as pd
from scipy.optimize import minimize

START, PERIODS = 2006, 42
EVENTS = {  # announced (station locations), opened
    "Woodlands": ("2012-08-29", "2020-01-31"),
    "Ang Mo Kio": ("2012-08-29", "2021-08-28"),
    "Bishan and Thomson": ("2012-08-29", "2021-08-28"),
    "Marine Parade": ("2014-08-15", "2024-06-23"),
}
QUESTIONS = {"announcement": "After the announcement, before opening",
             "opening": "Extra change after opening",
             "total": "Announcement to today"}


def half_year(date):
    return (int(date[:4]) - START) * 2 + (int(date[5:7]) > 6)


def load(path="data/neighbourhood_index.csv"):
    t = pd.read_csv(path)
    info = t.drop_duplicates("neighbourhood").set_index("neighbourhood")[["kind", "lat", "lon", "blocks"]]
    line = t.pivot(index="neighbourhood", columns="half", values="price_line").loc[info.index].values.copy()
    sales = t.pivot(index="neighbourhood", columns="half", values="sales").loc[info.index].values.copy()
    return info, line, sales


def mix_weights(target, others, penalty):
    """Shares (none below zero, adding to 1) that make the mix move like the target.
    Only the movement has to match, not the level. The penalty stops one place taking all the weight."""
    A = others - others.mean(1, keepdims=True)
    y = target - target.mean()
    G = A @ A.T + penalty * len(y) * np.diff(others, axis=1).var() * np.eye(len(A))
    g = A @ y
    fit = minimize(lambda w: w @ G @ w - 2 * w @ g, np.full(len(A), 1 / len(A)), jac=lambda w: 2 * (G @ w - g),
                   bounds=[(0, 1)] * len(A), constraints={"type": "eq", "fun": lambda w: w.sum() - 1, "jac": lambda w: np.ones(len(A))},
                   method="SLSQP", options={"maxiter": 500, "ftol": 1e-12})
    return fit.x


class Study:
    def __init__(self, path="data/neighbourhood_index.csv", method="mix", penalty=0.1, pool=("never had a station", "always had a station")):
        self.info, self.line, self.sales = load(path)
        self.names, self.kind = list(self.info.index), self.info.kind.values
        self.method, self.penalty, self.pool = method, penalty, pool
        self.fakes = [n for n, k in zip(self.names, self.kind) if k == "never had a station"]

    def gap(self, name, fit_until):
        """Real place minus its twin. The twin is built only from half-years before `fit_until`."""
        i = self.names.index(name)
        km = np.hypot((self.info.lat - self.info.lat.iloc[i]) * 110.57, (self.info.lon - self.info.lon.iloc[i]) * 111.29).values
        others = np.array([j for j in range(len(self.names)) if j != i and self.kind[j] in self.pool and km[j] > 1.2])
        if self.method == "average":
            w = np.full(len(others), 1 / len(others))
        elif self.method == "nearest five":
            others = others[np.argsort(km[others])[:5]]
            w = np.full(5, 0.2)
        else:
            w = mix_weights(self.line[i, :fit_until], self.line[others][:, :fit_until], self.penalty)
        gap = self.line[i] - w @ self.line[others]
        before = np.average(gap[:fit_until], weights=self.sales[i, :fit_until])
        return gap - before, pd.Series(w, index=[self.names[j] for j in others]).sort_values(ascending=False)

    def effects(self, name, announced, opened):
        """The half-year in which an event happens is skipped, because it is part before and part after."""
        i, a, o = self.names.index(name), half_year(announced), half_year(opened)
        mean = lambda g, periods: np.average(g[periods], weights=self.sales[i, periods])
        early, _ = self.gap(name, a)
        late, _ = self.gap(name, o)
        after = np.arange(o + 1, PERIODS)
        return {"announcement": mean(early, np.arange(a + 1, o)),
                "opening": mean(late, after) - mean(late, np.arange(o - 6, o)),     # compared with the 3 years before opening
                "total": mean(early, after)}

    def run(self, draws=20000, seed=1):
        real = pd.DataFrame({n: self.effects(n, *EVENTS[n]) for n in EVENTS}).T
        fake = {n: pd.DataFrame({f: self.effects(f, *EVENTS[n]) for f in self.fakes}).T for n in EVENTS}
        rng, rows = np.random.default_rng(seed), []
        for q in QUESTIONS:
            for n in EVENTS:
                f = fake[n][q].values
                rows.append((n, q, real.loc[n, q], np.percentile(f, 5), np.percentile(f, 95),
                             (1 + (np.abs(f) >= abs(real.loc[n, q])).sum()) / (1 + len(f))))
            # The average of the four real places is compared with the average of four random fakes.
            picks = np.array([rng.choice(len(self.fakes), 4, replace=False) for _ in range(draws)])
            f = np.mean([fake[n][q].values[picks[:, k]] for k, n in enumerate(EVENTS)], axis=0)
            m = real[q].mean()
            rows.append(("Average of four", q, m, np.percentile(f, 5), np.percentile(f, 95), (1 + (np.abs(f) >= abs(m)).sum()) / (1 + draws)))
        t = pd.DataFrame(rows, columns=["place", "question", "effect", "fake_low", "fake_high", "chance"])
        for c in ("effect", "fake_low", "fake_high"):
            t[c] = np.expm1(t[c]) * 100          # from log points to per cent
        return t, fake


def fooled(study):
    """How wrong is a method on places where the true answer is zero? Smaller is better."""
    _, fake = study.run(draws=10)
    return {q: np.sqrt(np.mean(np.concatenate([f[q].values for f in fake.values()]) ** 2)) * 100 for q in QUESTIONS}


if __name__ == "__main__":
    table, _ = Study().run()
    print(table.round(3).to_string(index=False))
    table.round(4).to_csv("data/results.csv", index=False)

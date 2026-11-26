"""
analyze.py
----------
STEP 4: Exploratory analysis + Matplotlib charts.

Run:  python src/analyze.py

Input : data/processed/covid_final.csv
Output: reports/*.png         (8 charts)
        reports/key_stats.json (numbers used in reports/insights.md)

A note on the data: since 2023 most countries report to WHO weekly, so
raw daily values are spiky ("0,0,0,0,0,0,50k"). All trend charts and peak
detection therefore use the 7-day moving average.
"""
import json

import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import pandas as pd

from config import FINAL_CSV, REPORTS_DIR
from theme import (apply_matplotlib_theme, CONTINENT_COLORS, PRIMARY,
                   PRIMARY_DARK, INK, INK_2)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def human(n: float) -> str:
    """Format big numbers for labels: 1_234_567 -> '1.2M'."""
    for div, suffix in [(1e9, "B"), (1e6, "M"), (1e3, "K")]:
        if abs(n) >= div:
            return f"{n / div:.1f}{suffix}"
    return f"{n:.0f}"


def human_axis(ax, axis: str = "y") -> None:
    """Show axis ticks as 1M / 2M instead of 1000000."""
    fmt = mticker.FuncFormatter(lambda v, _: human(v))
    (ax.yaxis if axis == "y" else ax.xaxis).set_major_formatter(fmt)


def subtitle(ax, text: str) -> None:
    """Small grey line under the title explaining the chart."""
    ax.text(0, 1.02, text, transform=ax.transAxes, color=INK_2, fontsize=9)


def save(fig, name: str, rect=None) -> None:
    path = REPORTS_DIR / name
    # rect leaves room at the top for a figure-level title/subtitle
    fig.tight_layout(rect=rect)
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    print(f"  saved {path.name}")


def find_peaks(series: pd.Series, window_days: int = 60, min_share: float = 0.15) -> pd.Series:
    """
    Very simple peak (wave) detector, no SciPy needed.

    A day is a peak if it is the highest value within +/- `window_days`
    AND at least `min_share` of the all-time maximum (ignores small bumps).
    """
    rolling_max = series.rolling(window_days * 2 + 1, center=True, min_periods=1).max()
    is_peak = (series == rolling_max) & (series >= series.max() * min_share)
    candidates = series[is_peak]

    # With weekly reporting the 7-day average stays flat for a whole week,
    # so one wave can produce several "peak" days in a row. Keep only the
    # first day of any run of candidates that are closer than `window_days`.
    peaks, last_date = {}, None
    for date, value in candidates.items():
        if last_date is None or (date - last_date).days > window_days:
            peaks[date] = value
        last_date = date
    return pd.Series(peaks, dtype=float)


# ---------------------------------------------------------------------------
# Data preparation
# ---------------------------------------------------------------------------
def load() -> pd.DataFrame:
    print(f"Loading {FINAL_CSV.name} ...")
    return pd.read_csv(FINAL_CSV, parse_dates=["date"])


def world_series(df: pd.DataFrame) -> pd.DataFrame:
    """Sum all countries per day -> global time series."""
    w = df.groupby("date").agg(
        new_cases=("daily_new_cases", "sum"),
        new_deaths=("daily_new_deaths", "sum"),
        total_cases=("total_cases", "sum"),
        total_deaths=("total_deaths", "sum"),
    )
    w["cases_7d"] = w["new_cases"].rolling(7, min_periods=1).mean()
    w["deaths_7d"] = w["new_deaths"].rolling(7, min_periods=1).mean()
    w["cfr"] = w["total_deaths"] / w["total_cases"] * 100

    # Most countries' data ends on 2024-08-04; only a handful report after.
    # Summing those last days would undercount the world, so keep only
    # dates where at least 90% of countries have a row.
    coverage = df.groupby("date")["location"].nunique()
    full_dates = coverage[coverage >= coverage.max() * 0.9].index
    return w.loc[: full_dates.max()]


def latest(df: pd.DataFrame) -> pd.DataFrame:
    """Most recent row per country."""
    return df.sort_values("date").groupby("location").tail(1).set_index("location")


# ---------------------------------------------------------------------------
# Charts
# ---------------------------------------------------------------------------
def chart_global_cases(world: pd.DataFrame, peaks: pd.Series) -> None:
    fig, ax = plt.subplots(figsize=(11, 5))
    # We plot only the 7-day average: the raw series is mostly weekly
    # reports (one big spike per week) that would hide the trend.
    ax.plot(world.index, world["cases_7d"], color=PRIMARY, lw=2)
    ax.fill_between(world.index, world["cases_7d"], color=PRIMARY, alpha=0.08)
    ax.set_ylim(0, world["cases_7d"].max() * 1.2)
    for date, value in peaks.items():
        ax.plot(date, value, "o", ms=7, color=PRIMARY_DARK, mec="white", mew=1.5)
        ax.annotate(f"{date:%b '%y}\n{human(value)}", (date, value),
                    xytext=(0, 10), textcoords="offset points",
                    ha="center", fontsize=8.5, color=INK)
    ax.set_title("Global new COVID-19 cases per day")
    subtitle(ax, "7-day average, all countries. Dots mark the major waves; "
                 "the Dec 2022 spike is China's post-zero-COVID surge.")
    human_axis(ax)
    save(fig, "01_global_cases_trend.png")


def chart_global_deaths(world: pd.DataFrame, peaks: pd.Series) -> None:
    fig, ax = plt.subplots(figsize=(11, 5))
    ax.plot(world.index, world["deaths_7d"], color=PRIMARY, lw=2)
    ax.fill_between(world.index, world["deaths_7d"], color=PRIMARY, alpha=0.08)
    for date, value in peaks.items():
        ax.plot(date, value, "o", ms=7, color=PRIMARY_DARK, mec="white", mew=1.5)
        ax.annotate(f"{date:%b %Y}\n{human(value)}/day", (date, value),
                    xytext=(0, 10), textcoords="offset points", ha="center", fontsize=8.5)
    ax.set_ylim(0, world["deaths_7d"].max() * 1.25)
    ax.set_title("Global new COVID-19 deaths")
    subtitle(ax, "7-day average of daily deaths, all countries")
    human_axis(ax)
    save(fig, "02_global_deaths_trend.png")


def chart_continent_monthly(df: pd.DataFrame) -> pd.DataFrame:
    """Small multiples: one panel per continent, same y-scale for fair comparison."""
    monthly = (df.groupby([pd.Grouper(key="date", freq="MS"), "continent"])
                 ["daily_new_cases"].sum().unstack())
    fig, axes = plt.subplots(2, 3, figsize=(13, 6.5), sharex=True, sharey=True)
    for ax, continent in zip(axes.flat, CONTINENT_COLORS):
        color = CONTINENT_COLORS[continent]
        # every other continent in light grey for context
        for other in monthly.columns:
            if other != continent:
                ax.plot(monthly.index, monthly[other], color="#e7e7e7", lw=1)
        ax.plot(monthly.index, monthly[continent], color=color, lw=2)
        ax.set_title(continent, fontsize=11)
        human_axis(ax)
        ax.tick_params(axis="x", labelrotation=0, labelsize=8)
    fig.suptitle("Monthly new cases by continent", x=0.01, ha="left",
                 fontsize=14, fontweight="bold")
    fig.text(0.01, 0.93, "Same scale in every panel; other continents in grey for context.",
             color=INK_2, fontsize=9)
    save(fig, "03_continent_monthly_cases.png", rect=[0, 0, 1, 0.93])
    return monthly


def chart_top10(snap: pd.DataFrame, column: str, title: str, sub: str,
                fname: str, fmt=human) -> pd.Series:
    top = snap[column].dropna().sort_values(ascending=False).head(10)
    fig, ax = plt.subplots(figsize=(9, 5.2))
    bars = ax.barh(top.index[::-1], top.values[::-1], color=PRIMARY, height=0.62)
    ax.bar_label(bars, labels=[fmt(v) for v in top.values[::-1]],
                 padding=4, fontsize=9, color=INK)
    ax.grid(axis="y", visible=False)
    ax.spines["left"].set_visible(False)
    ax.set_xlim(0, top.max() * 1.15)
    human_axis(ax, "x")
    ax.set_title(title)
    subtitle(ax, sub)
    save(fig, fname)
    return top


def chart_vaccination(df: pd.DataFrame) -> pd.DataFrame:
    """
    % of each continent's population with at least one dose.
    Countries that never reported vaccinations are excluded from both the
    numerator and denominator, so they don't drag the % down artificially.
    """
    d = df[df["date"] >= "2020-12-01"].copy()
    reporting = d.groupby("location")["people_vaccinated"].transform("max").notna()
    d = d[reporting]
    d["people_vaccinated"] = d["people_vaccinated"].fillna(0)
    g = d.groupby(["date", "continent"]).agg(vax=("people_vaccinated", "sum"),
                                              pop=("population", "sum"))
    pct = (g["vax"] / g["pop"] * 100).unstack()
    pct = pct[pct.index <= "2023-12-31"]  # reporting mostly stopped after 2023

    fig, ax = plt.subplots(figsize=(11, 5.5))
    for continent, color in CONTINENT_COLORS.items():
        ax.plot(pct.index, pct[continent], color=color, lw=2, label=continent)

    # End-of-line labels. Lines that finish close together (e.g. Asia 78%,
    # North America 77%) would overlap, so push labels apart to a 4-point gap.
    ends = pct.ffill().iloc[-1].sort_values()
    label_y, prev = {}, -100
    for continent, value in ends.items():
        prev = max(value, prev + 4)
        label_y[continent] = prev
    for continent, value in ends.items():
        ax.annotate(f"{continent} {value:.0f}%", (pct.index[-1], label_y[continent]),
                    xytext=(6, 0), textcoords="offset points", va="center",
                    fontsize=8.5, color=INK)

    ax.set_ylim(0, 100)
    ax.yaxis.set_major_formatter(mticker.PercentFormatter())
    ax.set_xlim(pct.index[0], pct.index[-1] + pd.Timedelta(days=150))
    ax.set_title("Vaccination progress by continent")
    subtitle(ax, "Share of population with at least one dose (reporting countries). "
                 "Asia's jump in mid-2021 is when China started reporting.")
    ax.legend(loc="upper left", ncols=3)
    save(fig, "06_vaccination_progress.png")
    return pct


def chart_cfr(world: pd.DataFrame) -> None:
    w = world[world["total_cases"] >= 100_000]  # CFR is unstable on tiny counts
    fig, ax = plt.subplots(figsize=(11, 4.8))
    ax.plot(w.index, w["cfr"], color=PRIMARY, lw=2)
    for date in ["2020-06-01", "2021-06-01", "2022-06-01", "2023-06-01", "2024-06-01"]:
        val = w.loc[date, "cfr"]
        ax.plot(pd.Timestamp(date), val, "o", ms=7, color=PRIMARY_DARK, mec="white", mew=1.5)
        ax.annotate(f"{val:.2f}%", (pd.Timestamp(date), val), xytext=(7, 7),
                    textcoords="offset points", ha="left", fontsize=8.5)
    ax.set_ylim(0, w["cfr"].max() * 1.15)
    ax.yaxis.set_major_formatter(mticker.PercentFormatter(decimals=1))
    ax.set_title("Global case fatality rate over time")
    subtitle(ax, "Cumulative deaths / cumulative confirmed cases")
    save(fig, "07_global_cfr_trend.png")


def chart_country_waves(df: pd.DataFrame, countries: list) -> dict:
    """Small multiples of the 7-day average for big countries, with each one's peak."""
    fig, axes = plt.subplots(2, 3, figsize=(13, 6.5), sharex=True)
    peaks = {}
    for ax, country in zip(axes.flat, countries):
        s = df[df["location"] == country].set_index("date")["cases_7day_avg"]
        peak_date, peak_val = s.idxmax(), s.max()
        peaks[country] = {"date": f"{peak_date:%Y-%m-%d}", "cases_7day_avg": round(peak_val)}
        ax.plot(s.index, s.values, color=PRIMARY, lw=1.6)
        ax.plot(peak_date, peak_val, "o", ms=7, color=PRIMARY_DARK, mec="white", mew=1.5)
        ax.annotate(f"Peak {peak_date:%b %Y}\n{human(peak_val)}/day", (peak_date, peak_val),
                    xytext=(8, -4), textcoords="offset points", va="top", fontsize=8.5)
        ax.set_ylim(0, peak_val * 1.2)
        ax.set_title(country, fontsize=11)
        human_axis(ax)
        ax.tick_params(axis="x", labelsize=8)
    fig.suptitle("Peak waves in the six countries with the most cases",
                 x=0.01, ha="left", fontsize=14, fontweight="bold")
    fig.text(0.01, 0.93, "7-day average of daily cases. Each panel has its own scale.",
             color=INK_2, fontsize=9)
    save(fig, "08_country_peak_waves.png", rect=[0, 0, 1, 0.93])
    return peaks


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main() -> None:
    REPORTS_DIR.mkdir(exist_ok=True)
    apply_matplotlib_theme()
    df = load()
    world = world_series(df)
    snap = latest(df)

    case_peaks = find_peaks(world["cases_7d"], min_share=0.10)
    death_peaks = find_peaks(world["deaths_7d"], min_share=0.4)

    print("Creating charts ...")
    chart_global_cases(world, case_peaks)
    chart_global_deaths(world, death_peaks)
    monthly = chart_continent_monthly(df)
    top_cases = chart_top10(snap, "total_cases", "Top 10 countries by total cases",
                            "Cumulative confirmed cases, latest available date",
                            "04_top10_total_cases.png")
    big = snap[snap["population"] >= 1_000_000]  # exclude micro-states from per-capita ranking
    top_dpm = chart_top10(big, "deaths_per_million", "Top 10 countries by deaths per million",
                          "Countries with population of 1M+, cumulative deaths per 1M people",
                          "05_top10_deaths_per_million.png", fmt=lambda v: f"{v:,.0f}")
    vax = chart_vaccination(df)
    chart_cfr(world)
    top6 = top_cases.head(6).index.tolist()
    country_peaks = chart_country_waves(df, top6)

    # ----- Key numbers for the insights report -----
    yearly = df.groupby("year")[["daily_new_cases", "daily_new_deaths"]].sum()
    continent_tot = snap.groupby("continent").agg(cases=("total_cases", "sum"),
                                                  deaths=("total_deaths", "sum"),
                                                  pop=("population", "sum"))
    continent_tot["deaths_per_million"] = continent_tot["deaths"] / continent_tot["pop"] * 1e6
    continent_tot["cfr"] = continent_tot["deaths"] / continent_tot["cases"] * 100
    big_cfr = big[big["total_cases"] >= 100_000]["case_fatality_rate"].sort_values()

    stats = {
        "date_range": [f"{df['date'].min():%Y-%m-%d}", f"{df['date'].max():%Y-%m-%d}"],
        "n_countries": int(df["location"].nunique()),
        "global_total_cases": int(snap["total_cases"].sum()),
        "global_total_deaths": int(snap["total_deaths"].sum()),
        "global_cfr_pct": round(snap["total_deaths"].sum() / snap["total_cases"].sum() * 100, 3),
        "global_case_waves": {f"{d:%Y-%m-%d}": round(v) for d, v in case_peaks.items()},
        "global_death_waves": {f"{d:%Y-%m-%d}": round(v) for d, v in death_peaks.items()},
        "cases_by_year": yearly["daily_new_cases"].round().astype(int).to_dict(),
        "deaths_by_year": yearly["daily_new_deaths"].round().astype(int).to_dict(),
        "top10_cases": top_cases.round().astype(int).to_dict(),
        "top10_deaths_per_million_1M_plus": top_dpm.round(0).to_dict(),
        "continents": continent_tot.round(2).to_dict(orient="index"),
        "cfr_at_dates": {d: round(world.loc[d, "cfr"], 3) for d in
                         ["2020-06-01", "2021-06-01", "2022-06-01", "2023-06-01", "2024-06-01"]},
        "vax_pct_end_2023": vax.iloc[-1].round(1).to_dict(),
        "highest_cfr_100k_cases": big_cfr.tail(5).round(2).to_dict(),
        "lowest_cfr_100k_cases": big_cfr.head(5).round(3).to_dict(),
        "country_peaks": country_peaks,
        "peak_month_by_continent": {c: f"{monthly[c].idxmax():%Y-%m}" for c in monthly.columns},
    }
    out = REPORTS_DIR / "key_stats.json"
    out.write_text(json.dumps(stats, indent=2, default=str))
    print(f"  saved {out.name}")
    print(json.dumps(stats, indent=2, default=str))


if __name__ == "__main__":
    main()

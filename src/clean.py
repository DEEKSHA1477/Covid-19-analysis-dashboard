"""
clean.py
--------
STEP 2: Clean the raw OWID COVID-19 data.

Run:  python src/clean.py

Input : data/raw/owid-covid-data.csv
Output: data/processed/covid_clean.csv        (one row per country per day)
        data/processed/covid_aggregates.csv   (World, continents, income groups, ...)

What we learned by profiling the raw file (this is why each step exists):
  * 429k rows x 67 columns, Jan 2020 - Aug 2024.
  * Aggregate rows such as "World", "Europe" or "High-income countries" are
    mixed in with real countries. Their `continent` is empty and their
    iso_code starts with "OWID_". Summing them with countries would
    double-count everything.
  * England, Scotland, Wales and Northern Ireland are sub-national rows that
    are ALSO included in "United Kingdom" -> another double-count risk.
  * 7,770 duplicated (location, date) pairs whose values differ slightly
    (two data feeds for the same place).
  * Many columns (ICU, hospital, excess mortality) are more than 90% empty.
"""
import numpy as np
import pandas as pd

from config import RAW_CSV, CLEAN_CSV, AGGREGATES_CSV, PROCESSED_DIR

# ---------------------------------------------------------------------------
# 1. Columns we keep
# ---------------------------------------------------------------------------
# We keep only the columns the project actually uses. Dropping the very
# sparse ones (ICU / hospital / excess mortality, 90%+ missing) makes the
# files smaller and the analysis easier to follow.
ID_COLS = ["iso_code", "continent", "location", "date"]

# Running totals: these only ever go up over time.
CUMULATIVE_COLS = [
    "total_cases", "total_deaths",
    "total_vaccinations", "people_vaccinated",
    "people_fully_vaccinated", "total_boosters",
]

# Daily (or weekly) flow numbers as reported by OWID.
FLOW_COLS = ["new_cases", "new_deaths", "new_vaccinations"]

# Already-smoothed numbers and ratios published by OWID (kept for reference).
OTHER_COLS = ["new_cases_smoothed", "new_deaths_smoothed",
              "reproduction_rate", "stringency_index", "positive_rate"]

# Country facts that do not change over time.
STATIC_COLS = [
    "population", "population_density", "median_age", "aged_65_older",
    "gdp_per_capita", "life_expectancy", "human_development_index",
    "hospital_beds_per_thousand",
]

KEEP_COLS = ID_COLS + CUMULATIVE_COLS + FLOW_COLS + OTHER_COLS + STATIC_COLS

# ---------------------------------------------------------------------------
# 2. Country-name standardisation
# ---------------------------------------------------------------------------
# OWID uses a few names that differ from the commonly used / ISO names.
# Standard names make joins with other datasets (and Power BI maps) easier.
NAME_FIXES = {
    "East Timor": "Timor-Leste",
    "Micronesia (country)": "Micronesia",
    "Cape Verde": "Cabo Verde",
    "Democratic Republic of Congo": "DR Congo",
    "Congo": "Republic of the Congo",
    "Curacao": "Curaçao",
    "Bonaire Sint Eustatius and Saba": "Caribbean Netherlands",
}

# Sub-national regions that are already counted inside "United Kingdom".
SUBNATIONAL = ["England", "Scotland", "Wales", "Northern Ireland"]

# How we label each aggregate row so it can be filtered later.
INCOME_GROUPS = ["High-income countries", "Upper-middle-income countries",
                 "Lower-middle-income countries", "Low-income countries"]
CONTINENTS = ["Africa", "Asia", "Europe", "North America", "Oceania", "South America"]


def load_raw() -> pd.DataFrame:
    """Read the raw CSV, keeping only the columns we need."""
    print(f"Loading {RAW_CSV.name} ...")
    df = pd.read_csv(RAW_CSV, usecols=KEEP_COLS)
    print(f"  raw shape: {df.shape}")
    return df


def fix_types(df: pd.DataFrame) -> pd.DataFrame:
    """Make sure every column has the right data type."""
    # Dates arrive as text ("2021-03-15"). Converting to real datetimes lets
    # us sort, resample and extract month/year. errors="coerce" turns any
    # malformed date into NaT so we can drop it instead of crashing.
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    bad_dates = df["date"].isna().sum()
    if bad_dates:
        print(f"  dropping {bad_dates} rows with unreadable dates")
        df = df.dropna(subset=["date"])

    # Text columns: strip stray spaces so "France " and "France" match.
    for col in ["iso_code", "continent", "location"]:
        df[col] = df[col].astype("string").str.strip()

    # Everything else must be numeric. coerce -> anything non-numeric becomes NaN.
    numeric_cols = [c for c in df.columns if c not in ID_COLS]
    df[numeric_cols] = df[numeric_cols].apply(pd.to_numeric, errors="coerce")
    return df


def standardize_names(df: pd.DataFrame) -> pd.DataFrame:
    """Rename a handful of countries to their standard names."""
    df["location"] = df["location"].replace(NAME_FIXES)
    return df


def remove_duplicates(df: pd.DataFrame) -> pd.DataFrame:
    """
    Keep one row per (location, date).

    The duplicates are NOT identical copies - they come from two different
    data feeds and their numbers differ. Instead of keeping an arbitrary
    one, we keep the MOST COMPLETE row (the one with the fewest missing
    values), breaking ties with the larger total_cases (the later revision).
    """
    before = len(df)
    df["_non_null"] = df.notna().sum(axis=1)
    df = (df.sort_values(["location", "date", "_non_null", "total_cases"],
                         na_position="first")
            .drop_duplicates(subset=["location", "date"], keep="last")
            .drop(columns="_non_null"))
    print(f"  removed {before - len(df):,} duplicate rows")
    return df


def split_aggregates(df: pd.DataFrame):
    """
    Separate real countries from aggregate / sub-national rows.

    Rule: a real country has a continent. Aggregates (World, Europe,
    income groups, EU) have an empty continent. Sub-national UK nations
    have a continent but must also be removed to avoid double-counting.
    """
    is_aggregate = df["continent"].isna()
    is_subnational = df["location"].isin(SUBNATIONAL)

    countries = df[~is_aggregate & ~is_subnational].copy()
    others = df[is_aggregate | is_subnational].copy()

    # Label each non-country row so it is easy to filter later.
    others["group_type"] = np.select(
        [others["location"].eq("World"),
         others["location"].isin(CONTINENTS),
         others["location"].isin(INCOME_GROUPS),
         others["location"].isin(SUBNATIONAL)],
        ["world", "continent", "income_group", "subnational"],
        default="region",   # e.g. "European Union (27)"
    )
    others = others.drop(columns="continent")

    print(f"  countries: {countries['location'].nunique()} locations, {len(countries):,} rows")
    print(f"  aggregates/sub-national: {others['location'].nunique()} locations, {len(others):,} rows")
    return countries, others


def handle_missing(df: pd.DataFrame) -> pd.DataFrame:
    """
    Fill missing values in a way that respects what each column means.
    Everything is done PER LOCATION (groupby) so one country's values
    never leak into another's.
    """
    df = df.sort_values(["location", "date"]).reset_index(drop=True)
    g = df.groupby("location")

    # (a) Cumulative totals: a missing day means "not reported", not "zero".
    #     The last known running total is still true, so carry it forward.
    df[CUMULATIVE_COLS] = g[CUMULATIVE_COLS].ffill()

    # (b) Cases / deaths before the first report really were zero.
    #     (We do NOT do this for vaccinations: a country that never reported
    #     vaccine data should stay "unknown", not "0% vaccinated".)
    df[["total_cases", "total_deaths"]] = df[["total_cases", "total_deaths"]].fillna(0)

    # (c) Flow numbers: no report on a day -> no new cases recorded that day.
    df[["new_cases", "new_deaths"]] = df[["new_cases", "new_deaths"]].fillna(0)

    # (d) Static facts (population, GDP, ...) are constant per country, so
    #     fill gaps from any other row of the same country.
    df[STATIC_COLS] = g[STATIC_COLS].transform(lambda s: s.ffill().bfill())

    # (e) Data-entry errors: negative counts are impossible. They usually come
    #     from retroactive corrections, so we treat them as 0.
    for col in FLOW_COLS:
        df[col] = df[col].clip(lower=0)

    # (f) Rows without a population can't be turned into per-capita metrics.
    missing_pop = df["population"].isna()
    if missing_pop.any():
        print(f"  dropping {missing_pop.sum():,} rows without population "
              f"({df.loc[missing_pop, 'location'].unique().tolist()})")
        df = df[~missing_pop]

    # Remaining NaNs (stringency, positive_rate, vaccines for non-reporting
    # countries, ...) are left as NaN on purpose: they mean "unknown".
    return df


def summarize(df: pd.DataFrame, label: str) -> None:
    """Print a short quality report."""
    print(f"\n{label}: {df.shape[0]:,} rows x {df.shape[1]} cols, "
          f"{df['date'].min():%Y-%m-%d} -> {df['date'].max():%Y-%m-%d}")
    missing = (df.isna().mean() * 100).round(1)
    missing = missing[missing > 0].sort_values(ascending=False)
    if len(missing):
        print("  remaining % missing (intentionally kept as unknown):")
        print("  " + missing.to_string().replace("\n", "\n  "))


def main() -> None:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    df = load_raw()
    df = fix_types(df)
    df = standardize_names(df)
    df = remove_duplicates(df)
    countries, aggregates = split_aggregates(df)

    countries = handle_missing(countries)
    aggregates = handle_missing(aggregates)

    summarize(countries, "Clean country data")

    # Sanity checks: fail loudly if something went wrong.
    assert not countries.duplicated(["location", "date"]).any(), "duplicates remain"
    assert countries["continent"].notna().all(), "aggregate rows leaked into countries"
    assert (countries["new_cases"] >= 0).all(), "negative cases remain"

    countries.to_csv(CLEAN_CSV, index=False)
    aggregates.to_csv(AGGREGATES_CSV, index=False)
    print(f"\nSaved {CLEAN_CSV}")
    print(f"Saved {AGGREGATES_CSV}")


if __name__ == "__main__":
    main()

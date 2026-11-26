"""
transform.py
------------
STEP 3a: Feature engineering + export to CSV and Excel.

Run:  python src/transform.py

Input : data/processed/covid_clean.csv
Output: data/processed/covid_final.csv   (full daily dataset with new features)
        data/processed/covid_final.xlsx  (summary sheets for Excel users)

New columns created
  daily_new_cases / daily_new_deaths   day-over-day change of the running total
  cases_7day_avg / deaths_7day_avg     7-day moving averages (smooth out reporting noise)
  case_fatality_rate                   deaths / cases * 100
  cases_per_million / deaths_per_million
  vaccinated_pct / fully_vaccinated_pct  share of the population vaccinated
  year, month, month_name, year_month  calendar helpers for grouping
"""
import numpy as np
import pandas as pd
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

from config import CLEAN_CSV, FINAL_CSV, FINAL_XLSX


# ---------------------------------------------------------------------------
# Feature engineering
# ---------------------------------------------------------------------------
def add_daily_changes(df: pd.DataFrame) -> pd.DataFrame:
    """
    Daily new cases/deaths = today's running total minus yesterday's.

    Why compute it ourselves when OWID has `new_cases`? Because deriving it
    from the cleaned (forward-filled) totals guarantees the daily numbers
    always add up exactly to the totals.
    Negative values come from retroactive data corrections, so clip to 0.
    """
    g = df.groupby("location")
    for total_col, new_col in [("total_cases", "daily_new_cases"),
                               ("total_deaths", "daily_new_deaths")]:
        # fillna(df[total_col]) -> the first row of each country has no
        # "yesterday", so its daily value is simply the total itself.
        df[new_col] = g[total_col].diff().fillna(df[total_col]).clip(lower=0)
    return df


def add_moving_averages(df: pd.DataFrame, window: int = 7) -> pd.DataFrame:
    """
    7-day moving average.

    IMPORTANT: since 2023 most countries report to WHO once a WEEK, so the
    raw daily series looks like "0, 0, 0, 0, 0, 0, 50,000". The 7-day
    average spreads each weekly report over the week and is the right
    number to plot and to use for finding peaks.
    """
    g = df.groupby("location")
    df["cases_7day_avg"] = g["daily_new_cases"].transform(
        lambda s: s.rolling(window, min_periods=1).mean())
    df["deaths_7day_avg"] = g["daily_new_deaths"].transform(
        lambda s: s.rolling(window, min_periods=1).mean())
    return df


def add_rates(df: pd.DataFrame) -> pd.DataFrame:
    """Per-capita and percentage metrics."""
    # Case fatality rate (CFR): % of confirmed cases that died.
    # Replace 0 cases with NaN first, so we never divide by zero.
    cfr = df["total_deaths"] / df["total_cases"].replace(0, np.nan) * 100
    # Leave CFR blank (NaN) when it is not meaningful:
    #  * fewer than 100 cases -> one death swings the rate wildly
    #  * deaths > cases -> early-2020 reporting lags in the source data
    #    (France, Germany, Mauritania, Zimbabwe, Botswana) - impossible values
    unreliable = (df["total_cases"] < 100) | (df["total_deaths"] > df["total_cases"])
    df["case_fatality_rate"] = cfr.mask(unreliable)

    # Per million people -> makes small and large countries comparable.
    df["cases_per_million"] = df["total_cases"] / df["population"] * 1_000_000
    df["deaths_per_million"] = df["total_deaths"] / df["population"] * 1_000_000

    # Vaccination % of population. Capped at 100 because a few places
    # (e.g. Gibraltar, Pitcairn) vaccinated many non-residents and exceed 100%.
    df["vaccinated_pct"] = (df["people_vaccinated"] / df["population"] * 100).clip(upper=100)
    df["fully_vaccinated_pct"] = (
        df["people_fully_vaccinated"] / df["population"] * 100).clip(upper=100)
    return df


def add_calendar_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Year / month helpers used for monthly grouping in SQL, Excel and Power BI."""
    df["year"] = df["date"].dt.year
    df["month"] = df["date"].dt.month
    df["month_name"] = df["date"].dt.strftime("%b")      # Jan, Feb, ...
    df["year_month"] = df["date"].dt.strftime("%Y-%m")   # 2021-03
    return df


def build_features(df: pd.DataFrame) -> pd.DataFrame:
    df = df.sort_values(["location", "date"]).reset_index(drop=True)
    df = add_daily_changes(df)
    df = add_moving_averages(df)
    df = add_rates(df)
    df = add_calendar_columns(df)

    # Round floats to keep file sizes sensible (we don't need 15 decimals).
    float_cols = df.select_dtypes("float").columns
    df[float_cols] = df[float_cols].round(4)
    return df


# ---------------------------------------------------------------------------
# Summary tables (used for the Excel workbook)
# ---------------------------------------------------------------------------
def latest_snapshot(df: pd.DataFrame) -> pd.DataFrame:
    """One row per country: the most recent values."""
    cols = ["location", "iso_code", "continent", "population", "total_cases",
            "total_deaths", "case_fatality_rate", "cases_per_million",
            "deaths_per_million", "vaccinated_pct", "fully_vaccinated_pct",
            "gdp_per_capita", "median_age"]
    latest = df.sort_values("date").groupby("location").tail(1)
    return latest[cols].sort_values("total_cases", ascending=False)


def monthly_by_country(df: pd.DataFrame) -> pd.DataFrame:
    """Monthly new cases / deaths per country, plus end-of-month totals."""
    return (df.groupby(["location", "continent", "year_month"], as_index=False)
              .agg(new_cases=("daily_new_cases", "sum"),
                   new_deaths=("daily_new_deaths", "sum"),
                   total_cases=("total_cases", "last"),
                   total_deaths=("total_deaths", "last"),
                   vaccinated_pct=("vaccinated_pct", "last")))


def monthly_by_continent(df: pd.DataFrame) -> pd.DataFrame:
    return (df.groupby(["continent", "year_month"], as_index=False)
              .agg(new_cases=("daily_new_cases", "sum"),
                   new_deaths=("daily_new_deaths", "sum")))


def world_daily(df: pd.DataFrame) -> pd.DataFrame:
    world = (df.groupby("date", as_index=False)
               .agg(daily_new_cases=("daily_new_cases", "sum"),
                    daily_new_deaths=("daily_new_deaths", "sum"),
                    total_cases=("total_cases", "sum"),
                    total_deaths=("total_deaths", "sum")))
    world["cases_7day_avg"] = world["daily_new_cases"].rolling(7, min_periods=1).mean().round(1)
    world["deaths_7day_avg"] = world["daily_new_deaths"].rolling(7, min_periods=1).mean().round(1)
    world["date"] = world["date"].dt.date
    return world


def style_sheet(ws) -> None:
    """Bold blue header, frozen first row, auto-filter and sensible widths."""
    header_fill = PatternFill("solid", fgColor="1F4E79")
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center")
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    for idx, col in enumerate(ws.iter_cols(min_row=1, max_row=50), start=1):
        width = max(len(str(c.value)) if c.value is not None else 0 for c in col)
        ws.column_dimensions[get_column_letter(idx)].width = min(max(width + 2, 10), 40)


def export_excel(df: pd.DataFrame) -> None:
    """
    Write a multi-sheet workbook.

    The full daily table (~400k rows x 40 cols) would make a very slow,
    100+ MB Excel file, so the workbook holds the summary tables instead.
    The complete daily data lives in covid_final.csv and the SQLite DB.
    """
    sheets = {
        "Country_Latest": latest_snapshot(df),
        "Monthly_By_Country": monthly_by_country(df),
        "Monthly_By_Continent": monthly_by_continent(df),
        "World_Daily": world_daily(df),
    }
    with pd.ExcelWriter(FINAL_XLSX, engine="openpyxl") as writer:
        for name, table in sheets.items():
            table.to_excel(writer, sheet_name=name, index=False)
            style_sheet(writer.sheets[name])
            print(f"  sheet {name:<22} {len(table):>7,} rows")


def main() -> None:
    print(f"Loading {CLEAN_CSV.name} ...")
    df = pd.read_csv(CLEAN_CSV, parse_dates=["date"])

    df = build_features(df)

    # Sanity checks
    assert (df["daily_new_cases"] >= 0).all()
    assert df["case_fatality_rate"].dropna().between(0, 100).all()
    # Daily changes should add back up to the final total for every country.
    # They can differ slightly because ~19 countries revised their totals
    # DOWN once (e.g. Philippines -65k in Aug 2023) and we clipped those
    # negative days to 0. We allow up to 5% difference (largest: Mayotte, ~2%) and report it.
    check = df.groupby("location").agg(s=("daily_new_cases", "sum"), t=("total_cases", "last"))
    rel_diff = (check["s"] - check["t"]).abs() / check["t"].replace(0, np.nan)
    print(f"  daily-vs-total mismatch: {(rel_diff > 0).sum()} countries, "
          f"max {rel_diff.max():.2%} ({rel_diff.idxmax()})")
    assert (rel_diff.fillna(0) < 0.05).all(), "daily cases drift too far from totals"

    df.to_csv(FINAL_CSV, index=False)
    print(f"Saved {FINAL_CSV}  ({df.shape[0]:,} rows x {df.shape[1]} cols)")

    print("Writing Excel workbook ...")
    export_excel(df)
    print(f"Saved {FINAL_XLSX}")


if __name__ == "__main__":
    main()

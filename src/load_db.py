"""
load_db.py
----------
STEP 3b: Load the final dataset into a SQLite database.

Run:  python src/load_db.py

Input : data/processed/covid_final.csv, data/processed/covid_aggregates.csv
Output: data/covid.db

Database design (a small "star schema"):
  countries    - one row per country (facts that don't change over time)
  covid_daily  - one row per country per day (the time-series metrics)
  aggregates   - World / continent / income-group rows, kept separate
                 so they are never accidentally summed with countries

Splitting country facts out of the daily table avoids repeating
population, GDP, etc. on 396k rows (this is called normalisation).
"""
import sqlite3

import pandas as pd

from config import FINAL_CSV, AGGREGATES_CSV, DB_PATH

# We write the schema by hand (instead of letting pandas guess) so that
# each column gets the right type and we can add a primary key.
SCHEMA = """
DROP TABLE IF EXISTS covid_daily;
DROP TABLE IF EXISTS countries;
DROP TABLE IF EXISTS aggregates;

CREATE TABLE countries (
    iso_code                   TEXT PRIMARY KEY,
    location                   TEXT NOT NULL UNIQUE,
    continent                  TEXT NOT NULL,
    population                 INTEGER,
    population_density         REAL,
    median_age                 REAL,
    aged_65_older              REAL,
    gdp_per_capita             REAL,
    life_expectancy            REAL,
    human_development_index    REAL,
    hospital_beds_per_thousand REAL
);

CREATE TABLE covid_daily (
    iso_code             TEXT NOT NULL REFERENCES countries(iso_code),
    location             TEXT NOT NULL,
    continent            TEXT NOT NULL,
    date                 TEXT NOT NULL,      -- ISO format YYYY-MM-DD sorts correctly as text
    year                 INTEGER,
    month                INTEGER,
    year_month           TEXT,
    total_cases          REAL,
    total_deaths         REAL,
    daily_new_cases      REAL,
    daily_new_deaths     REAL,
    cases_7day_avg       REAL,
    deaths_7day_avg      REAL,
    case_fatality_rate   REAL,
    cases_per_million    REAL,
    deaths_per_million   REAL,
    total_vaccinations   REAL,
    people_vaccinated    REAL,
    people_fully_vaccinated REAL,
    total_boosters       REAL,
    vaccinated_pct       REAL,
    fully_vaccinated_pct REAL,
    stringency_index     REAL,
    reproduction_rate    REAL,
    PRIMARY KEY (iso_code, date)
);

CREATE TABLE aggregates (
    iso_code           TEXT,
    location           TEXT NOT NULL,
    group_type         TEXT NOT NULL,   -- world / continent / income_group / region / subnational
    date               TEXT NOT NULL,
    population         INTEGER,
    total_cases        REAL,
    total_deaths       REAL,
    new_cases          REAL,
    new_deaths         REAL,
    people_vaccinated  REAL,
    people_fully_vaccinated REAL,
    PRIMARY KEY (location, date)
);
"""

# Indexes make WHERE / GROUP BY on these columns much faster.
INDEXES = """
CREATE INDEX idx_daily_location  ON covid_daily(location);
CREATE INDEX idx_daily_date      ON covid_daily(date);
CREATE INDEX idx_daily_continent ON covid_daily(continent);
CREATE INDEX idx_daily_yearmonth ON covid_daily(year_month);
"""

COUNTRY_COLS = ["iso_code", "location", "continent", "population",
                "population_density", "median_age", "aged_65_older",
                "gdp_per_capita", "life_expectancy", "human_development_index",
                "hospital_beds_per_thousand"]

DAILY_COLS = ["iso_code", "location", "continent", "date", "year", "month",
              "year_month", "total_cases", "total_deaths", "daily_new_cases",
              "daily_new_deaths", "cases_7day_avg", "deaths_7day_avg",
              "case_fatality_rate", "cases_per_million", "deaths_per_million",
              "total_vaccinations", "people_vaccinated", "people_fully_vaccinated",
              "total_boosters", "vaccinated_pct", "fully_vaccinated_pct",
              "stringency_index", "reproduction_rate"]

AGG_COLS = ["iso_code", "location", "group_type", "date", "population",
            "total_cases", "total_deaths", "new_cases", "new_deaths",
            "people_vaccinated", "people_fully_vaccinated"]


def main() -> None:
    print("Reading processed CSVs ...")
    daily = pd.read_csv(FINAL_CSV)
    aggregates = pd.read_csv(AGGREGATES_CSV)

    # Country dimension: the latest value of each static column per country.
    countries = daily.sort_values("date").groupby("iso_code").tail(1)[COUNTRY_COLS]

    with sqlite3.connect(DB_PATH) as conn:
        conn.executescript(SCHEMA)

        # if_exists="append" -> insert into the tables we just created
        # (keeps our hand-written types and primary keys).
        countries.to_sql("countries", conn, if_exists="append", index=False)
        daily[DAILY_COLS].to_sql("covid_daily", conn, if_exists="append",
                                 index=False, chunksize=20_000)
        aggregates[AGG_COLS].to_sql("aggregates", conn, if_exists="append",
                                    index=False, chunksize=20_000)

        conn.executescript(INDEXES)

        # Quick verification: row counts per table
        for table in ["countries", "covid_daily", "aggregates"]:
            n = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            print(f"  {table:<12} {n:>9,} rows")

    print(f"Saved {DB_PATH} ({DB_PATH.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()

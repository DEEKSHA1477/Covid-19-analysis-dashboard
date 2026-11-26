"""
config.py
---------
Central place for file paths and shared constants.
Every other script imports from here, so if you move a folder
you only have to change it in one place.
"""
from pathlib import Path

# Project root = the folder that contains src/
ROOT_DIR = Path(__file__).resolve().parent.parent

DATA_DIR = ROOT_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
REPORTS_DIR = ROOT_DIR / "reports"
SQL_DIR = ROOT_DIR / "sql"

# Raw input
RAW_CSV = RAW_DIR / "owid-covid-data.csv"

# Outputs of each pipeline stage
CLEAN_CSV = PROCESSED_DIR / "covid_clean.csv"            # country-level, cleaned
AGGREGATES_CSV = PROCESSED_DIR / "covid_aggregates.csv"  # World / continents / income groups
FINAL_CSV = PROCESSED_DIR / "covid_final.csv"            # cleaned + engineered features
FINAL_XLSX = PROCESSED_DIR / "covid_final.xlsx"          # Excel export (summary tables)
DB_PATH = DATA_DIR / "covid.db"                          # SQLite database

# Download sources (first one that works wins)
DATA_URLS = [
    "https://covid.ourworldindata.org/data/owid-covid-data.csv",
    "https://raw.githubusercontent.com/owid/covid-19-data/master/public/data/owid-covid-data.csv",
]

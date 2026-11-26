# COVID-19 Analysis Dashboard

An end-to-end data analytics project. It takes **4+ years of global COVID-19 data**
(Our World in Data, 239 countries, Jan 2020 – Aug 2024) through a full pipeline:
**collection → cleaning → feature engineering → SQL database → analysis → interactive dashboard**.

![Dashboard overview](reports/screenshots/dashboard_overview.png)

---

## Highlights

- **Reproducible Python pipeline:** five modular scripts, each with data-quality checks
  (`assert`s) that stop the run if something goes wrong.
- **Careful cleaning:**
  - de-duplicates 7,770 conflicting rows
  - separates aggregates (World, continents, income groups)
  - removes UK sub-national double-counting
  - handles reporting artefacts

  The cleaned country totals match OWID's World figures **exactly**.
- **SQLite star schema** (`countries`, `covid_daily`, `aggregates`) with 10 analytical SQL
  queries, including window functions (`ROW_NUMBER`, `RANK`, `LAG`) and CTEs.
- **8 publication-quality Matplotlib charts** that use one colour-blind-safe theme.
- **Interactive Streamlit + Plotly dashboard** organised into six tabs (Trends, World map,
  Rankings, Compare countries, Vaccination, Data):
  - KPI cards with sparklines
  - one-click time presets and a reset button
  - per-million country comparison with stable colours
  - a searchable data table you can download
- **Power BI guide** with a data model, about 20 DAX measures and a matching theme.

## Tech stack

| Area | Tools |
|---|---|
| Language | Python 3.13 |
| Data processing | Pandas, NumPy |
| Visualisation | Matplotlib (static reports), Plotly (interactive) |
| Dashboard | Streamlit |
| Database | SQLite (SQL) |
| Export | Excel via openpyxl |
| Notebook | Jupyter |
| BI | Power BI (guide + DAX) |
| Version control | Git / GitHub |

## Folder structure

```
covid-dashboard/
├── data/
│   ├── raw/                  # owid-covid-data.csv (downloaded, git-ignored)
│   ├── processed/            # covid_clean.csv, covid_final.csv/.xlsx, covid_aggregates.csv
│   └── covid.db              # SQLite database (generated)
├── notebooks/
│   └── eda.ipynb             # exploratory data analysis
├── src/
│   ├── config.py             # all file paths in one place
│   ├── theme.py              # shared colour theme (charts + dashboard)
│   ├── collect.py            # 1. download the dataset
│   ├── clean.py              # 2. clean & split countries / aggregates
│   ├── transform.py          # 3. feature engineering + CSV/Excel export
│   ├── load_db.py            # 3. load into SQLite
│   ├── analyze.py            # 4. analysis + 8 Matplotlib charts
│   └── run_queries.py        # 4. run every query in sql/queries.sql
├── sql/
│   └── queries.sql           # 10 analytical SQL queries
├── dashboard/
│   └── app.py                # Streamlit + Plotly dashboard
├── powerbi/
│   └── POWERBI_GUIDE.md      # rebuild the dashboard in Power BI (with DAX)
├── reports/
│   ├── *.png                 # charts
│   ├── insights.md           # key findings
│   ├── sql_results.md        # output of all SQL queries
│   ├── key_stats.json        # numbers behind the insights
│   └── screenshots/
├── .streamlit/config.toml    # dashboard theme
├── requirements.txt
└── README.md
```

## How to run

**1. Set up the environment**
```bash
git clone https://github.com/DEEKSHA1477/Covid-19-analysis-dashboard.git
cd Covid-19-analysis-dashboard
python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # macOS / Linux
python -m pip install -r requirements.txt
```

> Run every command below from inside the project folder (the one containing `README.md`).

**2. Run the pipeline** (about 1 minute in total)
```bash
python src/collect.py       # downloads ~98 MB into data/raw/
python src/clean.py         # -> data/processed/covid_clean.csv
python src/transform.py     # -> covid_final.csv + covid_final.xlsx
python src/load_db.py       # -> data/covid.db
python src/analyze.py       # -> reports/*.png + key_stats.json
python src/run_queries.py   # -> reports/sql_results.md
```

> If the download fails, get the file manually from
> <https://covid.ourworldindata.org/data/owid-covid-data.csv> (mirror:
> <https://raw.githubusercontent.com/owid/covid-19-data/master/public/data/owid-covid-data.csv>)
> and save it as `data/raw/owid-covid-data.csv`.

**3. Launch the dashboard**
```bash
python -m streamlit run dashboard/app.py
```
Then open <http://localhost:8501>.

**4. Explore the notebook** (optional)
```bash
python -m ipykernel install --user --name covid-dashboard
python -m notebook notebooks/eda.ipynb
```

### Troubleshooting

| Error | Fix |
|---|---|
| `An Application Control policy has blocked this file` / `streamlit.exe` blocked | Windows Smart App Control blocks the unsigned `.exe` launchers that pip creates in `venv\Scripts`. Use the `python -m ...` form of each command (`python -m streamlit`, `python -m pip`, `python -m notebook`) |
| `running scripts is disabled on this system` (activating the venv in PowerShell) | Run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, or skip activation and call `venv\Scripts\python.exe -m streamlit run dashboard/app.py` directly |
| Browser says *failed to load* / *unable to connect*, terminal shows `Email:` | Streamlit's first-run prompt is waiting for input. Press Enter in the terminal. (`.streamlit/config.toml` sets `headless = true` to skip it.) |
| `File does not exist: dashboard/app.py` | You are in the wrong folder. `cd` into the project folder (the one containing `README.md`) first |
| `Data file not found` in the dashboard | Run the pipeline (step 2) first; data files are not stored in git |
| `No module named ...` | The venv isn't active. Activate it, or use `venv\Scripts\python.exe` explicitly |

## Pipeline details

| Step | Script | What it does |
|---|---|---|
| Collect | `collect.py` | Streams the CSV to disk, falls back to a GitHub mirror, and prints manual instructions if both fail |
| Clean | `clean.py` | Fixes types and standardises names (e.g. *East Timor → Timor-Leste*). Removes duplicates by keeping the most complete row. Splits 16 aggregate and sub-national locations into their own file. Forward-fills cumulative totals, sets pre-outbreak cases to zero, and leaves never-reported vaccinations as *unknown* (not 0) |
| Transform | `transform.py` | Adds daily new cases/deaths, 7-day moving averages, case fatality rate, cases/deaths per million, vaccination %, and year/month columns. Writes CSV and a 4-sheet formatted Excel workbook |
| Load | `load_db.py` | Hand-written schema with primary keys and indexes, loaded into SQLite |
| Analyse | `analyze.py`, `queries.sql`, `eda.ipynb` | Trends, continent and country comparison, peak-wave detection, correlation analysis |

**Data quirks handled** (explained in code comments):
- **Weekly reporting since 2023:** WHO data puts a week's cases on one day, so all trends use 7-day averages.
- **Early 2020 inconsistencies:** five countries briefly reported more deaths than cases, so CFR is
  blanked where it is unreliable.
- **Downward revisions:** about 19 countries revised their totals down once (e.g. Philippines −65K), and
  those negative daily values are clipped to 0.
- **Incomplete final days:** only a handful of countries report after 4 Aug 2024, so global series
  stop at the last date with full coverage.

## Key insights

Full report with charts: **[reports/insights.md](reports/insights.md)**

1. **775.9M cases and 7.06M deaths** were recorded across 239 countries.
2. **2022 had 55% of all cases**, but **77% of deaths** happened in 2020–21.
3. The **case fatality rate fell from 6.8% (mid-2020) to 0.91% (2023)**.
4. **Omicron (Jan 2022)** was the all-time peak for 67 countries. China's Dec 2022 surge was the
   largest single wave (6.3M cases/day globally).
5. **Peru had the most deaths per million (6,490)**, and 8 of the top 10 are Central and Eastern European.
6. **Africa:** 17.9% of the world's population but only 1.7% of recorded cases, which points to under-testing.
7. **Vaccination followed wealth:** 42% in countries under $5k GDP per capita vs 81% in countries over $30k.
8. **Age was the strongest predictor of deaths per million** (r = 0.67 with share aged 65+).

## Screenshots

| | |
|---|---|
| Dashboard overview | ![Dashboard](reports/screenshots/dashboard_overview.png) |
| Compare countries tab | ![Compare](reports/screenshots/dashboard_compare.png) |
| Vaccination tab | ![Vaccination](reports/screenshots/dashboard_vaccination.png) |
| Power BI version | *placeholder: add `reports/screenshots/powerbi.png`* |

### Sample charts
| | |
|---|---|
| ![](reports/04_top10_total_cases.png) | ![](reports/06_vaccination_progress.png) |
| ![](reports/03_continent_monthly_cases.png) | ![](reports/07_global_cfr_trend.png) |

## Data source & license

Data: [Our World in Data – COVID-19 dataset](https://github.com/owid/covid-19-data), licensed
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Case and death figures come from the WHO.

Limitations: confirmed counts depend on each country's testing and reporting, and the true burden
(see excess-mortality estimates) is considerably higher.

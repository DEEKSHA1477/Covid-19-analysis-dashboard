# Rebuilding the COVID-19 Dashboard in Power BI

This guide recreates the Streamlit dashboard (`dashboard/app.py`) in **Power BI Desktop**.
It assumes you have already run the Python pipeline, so these files exist:

| File | Use in Power BI |
|---|---|
| `data/processed/covid_final.csv` | Main fact table: one row per country per day (396k rows) |
| `data/processed/covid_aggregates.csv` | Optional: World / continent / income-group rows |
| `data/processed/covid_final.xlsx` | Optional: pre-aggregated summary sheets |
| `data/covid.db` | Optional: SQLite (needs an ODBC driver; the CSV route is simpler) |

---

## 1. Import the data

1. Open Power BI Desktop → **Home → Get data → Text/CSV**.
2. Select `data/processed/covid_final.csv` → **Transform Data** (opens Power Query).
3. In Power Query, check the column types:
   - `date` → **Date**
   - `iso_code`, `continent`, `location`, `year_month`, `month_name` → **Text**
   - `year`, `month` → **Whole number**
   - all other numeric columns → **Decimal number**
4. Optional, to keep the file small: remove columns you won't use (for example
   `positive_rate`, `reproduction_rate`, `hospital_beds_per_thousand`).
5. Rename the query to **`covid`** → **Close & Apply**.

> The cleaning is already done in Python: aggregate rows (World, continents, income groups)
> and UK sub-national rows are **not** in this file, so you can safely sum across countries.

## 2. Build the data model

### 2a. Date table
**Modeling → New table**:

```DAX
Dates =
ADDCOLUMNS (
    CALENDAR ( MIN ( covid[date] ), MAX ( covid[date] ) ),
    "Year",       YEAR ( [Date] ),
    "Month No",   MONTH ( [Date] ),
    "Month",      FORMAT ( [Date], "MMM" ),
    "Year-Month", FORMAT ( [Date], "YYYY-MM" ),
    "Quarter",    "Q" & QUARTER ( [Date] )
)
```

- Select the table → **Table tools → Mark as date table** → choose `Date`.
- Sort `Month` by `Month No` (**Column tools → Sort by column**).

### 2b. Country dimension
**Modeling → New table**:

```DAX
Countries =
SUMMARIZE ( covid, covid[iso_code], covid[location], covid[continent], covid[population] )
```

- In **Column tools**, set `location` **Data category = Country/Region** (for the map).

### 2c. Relationships (Model view)
| From | To | Cardinality |
|---|---|---|
| `covid[date]` | `Dates[Date]` | Many-to-one, single direction |
| `covid[iso_code]` | `Countries[iso_code]` | Many-to-one, single direction |

Use **`Dates`** and **`Countries`** columns in slicers and axes, not the `covid` columns.

## 3. DAX measures

Create a blank table to hold them: **Home → Enter data** → name it `_Measures` → Load.
Then add each measure with **New measure**. Choose the format in **Measure tools**.

### Core KPIs (match the Streamlit KPI cards)

```DAX
Total Cases = SUM ( covid[daily_new_cases] )
```
```DAX
Total Deaths = SUM ( covid[daily_new_deaths] )
```
> These sum the **daily** values, so they respond correctly to any date range.
> (Summing `total_cases` would add the running total once per day and inflate the number.)

```DAX
Case Fatality Rate % =
DIVIDE ( [Total Deaths], [Total Cases] ) * 100
```

```DAX
-- Running totals as of the last date in the current filter context.
-- Takes each country's latest row, then sums across countries.
Cumulative Cases =
SUMX (
    VALUES ( Countries[iso_code] ),
    CALCULATE ( MAX ( covid[total_cases] ), LASTDATE ( Dates[Date] ) )
)
```
> `MAX` on `LASTDATE` works because cumulative totals never go down within a day.
> If a country has no row on the last date it returns blank, so for a robust version use:

```DAX
Cumulative Cases (robust) =
SUMX (
    VALUES ( Countries[iso_code] ),
    CALCULATE ( MAX ( covid[total_cases] ), DATESBETWEEN ( Dates[Date], BLANK (), MAX ( Dates[Date] ) ) )
)
```

```DAX
Cumulative Deaths =
SUMX (
    VALUES ( Countries[iso_code] ),
    CALCULATE ( MAX ( covid[total_deaths] ), DATESBETWEEN ( Dates[Date], BLANK (), MAX ( Dates[Date] ) ) )
)
```

### Vaccination

```DAX
People Vaccinated =
SUMX (
    VALUES ( Countries[iso_code] ),
    CALCULATE ( MAX ( covid[people_vaccinated] ), DATESBETWEEN ( Dates[Date], BLANK (), MAX ( Dates[Date] ) ) )
)
```

```DAX
-- Only count the population of countries that actually report vaccinations
Reporting Population =
SUMX (
    FILTER ( VALUES ( Countries[iso_code] ),
             CALCULATE ( MAX ( covid[people_vaccinated] ) ) > 0 ),
    CALCULATE ( MAX ( Countries[population] ) )
)
```

```DAX
Vaccinated % = DIVIDE ( [People Vaccinated], [Reporting Population] ) * 100
```

### Per-capita

```DAX
Population = SUMX ( VALUES ( Countries[iso_code] ), CALCULATE ( MAX ( Countries[population] ) ) )
```
```DAX
Cases per Million = DIVIDE ( [Cumulative Cases], [Population] ) * 1000000
```
```DAX
Deaths per Million = DIVIDE ( [Cumulative Deaths], [Population] ) * 1000000
```

### Trend measures

```DAX
-- 7-day moving average of daily cases (for the line chart)
Cases 7-Day Avg =
AVERAGEX (
    DATESINPERIOD ( Dates[Date], MAX ( Dates[Date] ), -7, DAY ),
    CALCULATE ( SUM ( covid[daily_new_cases] ) )
)
```
```DAX
Deaths 7-Day Avg =
AVERAGEX (
    DATESINPERIOD ( Dates[Date], MAX ( Dates[Date] ), -7, DAY ),
    CALCULATE ( SUM ( covid[daily_new_deaths] ) )
)
```
```DAX
Cases MoM % =
VAR ThisMonth = [Total Cases]
VAR PrevMonth = CALCULATE ( [Total Cases], DATEADD ( Dates[Date], -1, MONTH ) )
RETURN DIVIDE ( ThisMonth - PrevMonth, PrevMonth ) * 100
```
```DAX
Cases YoY % =
VAR ThisYear = [Total Cases]
VAR PrevYear = CALCULATE ( [Total Cases], SAMEPERIODLASTYEAR ( Dates[Date] ) )
RETURN DIVIDE ( ThisYear - PrevYear, PrevYear ) * 100
```

### Ranking and peak helpers

```DAX
Country Rank by Cases =
RANKX ( ALLSELECTED ( Countries[location] ), [Cumulative Cases], , DESC, Dense )
```
```DAX
Peak 7-Day Avg =
MAXX ( VALUES ( Dates[Date] ), [Cases 7-Day Avg] )
```
```DAX
Peak Date =
VAR PeakValue = [Peak 7-Day Avg]
RETURN
    MAXX (
        FILTER ( VALUES ( Dates[Date] ), [Cases 7-Day Avg] = PeakValue ),
        Dates[Date]
    )
```

### Dynamic titles

```DAX
Selection Label =
VAR n = DISTINCTCOUNT ( Countries[location] )
RETURN
    IF ( n = 1, SELECTEDVALUE ( Countries[location] ),
         IF ( ISFILTERED ( Countries[continent] ),
              CONCATENATEX ( VALUES ( Countries[continent] ), Countries[continent], ", " ),
              "World" ) )
    & " · " & FORMAT ( MIN ( Dates[Date] ), "d MMM yyyy" )
    & " – " & FORMAT ( MAX ( Dates[Date] ), "d MMM yyyy" )
```

**Formats:** set `Total Cases`, `Total Deaths`, `Cumulative *` and `People Vaccinated` to
*Whole number* with display units = **Auto** (shows 775.9M). Set the `%` measures to
*Decimal number*, 2 decimals.

## 4. Report layout (one page, 16:9)

```
┌───────────────┬──────────────────────────────────────────────────────────┐
│               │  COVID-19 Analysis Dashboard        [Selection Label]    │
│   SLICERS     ├────────────┬────────────┬────────────┬───────────────────┤
│               │ KPI Cases  │ KPI Deaths │ KPI Vacc.  │ KPI Fatality rate │
│  Date range   ├────────────┴────────────┴────────────┴───────────────────┤
│  Continent    │  Line chart: Cases 7-Day Avg by Dates[Date]               │
│  Country      ├──────────────────────────────┬───────────────────────────┤
│               │  Filled map: Cases per Mill. │  Bar: Top 10 countries    │
│               │                              │  (Cumulative Cases)       │
│               ├──────────────────────────────┴───────────────────────────┤
│               │  Line: Vaccinated % by Dates[Date], legend = continent    │
└───────────────┴──────────────────────────────────────────────────────────┘
```

| Visual | Fields | Settings |
|---|---|---|
| **Slicer** (Date) | `Dates[Date]` | Style: *Between* |
| **Slicer** (Continent) | `Countries[continent]` | Style: *Dropdown*, multi-select on |
| **Slicer** (Country) | `Countries[location]` | Dropdown + search. Filtered by the continent slicer automatically |
| **Card** ×4 (or new *Card* visual) | `Total Cases`, `Total Deaths`, `People Vaccinated`, `Case Fatality Rate %` | Callout value 28pt bold, label 10pt grey |
| **Line chart** | X: `Dates[Date]`, Y: `Cases 7-Day Avg` | Optional second line `Total Cases` (daily) in light blue. Use **one Y axis only** |
| **Filled map** | Location: `Countries[location]`, Color saturation: `Cases per Million` | Diverging off; gradient `#cce3fd` → `#0e3d7e` |
| **Clustered bar** | Y: `Countries[location]`, X: `Cumulative Cases` | Filter pane: **Top N = 10** by `Cumulative Cases`. Data labels on |
| **Line chart** | X: `Dates[Date]`, Y: `Vaccinated %`, Legend: `Countries[continent]` | Y axis 0–100 |
| **Text box / Card** | `Selection Label` | Used as a dynamic subtitle |

Tip: for the per-capita top 10 (deaths per million), add a visual-level filter
`Countries[population] >= 1,000,000` so micro-states don't dominate.

## 5. Theme (matches the Streamlit dashboard)

Save as `covid_theme.json` and load it with **View → Themes → Browse for themes**:

```json
{
  "name": "COVID Dashboard",
  "dataColors": ["#257de0", "#f47230", "#00b894", "#f2a600",
                 "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"],
  "background": "#ffffff",
  "foreground": "#191919",
  "tableAccent": "#257de0",
  "textClasses": {
    "title":   { "fontFace": "Segoe UI Semibold", "fontSize": 14, "color": "#191919" },
    "label":   { "fontFace": "Segoe UI", "fontSize": 10, "color": "#666666" },
    "callout": { "fontFace": "Segoe UI Semibold", "fontSize": 28, "color": "#191919" }
  },
  "visualStyles": {
    "*": { "*": {
      "background": [{ "color": { "solid": { "color": "#ffffff" } } }],
      "border":     [{ "show": true, "color": { "solid": { "color": "#e7e7e7" } }, "radius": 8 }]
    } }
  }
}
```

**Fixed continent colours** (the same as in the Python charts). Set them under
*Format → Lines/Data colors* for each continent:

| Continent | Colour |
|---|---|
| Asia | `#257de0` (blue) |
| Europe | `#f47230` (orange) |
| North America | `#00b894` (aqua) |
| South America | `#f2a600` (yellow) |
| Africa | `#ee7fac` (pink) |
| Oceania | `#008a17` (green) |

Page background: `#f9f9f9`. Gridlines: `#e7e7e7`, solid, thin.

## 6. Finishing touches

- **Tooltips:** add `Cases per Million`, `Deaths per Million` and `Vaccinated %` to the map's
  tooltip well.
- **Drill-through page:** create a "Country detail" page with `Countries[location]` as a
  drill-through field, a 7-day line chart, KPI cards, and `Peak Date` / `Peak 7-Day Avg` cards.
- **Data note:** add a small text box: *"Most countries report weekly since 2023; use 7-day averages for trends."*
- **Refresh:** re-run `python src/collect.py --force`, `clean.py` and `transform.py`, then
  **Home → Refresh** in Power BI.
- **Publish:** **Home → Publish** to the Power BI Service, then pin the visuals to a dashboard.

## 7. Check your numbers

With no filters applied, your cards should match the Streamlit dashboard:

| Measure | Expected |
|---|---|
| Total Cases (sum of daily) | 775,935,057 (≈ 775.94M) |
| Total Deaths (sum of daily) | 7,061,094 (≈ 7.06M) |
| Cumulative Cases (latest totals) | 775,866,783 |
| Cumulative Deaths (latest totals) | 7,057,132 |
| Case Fatality Rate % | 0.91 |
| Countries | 239 |

The sum of daily values is slightly higher (+0.01%) than the official cumulative totals. About 19
countries revised their totals **down** once, and the pipeline sets those negative days to 0
(see `src/transform.py`). Use the `Cumulative` measures when you need the official totals.

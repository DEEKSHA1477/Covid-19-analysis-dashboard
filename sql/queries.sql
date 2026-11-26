-- =====================================================================
-- COVID-19 Analysis - SQL queries (SQLite)
-- Database: data/covid.db   (built by src/load_db.py)
--
-- Tables
--   countries   (iso_code PK, location, continent, population, gdp_per_capita, ...)
--   covid_daily (iso_code, date, total_cases, total_deaths, daily_new_cases,
--                cases_7day_avg, case_fatality_rate, vaccinated_pct, ...)
--   aggregates  (World / continent / income-group rows - never mix with countries)
--
-- Run them all with:  python src/run_queries.py
-- Each query starts with a line "-- Qn: title" so the runner can split them.
-- =====================================================================


-- Q1: Top 10 countries by total confirmed cases
-- Idea: take each country's most recent row (MAX(date)) and sort by total_cases.
WITH latest AS (
    SELECT iso_code, MAX(date) AS last_date
    FROM covid_daily
    GROUP BY iso_code
)
SELECT d.location,
       d.continent,
       CAST(d.total_cases  AS INTEGER) AS total_cases,
       CAST(d.total_deaths AS INTEGER) AS total_deaths
FROM covid_daily d
JOIN latest l ON d.iso_code = l.iso_code AND d.date = l.last_date
ORDER BY d.total_cases DESC
LIMIT 10;


-- Q2: Global monthly trend of new cases and deaths
-- Sum every country's daily numbers per calendar month.
SELECT year_month,
       CAST(SUM(daily_new_cases)  AS INTEGER) AS new_cases,
       CAST(SUM(daily_new_deaths) AS INTEGER) AS new_deaths
FROM covid_daily
GROUP BY year_month
ORDER BY year_month;


-- Q3: Highest case fatality rate (countries with 100,000+ cases)
-- The case threshold avoids tiny countries where a few deaths give extreme rates.
WITH latest AS (
    SELECT iso_code, MAX(date) AS last_date FROM covid_daily GROUP BY iso_code
)
SELECT d.location,
       CAST(d.total_cases  AS INTEGER) AS total_cases,
       CAST(d.total_deaths AS INTEGER) AS total_deaths,
       ROUND(d.case_fatality_rate, 2)  AS cfr_pct
FROM covid_daily d
JOIN latest l ON d.iso_code = l.iso_code AND d.date = l.last_date
WHERE d.total_cases >= 100000
ORDER BY d.case_fatality_rate DESC
LIMIT 10;


-- Q4: Highest deaths per million (countries with 1M+ population)
-- Per-capita numbers make big and small countries comparable.
WITH latest AS (
    SELECT iso_code, MAX(date) AS last_date FROM covid_daily GROUP BY iso_code
)
SELECT d.location,
       c.population,
       ROUND(d.deaths_per_million, 0) AS deaths_per_million
FROM covid_daily d
JOIN latest    l ON d.iso_code = l.iso_code AND d.date = l.last_date
JOIN countries c ON d.iso_code = c.iso_code
WHERE c.population >= 1000000
ORDER BY d.deaths_per_million DESC
LIMIT 10;


-- Q5: Vaccination progress - share with at least one dose, end of each year
-- MAX() works because vaccinated_pct only grows over time (it is cumulative).
SELECT location,
       ROUND(MAX(CASE WHEN year = 2021 THEN vaccinated_pct END), 1) AS pct_end_2021,
       ROUND(MAX(CASE WHEN year = 2022 THEN vaccinated_pct END), 1) AS pct_end_2022,
       ROUND(MAX(vaccinated_pct), 1)                                AS pct_latest
FROM covid_daily
WHERE location IN ('United States', 'India', 'China', 'Brazil', 'Germany',
                   'United Kingdom', 'Japan', 'Nigeria', 'South Africa', 'Indonesia')
GROUP BY location
ORDER BY pct_latest DESC;


-- Q6: Continent comparison - cases, deaths, deaths per million, CFR
-- Uses each country's latest row, then aggregates by continent.
WITH latest AS (
    SELECT d.*
    FROM covid_daily d
    JOIN (SELECT iso_code, MAX(date) AS last_date FROM covid_daily GROUP BY iso_code) l
      ON d.iso_code = l.iso_code AND d.date = l.last_date
)
SELECT l.continent,
       COUNT(*)                                       AS countries,
       CAST(SUM(l.total_cases)  AS INTEGER)           AS total_cases,
       CAST(SUM(l.total_deaths) AS INTEGER)           AS total_deaths,
       ROUND(SUM(l.total_deaths) * 1e6 / SUM(c.population), 0) AS deaths_per_million,
       ROUND(SUM(l.total_deaths) * 100.0 / SUM(l.total_cases), 2) AS cfr_pct
FROM latest l
JOIN countries c ON l.iso_code = c.iso_code
GROUP BY l.continent
ORDER BY total_cases DESC;


-- Q7: Peak wave per country - the day with the highest 7-day average
-- Window function: rank each country's days by cases_7day_avg, keep rank 1.
WITH ranked AS (
    SELECT location, date, cases_7day_avg,
           ROW_NUMBER() OVER (PARTITION BY location
                              ORDER BY cases_7day_avg DESC, date) AS rn
    FROM covid_daily
)
SELECT location,
       date                             AS peak_date,
       CAST(cases_7day_avg AS INTEGER)  AS peak_7day_avg_cases
FROM ranked
WHERE rn = 1
ORDER BY peak_7day_avg_cases DESC
LIMIT 10;


-- Q8: Deadliest month for each continent
-- Step 1: monthly deaths per continent. Step 2: keep the top month per continent.
WITH monthly AS (
    SELECT continent, year_month, SUM(daily_new_deaths) AS deaths
    FROM covid_daily
    GROUP BY continent, year_month
),
ranked AS (
    SELECT *, RANK() OVER (PARTITION BY continent ORDER BY deaths DESC) AS rnk
    FROM monthly
)
SELECT continent, year_month AS deadliest_month, CAST(deaths AS INTEGER) AS deaths
FROM ranked
WHERE rnk = 1
ORDER BY deaths DESC;


-- Q9: Yearly totals with year-over-year change
-- LAG() looks at the previous row (the previous year).
WITH yearly AS (
    SELECT year,
           SUM(daily_new_cases)  AS cases,
           SUM(daily_new_deaths) AS deaths
    FROM covid_daily
    GROUP BY year
)
SELECT year,
       CAST(cases  AS INTEGER) AS new_cases,
       CAST(deaths AS INTEGER) AS new_deaths,
       ROUND((cases - LAG(cases) OVER (ORDER BY year)) * 100.0
             / LAG(cases) OVER (ORDER BY year), 1) AS cases_yoy_pct,
       ROUND(deaths * 100.0 / cases, 2)            AS period_cfr_pct
FROM yearly
ORDER BY year;


-- Q10: Do richer countries have more vaccination coverage?
-- Bucket countries into GDP-per-capita bands and average their latest vaccination %.
WITH latest_vax AS (
    SELECT iso_code, MAX(vaccinated_pct) AS vaccinated_pct
    FROM covid_daily
    GROUP BY iso_code
)
SELECT CASE
         WHEN c.gdp_per_capita <  5000 THEN '1. < $5k'
         WHEN c.gdp_per_capita < 15000 THEN '2. $5k-15k'
         WHEN c.gdp_per_capita < 30000 THEN '3. $15k-30k'
         ELSE                               '4. $30k+'
       END                              AS gdp_band,
       COUNT(*)                         AS countries,
       ROUND(AVG(v.vaccinated_pct), 1)  AS avg_vaccinated_pct
FROM countries c
JOIN latest_vax v ON c.iso_code = v.iso_code
WHERE c.gdp_per_capita IS NOT NULL
  AND v.vaccinated_pct IS NOT NULL
GROUP BY gdp_band
ORDER BY gdp_band;

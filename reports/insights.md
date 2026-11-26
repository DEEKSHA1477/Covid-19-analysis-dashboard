# COVID-19: Key Insights

**Data:** Our World in Data COVID-19 dataset (WHO case and death figures), 239 countries,
1 Jan 2020 – 14 Aug 2024. After cleaning, the totals are **775.9 million confirmed cases** and
**7.06 million confirmed deaths**. These match OWID's own "World" row exactly.

All numbers below come from `src/analyze.py` (saved in `reports/key_stats.json`) and
`sql/queries.sql` (results in `reports/sql_results.md`).

---

### 1. 2022 had the most cases; 2020–21 had the most deaths
| Year | New cases | New deaths | Deaths per case |
|---|---|---|---|
| 2020 | 80.3M | 1.90M | 2.36% |
| 2021 | 200.3M | 3.55M | 1.77% |
| 2022 | **424.0M** | 1.25M | **0.29%** |
| 2023 | 69.2M | 0.32M | 0.47% |
| 2024 (to Aug) | 2.1M | 0.04M | 2.05%* |

2022 alone accounts for **55% of all recorded cases**, yet **77% of all deaths** happened in
2020–2021, before vaccines and Omicron's milder profile. *The 2024 rate is high because almost
nobody was being tested any more, so only severe cases were recorded.

![Global cases](01_global_cases_trend.png)

### 2. The case fatality rate fell about 7× during the pandemic
The global case fatality rate (cumulative deaths ÷ cumulative cases) peaked near **8% in April 2020**.
It then fell to **6.8% (Jun 2020) → 2.2% (Jun 2021) → 1.2% (Jun 2022) → 0.91% (Jun 2023)**, and has
stayed flat since. Vaccination, better treatment and much wider testing (more mild cases counted)
all helped.

![CFR trend](07_global_cfr_trend.png)

### 3. Six global waves, and two of them were much larger than the rest
The peak detector on the global 7-day average found waves in **Jan 2021 (715K/day), Apr 2021
(814K), Aug 2021 (657K), Jan 2022 (3.36M), Jul 2022 (1.03M) and Dec 2022 (6.32M/day)**.
- **Omicron (January 2022)** was the most widespread wave: **67 of the 1M+ population countries hit their
  all-time peak in Jan 2022**, and 32 more in Feb 2022.
- **December 2022** was the largest single wave. It was driven almost entirely by **China** after zero-COVID
  ended (5.78M cases/day at its peak on 25 Dec 2022).
- **Deaths** peaked earlier: **14.8K/day in January 2021** (Alpha wave), then 13.7K/day in May 2021
  (Delta, led by India).

![Peak waves](08_country_peak_waves.png)

### 4. Europe and the Americas were hit hardest per person; Africa's figures are an undercount
| Continent | Share of cases | Share of population | Deaths per million | CFR |
|---|---|---|---|---|
| South America | 8.9% | 5.5% | **3,100** | 1.97% |
| Europe | **32.6%** | 9.4% | 2,813 | 0.83% |
| North America | 16.0% | 7.5% | 2,784 | 1.34% |
| Oceania | 1.9% | 0.6% | 731 | 0.22% |
| Asia | 38.9% | 59.2% | 347 | 0.54% |
| Africa | 1.7% | 17.9% | **182** | 1.97% |

Europe recorded about a third of all cases with under a tenth of the world's population. Africa
recorded **1.7% of cases with 17.9% of the population**. Its high fatality rate (1.97%) points to
limited testing, so many mild cases were never counted, rather than to a small epidemic.

### 5. Peru and Eastern Europe had the highest death tolls per person
Among countries with 1M+ people, **Peru had the most deaths per million (6,490)**, followed by
**Bulgaria (5,706), Bosnia & Herzegovina (5,069), Hungary (4,921) and North Macedonia (4,766)**.
Eight of the top ten are in Central and Eastern Europe. Peru also has the highest fatality rate of
any country with 100K+ cases (**4.88%**), ahead of Egypt (4.81%) and Mexico (4.39%). At the other
end, Singapore (0.07%), South Korea (0.10%) and New Zealand (0.16%) had the lowest.

![Deaths per million](05_top10_deaths_per_million.png)

### 6. Raw case counts mostly reflect population size and testing
The top countries by total cases are the **United States (103.4M), China (99.4M) and India (45.0M)**,
followed by France, Germany and Brazil (37.5–39.0M each). Per capita, though, the leaders are small,
well-tested countries such as **Austria (680K cases per million), South Korea and Slovenia**.
There, confirmed cases add up to about two thirds of the population (reinfections included). Countries
that tested heavily simply saw more of their epidemic.

### 7. Vaccination coverage followed wealth
By the end of 2023 (% of the population with at least one dose, reporting countries):
**South America 86%, Asia 78%, North America 77%, Europe 70%, Oceania 65%, Africa 39%.**
Grouping countries by GDP per capita shows a clear gradient:

| GDP per capita | Countries | Avg. vaccinated |
|---|---|---|
| < $5k | 51 | **42.0%** |
| $5k–15k | 55 | 59.2% |
| $15k–30k | 41 | 65.4% |
| $30k+ | 43 | **80.7%** |

The correlation between log(GDP per capita) and vaccination % is **r = 0.56**. Nigeria went from
**4.7% at the end of 2021 to 42.9%**, while China reached **88% by the end of 2021**.

![Vaccination](06_vaccination_progress.png)

### 8. Age was the strongest predictor of deaths per million
Across countries, deaths per million correlate most with **share of people aged 65+ (r = 0.67)** and
**median age (r = 0.65)**, then life expectancy (0.47). These are all markers of older populations.
GDP per capita is only weakly related (0.24). Older, richer countries report *more* deaths per
person, partly because of real age risk and partly because they record deaths more completely.

---

## Caveats
- **Reporting changed over time.** Since 2023 most countries report weekly, and testing collapsed
  after 2022. Trend charts therefore use 7-day averages, and post-2022 case counts understate true infections.
- **Confirmed ≠ actual.** Case and death counts depend on testing and death registration, which vary
  widely between countries. Excess-mortality studies suggest the true death toll is several times higher.
- **Data cleaning choices** (explained in the `src/` scripts): about 19 downward revisions were set to 0
  in the daily series, CFR is left blank below 100 cases, and vaccination % is capped at 100%.

"""
COVID-19 Analysis Dashboard (Streamlit + Plotly)
------------------------------------------------
Run from the project root:

    streamlit run dashboard/app.py

Reads data/processed/covid_final.csv (built by src/transform.py).

Layout
  Sidebar : continent, country and date-range filters (+ map metric)
  Row 1   : KPI cards - cases, deaths, people vaccinated, fatality rate
  Row 2   : daily cases over time with the 7-day average
  Row 3   : choropleth world map
  Row 4   : top-10 countries bar chart | vaccination progress
Every chart and KPI uses the same filtered data, so the numbers always agree.
"""
import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

# Make src/ importable so the dashboard shares the project's colour theme
ROOT = Path(__file__).resolve().parent.parent
sys.path.append(str(ROOT / "src"))
from theme import (CONTINENT_COLORS, PRIMARY, PRIMARY_DARK, SEQUENTIAL_BLUES,  # noqa: E402
                   INK, INK_2, GRID, AXIS, SURFACE, FONT)

DATA_FILE = ROOT / "data" / "processed" / "covid_final.csv"

# Only load the columns the dashboard needs (faster, less memory)
COLUMNS = ["iso_code", "continent", "location", "date", "population",
           "total_cases", "total_deaths", "daily_new_cases", "daily_new_deaths",
           "people_vaccinated", "cases_per_million", "deaths_per_million",
           "case_fatality_rate", "vaccinated_pct"]

# Metrics the user can choose for the map and the top-10 chart
METRICS = {
    "Total cases": "total_cases",
    "Total deaths": "total_deaths",
    "Cases per million": "cases_per_million",
    "Deaths per million": "deaths_per_million",
    "Case fatality rate (%)": "case_fatality_rate",
    "Vaccinated, 1+ dose (%)": "vaccinated_pct",
}

st.set_page_config(page_title="COVID-19 Analysis Dashboard", page_icon="🦠",
                   layout="wide")


# ---------------------------------------------------------------------------
# Styling
# ---------------------------------------------------------------------------
st.markdown(f"""
<style>
  .block-container {{ padding-top: 2rem; padding-bottom: 2rem; }}
  .kpi-card {{
      background: {SURFACE};
      border: 1px solid rgba(11,11,11,0.10);
      border-radius: 10px;
      padding: 16px 20px;
  }}
  .kpi-label {{ color: {INK_2}; font-size: 0.85rem; margin-bottom: 4px; }}
  .kpi-value {{ color: {INK}; font-size: 1.9rem; font-weight: 700; line-height: 1.2; }}
  .kpi-note  {{ color: {INK_2}; font-size: 0.78rem; margin-top: 4px; }}
  .kpi-bar   {{ height: 3px; width: 36px; border-radius: 2px; margin-bottom: 10px;
                background: {PRIMARY}; }}
  h1 {{ font-size: 1.9rem !important; }}
</style>
""", unsafe_allow_html=True)


def base_layout(fig: go.Figure, title: str, height: int = 380) -> go.Figure:
    """Apply the shared look to every Plotly figure."""
    fig.update_layout(
        title=dict(text=title, x=0, xanchor="left", font=dict(size=16, color=INK)),
        height=height,
        margin=dict(l=10, r=10, t=50, b=10),
        paper_bgcolor=SURFACE,
        plot_bgcolor=SURFACE,
        font=dict(family=FONT, color=INK_2, size=12),
        hoverlabel=dict(bgcolor="white", font=dict(color=INK, family=FONT)),
        legend=dict(orientation="h", yanchor="bottom", y=1.0, x=0, title=None),
    )
    fig.update_xaxes(showgrid=False, linecolor=AXIS, ticks="")
    fig.update_yaxes(gridcolor=GRID, zeroline=False, linecolor=AXIS)
    return fig


def human(n: float) -> str:
    """1_234_567 -> '1.23M'."""
    if pd.isna(n):
        return "n/a"
    for div, suffix in [(1e9, "B"), (1e6, "M"), (1e3, "K")]:
        if abs(n) >= div:
            return f"{n / div:.2f}{suffix}"
    return f"{n:,.0f}"


def kpi_card(col, label: str, value: str, note: str = "") -> None:
    col.markdown(f"""
        <div class="kpi-card">
          <div class="kpi-bar"></div>
          <div class="kpi-label">{label}</div>
          <div class="kpi-value">{value}</div>
          <div class="kpi-note">{note}</div>
        </div>""", unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------
@st.cache_data(show_spinner="Loading COVID-19 data ...")
def load_data() -> pd.DataFrame:
    df = pd.read_csv(DATA_FILE, usecols=COLUMNS, parse_dates=["date"])
    return df


if not DATA_FILE.exists():
    st.error(f"Data file not found: `{DATA_FILE}`.\n\nRun the pipeline first:\n"
             "`python src/collect.py && python src/clean.py && python src/transform.py`")
    st.stop()

df = load_data()


# ---------------------------------------------------------------------------
# Sidebar filters
# ---------------------------------------------------------------------------
st.sidebar.header("Filters")

min_date, max_date = df["date"].min().date(), df["date"].max().date()
date_range = st.sidebar.date_input("Date range", value=(min_date, max_date),
                                   min_value=min_date, max_value=max_date)
# While the user is picking, date_input can briefly return a single date
if isinstance(date_range, (tuple, list)) and len(date_range) == 2:
    start_date, end_date = date_range
else:
    start_date, end_date = min_date, max_date

all_continents = sorted(df["continent"].unique())
continents = st.sidebar.multiselect("Continent", all_continents,
                                    placeholder="All continents")

# Country list only offers countries in the chosen continents
country_pool = df if not continents else df[df["continent"].isin(continents)]
countries = st.sidebar.multiselect("Country", sorted(country_pool["location"].unique()),
                                   placeholder="All countries")

metric_label = st.sidebar.selectbox("Map & ranking metric", list(METRICS), index=2)
metric = METRICS[metric_label]

show_raw = st.sidebar.checkbox("Show raw daily reports on the line chart", value=False,
                               help="Most countries report weekly since 2023, so raw "
                                    "values spike once a week. Off = 7-day average only.")

st.sidebar.caption("Leave Continent / Country empty to include everything.")
st.sidebar.markdown("---")
st.sidebar.caption("Source: [Our World in Data](https://github.com/owid/covid-19-data) "
                   "(WHO case/death data). Most countries report weekly since 2023.")

# Apply the filters
mask = df["date"].between(pd.Timestamp(start_date), pd.Timestamp(end_date))
if continents:
    mask &= df["continent"].isin(continents)
if countries:
    mask &= df["location"].isin(countries)
fdf = df[mask]

if fdf.empty:
    st.warning("No data for this combination of filters. Try widening them.")
    st.stop()

# Latest row per country inside the selected period (for snapshot metrics)
latest = fdf.sort_values("date").groupby("location").tail(1)


# ---------------------------------------------------------------------------
# Header + KPI cards
# ---------------------------------------------------------------------------
scope = ", ".join(countries) if countries else (", ".join(continents) if continents else "World")
if len(scope) > 80:
    scope = scope[:77] + "..."
st.title("COVID-19 Analysis Dashboard")
st.caption(f"**{scope}** · {start_date:%d %b %Y} – {end_date:%d %b %Y} · "
           f"{fdf['location'].nunique()} countries")

# Cases / deaths reported INSIDE the selected period
period_cases = fdf["daily_new_cases"].sum()
period_deaths = fdf["daily_new_deaths"].sum()
period_cfr = period_deaths / period_cases * 100 if period_cases else float("nan")
# Vaccination is cumulative: take the latest known value per country
vaccinated = latest["people_vaccinated"].sum()
pop_reporting = latest.loc[latest["people_vaccinated"].notna(), "population"].sum()
vax_pct = vaccinated / pop_reporting * 100 if pop_reporting else float("nan")

k1, k2, k3, k4 = st.columns(4)
kpi_card(k1, "Confirmed cases", human(period_cases), "reported in selected period")
kpi_card(k2, "Deaths", human(period_deaths), "reported in selected period")
kpi_card(k3, "People vaccinated (1+ dose)", human(vaccinated),
         f"{vax_pct:.1f}% of reporting population" if vaccinated else "no data reported")
kpi_card(k4, "Case fatality rate", f"{period_cfr:.2f}%" if period_cases else "n/a",
         "deaths ÷ cases in period")
st.write("")


# ---------------------------------------------------------------------------
# Line chart: daily cases + 7-day average
# ---------------------------------------------------------------------------
daily = fdf.groupby("date").agg(cases=("daily_new_cases", "sum"),
                                countries=("location", "nunique"))
# The last few days of the dataset only cover a handful of countries; drop
# dates covered by < 90% of the selected countries so the line doesn't
# fall off a cliff at the end.
daily = daily[daily["countries"] >= daily["countries"].max() * 0.9]
daily["avg7"] = daily["cases"].rolling(7, min_periods=1).mean()

fig_line = go.Figure()
if show_raw:
    fig_line.add_bar(x=daily.index, y=daily["cases"], name="Reported daily",
                     marker_color="#cce3fd", marker_line_width=0,
                     hovertemplate="%{y:,.0f}<extra>Reported</extra>")
fig_line.add_scatter(x=daily.index, y=daily["avg7"], name="7-day average",
                     mode="lines", line=dict(color=PRIMARY, width=2),
                     fill="tozeroy", fillcolor="rgba(37,125,224,0.08)",
                     hovertemplate="%{y:,.0f}<extra>7-day avg</extra>")
base_layout(fig_line, "New cases per day (7-day average)")
fig_line.update_layout(hovermode="x unified", bargap=0, showlegend=show_raw)
if show_raw and daily["avg7"].max() > 0:
    # Raw weekly reports spike far above the trend; cap the axis so the average stays readable
    fig_line.update_yaxes(range=[0, daily["avg7"].max() * 1.6])
st.plotly_chart(fig_line, width="stretch")
st.caption("Most countries report weekly since 2023, so the 7-day average is the reliable trend. "
           "Tick *Show raw daily reports* in the sidebar to see the reported values.")


# ---------------------------------------------------------------------------
# Choropleth map
# ---------------------------------------------------------------------------
map_data = latest.dropna(subset=[metric])
fig_map = go.Figure(go.Choropleth(
    locations=map_data["iso_code"],
    z=map_data[metric],
    text=map_data["location"],
    colorscale=[[i / (len(SEQUENTIAL_BLUES) - 1), c] for i, c in enumerate(SEQUENTIAL_BLUES)],
    marker_line_color="white",
    marker_line_width=0.5,
    colorbar=dict(title=None, thickness=12, len=0.7),
    hovertemplate="<b>%{text}</b><br>" + metric_label + ": %{z:,.2f}<extra></extra>",
))
base_layout(fig_map, f"{metric_label} by country (latest in period)", height=480)
fig_map.update_geos(showframe=False, showcoastlines=False, projection_type="natural earth",
                    showcountries=True, countrycolor="#e7e7e7", landcolor="#f3f3f3",
                    bgcolor=SURFACE)
st.plotly_chart(fig_map, width="stretch")


# ---------------------------------------------------------------------------
# Top 10 bar chart  |  vaccination progress
# ---------------------------------------------------------------------------
left, right = st.columns(2)

with left:
    ranking = latest
    # Per-capita metrics are noisy for micro-states, so rank only 1M+ populations
    if metric in ("cases_per_million", "deaths_per_million", "case_fatality_rate", "vaccinated_pct"):
        ranking = ranking[ranking["population"] >= 1_000_000]
    if metric == "case_fatality_rate":
        ranking = ranking[ranking["total_cases"] >= 100_000]
    top10 = ranking.nlargest(10, metric).sort_values(metric)
    fig_bar = go.Figure(go.Bar(
        x=top10[metric], y=top10["location"], orientation="h",
        marker=dict(color=PRIMARY, cornerradius=4),
        # Percent metrics get 1 decimal; counts are shortened (680,312 -> 680.31K)
        text=[f"{v:.1f}%" if metric in ("case_fatality_rate", "vaccinated_pct") else human(v)
              for v in top10[metric]],
        textposition="outside", cliponaxis=False,
        hovertemplate="<b>%{y}</b><br>%{x:,.2f}<extra></extra>",
    ))
    base_layout(fig_bar, f"Top 10 countries · {metric_label}", height=420)
    # Leave 20% headroom on the right so the value labels are never cut off
    fig_bar.update_xaxes(showgrid=True, gridcolor=GRID, range=[0, top10[metric].max() * 1.2])
    fig_bar.update_yaxes(showgrid=False)
    st.plotly_chart(fig_bar, width="stretch")
    if metric != "total_cases" and metric != "total_deaths":
        st.caption("Per-capita rankings include countries with 1M+ people only "
                   "(CFR also requires 100K+ cases).")

with right:
    # Up to 6 selected countries -> one line each; otherwise one line per continent.
    vax = fdf.dropna(subset=["people_vaccinated"])
    fig_vax = go.Figure()
    if countries and len(countries) <= 6:
        palette = list(CONTINENT_COLORS.values())
        for i, country in enumerate(countries):
            s = vax[vax["location"] == country]
            fig_vax.add_scatter(x=s["date"], y=s["vaccinated_pct"], name=country,
                                mode="lines", line=dict(color=palette[i], width=2),
                                hovertemplate="%{y:.1f}%<extra>" + country + "</extra>")
    else:
        # Weighted by population: sum(vaccinated) / sum(population), counting only
        # countries that report vaccinations (forward-filled per country).
        rep = fdf[fdf["location"].isin(vax["location"].unique())].copy()
        rep["people_vaccinated"] = rep.groupby("location")["people_vaccinated"].ffill().fillna(0)
        g = rep.groupby(["date", "continent"])[["people_vaccinated", "population"]].sum()
        pct = (g["people_vaccinated"] / g["population"] * 100).unstack()
        pct = pct[pct.index >= "2020-12-01"]
        pct = pct[pct.index <= "2023-12-31"]   # reporting mostly stops after 2023
        for continent in [c for c in CONTINENT_COLORS if c in pct.columns]:
            fig_vax.add_scatter(x=pct.index, y=pct[continent], name=continent,
                                mode="lines",
                                line=dict(color=CONTINENT_COLORS[continent], width=2),
                                hovertemplate="%{y:.1f}%<extra>" + continent + "</extra>")
    base_layout(fig_vax, "Vaccination progress (% with 1+ dose)", height=420)
    # Legend under the plot so it never collides with the title
    fig_vax.update_layout(hovermode="x unified",
                          legend=dict(orientation="h", yanchor="top", y=-0.12, x=0))
    fig_vax.update_yaxes(range=[0, 100], ticksuffix="%")
    st.plotly_chart(fig_vax, width="stretch")


# ---------------------------------------------------------------------------
# Data table (every number on the page is reachable without hovering)
# ---------------------------------------------------------------------------
with st.expander("Show data table (latest values per country in the selected period)"):
    table = (latest[["location", "continent", "total_cases", "total_deaths",
                     "cases_per_million", "deaths_per_million",
                     "case_fatality_rate", "vaccinated_pct"]]
             .sort_values("total_cases", ascending=False)
             .reset_index(drop=True))
    st.dataframe(table, width="stretch", hide_index=True)
    st.download_button("Download CSV", table.to_csv(index=False),
                       file_name="covid_filtered.csv", mime="text/csv")

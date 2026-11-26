"""
COVID-19 Analysis Dashboard (Streamlit + Plotly)
------------------------------------------------
Run from the project folder:

    streamlit run dashboard/app.py

Reads data/processed/covid_final.csv (built by src/transform.py).

Layout
  Sidebar : time-period presets, continent & country filters, reset button
  Header  : title + badges describing the current selection
  KPIs    : cases, deaths, vaccinated %, fatality rate (each with a sparkline)
  Tabs    : Trends | World map | Rankings | Compare countries | Vaccination | Data
Every tab uses the same filtered data, so the numbers always agree.
"""
import sys
from datetime import date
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

COLUMNS = ["iso_code", "continent", "location", "date", "population",
           "total_cases", "total_deaths", "daily_new_cases", "daily_new_deaths",
           "cases_7day_avg", "deaths_7day_avg", "people_vaccinated",
           "cases_per_million", "deaths_per_million", "case_fatality_rate",
           "vaccinated_pct", "gdp_per_capita"]

# Short label -> (column, long label, is_percent)
METRICS = {
    "Cases": ("total_cases", "Total cases", False),
    "Deaths": ("total_deaths", "Total deaths", False),
    "Cases / 1M": ("cases_per_million", "Cases per million people", False),
    "Deaths / 1M": ("deaths_per_million", "Deaths per million people", False),
    "Fatality %": ("case_fatality_rate", "Case fatality rate (%)", True),
    "Vaccinated %": ("vaccinated_pct", "Population with 1+ dose (%)", True),
}

# Categorical palette in fixed order (colour-blind validated, see src/theme.py)
SERIES_COLORS = list(CONTINENT_COLORS.values())

PERIODS = ["All time", "2020", "2021", "2022", "2023–24", "Custom"]

st.set_page_config(page_title="COVID-19 Dashboard", page_icon="🦠", layout="wide",
                   initial_sidebar_state="expanded")


# ---------------------------------------------------------------------------
# Styling
# ---------------------------------------------------------------------------
st.markdown(f"""
<style>
  .block-container {{ padding-top: 1.6rem; padding-bottom: 3rem; max-width: 1400px; }}
  h1 {{ font-size: 1.85rem !important; font-weight: 700 !important; margin-bottom: 0 !important; }}
  /* KPI cards */
  [data-testid="stMetric"] {{ background: {SURFACE}; border-radius: 12px; }}
  [data-testid="stMetricLabel"] p {{ color: {INK_2}; font-size: 0.85rem; }}
  [data-testid="stMetricValue"] {{ font-size: 1.85rem; font-weight: 700; color: {INK}; }}
  /* Tabs */
  .stTabs [data-baseweb="tab-list"] {{ gap: 6px; border-bottom: 1px solid {GRID}; }}
  .stTabs [data-baseweb="tab"] {{ padding: 8px 14px; font-weight: 600; }}
  /* Bordered chart containers */
  [data-testid="stVerticalBlockBorderWrapper"] {{ background: {SURFACE}; border-radius: 12px; }}
  /* Sidebar */
  section[data-testid="stSidebar"] {{ border-right: 1px solid {GRID}; }}
  section[data-testid="stSidebar"] h2 {{ font-size: 1.05rem; }}
  .sb-brand {{ font-size: 1.15rem; font-weight: 700; color: {INK}; margin-bottom: 2px; }}
  .sb-sub {{ color: {INK_2}; font-size: 0.8rem; margin-bottom: 8px; }}
  .fact-label {{ color: {INK_2}; font-size: 0.78rem; }}
  .fact-value {{ color: {INK}; font-size: 1.05rem; font-weight: 600; }}
</style>
""", unsafe_allow_html=True)

PLOTLY_CONFIG = {"displayModeBar": False}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def human(n: float, decimals: int = 2) -> str:
    """1_234_567 -> '1.23M'."""
    if n is None or pd.isna(n):
        return "–"
    for div, suffix in [(1e9, "B"), (1e6, "M"), (1e3, "K")]:
        if abs(n) >= div:
            return f"{n / div:.{decimals}f}{suffix}"
    return f"{n:,.0f}"


def fmt_metric(value: float, is_pct: bool) -> str:
    return f"{value:.1f}%" if is_pct else human(value)


def style(fig: go.Figure, title: str | None = None, height: int = 380) -> go.Figure:
    """Shared look for every Plotly figure."""
    fig.update_layout(
        title=dict(text=title, x=0, xanchor="left", font=dict(size=15, color=INK)) if title else None,
        height=height,
        margin=dict(l=8, r=8, t=48 if title else 12, b=8),
        paper_bgcolor=SURFACE, plot_bgcolor=SURFACE,
        font=dict(family=FONT, color=INK_2, size=12),
        hoverlabel=dict(bgcolor="white", bordercolor=GRID, font=dict(color=INK, family=FONT)),
        legend=dict(orientation="h", yanchor="top", y=-0.1, x=0, title=None),
    )
    fig.update_xaxes(showgrid=False, linecolor=AXIS, ticks="")
    fig.update_yaxes(gridcolor=GRID, zeroline=False, linecolor=AXIS)
    return fig


def fact(col, label: str, value: str) -> None:
    col.markdown(f'<div class="fact-label">{label}</div><div class="fact-value">{value}</div>',
                 unsafe_allow_html=True)


def complete_dates(daily: pd.DataFrame) -> pd.DataFrame:
    """Drop the final days covered by <90% of countries (only a few report after Aug 4 2024)."""
    return daily[daily["countries"] >= daily["countries"].max() * 0.9]


def vaccination_share(frame: pd.DataFrame, by: str | None = "continent") -> pd.DataFrame | pd.Series:
    """
    Population-weighted % with 1+ dose over time. Only countries that ever
    report vaccinations count (their gaps are forward-filled), so
    non-reporting countries don't drag the share down.
    """
    reporters = frame.loc[frame["people_vaccinated"].notna(), "location"].unique()
    rep = frame[frame["location"].isin(reporters)].copy()
    if rep.empty:
        return pd.DataFrame()
    rep["people_vaccinated"] = rep.groupby("location")["people_vaccinated"].ffill().fillna(0)
    keys = ["date", by] if by else ["date"]
    g = rep.groupby(keys)[["people_vaccinated", "population"]].sum()
    pct = g["people_vaccinated"] / g["population"] * 100
    pct = pct.unstack() if by else pct
    return pct[(pct.index >= "2020-12-01") & (pct.index <= "2023-12-31")]


# ---------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------
@st.cache_data(show_spinner="Loading COVID-19 data …")
def load_data() -> pd.DataFrame:
    return pd.read_csv(DATA_FILE, usecols=COLUMNS, parse_dates=["date"])


if not DATA_FILE.exists():
    st.error(f"Data file not found: `{DATA_FILE}`.\n\nRun the pipeline first:\n"
             "`python src/collect.py && python src/clean.py && python src/transform.py`")
    st.stop()

df = load_data()
MIN_DATE, MAX_DATE = df["date"].min().date(), df["date"].max().date()
PERIOD_RANGES = {
    "All time": (MIN_DATE, MAX_DATE),
    "2020": (date(2020, 1, 1), date(2020, 12, 31)),
    "2021": (date(2021, 1, 1), date(2021, 12, 31)),
    "2022": (date(2022, 1, 1), date(2022, 12, 31)),
    "2023–24": (date(2023, 1, 1), MAX_DATE),
}


# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------
def reset_filters() -> None:
    st.session_state["period"] = "All time"
    st.session_state["continents"] = []
    st.session_state["countries"] = []


with st.sidebar:
    st.markdown('<div class="sb-brand">🦠 COVID-19 Explorer</div>'
                '<div class="sb-sub">239 countries · Jan 2020 – Aug 2024</div>',
                unsafe_allow_html=True)

    st.subheader("Time period")
    # Default lives in session_state (not default=) because Reset also writes to it
    st.session_state.setdefault("period", "All time")
    period = st.segmented_control("Time period", PERIODS, required=True,
                                  key="period", label_visibility="collapsed")
    if period == "Custom":
        picked = st.date_input("Custom range", value=(MIN_DATE, MAX_DATE),
                               min_value=MIN_DATE, max_value=MAX_DATE, format="DD/MM/YYYY")
        # While the user is mid-selection only one date is returned
        start_date, end_date = picked if isinstance(picked, (tuple, list)) and len(picked) == 2 \
            else (MIN_DATE, MAX_DATE)
    else:
        start_date, end_date = PERIOD_RANGES[period]

    st.subheader("Region")
    continents = st.multiselect("Continent", sorted(df["continent"].unique()),
                                key="continents", placeholder="All continents")
    pool = df if not continents else df[df["continent"].isin(continents)]
    countries = st.multiselect("Country", sorted(pool["location"].unique()),
                               key="countries", placeholder="All countries")

    st.button("↺  Reset filters", on_click=reset_filters, width="stretch")

    st.divider()
    st.caption("**Source:** [Our World in Data](https://github.com/owid/covid-19-data) "
               "(WHO case & death figures).")
    st.caption("Most countries report weekly since 2023, so trends use 7-day averages.")


# ---------------------------------------------------------------------------
# Filtering
# ---------------------------------------------------------------------------
mask = df["date"].between(pd.Timestamp(start_date), pd.Timestamp(end_date))
if continents:
    mask &= df["continent"].isin(continents)
if countries:
    mask &= df["location"].isin(countries)
fdf = df[mask]

if fdf.empty:
    st.warning("No data for this combination of filters. Try widening them, or press **Reset filters**.")
    st.stop()

latest = fdf.sort_values("date").groupby("location").tail(1)   # latest row per country in period

daily = complete_dates(fdf.groupby("date").agg(
    cases=("daily_new_cases", "sum"), deaths=("daily_new_deaths", "sum"),
    countries=("location", "nunique")))
daily["cases_7d"] = daily["cases"].rolling(7, min_periods=1).mean()
daily["deaths_7d"] = daily["deaths"].rolling(7, min_periods=1).mean()
monthly = daily[["cases", "deaths"]].resample("MS").sum()


# ---------------------------------------------------------------------------
# Header
# ---------------------------------------------------------------------------
scope = ", ".join(countries) if countries else (", ".join(continents) if continents else "World")
if len(scope) > 70:
    scope = scope[:67] + "…"

st.title("COVID-19 Analysis Dashboard")
with st.container(horizontal=True, gap="small"):
    st.badge(scope, icon=":material/public:", color="blue")
    st.badge(f"{start_date:%d %b %Y} – {end_date:%d %b %Y}", icon=":material/calendar_month:",
             color="gray")
    st.badge(f"{fdf['location'].nunique()} countries", icon=":material/flag:", color="gray")
st.space("small")


# ---------------------------------------------------------------------------
# KPI cards (with monthly sparklines)
# ---------------------------------------------------------------------------
period_cases = fdf["daily_new_cases"].sum()
period_deaths = fdf["daily_new_deaths"].sum()
period_cfr = period_deaths / period_cases * 100 if period_cases else float("nan")
vaccinated = latest["people_vaccinated"].sum()
pop_reporting = latest.loc[latest["people_vaccinated"].notna(), "population"].sum()
vax_pct = vaccinated / pop_reporting * 100 if pop_reporting else float("nan")
vax_trend = vaccination_share(fdf, by=None)

monthly_cfr = (monthly["deaths"].cumsum() / monthly["cases"].cumsum().replace(0, pd.NA) * 100)

k1, k2, k3, k4 = st.columns(4)
k1.metric("Confirmed cases", human(period_cases), border=True,
          chart_data=monthly["cases"].tolist(), chart_type="bar",
          help="New cases reported in the selected period. Sparkline = cases per month.")
k2.metric("Deaths", human(period_deaths), border=True,
          chart_data=monthly["deaths"].tolist(), chart_type="bar",
          help="New deaths reported in the selected period. Sparkline = deaths per month.")
k3.metric("Vaccinated (1+ dose)", f"{vax_pct:.1f}%" if pop_reporting else "–", border=True,
          chart_data=vax_trend.resample("MS").last().dropna().tolist() if len(vax_trend) else None,
          chart_type="area",
          help=f"{human(vaccinated)} people, as a share of the population of countries "
               "that report vaccinations. Sparkline = % over time.")
k4.metric("Case fatality rate", f"{period_cfr:.2f}%" if period_cases else "–", border=True,
          chart_data=monthly_cfr.dropna().astype(float).tolist(), chart_type="line",
          help="Deaths ÷ confirmed cases in the selected period. "
               "Sparkline = cumulative rate month by month.")
st.space("small")


# ---------------------------------------------------------------------------
# Tabs
# ---------------------------------------------------------------------------
tab_trend, tab_map, tab_rank, tab_compare, tab_vax, tab_data = st.tabs([
    ":material/show_chart: Trends", ":material/public: World map",
    ":material/leaderboard: Rankings", ":material/compare_arrows: Compare countries",
    ":material/vaccines: Vaccination", ":material/table: Data"])

# ---- Trends ---------------------------------------------------------------
with tab_trend:
    c1, c2 = st.columns([3, 2], vertical_alignment="center")
    measure = c1.segmented_control("Measure", ["Cases", "Deaths"], default="Cases",
                                   required=True, key="trend_measure", label_visibility="collapsed")
    show_raw = c2.toggle("Show raw daily reports", value=False,
                         help="Most countries report weekly since 2023, so raw values spike once "
                              "a week. The 7-day average shows the real trend.")
    raw_col, avg_col = ("cases", "cases_7d") if measure == "Cases" else ("deaths", "deaths_7d")

    with st.container(border=True):
        fig = go.Figure()
        if show_raw:
            fig.add_bar(x=daily.index, y=daily[raw_col], name="Reported daily",
                        marker_color=SEQUENTIAL_BLUES[0], marker_line_width=0,
                        hovertemplate="%{y:,.0f}<extra>Reported</extra>")
        fig.add_scatter(x=daily.index, y=daily[avg_col], name="7-day average", mode="lines",
                        line=dict(color=PRIMARY, width=2), fill="tozeroy",
                        fillcolor="rgba(37,125,224,0.08)",
                        hovertemplate="%{y:,.0f}<extra>7-day avg</extra>")
        if daily[avg_col].max() > 0:
            peak_day, peak_val = daily[avg_col].idxmax(), daily[avg_col].max()
            fig.add_scatter(x=[peak_day], y=[peak_val], mode="markers", showlegend=False,
                            marker=dict(size=9, color=PRIMARY_DARK, line=dict(color="white", width=2)),
                            hoverinfo="skip")
            fig.add_annotation(x=peak_day, y=peak_val, text=f"Peak · {peak_day:%b %Y}",
                               showarrow=False, yshift=16, font=dict(color=INK, size=12))
            if show_raw:
                fig.update_yaxes(range=[0, peak_val * 1.6])
        style(fig, f"New {measure.lower()} per day (7-day average)", height=400)
        fig.update_layout(hovermode="x unified", bargap=0, showlegend=show_raw)
        st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG)

        f1, f2, f3, f4 = st.columns(4)
        fact(f1, "Peak 7-day average", human(daily[avg_col].max()) + " / day")
        fact(f2, "Peak date", f"{daily[avg_col].idxmax():%d %b %Y}" if daily[avg_col].max() > 0 else "–")
        fact(f3, "Busiest month", f"{monthly[raw_col].idxmax():%b %Y}" if monthly[raw_col].max() > 0 else "–")
        fact(f4, f"Total {measure.lower()} in period", human(daily[raw_col].sum()))

    with st.container(border=True):
        by_cont = (fdf.groupby([pd.Grouper(key="date", freq="MS"), "continent"])
                      ["daily_new_cases" if measure == "Cases" else "daily_new_deaths"].sum()
                      .unstack(fill_value=0))
        fig = go.Figure()
        for cont in [c for c in CONTINENT_COLORS if c in by_cont.columns]:
            fig.add_scatter(x=by_cont.index, y=by_cont[cont], name=cont, mode="lines",
                            line=dict(color=CONTINENT_COLORS[cont], width=2),
                            hovertemplate="%{y:,.0f}<extra>" + cont + "</extra>")
        style(fig, f"Monthly new {measure.lower()} by continent", height=360)
        fig.update_layout(hovermode="x unified")
        st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG)

# ---- World map ------------------------------------------------------------
with tab_map:
    map_choice = st.segmented_control("Map metric", list(METRICS), default="Cases / 1M",
                                      required=True, key="map_metric")
    col, long_label, is_pct = METRICS[map_choice]
    with st.container(border=True):
        map_data = latest.dropna(subset=[col])
        fig = go.Figure(go.Choropleth(
            locations=map_data["iso_code"], z=map_data[col], text=map_data["location"],
            colorscale=[[i / (len(SEQUENTIAL_BLUES) - 1), c] for i, c in enumerate(SEQUENTIAL_BLUES)],
            marker_line_color="white", marker_line_width=0.5,
            colorbar=dict(title=None, thickness=10, len=0.6, outlinewidth=0,
                          ticksuffix="%" if is_pct else ""),
            hovertemplate="<b>%{text}</b><br>" + long_label + ": %{z:,.2f}<extra></extra>",
        ))
        style(fig, f"{long_label} · latest value in period", height=500)
        fig.update_layout(margin=dict(l=0, r=0, t=48, b=0))
        fig.update_geos(showframe=False, showcoastlines=False, projection_type="natural earth",
                        showcountries=True, countrycolor="#e7e7e7", landcolor="#f1f1f1",
                        showocean=False, bgcolor=SURFACE,
                        # zoom in a little and centre on the inhabited latitudes
                        projection_scale=1.45, center=dict(lat=24, lon=10),
                        domain=dict(x=[0, 1], y=[0, 1]))
        st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG)
        st.caption("Hover a country for its value. Grey = no data for this metric.")

# ---- Rankings -------------------------------------------------------------
with tab_rank:
    r1, r2, r3 = st.columns([4.2, 1.5, 1.6], vertical_alignment="bottom")
    rank_choice = r1.segmented_control("Rank by", list(METRICS), default="Deaths / 1M",
                                       required=True, key="rank_metric")
    order = r2.segmented_control("Order", ["Highest", "Lowest"], default="Highest",
                                 required=True, key="rank_order")
    top_n = r3.slider("Countries shown", 5, 25, 10, key="rank_n")
    col, long_label, is_pct = METRICS[rank_choice]

    ranking = latest.dropna(subset=[col])
    notes = []
    if col not in ("total_cases", "total_deaths"):
        ranking = ranking[ranking["population"] >= 1_000_000]
        notes.append("countries with 1M+ people")
    if col == "case_fatality_rate":
        ranking = ranking[ranking["total_cases"] >= 100_000]
        notes.append("100K+ cases")
    picked = ranking.nlargest(top_n, col) if order == "Highest" else ranking.nsmallest(top_n, col)
    picked = picked.iloc[::-1]          # largest at the top of a horizontal bar chart

    with st.container(border=True):
        fig = go.Figure(go.Bar(
            x=picked[col], y=picked["location"], orientation="h",
            marker=dict(color=PRIMARY, cornerradius=4),
            text=[fmt_metric(v, is_pct) for v in picked[col]], textposition="outside",
            cliponaxis=False, customdata=picked["continent"],
            hovertemplate="<b>%{y}</b> · %{customdata}<br>%{x:,.2f}<extra></extra>",
        ))
        style(fig, f"{order} {top_n} countries · {long_label}", height=max(320, 34 * len(picked) + 80))
        fig.update_xaxes(showgrid=True, gridcolor=GRID, range=[0, picked[col].max() * 1.18],
                         ticksuffix="%" if is_pct else "")
        fig.update_yaxes(showgrid=False)
        fig.update_layout(bargap=0.35)
        st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG)
        if notes:
            st.caption("Includes " + " and ".join(notes) + " (avoids tiny countries skewing ratios).")

# ---- Compare countries ----------------------------------------------------
with tab_compare:
    options = sorted(fdf["location"].unique())
    default = countries[:6] if countries else \
        latest.nlargest(4, "total_cases")["location"].tolist()
    a1, a2 = st.columns([3, 2], vertical_alignment="bottom")
    chosen = a1.multiselect("Countries to compare (up to 6)", options, default=default,
                            max_selections=6, key=f"compare_{hash(tuple(options))}")
    compare_metric = a2.segmented_control(
        "Metric", ["Cases / 1M", "Deaths / 1M", "Vaccinated %"], default="Cases / 1M",
        required=True, key="compare_metric",
        help="Per-million values let you compare countries of very different sizes.")

    # Each country keeps its colour while it stays selected (colour follows the entity)
    slots = st.session_state.setdefault("color_slots", {})
    for c in list(slots):
        if c not in chosen:
            del slots[c]
    for c in chosen:
        if c not in slots:
            slots[c] = min(set(range(len(SERIES_COLORS))) - set(slots.values()))

    if not chosen:
        st.info("Pick one or more countries above to compare them.")
    else:
        sub = fdf[fdf["location"].isin(chosen)].copy()
        if compare_metric == "Cases / 1M":
            sub["value"] = sub["cases_7day_avg"] / sub["population"] * 1e6
            title, fmt = "New cases per million people (7-day average)", ",.1f"
        elif compare_metric == "Deaths / 1M":
            sub["value"] = sub["deaths_7day_avg"] / sub["population"] * 1e6
            title, fmt = "New deaths per million people (7-day average)", ",.2f"
        else:
            sub["value"] = sub["vaccinated_pct"]
            sub = sub.dropna(subset=["value"])
            title, fmt = "Population with at least one dose (%)", ".1f"

        with st.container(border=True):
            fig = go.Figure()
            for country in chosen:
                s = sub[sub["location"] == country]
                fig.add_scatter(x=s["date"], y=s["value"], name=country, mode="lines",
                                line=dict(color=SERIES_COLORS[slots[country]], width=2),
                                hovertemplate="%{y:" + fmt + "}<extra>" + country + "</extra>")
            style(fig, title, height=420)
            fig.update_layout(hovermode="x unified")
            if compare_metric == "Vaccinated %":
                fig.update_yaxes(range=[0, 100], ticksuffix="%")
            st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG)

        snap = latest[latest["location"].isin(chosen)].set_index("location").loc[chosen].reset_index()
        st.dataframe(
            snap[["location", "continent", "total_cases", "total_deaths", "cases_per_million",
                  "deaths_per_million", "case_fatality_rate", "vaccinated_pct"]],
            width="stretch", hide_index=True,
            column_config={
                "location": "Country",
                "continent": "Continent",
                "total_cases": st.column_config.NumberColumn("Cases", format="compact"),
                "total_deaths": st.column_config.NumberColumn("Deaths", format="compact"),
                "cases_per_million": st.column_config.NumberColumn("Cases / 1M", format="compact"),
                "deaths_per_million": st.column_config.NumberColumn("Deaths / 1M", format="localized"),
                "case_fatality_rate": st.column_config.NumberColumn("Fatality %", format="%.2f%%"),
                "vaccinated_pct": st.column_config.ProgressColumn(
                    "Vaccinated", min_value=0, max_value=100, format="%.0f%%"),
            })

# ---- Vaccination ----------------------------------------------------------
with tab_vax:
    v1, v2 = st.columns([3, 2])
    with v1, st.container(border=True):
        pct = vaccination_share(fdf, by="continent")
        fig = go.Figure()
        if isinstance(pct, pd.DataFrame) and not pct.empty:
            for cont in [c for c in CONTINENT_COLORS if c in pct.columns]:
                fig.add_scatter(x=pct.index, y=pct[cont], name=cont, mode="lines",
                                line=dict(color=CONTINENT_COLORS[cont], width=2),
                                hovertemplate="%{y:.1f}%<extra>" + cont + "</extra>")
        style(fig, "Vaccination progress by continent (% with 1+ dose)", height=430)
        fig.update_layout(hovermode="x unified")
        fig.update_yaxes(range=[0, 100], ticksuffix="%")
        st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG)
        st.caption("Population-weighted, reporting countries only. Asia's jump in mid-2021 is "
                   "when China began reporting.")

    with v2, st.container(border=True):
        # Highest vaccination % reached by each country (not just the last row)
        vmax = (fdf.groupby("location")
                   .agg(vaccinated=("vaccinated_pct", "max"), gdp=("gdp_per_capita", "last"),
                        continent=("continent", "first"), population=("population", "last"))
                   .dropna(subset=["vaccinated", "gdp"]))
        fig = go.Figure()
        for cont in [c for c in CONTINENT_COLORS if c in vmax["continent"].unique()]:
            part = vmax[vmax["continent"] == cont]
            fig.add_scatter(x=part["gdp"], y=part["vaccinated"], mode="markers", name=cont,
                            text=part.index,
                            marker=dict(size=9, color=CONTINENT_COLORS[cont], opacity=0.85,
                                        line=dict(color="white", width=1)),
                            hovertemplate="<b>%{text}</b><br>GDP/capita $%{x:,.0f}"
                                          "<br>Vaccinated %{y:.1f}%<extra></extra>")
        style(fig, "Richer countries vaccinated more", height=430)
        fig.update_xaxes(type="log", showgrid=True, gridcolor=GRID,
                         tickvals=[1000, 3000, 10000, 30000, 100000],
                         ticktext=["$1k", "$3k", "$10k", "$30k", "$100k"])
        fig.update_yaxes(range=[0, 105], ticksuffix="%")
        st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG)
        st.caption("Each dot is a country: GDP per capita (log scale) vs. highest share "
                   "vaccinated with 1+ dose.")

# ---- Data -----------------------------------------------------------------
with tab_data:
    table = (latest[["location", "continent", "population", "total_cases", "total_deaths",
                     "cases_per_million", "deaths_per_million", "case_fatality_rate",
                     "vaccinated_pct"]]
             .sort_values("total_cases", ascending=False).reset_index(drop=True))
    search = st.text_input("Search country", placeholder="Type to filter…",
                           label_visibility="collapsed", icon=":material/search:")
    if search:
        table = table[table["location"].str.contains(search, case=False, na=False)]
    st.dataframe(
        table, width="stretch", hide_index=True, height=520,
        column_config={
            "location": st.column_config.TextColumn("Country", pinned=True),
            "continent": "Continent",
            "population": st.column_config.NumberColumn("Population", format="compact"),
            "total_cases": st.column_config.NumberColumn("Cases", format="localized"),
            "total_deaths": st.column_config.NumberColumn("Deaths", format="localized"),
            "cases_per_million": st.column_config.NumberColumn("Cases / 1M", format="localized"),
            "deaths_per_million": st.column_config.NumberColumn("Deaths / 1M", format="localized"),
            "case_fatality_rate": st.column_config.NumberColumn("Fatality %", format="%.2f%%"),
            "vaccinated_pct": st.column_config.ProgressColumn(
                "Vaccinated", min_value=0, max_value=100, format="%.0f%%"),
        })
    st.download_button(":material/download: Download CSV", table.to_csv(index=False),
                       file_name="covid_filtered.csv", mime="text/csv")

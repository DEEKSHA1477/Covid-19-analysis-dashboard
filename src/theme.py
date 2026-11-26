"""
theme.py
--------
One shared color theme for the Matplotlib charts AND the Streamlit/Plotly
dashboard, so every visual in the project looks consistent.

The categorical colors are a colorblind-validated palette. Each continent
always gets the SAME color everywhere (color follows the entity, not its
rank), so a reader who learns "Europe = orange" is never misled.
"""

# Chart chrome
SURFACE = "#ffffff"      # chart background
PAGE = "#f9f9f9"         # page background (dashboard)
INK = "#191919"          # primary text
INK_2 = "#666666"        # secondary text: axis ticks, legends, subtitles
GRID = "#e7e7e7"         # hairline gridlines
AXIS = "#c2c2c2"         # baseline / axis line

# Main single-series color (blue) + a darker step for emphasis
PRIMARY = "#257de0"
PRIMARY_DARK = "#1757ac"
MUTED = "#c2c2c2"        # de-emphasised marks (e.g. raw daily values behind an average)

# Fixed continent -> color mapping
CONTINENT_COLORS = {
    "Asia": "#257de0",           # blue
    "Europe": "#f47230",         # orange
    "North America": "#00b894",  # aqua
    "South America": "#f2a600",  # yellow
    "Africa": "#ee7fac",         # magenta
    "Oceania": "#008a17",        # green
}

# Sequential blue scale (light -> dark) for magnitude, e.g. the choropleth map
SEQUENTIAL_BLUES = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced",
                    "#2370cd", "#1757ac", "#0e3d7e"]

FONT = "Segoe UI, system-ui, -apple-system, sans-serif"


def apply_matplotlib_theme() -> None:
    """Set Matplotlib defaults: clean white charts, hairline grid, thin lines."""
    import matplotlib as mpl

    mpl.rcParams.update({
        "figure.facecolor": SURFACE,
        "axes.facecolor": SURFACE,
        "savefig.facecolor": SURFACE,
        "figure.dpi": 110,
        "savefig.dpi": 150,
        "font.family": ["Segoe UI", "DejaVu Sans", "sans-serif"],
        "font.size": 10,
        "text.color": INK,
        "axes.labelcolor": INK_2,
        "axes.titlesize": 13,
        "axes.titleweight": "bold",
        "axes.titlelocation": "left",
        "axes.titlepad": 24,
        "axes.edgecolor": AXIS,
        "axes.linewidth": 0.8,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "axes.axisbelow": True,
        "grid.color": GRID,
        "grid.linewidth": 0.8,
        "grid.linestyle": "-",
        "xtick.color": INK_2,
        "ytick.color": INK_2,
        "xtick.major.size": 0,
        "ytick.major.size": 0,
        "lines.linewidth": 2,
        "legend.frameon": False,
        "legend.labelcolor": INK_2,
    })

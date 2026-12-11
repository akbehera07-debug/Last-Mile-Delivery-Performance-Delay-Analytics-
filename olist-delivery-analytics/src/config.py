"""Shared paths, constants and plotting style for the Olist last-mile analytics project."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
IMAGES = ROOT / "images"
REPORTS = ROOT / "reports"
SQL_DIR = ROOT / "sql"
SQL_OUT = ROOT / "outputs" / "sql_results"
DB_PATH = ROOT / "outputs" / "olist.db"          # git-ignored, rebuilt by src/build_sqlite.py

for p in (PROCESSED, IMAGES, REPORTS, SQL_OUT):
    p.mkdir(parents=True, exist_ok=True)

# IBGE macro-regions of Brazil
REGION_MAP = {
    "AC": "North", "AP": "North", "AM": "North", "PA": "North", "RO": "North", "RR": "North", "TO": "North",
    "AL": "Northeast", "BA": "Northeast", "CE": "Northeast", "MA": "Northeast", "PB": "Northeast",
    "PE": "Northeast", "PI": "Northeast", "RN": "Northeast", "SE": "Northeast",
    "DF": "Center-West", "GO": "Center-West", "MT": "Center-West", "MS": "Center-West",
    "ES": "Southeast", "MG": "Southeast", "RJ": "Southeast", "SP": "Southeast",
    "PR": "South", "RS": "South", "SC": "South",
}
STATE_NAMES = {
    "AC": "Acre", "AL": "Alagoas", "AP": "Amapá", "AM": "Amazonas", "BA": "Bahia", "CE": "Ceará",
    "DF": "Distrito Federal", "ES": "Espírito Santo", "GO": "Goiás", "MA": "Maranhão", "MT": "Mato Grosso",
    "MS": "Mato Grosso do Sul", "MG": "Minas Gerais", "PA": "Pará", "PB": "Paraíba", "PR": "Paraná",
    "PE": "Pernambuco", "PI": "Piauí", "RJ": "Rio de Janeiro", "RN": "Rio Grande do Norte",
    "RS": "Rio Grande do Sul", "RO": "Rondônia", "RR": "Roraima", "SC": "Santa Catarina",
    "SP": "São Paulo", "SE": "Sergipe", "TO": "Tocantins",
}
# Brazil bounding box used to drop corrupt geolocation rows
BR_LAT = (-33.75, 5.27)
BR_LNG = (-73.99, -34.79)

# Business target used in the Excel tracker / Power BI (assumption - editable)
OTD_TARGET = 0.95

# Palette (validated reference palette: blue / red / neutral)
BLUE, RED, ORANGE, GREY, DARK = "#257de0", "#ec4647", "#f47230", "#9c9c9c", "#191919"
BLUE_RAMP = ["#cce3fd", "#84b9f3", "#338ced", "#1b64be", "#0e3d7e"]


def set_style():
    import matplotlib as mpl
    import seaborn as sns
    sns.set_theme(style="whitegrid")
    mpl.rcParams.update({
        "figure.dpi": 110, "savefig.dpi": 150, "savefig.bbox": "tight",
        "axes.spines.top": False, "axes.spines.right": False,
        "axes.edgecolor": "#cccccc", "grid.color": "#ebebeb", "grid.linewidth": 0.8,
        "axes.titlesize": 12, "axes.titleweight": "bold", "axes.titlelocation": "left",
        "axes.labelcolor": "#444444", "xtick.color": "#666666", "ytick.color": "#666666",
        "font.size": 10, "legend.frameon": False,
    })

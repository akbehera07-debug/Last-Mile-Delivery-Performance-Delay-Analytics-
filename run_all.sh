#!/usr/bin/env bash
# Rebuilds every output of the project from the raw Olist CSVs in data/raw/
set -euo pipefail
cd "$(dirname "$0")"
python src/01_data_cleaning.py        # clean + validate -> data/processed/
python src/02_sql_analysis.py         # SQLite + sql/*.sql -> outputs/sql_results/
python src/03_kpi_eda.py              # KPI reconciliation + charts -> images/
python src/04_statistical_analysis.py # hypothesis tests, anomalies, drivers -> reports/, images/
python src/05_build_excel.py          # excel/Last_Mile_KPI_Tracker.xlsx
python src/06_export_powerbi.py       # data/powerbi/*.csv
python src/07_impact_scenarios.py     # reports/impact_scenarios.csv
python tools/build_notebooks.py       # executed notebooks -> notebooks/
echo "Done."

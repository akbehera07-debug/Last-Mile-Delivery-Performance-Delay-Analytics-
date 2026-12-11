# %% [markdown]
# # 02 - SQL Analysis (SQLite)
# Loads the **raw** tables (for data-quality checks) and the **cleaned** tables (for KPIs) into a local SQLite
# database, then runs every query in `sql/` and saves the result sets to `outputs/sql_results/`.
#
# The same `.sql` files run on PostgreSQL / MySQL / SQL Server with trivial changes
# (`strftime` -> `to_char` / `FORMAT`, `NTILE`, window frames are standard).

# %%
import sqlite3
import pandas as pd
from config import RAW, PROCESSED, SQL_DIR, SQL_OUT, DB_PATH

pd.set_option("display.width", 220)
pd.set_option("display.max_columns", 40)
DB_PATH.parent.mkdir(parents=True, exist_ok=True)
if DB_PATH.exists():
    DB_PATH.unlink()
con = sqlite3.connect(DB_PATH)

# %% [markdown]
# ## 1. Build the database
# - `raw_*` - untouched source tables (used only by `01_data_quality_checks.sql`)
# - `delivery_master`, `order_seller`, `dim_seller`, `dim_state`, `dim_date` - cleaned tables from step 01

# %%
raw_files = {
    "raw_orders": "olist_orders_dataset.csv", "raw_order_items": "olist_order_items_dataset.csv",
    "raw_order_reviews": "olist_order_reviews_dataset.csv", "raw_products": "olist_products_dataset.csv",
    "raw_customers": "olist_customers_dataset.csv", "raw_sellers": "olist_sellers_dataset.csv",
}
for table, f in raw_files.items():
    pd.read_csv(RAW / f, dtype=str if table in ("raw_customers", "raw_sellers") else None).to_sql(
        table, con, index=False)

for table in ["delivery_master", "order_seller", "dim_seller", "dim_state", "dim_date"]:
    df = pd.read_csv(PROCESSED / f"{table}.csv", dtype={"seller_zip": str})
    df.to_sql(table, con, index=False)

con.executescript("""
CREATE INDEX idx_raw_orders_id ON raw_orders(order_id);
CREATE INDEX idx_raw_items_order ON raw_order_items(order_id);
CREATE INDEX idx_dm_order  ON delivery_master(order_id);
CREATE INDEX idx_dm_scope  ON delivery_master(in_scope);
CREATE INDEX idx_os_seller ON order_seller(seller_id);
CREATE INDEX idx_os_order  ON order_seller(order_id);
""")
print(pd.read_sql("SELECT name, type FROM sqlite_master WHERE type='table' ORDER BY name", con).to_string(index=False))

# %% [markdown]
# ## 2. Run every query file
# One statement per file. Results are written to CSV (they also feed the Excel tracker and Power BI).

# %%
results = {}
for path in sorted(SQL_DIR.glob("*.sql")):
    df = pd.read_sql(path.read_text(), con)
    df.to_csv(SQL_OUT / f"{path.stem}.csv", index=False)
    results[path.stem] = df
    print(f"{path.name:36s} -> {df.shape[0]:>5,} rows x {df.shape[1]:>2} cols")

# %% [markdown]
# ### 01 - Data-quality checks on raw tables

# %%
results["01_data_quality_checks"]

# %% [markdown]
# ### 02 - Headline KPIs

# %%
results["02_kpi_overview"].T

# %% [markdown]
# ### 03 - Region performance (window functions: share of late orders, rank, gap vs national)

# %%
results["03_region_performance"]

# %% [markdown]
# ### 04 - State performance with Pareto

# %%
results["04_state_performance"].head(12)

# %% [markdown]
# ### 05 - Seller scorecard (CTEs + NTILE + RANK OVER PARTITION)

# %%
sc = results["05_seller_scorecard"]
print(sc.seller_tier.value_counts())
sc.head(10)

# %% [markdown]
# ### 06 - Route analysis

# %%
results["06_route_analysis"].head(10)

# %% [markdown]
# ### 07 - Monthly trend (LAG + moving average)

# %%
results["07_monthly_trend"]

# %% [markdown]
# ### 08 - Delay root cause: seller hand-off vs carrier transit

# %%
results["08_delay_root_cause"]

# %% [markdown]
# ### 09 - Freight cost by region and distance band

# %%
results["09_freight_cost_analysis"].head(15)

# %% [markdown]
# ### 10 - Seller Pareto

# %%
p = results["10_seller_pareto"]
for pct in (10, 20, 30):
    row = p[p.cum_pct_of_sellers <= pct].iloc[-1]
    print(f"Top {pct}% of sellers (by late orders) -> {row.cum_pct_of_late_orders:.1f}% of all late orders")

# %% [markdown]
# ### 11 - Review impact

# %%
results["11_review_impact"]

# %%
con.close()

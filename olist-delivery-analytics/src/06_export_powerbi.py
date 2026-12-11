# %% [markdown]
# # 06 - Export Power BI-ready star schema
# Power BI imports these CSVs from `data/powerbi/`. Fact tables contain **delivered, in-scope orders only**
# so DAX measures stay simple (no `in_scope` filters needed).
#
# ```
# dim_date  (date)          1 --> *  fact_orders (purchase_date)        1 --> * fact_order_seller (order_id)*
# dim_state (state_code)    1 --> *  fact_orders (customer_state)
# dim_state (state_code)    1 --> *  fact_order_seller (customer_state)
# dim_date  (date)          1 --> *  fact_order_seller (purchase_date)
# dim_seller (seller_id)    1 --> *  fact_order_seller (seller_id)
# ```
# *order_id link is optional (fact_order_seller is queried on its own for seller visuals).*

# %%
import pandas as pd
from config import PROCESSED, SQL_OUT, REPORTS, ROOT

PBI = ROOT / "data" / "powerbi"
PBI.mkdir(parents=True, exist_ok=True)
master = pd.read_csv(PROCESSED / "delivery_master.csv", parse_dates=["order_purchase_timestamp"])
fo = master[master.in_scope].copy()
fo["purchase_date"] = fo.order_purchase_timestamp.dt.date
fo["late_status"] = fo.is_late.map({1: "Late", 0: "On time"})
bucket_order = {"Early": 1, "On time (due day)": 2, "Late 1-3d": 3, "Late 4-7d": 4, "Late 8d+": 5}
band_order = {"<100 km": 1, "100-300": 2, "300-600": 3, "600-1,000": 4, "1,000-2,000": 5, "2,000+": 6}
fo["delay_bucket_sort"] = fo.delay_bucket.map(bucket_order)
fo["distance_band_sort"] = fo.distance_band.map(band_order)
cols = ["order_id", "purchase_date", "customer_state", "customer_region", "seller_state", "seller_region", "route",
        "route_type", "primary_seller_id", "primary_category", "n_items", "n_sellers", "items_value", "freight_total",
        "freight_ratio", "total_weight_g", "handling_days", "transit_days", "delivery_days", "estimated_days",
        "delay_days", "days_late", "is_late", "late_status", "delay_bucket", "delay_bucket_sort",
        "seller_missed_ship_limit", "distance_km", "distance_band", "distance_band_sort", "review_score"]
fo[cols].to_csv(PBI / "fact_orders.csv", index=False)

os_ = pd.read_csv(PROCESSED / "order_seller.csv", parse_dates=["order_purchase_timestamp"])
os_ = os_[os_.in_scope & os_.is_late.notna()].copy()
os_["purchase_date"] = os_.order_purchase_timestamp.dt.date
os_[["order_id", "seller_id", "purchase_date", "customer_state", "customer_region", "seller_state", "seller_region",
     "is_late", "delay_days", "price", "freight", "seller_missed_ship_limit", "handling_days", "review_score"]
    ].to_csv(PBI / "fact_order_seller.csv", index=False)

pd.read_csv(PROCESSED / "dim_seller.csv", dtype={"seller_zip": str}).to_csv(PBI / "dim_seller.csv", index=False)
pd.read_csv(PROCESSED / "dim_state.csv").to_csv(PBI / "dim_state.csv", index=False)
pd.read_csv(PROCESSED / "dim_date.csv").to_csv(PBI / "dim_date.csv", index=False)
pd.read_csv(SQL_OUT / "05_seller_scorecard.csv").to_csv(PBI / "seller_scorecard.csv", index=False)
pd.read_csv(REPORTS / "route_anomalies_flagged.csv").to_csv(PBI / "route_watchlist.csv", index=False)
pd.read_csv(SQL_OUT / "10_seller_pareto.csv").to_csv(PBI / "seller_pareto.csv", index=False)

for f in sorted(PBI.glob("*.csv")):
    print(f"{f.name:24s} {f.stat().st_size / 1e6:6.1f} MB")

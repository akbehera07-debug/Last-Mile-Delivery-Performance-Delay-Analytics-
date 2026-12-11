# %% [markdown]
# # 01 - Data Collection, Cleaning & Validation
# **Goal:** turn 9 raw Olist tables into one validated, analysis-ready *delivery master* table
# (one row per order) plus supporting dimension tables for SQL and Power BI.
#
# Every cleaning decision is written to a data-quality log so it can be audited.

# %%
import numpy as np
import pandas as pd
from config import RAW, PROCESSED, REPORTS, REGION_MAP, STATE_NAMES, BR_LAT, BR_LNG

pd.set_option("display.width", 200)
pd.set_option("display.max_columns", 60)
LOG = []   # (table, issue, rows_affected, action)


def log(table, issue, n, action):
    LOG.append({"table": table, "issue": issue, "rows_affected": int(n), "action": action})
    print(f"[{table}] {issue}: {int(n):,} -> {action}")


# %% [markdown]
# ## 1. Load raw tables
# ZIP-code prefixes are read as **strings** - reading them as integers silently drops leading zeros
# (e.g. `01037` -> `1037`) and breaks every join to the geolocation table.

# %%
zip_cols = {"customer_zip_code_prefix": str, "seller_zip_code_prefix": str, "geolocation_zip_code_prefix": str}
orders = pd.read_csv(RAW / "olist_orders_dataset.csv")
items = pd.read_csv(RAW / "olist_order_items_dataset.csv")
payments = pd.read_csv(RAW / "olist_order_payments_dataset.csv")
reviews = pd.read_csv(RAW / "olist_order_reviews_dataset.csv")
customers = pd.read_csv(RAW / "olist_customers_dataset.csv", dtype=zip_cols)
sellers = pd.read_csv(RAW / "olist_sellers_dataset.csv", dtype=zip_cols)
products = pd.read_csv(RAW / "olist_products_dataset.csv")
geo = pd.read_csv(RAW / "olist_geolocation_dataset.csv", dtype=zip_cols)
cat_tr = pd.read_csv(RAW / "product_category_name_translation.csv", encoding="utf-8-sig")

for name, df in dict(orders=orders, items=items, payments=payments, reviews=reviews, customers=customers,
                     sellers=sellers, products=products, geolocation=geo).items():
    print(f"{name:12s} {df.shape}")

# %% [markdown]
# ## 2. Orders - types, status and date anomalies

# %%
dt_cols = ["order_purchase_timestamp", "order_approved_at", "order_delivered_carrier_date",
           "order_delivered_customer_date", "order_estimated_delivery_date"]
for c in dt_cols:
    orders[c] = pd.to_datetime(orders[c], errors="coerce")

log("orders", "duplicate order_id", orders.order_id.duplicated().sum(), "none found - key is unique")
print(orders.order_status.value_counts())

# Flags (rows are kept, flagged, and excluded only from the calculations they would corrupt)
o = orders
o["flag_missing_delivery_date"] = (o.order_status == "delivered") & o.order_delivered_customer_date.isna()
o["flag_delivery_date_on_undelivered"] = (o.order_status != "delivered") & o.order_delivered_customer_date.notna()
o["flag_carrier_before_purchase"] = o.order_delivered_carrier_date < o.order_purchase_timestamp
o["flag_delivered_before_carrier"] = o.order_delivered_customer_date < o.order_delivered_carrier_date
o["flag_missing_approval"] = o.order_approved_at.isna()
o["flag_estimate_before_purchase"] = o.order_estimated_delivery_date < o.order_purchase_timestamp

log("orders", "status=delivered but delivery date missing", o.flag_missing_delivery_date.sum(),
    "excluded from delivery KPIs (cannot compute delay)")
log("orders", "delivery date present on non-delivered status", o.flag_delivery_date_on_undelivered.sum(),
    "excluded from delivery KPIs (status contradicts timestamp)")
log("orders", "carrier pickup timestamp earlier than purchase", o.flag_carrier_before_purchase.sum(),
    "stage durations set to NaN; order kept for on-time KPI")
log("orders", "customer delivery earlier than carrier pickup", o.flag_delivered_before_carrier.sum(),
    "transit duration set to NaN; order kept for on-time KPI")
log("orders", "approval timestamp missing", o.flag_missing_approval.sum(),
    "approval duration left NaN (not imputed)")
log("orders", "estimated date before purchase", o.flag_estimate_before_purchase.sum(), "none - no action")

# Analysis population: delivered, with a valid delivery date
o["in_scope"] = (o.order_status == "delivered") & o.order_delivered_customer_date.notna()
print("In-scope delivered orders:", o.in_scope.sum(), "of", len(o))

# %% [markdown]
# ## 3. Order items -> order level and order x seller level
# An order can contain several items and up to 5 sellers. Freight and price are summed per order;
# the *primary seller* (largest item value) is used to attribute an order to one origin.

# %%
log("order_items", "full-row duplicates", items.duplicated().sum(), "none found")
log("order_items", "price <= 0", (items.price <= 0).sum(), "none found")
log("order_items", "freight_value = 0", (items.freight_value == 0).sum(), "kept (free-shipping promotions)")
items["shipping_limit_date"] = pd.to_datetime(items.shipping_limit_date, errors="coerce")

# FK integrity
log("order_items", "order_id not in orders", (~items.order_id.isin(orders.order_id)).sum(), "none - FK intact")
log("orders", "orders with no items", (~orders.order_id.isin(items.order_id)).sum(),
    "kept in master with NaN item fields (mostly unavailable / cancelled)")

# order x seller grain (used for seller KPIs)
order_seller = (items.groupby(["order_id", "seller_id"])
                .agg(items_in_order=("order_item_id", "count"), price=("price", "sum"),
                     freight=("freight_value", "sum"), shipping_limit_date=("shipping_limit_date", "max"))
                .reset_index())

# product attributes at item level -> weight per order
products = products.rename(columns={"product_name_lenght": "product_name_length",
                                    "product_description_lenght": "product_description_length"})
log("products", "misspelled column names (lenght)", 2, "renamed to *_length")
log("products", "missing category/name/description/photos", products.product_category_name.isna().sum(),
    "category -> 'unknown'")
log("products", "missing weight/dimensions", products.product_weight_g.isna().sum(), "left NaN (2 products)")
products["product_category_name"] = products.product_category_name.fillna("unknown")
products = products.merge(cat_tr, on="product_category_name", how="left")
untranslated = products.product_category_name_english.isna() & (products.product_category_name != "unknown")
log("products", "categories missing English translation", untranslated.sum(), "fell back to Portuguese name")
products["product_category_name_english"] = (products.product_category_name_english
                                             .fillna(products.product_category_name))

it = items.merge(products[["product_id", "product_category_name_english", "product_weight_g"]],
                 on="product_id", how="left")
primary_seller = (it.groupby(["order_id", "seller_id"]).price.sum().reset_index()
                  .sort_values(["order_id", "price"], ascending=[True, False])
                  .drop_duplicates("order_id").rename(columns={"seller_id": "primary_seller_id"})
                  [["order_id", "primary_seller_id"]])
primary_cat = (it.sort_values("price", ascending=False).drop_duplicates("order_id")
               [["order_id", "product_category_name_english"]]
               .rename(columns={"product_category_name_english": "primary_category"}))
order_items_agg = (it.groupby("order_id")
                   .agg(n_items=("order_item_id", "count"), n_sellers=("seller_id", "nunique"),
                        items_value=("price", "sum"), freight_total=("freight_value", "sum"),
                        total_weight_g=("product_weight_g", "sum"),
                        ship_limit=("shipping_limit_date", "max"))
                   .reset_index()
                   .merge(primary_seller, on="order_id").merge(primary_cat, on="order_id"))
log("order_items", "orders fulfilled by >1 seller", (order_items_agg.n_sellers > 1).sum(),
    "attributed to primary seller (highest item value) for order-level KPIs; "
    "seller KPIs use order x seller grain")

# %% [markdown]
# ## 4. Reviews - one review per order
# 814 `review_id`s repeat and 551 orders have more than one review. Keep the **latest** answer per order.

# %%
log("reviews", "duplicate review_id", reviews.review_id.duplicated().sum(), "see below")
log("reviews", "orders with >1 review", reviews.order_id.duplicated().sum(),
    "kept latest review_answer_timestamp per order")
reviews["review_answer_timestamp"] = pd.to_datetime(reviews.review_answer_timestamp, errors="coerce")
reviews["review_creation_date"] = pd.to_datetime(reviews.review_creation_date, errors="coerce")
reviews_clean = (reviews.sort_values("review_answer_timestamp")
                 .drop_duplicates("order_id", keep="last")[["order_id", "review_score", "review_creation_date"]])
log("reviews", "review score outside 1-5", (~reviews_clean.review_score.between(1, 5)).sum(), "none found")
log("reviews", "comment title/message empty", reviews.review_comment_message.isna().sum(),
    "free text not needed for this analysis - dropped")

# %% [markdown]
# ## 5. Payments - one row per order

# %%
pay_agg = (payments.sort_values(["order_id", "payment_sequential"])
           .groupby("order_id")
           .agg(payment_value=("payment_value", "sum"), max_installments=("payment_installments", "max"),
                main_payment_type=("payment_type", "first")).reset_index())
log("payments", "payment_type = 'not_defined' / payment_value = 0", (payments.payment_value == 0).sum(),
    "kept (voucher / zero-value rows); payment not used as a delay driver")

# %% [markdown]
# ## 6. Geolocation - dedupe, bound-check, collapse to one centroid per ZIP prefix
# The raw table has 1M rows for only ~19k ZIP prefixes.

# %%
n0 = len(geo)
dups = geo.duplicated().sum()
geo = geo.drop_duplicates()
log("geolocation", "full-row duplicates", dups, "dropped")
out_of_brazil = ~(geo.geolocation_lat.between(*BR_LAT) & geo.geolocation_lng.between(*BR_LNG))
log("geolocation", "coordinates outside Brazil bounding box", out_of_brazil.sum(), "dropped")
geo = geo[~out_of_brazil]
geo["geolocation_city"] = geo.geolocation_city.str.strip().str.lower()
geo_zip = (geo.groupby("geolocation_zip_code_prefix")
           .agg(lat=("geolocation_lat", "median"), lng=("geolocation_lng", "median"),
                state=("geolocation_state", lambda s: s.mode().iat[0]),
                n_points=("geolocation_lat", "size")).reset_index()
           .rename(columns={"geolocation_zip_code_prefix": "zip_prefix"}))
print(f"geolocation: {n0:,} raw rows -> {len(geo_zip):,} ZIP-prefix centroids")

# %% [markdown]
# ## 7. Customers & sellers - text standardisation, region, coordinates

# %%
for df, p in ((customers, "customer"), (sellers, "seller")):
    df[f"{p}_city"] = df[f"{p}_city"].str.strip().str.lower()
    df[f"{p}_state"] = df[f"{p}_state"].str.strip().str.upper()
    df[f"{p}_region"] = df[f"{p}_state"].map(REGION_MAP)
    log(f"{p}s", "state code not in the 27 Brazilian UFs", df[f"{p}_region"].isna().sum(), "none found")

customers = customers.merge(geo_zip[["zip_prefix", "lat", "lng"]].rename(
    columns={"zip_prefix": "customer_zip_code_prefix", "lat": "customer_lat", "lng": "customer_lng"}),
    on="customer_zip_code_prefix", how="left")
sellers = sellers.merge(geo_zip[["zip_prefix", "lat", "lng"]].rename(
    columns={"zip_prefix": "seller_zip_code_prefix", "lat": "seller_lat", "lng": "seller_lng"}),
    on="seller_zip_code_prefix", how="left")
log("customers", "ZIP prefix with no geolocation match", customers.customer_lat.isna().sum(),
    "distance left NaN (not imputed)")
log("sellers", "ZIP prefix with no geolocation match", sellers.seller_lat.isna().sum(), "distance left NaN")
log("customers", "repeat customers (customer_unique_id appears >1 time)",
    customers.customer_unique_id.duplicated().sum(),
    "customer_id is per-order; customer_unique_id used for person-level counts")

# %% [markdown]
# ## 8. Build the delivery master table (1 row per order)
# **Definitions used throughout the project**
# - `delay_days` = delivered *date* - estimated *date* (calendar days; > 0 means late). Date-level comparison is used
#   because the estimate is always stamped 00:00, so a same-day afternoon delivery is not "late".
# - `is_late` = `delay_days > 0`; **On-time delivery % (OTD)** = share of in-scope orders with `is_late = 0`.
# - `handling_days` = carrier pickup - purchase (approval + seller packing); `transit_days` = customer delivery - carrier pickup.
# - `seller_missed_ship_limit` = carrier pickup after the seller's promised `shipping_limit_date`.

# %%
def haversine_km(lat1, lng1, lat2, lng2):
    r = 6371.0088
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dphi, dl = p2 - p1, np.radians(lng2 - lng1)
    a = np.sin(dphi / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dl / 2) ** 2
    return 2 * r * np.arcsin(np.sqrt(a))


m = (orders.merge(customers[["customer_id", "customer_unique_id", "customer_city", "customer_state",
                              "customer_region", "customer_zip_code_prefix", "customer_lat", "customer_lng"]],
                  on="customer_id", how="left")
     .merge(order_items_agg, on="order_id", how="left")
     .merge(sellers[["seller_id", "seller_city", "seller_state", "seller_region", "seller_lat", "seller_lng"]]
            .rename(columns={"seller_id": "primary_seller_id"}), on="primary_seller_id", how="left")
     .merge(reviews_clean, on="order_id", how="left")
     .merge(pay_agg, on="order_id", how="left"))

d = lambda c: m[c].dt.normalize()
m["delay_days"] = (d("order_delivered_customer_date") - d("order_estimated_delivery_date")).dt.days
m["is_late"] = np.where(m.in_scope, (m.delay_days > 0).astype(float), np.nan)
m["days_late"] = np.where(m.in_scope, m.delay_days.clip(lower=0), np.nan)
m.loc[~m.in_scope, "delay_days"] = np.nan

day = 86400
m["approval_hours"] = (m.order_approved_at - m.order_purchase_timestamp).dt.total_seconds() / 3600
m["handling_days"] = (m.order_delivered_carrier_date - m.order_purchase_timestamp).dt.total_seconds() / day
m["transit_days"] = (m.order_delivered_customer_date - m.order_delivered_carrier_date).dt.total_seconds() / day
m["delivery_days"] = (m.order_delivered_customer_date - m.order_purchase_timestamp).dt.total_seconds() / day
m["estimated_days"] = (m.order_estimated_delivery_date - m.order_purchase_timestamp).dt.total_seconds() / day
# invalidate impossible durations
m.loc[m.flag_carrier_before_purchase, ["handling_days", "approval_hours"]] = np.nan
m.loc[m.flag_carrier_before_purchase | m.flag_delivered_before_carrier, "transit_days"] = np.nan
m.loc[m.approval_hours < 0, "approval_hours"] = np.nan
m.loc[~m.in_scope, ["delivery_days", "transit_days"]] = np.nan

m["seller_missed_ship_limit"] = np.where(
    m.order_delivered_carrier_date.notna() & m.ship_limit.notna() & ~m.flag_carrier_before_purchase,
    (m.order_delivered_carrier_date > m.ship_limit).astype(float), np.nan)

m["distance_km"] = haversine_km(m.seller_lat, m.seller_lng, m.customer_lat, m.customer_lng)
m["same_state"] = (m.seller_state == m.customer_state).astype(float).where(m.seller_state.notna())
m["route"] = m.seller_state + " -> " + m.customer_state
m["route_type"] = np.select([m.same_state == 1, m.seller_region == m.customer_region],
                            ["Same state", "Same region, different state"], "Cross-region")
m.loc[m.seller_state.isna(), "route_type"] = np.nan
m["freight_ratio"] = m.freight_total / m.items_value.replace(0, np.nan)

m["purchase_month"] = m.order_purchase_timestamp.dt.to_period("M").dt.to_timestamp()
m["purchase_year"] = m.order_purchase_timestamp.dt.year
m["purchase_dow"] = m.order_purchase_timestamp.dt.day_name()
m["delay_bucket"] = pd.cut(m.delay_days, [-np.inf, -1, 0, 3, 7, np.inf],
                           labels=["Early", "On time (due day)", "Late 1-3d", "Late 4-7d", "Late 8d+"])
m["distance_band"] = pd.cut(m.distance_km, [0, 100, 300, 600, 1000, 2000, np.inf],
                            labels=["<100 km", "100-300", "300-600", "600-1,000", "1,000-2,000", "2,000+"])
m["customer_state_name"] = m.customer_state.map(STATE_NAMES)

print("Master shape:", m.shape)
print("Duplicate order_id in master:", m.order_id.duplicated().sum())

# %% [markdown]
# ## 9. Validation checks (assertions - the pipeline fails loudly if a rule is broken)

# %%
s = m[m.in_scope]
checks = {
    "one row per order": m.order_id.is_unique,
    "row count unchanged from raw orders": len(m) == len(orders),
    "in-scope orders all delivered": (s.order_status == "delivered").all(),
    "in-scope orders have no missing delay": s.delay_days.notna().all(),
    "delivery never before purchase": (s.delivery_days >= 0).all(),
    "late flag consistent with delay_days": ((s.delay_days > 0) == (s.is_late == 1)).all(),
    "distance within Brazil extent (< 5,500 km)": (s.distance_km.dropna() < 5500).all(),
    "review scores in 1..5": s.review_score.dropna().between(1, 5).all(),
    "freight non-negative": (s.freight_total.dropna() >= 0).all(),
    "region mapped for all in-scope customers": s.customer_region.notna().all(),
}
for k, v in checks.items():
    print(("PASS" if v else "FAIL"), "-", k)
assert all(checks.values()), "Validation failed - see above"

otd = 1 - s.is_late.mean()
print(f"\nHeadline: {len(s):,} delivered orders | OTD {otd:.1%} | avg delay when late "
      f"{s.loc[s.is_late == 1, 'delay_days'].mean():.1f} d | avg freight R$ {s.freight_total.mean():.2f}")

# %% [markdown]
# ## 10. Save processed tables
# Output tables are the single source for SQL, notebooks, Excel and Power BI.

# %%
master_cols = [
    "order_id", "customer_id", "customer_unique_id", "order_status", "in_scope",
    "customer_state", "customer_region",
    "primary_seller_id", "seller_state", "seller_region", "route", "route_type", "same_state",
    "primary_category", "n_items", "n_sellers", "items_value", "freight_total", "freight_ratio", "total_weight_g",
    "payment_value", "main_payment_type", "max_installments",
    "order_purchase_timestamp", "order_approved_at", "order_delivered_carrier_date",
    "order_delivered_customer_date", "order_estimated_delivery_date", 
    "purchase_month", 
    "approval_hours", "handling_days", "transit_days", "delivery_days", "estimated_days",
    "delay_days", "days_late", "is_late", "delay_bucket", "seller_missed_ship_limit",
    "distance_km", "distance_band", "review_score",
    "flag_missing_delivery_date", "flag_delivery_date_on_undelivered", "flag_carrier_before_purchase",
    "flag_delivered_before_carrier", "flag_missing_approval",
]
master = m[master_cols].copy()
# whole-number columns are floats only because of NaN; store them as nullable ints to keep CSVs small
int_cols = ["n_items", "n_sellers", "max_installments", "review_score", "same_state", "is_late",
            "seller_missed_ship_limit", "days_late", "delay_days"]
for c in int_cols:
    master[c] = master[c].round().astype("Int64")
master["total_weight_g"] = master.total_weight_g.round().astype("Int64")
master["distance_km"] = master.distance_km.round(1)
master.to_csv(PROCESSED / "delivery_master.csv", index=False, float_format="%.2f")

order_seller = (order_seller.merge(orders[["order_id", "order_status", "order_purchase_timestamp",
                                           "order_delivered_carrier_date", "order_delivered_customer_date",
                                           "order_estimated_delivery_date", "in_scope",
                                           "flag_carrier_before_purchase"]], on="order_id")
                .merge(sellers[["seller_id", "seller_state", "seller_region"]], on="seller_id", how="left")
                .merge(m[["order_id", "customer_state", "customer_region", "delay_days", "is_late",
                          "review_score", "distance_km"]], on="order_id", how="left"))
order_seller["seller_missed_ship_limit"] = np.where(
    order_seller.order_delivered_carrier_date.notna() & ~order_seller.flag_carrier_before_purchase,
    (order_seller.order_delivered_carrier_date > order_seller.shipping_limit_date).astype(float), np.nan)
order_seller["handling_days"] = ((order_seller.order_delivered_carrier_date - order_seller.order_purchase_timestamp)
                                 .dt.total_seconds() / day).where(~order_seller.flag_carrier_before_purchase)
order_seller = order_seller.drop(columns=["order_delivered_carrier_date", "order_delivered_customer_date",
                                          "order_estimated_delivery_date", "flag_carrier_before_purchase"])
for c in ["items_in_order", "seller_missed_ship_limit", "is_late", "review_score", "delay_days"]:
    order_seller[c] = order_seller[c].round().astype("Int64")
order_seller["distance_km"] = order_seller.distance_km.round(1)
order_seller.to_csv(PROCESSED / "order_seller.csv", index=False, float_format="%.2f")

dim_seller = sellers.rename(columns={"seller_zip_code_prefix": "seller_zip"}).drop(columns=[])
dim_seller.to_csv(PROCESSED / "dim_seller.csv", index=False, float_format="%.5f")

dim_state = (geo_zip.groupby("state").agg(lat=("lat", "mean"), lng=("lng", "mean")).reset_index()
             .rename(columns={"state": "state_code"}))
dim_state["state_name"] = dim_state.state_code.map(STATE_NAMES)
dim_state["region"] = dim_state.state_code.map(REGION_MAP)
dim_state.to_csv(PROCESSED / "dim_state.csv", index=False, float_format="%.5f")

cal = pd.DataFrame({"date": pd.date_range(master.order_purchase_timestamp.min().normalize(),
                                          master.order_purchase_timestamp.max().normalize())})
cal["year"], cal["month_num"] = cal.date.dt.year, cal.date.dt.month
cal["month"] = cal.date.dt.strftime("%b")
cal["year_month"] = cal.date.dt.strftime("%Y-%m")
cal["month_start"] = cal.date.dt.to_period("M").dt.to_timestamp()
cal["quarter"] = "Q" + cal.date.dt.quarter.astype(str)
cal["weekday"] = cal.date.dt.day_name()
cal["is_peak_season"] = cal.month_num.isin([11, 12])
cal.to_csv(PROCESSED / "dim_date.csv", index=False)

log_df = pd.DataFrame(LOG)
log_df.to_csv(PROCESSED / "data_quality_log.csv", index=False)
with open(REPORTS / "data_quality_log.md", "w") as f:
    f.write("# Data Quality Log\n\nGenerated by `src/01_data_cleaning.py`. Every issue found in the raw data and how it was handled.\n\n")
    f.write("| Table | Issue | Rows affected | Action |\n|---|---|---:|---|\n")
    for r in LOG:
        f.write(f"| {r['table']} | {r['issue']} | {r['rows_affected']:,} | {r['action']} |\n")
print("Saved:", sorted(p.name for p in PROCESSED.glob("*.csv")))
log_df

# %% [markdown]
# # 07 - Impact Scenarios (sizing the recommendations)
# Simple, transparent what-if sizing: *how many late orders would disappear if a problem segment performed like the
# rest of the network?* These are **upper-bound, associational** estimates (they assume the gap is fixable), not forecasts.

# %%
import numpy as np
import pandas as pd
from config import PROCESSED, SQL_OUT, REPORTS

master = pd.read_csv(PROCESSED / "delivery_master.csv", parse_dates=["purchase_month"])
df = master[master.in_scope].copy()
TOTAL_LATE = int(df.is_late.sum())
NAT = df.is_late.mean()
rows = []


def scenario(name, segment_mask, baseline_rate, action):
    seg = df[segment_mask]
    late, n = int(seg.is_late.sum()), len(seg)
    avoided = max(late - n * baseline_rate, 0)
    rows.append({"scenario": name, "orders_in_segment": n, "late_orders_now": late,
                 "late_pct_now": round(100 * late / n, 2), "benchmark_late_pct": round(100 * baseline_rate, 2),
                 "late_orders_avoided": int(round(avoided)),
                 "pct_of_all_late_orders": round(100 * avoided / TOTAL_LATE, 1), "action": action})


# 1. Seller hand-off compliance
ok = df[df.seller_missed_ship_limit == 0].is_late.mean()
scenario("Sellers hand over parcels by the ship-by date", df.seller_missed_ship_limit == 1, ok,
         "Ship-by SLA with penalties/alerts; carrier-pickup scanning at 24h before limit")

# 2. Watchlist routes at national rate
wl = pd.read_csv(REPORTS / "route_anomalies_flagged.csv")
scenario("17 watchlist routes perform at national late %", df.route.isin(wl.route), NAT,
         "Re-calibrate promised dates, add regional carrier / cross-dock capacity on these lanes")

# 3. Northeast + North destinations at South/Southeast rate
ref = df[df.customer_region.isin(["South", "Southeast"])].is_late.mean()
scenario("North & Northeast destinations match South/Southeast", df.customer_region.isin(["North", "Northeast"]), ref,
         "Regional fulfilment hub / second carrier for the North & Northeast")

# 4. Critical sellers at national rate (seller-order grain mapped to primary seller)
sc = pd.read_csv(SQL_OUT / "05_seller_scorecard.csv")
crit = sc[sc.seller_tier == "Critical"].seller_id
scenario("53 'Critical' sellers perform at national late %", df.primary_seller_id.isin(crit), NAT,
         "Seller coaching / probation, ship-from-nearest-warehouse routing")

# 5. Demand-surge months at baseline
base = df[(df.purchase_month >= "2017-01-01") & (df.purchase_month <= "2017-10-01")].is_late.mean()
surge = df.purchase_month.isin(pd.to_datetime(["2017-11-01", "2018-02-01", "2018-03-01"]))
scenario("Surge months (Nov-17, Feb-18, Mar-18) at Jan-Oct 2017 baseline", surge, base,
         "Peak-season capacity plan: pre-position stock, temporary carrier capacity, dynamic promise dates")

out = pd.DataFrame(rows)
out.to_csv(REPORTS / "impact_scenarios.csv", index=False)
print(f"Total late orders: {TOTAL_LATE:,} ({NAT:.2%})")
print(out.drop(columns="action").to_string(index=False))
print("\nNote: scenarios overlap (e.g. a Northeast order shipped by a Critical seller) - do NOT add them together.")

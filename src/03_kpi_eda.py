# %% [markdown]
# # 03 - KPI Tracking & Exploratory Analysis
# Recomputes the headline KPIs in pandas, **reconciles them against the SQL results** (two independent
# implementations must agree), then explores where and why deliveries run late.
#
# KPI definitions: *On-time delivery % (OTD)* = delivered on or before the estimated date; *late %* = 100 - OTD;
# *avg days late* = mean of `delay_days` over late orders only.

# %%
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
from matplotlib.ticker import PercentFormatter
from config import PROCESSED, SQL_OUT, IMAGES, BLUE, RED, GREY, DARK, ORANGE, BLUE_RAMP, OTD_TARGET, set_style

set_style()
pd.set_option("display.width", 200)
pd.set_option("display.max_columns", 40)

parse = ["order_purchase_timestamp", "order_delivered_carrier_date", "order_delivered_customer_date",
         "order_estimated_delivery_date", "purchase_month"]
master = pd.read_csv(PROCESSED / "delivery_master.csv", parse_dates=parse)
df = master[master.in_scope].copy()
print(f"{len(df):,} delivered orders | {df.order_purchase_timestamp.min():%Y-%m-%d} to {df.order_purchase_timestamp.max():%Y-%m-%d}")


def save(fig, name):
    fig.savefig(IMAGES / name)
    plt.show()


# %% [markdown]
# ## 1. Headline KPIs - reconciled with SQL

# %%
kpi = {
    "delivered_orders": len(df),
    "on_time_delivery_pct": round(100 * (1 - df.is_late.mean()), 2),
    "avg_days_late_when_late": round(df.loc[df.is_late == 1, "delay_days"].mean(), 2),
    "avg_delivery_days": round(df.delivery_days.mean(), 2),
    "avg_promised_days": round(df.estimated_days.mean(), 2),
    "avg_freight_per_order": round(df.freight_total.mean(), 2),
    "avg_review_score": round(df.review_score.mean(), 2),
}
sql_kpi = pd.read_csv(SQL_OUT / "02_kpi_overview.csv").iloc[0]
rec = pd.DataFrame({"python": kpi, "sql": {k: sql_kpi[k] for k in kpi}})
rec["match"] = np.isclose(rec.python, rec.sql, atol=0.011)
print(rec)
assert rec.match.all(), "pandas and SQL KPIs disagree"

# %% [markdown]
# ## 2. Monthly on-time delivery trend
# Two sharp drops stand out: **Nov-2017** (Black Friday demand surge) and **Feb-Mar 2018**.
# The dashed line is an *assumed* 95% service target (editable in `config.py`).

# %%
monthly = (df.groupby("purchase_month")
           .agg(orders=("order_id", "size"), otd=("is_late", lambda s: 100 * (1 - s.mean())))
           .query("orders >= 300"))
fig, ax = plt.subplots(figsize=(10, 4.2))
ax.plot(monthly.index, monthly.otd, color=BLUE, lw=2, marker="o", ms=5, mfc=BLUE, mec="white", mew=1.5)
ax.axhline(OTD_TARGET * 100, color=GREY, ls="--", lw=1)
ax.text(monthly.index[0], OTD_TARGET * 100 + 0.4, "Assumed target 95%", color="#666", fontsize=9)
for d in monthly.otd.nsmallest(3).index:
    ax.annotate(f"{d:%b-%y}\n{monthly.otd[d]:.1f}%", (d, monthly.otd[d]), xytext=(0, -30),
                textcoords="offset points", ha="center", fontsize=9, color=RED,
                arrowprops=dict(arrowstyle="-", color=RED, lw=0.8))
ax.yaxis.set_major_formatter(PercentFormatter(decimals=0))
ax.set_ylim(75, 100)
ax.set_title("Monthly on-time delivery % (orders purchased Jan-2017 to Aug-2018)")
ax.set_ylabel("On-time delivery")
ax.set_xlabel("")
save(fig, "01_monthly_otd_trend.png")

# %% [markdown]
# ## 3. Late % by destination state

# %%
nat = 100 * df.is_late.mean()
st = (df.groupby(["customer_region", "customer_state"])
      .agg(orders=("order_id", "size"), late=("is_late", lambda s: 100 * s.mean())).reset_index()
      .sort_values("late"))
colors = [GREY if o < 300 else (RED if l > nat else BLUE) for o, l in zip(st.orders, st.late)]
fig, ax = plt.subplots(figsize=(8, 8))
ax.barh(st.customer_state, st.late, color=colors, height=0.7)
for y, (l, o) in enumerate(zip(st.late, st.orders)):
    ax.text(l + 0.3, y, f"{l:.1f}%  (n={o:,})", va="center", fontsize=8, color="#444",
            bbox=dict(facecolor="white", edgecolor="none", pad=0.8), zorder=4)
ax.axvline(nat, color=DARK, lw=1, ls="--")
ax.text(nat + 0.2, -0.9, f"National {nat:.1f}%", fontsize=9, color=DARK)
ax.set_xlim(0, 28)
ax.xaxis.set_major_formatter(PercentFormatter(decimals=0))
ax.set_title("Late delivery % by customer state")
ax.set_xlabel("Share of delivered orders arriving after the estimated date")
fig.text(0.01, -0.01, "Red = above national, blue = at/below, grey = fewer than 300 orders (unstable).", fontsize=8, color="#666")
save(fig, "02_late_pct_by_state.png")

# %% [markdown]
# ## 4. Delay distribution - the estimate is padded, but the late tail is long

# %%
fig, ax = plt.subplots(figsize=(9, 4))
clipped = df.delay_days.clip(-40, 30)
ax.hist(clipped[df.delay_days <= 0], bins=np.arange(-40.5, 0.5, 1), color=BLUE, alpha=0.9, label="On time / early")
ax.hist(clipped[df.delay_days > 0], bins=np.arange(0.5, 31.5, 1), color=RED, alpha=0.9, label="Late")
ax.axvline(0, color=DARK, lw=1)
ax.set_title("Delivery date minus estimated date (days, clipped to -40..+30)")
ax.set_xlabel("Days  (negative = early, positive = late)")
ax.set_ylabel("Orders")
ax.legend()
print(f"Median order arrives {abs(df.delay_days.median()):.0f} days EARLY; "
      f"{(df.delay_days >= 8).mean():.1%} arrive 8+ days late")
save(fig, "03_delay_distribution.png")

# %% [markdown]
# ## 5. Route heatmap: seller region -> customer region

# %%
rt = df.dropna(subset=["seller_region"])
piv = rt.pivot_table(index="seller_region", columns="customer_region", values="is_late", aggfunc="mean") * 100
cnt = rt.pivot_table(index="seller_region", columns="customer_region", values="is_late", aggfunc="size")
annot = piv.round(1).astype(str) + "%\n(n=" + cnt.fillna(0).astype(int).map("{:,}".format) + ")"
annot = annot.where(cnt >= 100, "n<100")
fig, ax = plt.subplots(figsize=(8.5, 5))
sns.heatmap(piv.where(cnt >= 100), annot=annot, fmt="", cmap=sns.light_palette(BLUE, as_cmap=True), cbar_kws={"label": "Late %"},
            linewidths=2, linecolor="white", ax=ax, annot_kws={"fontsize": 8})
ax.set_title("Late % by route region (rows = seller origin, columns = customer destination)")
ax.set_xlabel("Customer region")
ax.set_ylabel("Seller region")
save(fig, "04_route_region_heatmap.png")

# %% [markdown]
# ## 6. Distance, freight and lateness (two measures -> two panels, no dual axis)

# %%
bd = (df.dropna(subset=["distance_band"]).groupby("distance_band", observed=True)
      .agg(orders=("order_id", "size"), late=("is_late", lambda s: 100 * s.mean()),
           freight=("freight_total", "mean"), days=("delivery_days", "median")).reset_index())
fig, axes = plt.subplots(1, 2, figsize=(11, 4), sharex=True)
axes[0].bar(bd.distance_band.astype(str), bd.late, color=BLUE, width=0.65)
for x, v in enumerate(bd.late):
    axes[0].text(x, v + 0.2, f"{v:.1f}%", ha="center", fontsize=9)
axes[0].set_title("Late % by seller-to-customer distance")
axes[0].yaxis.set_major_formatter(PercentFormatter(decimals=0))
axes[1].bar(bd.distance_band.astype(str), bd.freight, color=ORANGE, width=0.65)
for x, v in enumerate(bd.freight):
    axes[1].text(x, v + 0.6, f"R${v:.0f}", ha="center", fontsize=9)
axes[1].set_title("Average freight per order (R$)")
for a in axes:
    a.set_xlabel("Distance band")
    a.tick_params(axis="x", rotation=25)
save(fig, "05_distance_late_freight.png")

# %% [markdown]
# ## 7. Where is the time lost? Seller hand-off vs carrier transit
# Stage durations for on-time vs late orders (median, days). Late orders lose time in **both** stages,
# but transit is the larger absolute gap.

# %%
stage = (df.dropna(subset=["handling_days", "transit_days"])
         .assign(group=lambda d: np.where(d.is_late == 1, "Late orders", "On-time orders"))
         .groupby("group")[["handling_days", "transit_days"]].median())
print(stage.round(2))
fig, ax = plt.subplots(figsize=(8, 3))
ax.barh(stage.index, stage.handling_days, color=BLUE, height=0.55, label="Purchase -> carrier pickup (seller handling)")
ax.barh(stage.index, stage.transit_days, left=stage.handling_days + 0.12, color=ORANGE, height=0.55, label="Carrier pickup -> delivered (transit)")
for i, (h, t) in enumerate(zip(stage.handling_days, stage.transit_days)):
    ax.text(h / 2, i, f"{h:.1f}d", ha="center", va="center", color="white", fontsize=9, fontweight="bold")
    ax.text(h + 0.12 + t / 2, i, f"{t:.1f}d", ha="center", va="center", color="white", fontsize=9, fontweight="bold")
ax.set_title("Median days spent in each stage")
ax.set_xlabel("Days")
ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.3), ncol=1, fontsize=8)
save(fig, "06_stage_durations.png")

# %% [markdown]
# ## 8. Customer impact - review score by delay bucket

# %%
order = ["Early", "On time (due day)", "Late 1-3d", "Late 4-7d", "Late 8d+"]
rv = df.dropna(subset=["review_score"]).groupby("delay_bucket", observed=True).review_score.agg(["mean", "size"]).reindex(order)
fig, ax = plt.subplots(figsize=(8, 3.8))
bars = ax.bar(rv.index, rv["mean"], color=[BLUE, BLUE, RED, RED, RED], width=0.6)
for x, (m_, n_) in enumerate(zip(rv["mean"], rv["size"])):
    ax.text(x, m_ + 0.06, f"{m_:.2f}", ha="center", fontsize=10, fontweight="bold")
    ax.text(x, 0.12, f"n={n_:,}", ha="center", fontsize=8, color="white")
ax.set_ylim(0, 5)
ax.set_title("Average review score by delivery outcome (1-5)")
ax.set_ylabel("Average review score")
ax.tick_params(axis="x", rotation=10)
save(fig, "07_review_by_delay.png")

# %% [markdown]
# ## 9. Seller drill-down (from SQL scorecard)

# %%
sc = pd.read_csv(SQL_OUT / "05_seller_scorecard.csv")
tier_col = {"Healthy": BLUE, "Watch": ORANGE, "Critical": RED}
fig, ax = plt.subplots(figsize=(9, 5))
for tier, g in sc.groupby("seller_tier"):
    ax.scatter(g.orders, g.late_pct, s=22, color=tier_col[tier], alpha=0.75, edgecolor="white", linewidth=0.5,
               label=f"{tier} ({len(g)})")
ax.axhline(nat, color=DARK, ls="--", lw=1)
ax.text(sc.orders.max(), nat + 0.8, f"National {nat:.1f}%", ha="right", fontsize=9)
ax.set_xscale("log")
ax.yaxis.set_major_formatter(PercentFormatter(decimals=0))
ax.set_xlabel("Delivered orders (log scale)")
ax.set_ylabel("Late %")
ax.set_title("Seller scorecard: volume vs late % (sellers with 30+ orders)")
ax.legend(title="Tier: Critical = 2x national late %", loc="upper right")
save(fig, "08_seller_scatter.png")

# %%
pareto = pd.read_csv(SQL_OUT / "10_seller_pareto.csv")
fig, ax = plt.subplots(figsize=(7.5, 4.2))
ax.plot(pareto.cum_pct_of_sellers, pareto.cum_pct_of_late_orders, color=RED, lw=2)
ax.plot([0, 100], [0, 100], color=GREY, ls="--", lw=1)
for pct in (10, 20):
    r = pareto[pareto.cum_pct_of_sellers <= pct].iloc[-1]
    ax.scatter([pct], [r.cum_pct_of_late_orders], color=RED, zorder=3)
    ax.annotate(f"Top {pct}% of sellers\n= {r.cum_pct_of_late_orders:.0f}% of late orders", (pct, r.cum_pct_of_late_orders),
                xytext=(pct + 8, r.cum_pct_of_late_orders - 18), fontsize=9, arrowprops=dict(arrowstyle="-", color="#888"))
ax.set_xlim(0, 100); ax.set_ylim(0, 102)
ax.xaxis.set_major_formatter(PercentFormatter(decimals=0)); ax.yaxis.set_major_formatter(PercentFormatter(decimals=0))
ax.set_xlabel("Cumulative % of sellers (ranked by number of late orders)")
ax.set_ylabel("Cumulative % of all late orders")
ax.set_title("Late orders are concentrated in a small group of sellers")
save(fig, "09_seller_pareto.png")

# %% [markdown]
# ## 10. KPI summary table (feeds the README and Excel tracker)

# %%
summary = {
    "National OTD %": round(100 - nat, 2),
    "Worst region (late %)": df.groupby("customer_region").is_late.mean().mul(100).round(2).idxmax(),
    "Best region (late %)": df.groupby("customer_region").is_late.mean().mul(100).round(2).idxmin(),
}
print(summary)
pd.Series(kpi).to_csv(PROCESSED.parent.parent / "outputs" / "kpi_summary.csv", header=["value"])

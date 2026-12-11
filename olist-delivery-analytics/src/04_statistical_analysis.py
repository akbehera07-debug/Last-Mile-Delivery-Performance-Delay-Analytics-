# %% [markdown]
# # 04 - Statistical Analysis: Drivers of Delay & Anomalies
# 1. Hypothesis tests (with **effect sizes** - with ~96k orders almost everything is "significant", so size matters more than p)
# 2. Anomaly detection - months, days, routes and sellers that are unusually late
# 3. Multivariate drivers - logistic regression (odds ratios with bootstrap CIs) cross-checked with gradient-boosting permutation importance
#
# Significance level alpha = 0.05; multiple route/seller tests use Benjamini-Hochberg FDR control.

# %%
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter
from scipy import stats
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.inspection import permutation_importance
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from config import PROCESSED, SQL_OUT, IMAGES, REPORTS, BLUE, RED, GREY, DARK, ORANGE, set_style

set_style()
rng = np.random.default_rng(42)
pd.set_option("display.width", 220)
pd.set_option("display.max_columns", 40)

parse = ["order_purchase_timestamp", "order_delivered_carrier_date", "order_delivered_customer_date",
         "order_estimated_delivery_date", "purchase_month"]
master = pd.read_csv(PROCESSED / "delivery_master.csv", parse_dates=parse)
df = master[master.in_scope].copy()
df["is_late"] = df.is_late.astype(int)
NAT = df.is_late.mean()
print(f"n = {len(df):,} delivered orders, national late rate = {NAT:.2%}")

# %% [markdown]
# ## 1. Helpers

# %%
def cramers_v(table):
    chi2 = stats.chi2_contingency(table, correction=False)[0]
    n = table.values.sum() if hasattr(table, "values") else table.sum()
    k = min(table.shape) - 1
    return np.sqrt(chi2 / (n * k))


def odds_ratio(a, b, c, d):
    """2x2 [[a,b],[c,d]] -> OR and 95% CI (log method)."""
    orr = (a * d) / (b * c)
    se = np.sqrt(1 / a + 1 / b + 1 / c + 1 / d)
    return orr, np.exp(np.log(orr) - 1.96 * se), np.exp(np.log(orr) + 1.96 * se)


def bh_fdr(p):
    p = np.asarray(p)
    order = np.argsort(p)
    ranked = p[order] * len(p) / (np.arange(len(p)) + 1)
    q = np.minimum.accumulate(ranked[::-1])[::-1]
    out = np.empty_like(q)
    out[order] = np.minimum(q, 1)
    return out


def wilson(k, n, z=1.96):
    ph = k / n
    den = 1 + z ** 2 / n
    c = (ph + z ** 2 / (2 * n)) / den
    h = z * np.sqrt(ph * (1 - ph) / n + z ** 2 / (4 * n ** 2)) / den
    return c - h, c + h


def size_label(x, kind):
    x = abs(x)
    cuts = {"v": (0.1, 0.3, 0.5), "rho": (0.1, 0.3, 0.5), "rb": (0.1, 0.3, 0.5), "eps": (0.01, 0.08, 0.26)}[kind]
    return ["negligible", "small", "medium", "large"][sum(x >= c for c in cuts)]


TESTS = []


def record(hid, question, test, stat, p, effect_name, effect, kind, finding):
    TESTS.append({"id": hid, "question": question, "test": test, "statistic": round(float(stat), 2),
                  "p_value": float(p), "effect_size_type": effect_name, "effect_size": round(float(effect), 3),
                  "effect_magnitude": size_label(effect, kind) if kind else "-", "finding": finding})
    pv = "<0.001" if p < 0.001 else f"{p:.3f}"
    print(f"{hid}: {question}\n    {test}: stat={stat:.2f}, p={pv}, {effect_name}={effect:.3f} "
          f"({size_label(effect, kind) if kind else '-'})\n    -> {finding}\n")


# %% [markdown]
# ## 2. Hypothesis tests
# ### H1 - Do late rates differ by destination region?
# H0: late rate is the same in all 5 regions.  Test: chi-square test of independence.

# %%
ct = pd.crosstab(df.customer_region, df.is_late)
chi2, p, dof, _ = stats.chi2_contingency(ct)
rates = df.groupby("customer_region").is_late.mean().mul(100).round(2)
record("H1", "Late rate differs by destination region?", f"Chi-square (df={dof})", chi2, p,
       "Cramer's V", cramers_v(ct), "v",
       f"Reject H0. Northeast {rates['Northeast']}% and North {rates['North']}% vs Southeast {rates['Southeast']}% / South {rates['South']}%")

# %% [markdown]
# ### H2 - Are cross-state routes later than same-state routes?

# %%
d2 = df.dropna(subset=["same_state"])
ct = pd.crosstab(d2.same_state, d2.is_late)
chi2, p, _, _ = stats.chi2_contingency(ct)
orr, lo, hi = odds_ratio(ct.loc[0, 1], ct.loc[0, 0], ct.loc[1, 1], ct.loc[1, 0])
r_same, r_cross = d2[d2.same_state == 1].is_late.mean() * 100, d2[d2.same_state == 0].is_late.mean() * 100
record("H2", "Cross-state orders more likely late than same-state?", "Chi-square 2x2", chi2, p,
       "Odds ratio", orr, None, f"Reject H0. Late {r_cross:.1f}% cross-state vs {r_same:.1f}% same-state; "
       f"OR = {orr:.2f} (95% CI {lo:.2f}-{hi:.2f})")

# %% [markdown]
# ### H3 - Does total delivery time differ by region? (non-normal -> Kruskal-Wallis)

# %%
groups = [g.delivery_days.dropna().values for _, g in df.groupby("customer_region")]
H, p = stats.kruskal(*groups)
n = sum(len(g) for g in groups)
eps2 = (H - len(groups) + 1) / (n - len(groups))
med = df.groupby("customer_region").delivery_days.median().round(1).to_dict()
record("H3", "Delivery time differs by region?", "Kruskal-Wallis", H, p, "Epsilon-squared", eps2, "eps",
       f"Reject H0. Median days: {med}")

# %% [markdown]
# ### H4 - Does distance drive delay and delivery time? (Spearman)

# %%
d4 = df.dropna(subset=["distance_km", "delay_days"])
rho_delay, p1 = stats.spearmanr(d4.distance_km, d4.delay_days)
rho_days, p2 = stats.spearmanr(d4.distance_km, d4.delivery_days)
record("H4a", "Distance vs delay_days (late-ness vs promise)", "Spearman", rho_delay * 100, p1, "rho", rho_delay, "rho",
       "Weak: the promised date already scales with distance, so distance explains little *residual* delay")
record("H4b", "Distance vs delivery_days (raw duration)", "Spearman", rho_days * 100, p2, "rho", rho_days, "rho",
       "Distance strongly drives raw duration - but the estimate absorbs most of it")

# %% [markdown]
# ### H5 - Do sellers who miss the ship-by date cause late deliveries?

# %%
d5 = df.dropna(subset=["seller_missed_ship_limit"])
ct = pd.crosstab(d5.seller_missed_ship_limit, d5.is_late)
chi2, p, _, _ = stats.chi2_contingency(ct)
orr, lo, hi = odds_ratio(ct.loc[1, 1], ct.loc[1, 0], ct.loc[0, 1], ct.loc[0, 0])
r1, r0 = d5[d5.seller_missed_ship_limit == 1].is_late.mean() * 100, d5[d5.seller_missed_ship_limit == 0].is_late.mean() * 100
record("H5", "Missing the seller ship-by date raises late probability?", "Chi-square 2x2", chi2, p, "Odds ratio", orr, None,
       f"Reject H0. Late {r1:.1f}% when ship-by missed vs {r0:.1f}% when met; OR = {orr:.2f} (95% CI {lo:.2f}-{hi:.2f})")

# %% [markdown]
# ### H6 - Are late orders rated lower? (Mann-Whitney U)

# %%
d6 = df.dropna(subset=["review_score"])
a, b = d6[d6.is_late == 1].review_score, d6[d6.is_late == 0].review_score
U, p = stats.mannwhitneyu(a, b, alternative="two-sided")
rb = 1 - 2 * U / (len(a) * len(b))   # rank-biserial (positive => late orders rated lower)
record("H6", "Late orders receive lower review scores?", "Mann-Whitney U", U, p, "Rank-biserial r", rb, "rb",
       f"Reject H0. Mean score {a.mean():.2f} (late) vs {b.mean():.2f} (on time)")

# %% [markdown]
# ### H7 - Was Nov-2017 (Black Friday) worse than the earlier months of 2017?

# %%
jan_oct = df[(df.purchase_month >= "2017-01-01") & (df.purchase_month <= "2017-10-01")]
nov = df[df.purchase_month == "2017-11-01"]
ct = np.array([[nov.is_late.sum(), len(nov) - nov.is_late.sum()],
               [jan_oct.is_late.sum(), len(jan_oct) - jan_oct.is_late.sum()]])
chi2, p, _, _ = stats.chi2_contingency(ct)
orr, lo, hi = odds_ratio(*ct.ravel())
record("H7", "Nov-2017 late rate > Jan-Oct 2017?", "Chi-square 2x2", chi2, p, "Odds ratio", orr, None,
       f"Reject H0. {nov.is_late.mean():.1%} vs {jan_oct.is_late.mean():.1%}; OR = {orr:.2f} (95% CI {lo:.2f}-{hi:.2f})")

# %% [markdown]
# ### H8 - Do multi-seller orders run later?

# %%
d8 = df.dropna(subset=["n_sellers"]).assign(multi=lambda d: (d.n_sellers > 1).astype(int))
ct = pd.crosstab(d8.multi, d8.is_late)
chi2, p, _, _ = stats.chi2_contingency(ct)
orr, lo, hi = odds_ratio(ct.loc[1, 1], ct.loc[1, 0], ct.loc[0, 1], ct.loc[0, 0])
record("H8", "Multi-seller orders more likely late?", "Chi-square 2x2", chi2, p, "Odds ratio", orr, None,
       f"{'Reject' if p < .05 else 'Fail to reject'} H0 - but opposite to the hypothesis. Late {d8[d8.multi == 1].is_late.mean():.1%} vs "
       f"{d8[d8.multi == 0].is_late.mean():.1%}; OR = {orr:.2f} ({lo:.2f}-{hi:.2f}). Only {int(ct.loc[1, 1])} late multi-seller orders "
       "out of 1,275 - treat as a selection effect (these baskets ship faster), not a lever")

# %% [markdown]
# ### H9 - Is freight cost related to lateness? (a "negative" result is still a finding)

# %%
d9 = df.dropna(subset=["freight_ratio"])
a, b = d9[d9.is_late == 1].freight_ratio, d9[d9.is_late == 0].freight_ratio
U, p = stats.mannwhitneyu(a, b)
rb = 1 - 2 * U / (len(a) * len(b))
record("H9", "Freight-to-value ratio differs between late and on-time orders?", "Mann-Whitney U", U, p,
       "Rank-biserial r", rb, "rb", f"Median freight/value {a.median():.2f} (late) vs {b.median():.2f} (on time): "
       "freight cost is NOT a useful predictor of lateness - it tracks distance, not service failure")

# %% [markdown]
# ## 3. Test summary table

# %%
tests = pd.DataFrame(TESTS)
tests["significant_at_0.05"] = tests.p_value < 0.05
tests.to_csv(REPORTS / "hypothesis_tests.csv", index=False)
tests[["id", "question", "test", "p_value", "effect_size_type", "effect_size", "effect_magnitude"]]

# %% [markdown]
# ## 4. Anomaly detection
# **Months & days:** modified z-score (median / MAD) - robust to the very spikes we want to find;
# flag when modified z > 3.5 (days) / > 3 (months, only 20 points).
# **Routes & sellers:** one-sided exact binomial test vs the national late rate, Benjamini-Hochberg FDR q < 0.05.

# %%
def mod_z(x):
    x = np.asarray(x, float)
    med = np.median(x)
    mad = np.median(np.abs(x - med))
    return 0.6745 * (x - med) / mad


monthly = (df.groupby("purchase_month").agg(orders=("order_id", "size"), late=("is_late", "mean"))
           .query("orders >= 300"))
monthly["late_pct"] = monthly.late * 100
monthly["mod_z"] = mod_z(monthly.late_pct)
monthly["anomaly"] = monthly.mod_z > 3
print(monthly[["orders", "late_pct", "mod_z", "anomaly"]].round(2).to_string())

# %%
daily = (df.assign(day=df.order_purchase_timestamp.dt.normalize()).groupby("day")
         .agg(orders=("order_id", "size"), late_orders=("is_late", "sum")))
daily = daily[(daily.orders >= 50) & (daily.index >= "2017-01-01")].copy()
daily["late_pct"] = 100 * daily.late_orders / daily.orders
daily["mod_z"] = mod_z(daily.late_pct)
daily["anomaly"] = daily.mod_z > 3.5
anom_days = daily[daily.anomaly].sort_values("late_pct", ascending=False)
print(f"{len(anom_days)} anomalous purchase days out of {len(daily)}. Top 8:")
print(anom_days.head(8).round(1).to_string())
anom_days.round(2).to_csv(REPORTS / "anomalous_days.csv")
by_month = anom_days.groupby(anom_days.index.to_period("M")).size()
print("Anomalous days per month:", by_month.to_dict())

fig, ax = plt.subplots(figsize=(11, 4.2))
ax.scatter(daily.index, daily.late_pct, s=9, color=GREY, alpha=0.6, label="Daily late % (days with 50+ orders)")
ax.plot(daily.late_pct.rolling(7, center=True).mean(), color=BLUE, lw=2, label="7-day average")
ax.scatter(anom_days.index, anom_days.late_pct, s=22, color=RED, zorder=3, label=f"Anomalous days (n={len(anom_days)})")
ax.axhline(NAT * 100, color=DARK, ls="--", lw=1)
ax.yaxis.set_major_formatter(PercentFormatter(decimals=0))
ax.set_title("Daily late % by purchase date, with statistical anomalies")
ax.set_ylabel("Late %")
ax.legend(loc="upper left")
fig.savefig(IMAGES / "10_anomaly_daily.png")
plt.show()

# %%
rt = (df.dropna(subset=["seller_state"]).groupby(["route", "seller_state", "customer_state"])
      .agg(orders=("order_id", "size"), late_orders=("is_late", "sum")).reset_index().query("orders >= 50"))
rt["late_pct"] = 100 * rt.late_orders / rt.orders
rt["p_value"] = [stats.binomtest(int(k), int(n), NAT, alternative="greater").pvalue for k, n in zip(rt.late_orders, rt.orders)]
rt["q_value"] = bh_fdr(rt.p_value)
rt["ci_low"], rt["ci_high"] = zip(*[wilson(k, n) for k, n in zip(rt.late_orders, rt.orders)])
rt["anomalous"] = rt.q_value < 0.05
anom_routes = rt[rt.anomalous].sort_values("late_pct", ascending=False)
print(f"{len(rt)} routes tested, {len(anom_routes)} significantly above national ({NAT:.1%}) after FDR:")
print(anom_routes.head(15)[["route", "orders", "late_orders", "late_pct", "q_value"]].round(4).to_string(index=False))
print(f"Those routes hold {anom_routes.late_orders.sum() / df.is_late.sum():.1%} of all late orders "
      f"on {anom_routes.orders.sum() / len(df):.1%} of orders")
rt.sort_values("late_pct", ascending=False).round(4).to_csv(REPORTS / "route_anomalies.csv", index=False)

# promise calibration: is the estimated date realistic for the flagged routes?
cal = (df.dropna(subset=["seller_state"]).groupby("route")
       .agg(avg_promised_days=("estimated_days", "mean"), median_actual_days=("delivery_days", "median"),
            p90_actual_days=("delivery_days", lambda s: s.quantile(0.9))).round(1))
anom_routes = anom_routes.merge(cal, left_on="route", right_index=True)
anom_routes["p90_minus_promise"] = (anom_routes.p90_actual_days - anom_routes.avg_promised_days).round(1)
print(anom_routes.head(10)[["route", "orders", "late_pct", "avg_promised_days", "median_actual_days", "p90_actual_days", "p90_minus_promise"]].to_string(index=False))
anom_routes.round(4).to_csv(REPORTS / "route_anomalies_flagged.csv", index=False)
top_late_share = anom_routes.sort_values("late_orders", ascending=False).head(5)
print("Largest absolute contributors (late orders):")
print(top_late_share[["route", "orders", "late_orders", "late_pct"]].assign(share_of_all_late=lambda d: (100 * d.late_orders / df.is_late.sum()).round(1)).to_string(index=False))

top = anom_routes.head(12).iloc[::-1]
fig, ax = plt.subplots(figsize=(8, 5))
ax.barh(top.route, top.late_pct, color=RED, height=0.65,
        xerr=[(top.late_pct - 100 * top.ci_low), (100 * top.ci_high - top.late_pct)],
        error_kw=dict(ecolor="#555", lw=1, capsize=2))
for y, (l, n) in enumerate(zip(top.late_pct, top.orders)):
    ax.text(100 * top.ci_high.iloc[y] + 0.5, y, f"{l:.1f}%  (n={n})", va="center", fontsize=8)
ax.axvline(NAT * 100, color=DARK, ls="--", lw=1)
ax.set_xlim(0, 42)
ax.xaxis.set_major_formatter(PercentFormatter(decimals=0))
ax.set_title("Routes with significantly elevated late % (FDR q < 0.05)")
ax.set_xlabel("Late %  (bars: 95% Wilson interval; dashed = national)")
fig.savefig(IMAGES / "11_anomalous_routes.png")
plt.show()

# %%
sc = pd.read_csv(SQL_OUT / "05_seller_scorecard.csv")
sc["p_value"] = [stats.binomtest(int(k), int(n), NAT, alternative="greater").pvalue for k, n in zip(sc.late_orders, sc.orders)]
sc["q_value"] = bh_fdr(sc.p_value)
sc["anomalous"] = sc.q_value < 0.05
print(f"{sc.anomalous.sum()} of {len(sc)} sellers (30+ orders) have a significantly elevated late rate (FDR q<0.05); "
      f"they account for {sc[sc.anomalous].late_orders.sum() / df.is_late.sum():.1%} of all late orders")
sc[sc.anomalous].sort_values("late_pct", ascending=False).round(4).to_csv(REPORTS / "seller_anomalies.csv", index=False)
sc.sort_values("late_pct", ascending=False).head(10)[["seller_id", "seller_state", "orders", "late_pct", "missed_ship_by_pct", "q_value"]].round(4)

# %% [markdown]
# ## 5. Multivariate drivers of late delivery
# Logistic regression on **information available before/at hand-off** (no leakage from transit time or delivery date):
# distance, seller hand-off time, missed ship-by date, basket and parcel characteristics, promised lead time,
# destination region, and a congestion proxy (orders placed in the trailing 7 days).
# Coefficients are shown as **odds ratios per +1 SD** so features are comparable.

# %%
daily_cnt = master.groupby(master.order_purchase_timestamp.dt.normalize()).size()
vol7 = daily_cnt.rolling(7, min_periods=1).sum()
df["orders_last_7d"] = df.order_purchase_timestamp.dt.normalize().map(vol7)

feat = pd.DataFrame({
    "distance_km (log)": np.log1p(df.distance_km),
    "seller handling days": df.handling_days.clip(upper=30),
    "seller missed ship-by": df.seller_missed_ship_limit,
    "promised lead time (days)": df.estimated_days,
    "freight/value ratio": df.freight_ratio.clip(upper=3),
    "parcel weight (log g)": np.log1p(df.total_weight_g),
    "basket value (log R$)": np.log1p(df.items_value),
    "items in order": df.n_items.clip(upper=10),
    "multi-seller order": (df.n_sellers > 1).astype(float),
    "same-state route": df.same_state,
    "orders in prior 7 days (congestion)": df.orders_last_7d / 1000,
})
for r in ["Northeast", "North", "Center-West", "South"]:        # reference = Southeast
    feat[f"dest: {r}"] = (df.customer_region == r).astype(float)
feat = feat.fillna(feat.median())
y = df.is_late.values

X_tr, X_te, y_tr, y_te = train_test_split(feat, y, test_size=0.25, random_state=42, stratify=y)
scaler = StandardScaler().fit(X_tr)
lr = LogisticRegression(max_iter=2000).fit(scaler.transform(X_tr), y_tr)
auc_lr = roc_auc_score(y_te, lr.predict_proba(scaler.transform(X_te))[:, 1])

boot = []
Xs, n = scaler.transform(feat), len(feat)
for _ in range(100):
    idx = rng.integers(0, n, n)
    boot.append(LogisticRegression(max_iter=1000).fit(Xs[idx], y[idx]).coef_[0])
boot = np.array(boot)
odds = pd.DataFrame({"feature": feat.columns, "odds_ratio_per_sd": np.exp(lr.coef_[0]),
                     "ci_low": np.exp(np.percentile(boot, 2.5, axis=0)),
                     "ci_high": np.exp(np.percentile(boot, 97.5, axis=0))}).sort_values("odds_ratio_per_sd", ascending=False)
odds["significant"] = (odds.ci_low > 1) | (odds.ci_high < 1)
print(f"Logistic regression hold-out ROC-AUC = {auc_lr:.3f}")
print(odds.round(3).to_string(index=False))
odds.round(4).to_csv(REPORTS / "driver_odds_ratios.csv", index=False)

# %%
plot = odds.iloc[::-1]
colors = [RED if (r > 1 and s) else BLUE if (r < 1 and s) else GREY for r, s in zip(plot.odds_ratio_per_sd, plot.significant)]
fig, ax = plt.subplots(figsize=(9, 6))
ax.hlines(plot.feature, plot.ci_low, plot.ci_high, color=colors, lw=2)
ax.scatter(plot.odds_ratio_per_sd, plot.feature, color=colors, s=40, zorder=3)
ax.axvline(1, color=DARK, lw=1)
ax.set_xscale("log")
ax.set_xticks([0.4, 0.5, 0.75, 1, 1.5, 2])
ax.set_xticklabels(["0.4", "0.5", "0.75", "1", "1.5", "2"])
ax.xaxis.set_minor_formatter(plt.NullFormatter())
ax.set_xlabel("Odds ratio of being late per +1 SD (log scale; 95% bootstrap CI)")
ax.set_title("Drivers of late delivery (logistic regression)")
fig.text(0.01, -0.01, "Red = raises late odds, blue = lowers, grey = CI crosses 1. Destination dummies are vs Southeast.",
         fontsize=8, color="#666")
fig.savefig(IMAGES / "12_driver_odds_ratios.png")
plt.show()

# %% [markdown]
# ### Cross-check: non-linear model + permutation importance
# If a gradient-boosting model ranks the same features on top, the conclusions do not depend on the linear form.

# %%
hgb = HistGradientBoostingClassifier(max_iter=200, learning_rate=0.08, random_state=42).fit(X_tr, y_tr)
auc_hgb = roc_auc_score(y_te, hgb.predict_proba(X_te)[:, 1])
sub = X_te.sample(12000, random_state=1)
pi = permutation_importance(hgb, sub, y_te[X_te.index.get_indexer(sub.index)], scoring="roc_auc", n_repeats=5, random_state=42)
imp = pd.DataFrame({"feature": feat.columns, "auc_drop": pi.importances_mean}).sort_values("auc_drop", ascending=False)
print(f"Gradient boosting hold-out ROC-AUC = {auc_hgb:.3f}")
print(imp.round(4).head(8).to_string(index=False))
imp.round(4).to_csv(REPORTS / "driver_permutation_importance.csv", index=False)

# %% [markdown]
# ## 6. What the evidence says
# See `reports/insights_and_recommendations.md` for the written conclusions and the recommended actions.

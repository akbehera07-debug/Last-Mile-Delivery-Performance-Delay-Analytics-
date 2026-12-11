# Insights & Recommendations

**Scope:** 96,470 delivered Olist orders (Brazil), purchased Sep-2016 → Aug-2018. **On-time** = delivered on or before the estimated delivery date.
All figures are reproducible from `src/` and cross-checked between SQL, pandas, Excel and the Power BI validation table.

## Headline

| KPI | Value |
|---|---:|
| On-time delivery (OTD) | **93.2 %** (6,534 late orders = 6.8 %) |
| Average delay when late | **10.6 days** |
| Average delivery time vs promise | 12.6 days vs 23.7 days promised |
| Average freight / order | R$ 22.79 (16.6 % of item value) |
| Review score on-time vs late | 4.29 vs 2.27 (8+ days late: 1.70) |

Averages look healthy because the promise is generous - the median order arrives **12 days early**. The business problem is the **tail**:
late orders are concentrated in specific *lanes*, *sellers* and *demand surges*, and each late order costs ~2 review stars.

## What drives late deliveries

| # | Finding | Evidence |
|---|---|---|
| 1 | **Demand surges are the single biggest lever.** Nov-2017 (12.4 % late), Feb-2018 (14.1 %) and Mar-2018 (19.0 %) are statistical anomalies (modified z > 3). Those three months hold 22 % of delivered orders but **~48 % of all late orders**. | `07_monthly_trend.sql`, H7 (OR 3.7), anomaly tests; congestion (orders in prior 7 days) has the highest permutation importance. |
| 2 | **Network geography: North/Northeast and a few big lanes.** Northeast 12.7 % late (vs 6.1 % Southeast); AL 21.4 %, MA 17.4 %, SE 15.2 %. **17 routes** are significantly above national and carry **41 % of late orders on 21 % of orders**. The largest single contributor is **SP → RJ**: 8,155 orders, 14.1 % late = 17.6 % of all late orders. | H1, H2 (cross-state OR 1.86), `06_route_analysis.sql`, route FDR test. |
| 3 | **Seller hand-off discipline.** 9 % of orders reach the carrier after the seller's ship-by date; those are late **20.8 %** of the time vs **5.4 %** (OR 4.6). They account for 28 % of late orders. Seller handling time is the strongest controllable driver in the regression (OR 1.83 per SD). | H5, `08_delay_root_cause.sql`, logistic regression. |
| 4 | **Most lateness is carrier transit, not seller handling.** 72 % of late orders had the seller ship on time. Median transit for late orders is 26 days vs 7 for on-time. | `08_delay_root_cause.sql`, `images/06_stage_durations.png`. |
| 5 | **Promised dates are mis-calibrated on the worst lanes.** On e.g. SP → AL the average promise is 32 days but the P90 actual is 41 days (+9); on NE lanes P90 exceeds the promise by 2–9 days. A longer promise sharply lowers late odds (OR 0.43 per SD). | `reports/route_anomalies_flagged.csv`. |
| 6 | **A small group of sellers causes most late orders.** The worst 10 % of sellers (by late orders) account for 74 % of late orders; 53 sellers are *Critical* (late % ≥ 2× national) and 22 are significantly elevated after FDR correction. | `10_seller_pareto.sql`, `05_seller_scorecard.sql`. |
| 7 | **Freight cost is *not* a delay driver.** Freight/value ratio does not differ between late and on-time orders (H9: p = 0.20, effect ≈ 0). Freight tracks distance (R$13 under 100 km → R$40 at 2,000 km+). It is a margin issue, not a service issue. | H9, `09_freight_cost_analysis.sql`. |
| 8 | **Distance matters, but less than lane and capacity.** Late % rises from 4.5 % (<100 km) to 12.0 % (2,000 km+), yet "same region, different state" routes (8.6 %) are later than cross-region (7.7 %) because of SP → RJ/ES. | `images/05_distance_late_freight.png`. |

> **Interpretation guardrail:** results are associational. Tests use ~96k orders, so p-values are tiny; importance is judged by effect size
> (see `reports/hypothesis_tests.csv`). The dataset has no carrier, weather or capacity fields, so *why* a surge or lane failed cannot be proven here.
> The Nov-2017 surge coincides with Black Friday; the cause of Feb-Mar 2018 is not identifiable from this data.

## Recommendations (sized with `src/07_impact_scenarios.py`)

| Priority | Action | Late orders avoided (upper bound) |
|---|---|---:|
| 1 | **Peak-season capacity plan** - pre-position stock, reserve temporary carrier capacity, trigger *dynamic promise dates* when trailing-7-day volume exceeds a threshold (alert on the Power BI congestion visual). | up to 2,383 (36 % of late orders) if surge months matched the Jan-Oct 2017 baseline |
| 2 | **Seller ship-by SLA** - alert 24 h before `shipping_limit_date`, auto-flag sellers with > 20 % missed ship-by, tiered penalties/coaching for the 53 Critical sellers. | ~1,345 (21 %) if missed-ship-by orders performed like on-time-hand-off orders |
| 3 | **Fix the top lanes** - re-calibrate promised dates (+P90 buffer) and add regional carrier / cross-dock capacity on SP → RJ, SP → BA, SP → CE/MA/PI/SE/AL. | ~1,304 (20 %) if the 17 watchlist routes matched the national rate |
| 4 | **North/Northeast fulfilment** - regional hub or second carrier. | ~645 (10 %) if they matched South/Southeast |
| 5 | **Monitoring** - keep the Power BI dashboard + Excel tracker as the weekly KPI review (OTD vs 95 % target, seller tiers, route watchlist). | - |

Scenarios overlap and **must not be summed**. The 95 % OTD target is an assumption (Olist publishes no SLA).

## Data-quality summary
See `reports/data_quality_log.md`. Key items: 8 delivered orders without a delivery date and 6 non-delivered orders with one (excluded); 166 pickups
timestamped before purchase and 23 deliveries before pickup (stage durations nulled, orders kept); 551 duplicate reviews (latest kept);
261,831 duplicate + 33 out-of-Brazil geolocation rows removed; 1,278 multi-seller orders attributed to the highest-value seller for order-level KPIs.

## Limitations
- Single marketplace, 2016-2018; seasonality is confounded with growth.
- Estimated delivery date is Olist's promise, not a customer SLA; "late" is relative to that promise.
- ZIP-prefix centroids → distances are approximate; 279 customer ZIPs have no coordinates (distance missing).
- Multi-seller orders (1.3 %) cannot attribute a delay to one seller; seller KPIs count the order for every seller involved.

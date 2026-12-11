# Power BI Dashboard - Build Guide (≈ 90 minutes)

Result: a 4-page dashboard - **Executive KPIs → Regional Delay → Seller Drill-down → Root Cause & Anomalies** - fed by the
star schema in `data/powerbi/`. Power BI Desktop is Windows-only; if you are on Mac, use Power BI Service (web) or a VM.

> A `.pbix` file cannot be generated outside Power BI Desktop, so this folder gives you everything *except* the final
> click-together: clean data, relationships, every DAX measure, a theme, exact visual specs and numbers to validate against.

## 0 · Generate the data
```bash
python src/01_data_cleaning.py && python src/02_sql_analysis.py && python src/04_statistical_analysis.py && python src/06_export_powerbi.py
```
This creates `data/powerbi/*.csv` (≈ 40 MB).

## 1 · Load (Home → Get data → Text/CSV → Transform data)
| Table | File | Rows | Notes |
|---|---|---:|---|
| `fact_orders` | fact_orders.csv | 96,470 | one row per delivered order |
| `fact_order_seller` | fact_order_seller.csv | 97,811 | order × seller grain for seller KPIs |
| `dim_date` | dim_date.csv | 774 | mark as **Date table** on `date` |
| `dim_state` | dim_state.csv | 27 | state, region, lat/lng |
| `dim_seller` | dim_seller.csv | 3,095 | seller city/state/region |
| `seller_scorecard` | seller_scorecard.csv | 627 | static SQL output (tiers, rank) |
| `route_watchlist` | route_watchlist.csv | 17 | statistically anomalous routes |

Power Query checks (2 min): set `purchase_date` / `date` to **Date**; `is_late`, `seller_missed_ship_limit` to **Whole number**;
`delay_bucket` sorted by `delay_bucket_sort`, `distance_band` by `distance_band_sort` (Column tools → Sort by column);
`dim_state[lat]`/`[lng]` → Data category *Latitude/Longitude*; `dim_state[state_code]` → Data category *State or Province*.

## 2 · Model (Model view)
```
dim_date[date]            1 ──► *  fact_orders[purchase_date]
dim_date[date]            1 ──► *  fact_order_seller[purchase_date]
dim_state[state_code]     1 ──► *  fact_orders[customer_state]
dim_state[state_code]     1 ──► *  fact_order_seller[customer_state]
dim_seller[seller_id]     1 ──► *  fact_order_seller[seller_id]
dim_seller[seller_id]     1 ──► *  fact_orders[primary_seller_id]     (inactive is fine; optional)
```
All single-direction, one-to-many. `seller_scorecard` and `route_watchlist` stay disconnected (static tables).

## 3 · Theme and measures
- View → Themes → **Browse for themes** → `powerbi/theme.json`
- Create the measures from `powerbi/dax_measures.md` in a `_Measures` table.
- Create the `OTD Target` What-if parameter (default 95%, **assumption**).

## 4 · Pages

### Page 1 - Executive Overview
| Visual | Fields |
|---|---|
| 6 KPI **cards** (top row) | `OTD %`, `Late %`, `Avg Days Late`, `Avg Delivery Days`, `Avg Freight per Order`, `Avg Review Score` |
| Subtitle on OTD card | `OTD vs Target (pp)` with conditional font colour from `OTD Status Color` |
| **Line chart** - monthly OTD | X `dim_date[year_month]`, Y `OTD %`, second line `OTD Target Value` (page filter year_month 2017-01…2018-08) |
| **Clustered bar** - OTD by region | Axis `dim_state[region]`, Value `Late %`, sort desc, data labels |
| **Column** - delay buckets | Axis `fact_orders[delay_bucket]`, Value `Delivered Orders` |
| **Slicers** | `dim_date[year]`, `dim_state[region]`, `fact_orders[route_type]` |

### Page 2 - Regional Delay
| Visual | Fields |
|---|---|
| **Filled map or bubble map** | Location `dim_state[state_code]` (or Lat/Lng), Size `Delivered Orders`, Colour `Late %` (diverging blue→red, centre = `National Late %`) |
| **Table** - state scorecard | `state_name`, `Delivered Orders`, `OTD %`, `Late %`, `Gap vs National (pp)`, `Share of All Late Orders`, `Avg Delivery Days`, `Avg Freight per Order` - data bars on Late %, red font when gap > 0 |
| **Matrix** heat-map | Rows `fact_orders[seller_region]`, Columns `dim_state[region]`, Values `Late %` with background colour scale |
| **Column** | Axis `distance_band`, Value `Late %` |
| **Drill-through** | Right-click a state → *Drill through* → Page 3 (add `dim_state[state_code]` to the drill-through bucket) |

### Page 3 - Seller Drill-down
| Visual | Fields |
|---|---|
| **Slicers** | `dim_seller[seller_state]`, `Seller Tier` (use `seller_scorecard[seller_tier]` for a static slicer) |
| **Table** - seller scorecard | `seller_id`, `seller_state`, `Seller Orders`, `Seller OTD %`, `Seller Avg Days Late`, `Seller Missed Ship-by %`, `Seller Avg Freight`, `Seller Tier`; Top N 50 by `Seller Late Orders`; icon/colour for tier |
| **Scatter** | X `Seller Orders` (log), Y `Seller Late %`, Details `dim_seller[seller_id]`, Legend `Seller Tier` |
| **Pareto** (line + column) | Axis `dim_seller[seller_id]` Top 300 by late orders; Column `Seller Late Orders`; Line `Cumulative % of Late Orders` |
| **Tooltip page** (optional) | seller's monthly `Seller Late %` sparkline |
| **Cards** | `Seller Orders`, `Seller OTD %`, `Seller Late % vs Network (pp)` for the selected seller |

### Page 4 - Root Cause & Anomalies
| Visual | Fields |
|---|---|
| **Clustered column** | Axis `fact_orders[late_status]`, Values `Avg Handling Days`, `Avg Transit Days` (or the two-series chart from `images/06_stage_durations.png`) |
| **Clustered column** | Axis `seller_missed_ship_limit` (0 = met, 1 = missed), Value `Late %` |
| **Line chart** with anomaly markers | X `year_month`, Y `Late %`; conditional marker colour from `Anomaly Flag` |
| **Table** - route watchlist | `route_watchlist[route, orders, late_pct, avg_promised_days, p90_actual_days, p90_minus_promise]` |
| **Column** | `delay_bucket` vs `Avg Review Score` |
| **Text box** | 3 recommendations from `reports/insights_and_recommendations.md` |

## 5 · Polish
Page size 16:9 · consistent 16 px gutters · titles say what is shown · hide the `_Measures` helper column ·
Sync slicers across pages 1-2 (View → Sync slicers) · Bookmarks "Full network" / "Northeast only" · Alt-text on visuals.
Export screenshots of each page to `images/dashboard_page1.png` … (the README links to them).

## 6 · Validation targets (all-time, no filters) - cards **must** match
| Measure | Expected |
|---|---:|
| Delivered Orders | 96,470 |
| OTD % | 93.23 % |
| Late % | 6.77 % |
| Avg Days Late | 10.62 |
| Avg Delivery Days | 12.56 |
| Avg Promised Days | 23.74 |
| Avg Freight per Order | R$ 22.79 |
| Avg Review Score | 4.16 |

| Region | Orders | Late % | Share of late orders |
|---|---:|---:|---:|
| Northeast | 9,044 | 12.72 % | 17.6 % |
| North | 1,796 | 8.57 % | 2.4 % |
| Center-West | 5,624 | 6.53 % | 5.6 % |
| Southeast | 66,193 | 6.12 % | 62.0 % |
| South | 13,813 | 5.90 % | 12.5 % |

Other checks: `Late % - Seller Missed Ship-by` = 20.8 % vs `Late % - Seller On Time` = 5.4 %; Anomaly Flag = *Anomaly* for 2017-11, 2018-02, 2018-03;
seller tiers (30+ orders): 383 Healthy / 191 Watch / 53 Critical.
If a number differs, check (1) the page filter on dates, (2) relationship direction, (3) that `is_late` is numeric.

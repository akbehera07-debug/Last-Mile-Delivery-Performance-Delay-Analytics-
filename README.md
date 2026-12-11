# Last-Mile Delivery Performance & Delay Analytics

> End-to-end analysis of **96,470 delivered e-commerce orders** (Olist, Brazil) - where deliveries run late, why, and what to do about it.
> **SQL · Python (Pandas, NumPy, Matplotlib, Seaborn, SciPy) · Power BI · Excel · KPI tracking · Data cleaning · Hypothesis testing**

![Monthly on-time delivery](images/01_monthly_otd_trend.png)

## Business problem
Late deliveries drive bad reviews (average **4.29★ on-time vs 2.27★ late**) and repeat-purchase risk. Operations leaders need to know
*where* delays concentrate (regions, routes, sellers), *what drives them*, and *which fixes move the KPI most*.

## Results at a glance
| | |
|---|---|
| **On-time delivery** | **93.2 %** (6.8 % late), avg **10.6 days** late when late |
| **Where** | Northeast **12.7 %** late vs Southeast 6.1 %; **17 routes** hold **41 %** of late orders on 21 % of orders; **SP → RJ alone = 17.6 %** of all late orders |
| **When** | Nov-2017, Feb-2018, Mar-2018 are statistical anomalies - 22 % of orders but **~48 %** of late orders |
| **Who** | Top 10 % of sellers = **74 %** of late orders; 53 *Critical* sellers (late % ≥ 2× national) |
| **Why** | Missed seller ship-by date → **20.8 % vs 5.4 %** late (OR 4.6); most lateness (72 %) arises in carrier transit; promised dates too tight on the worst lanes; **freight cost is *not* a driver** |
| **So what** | Peak-season capacity plan (≤36 % of late orders), seller ship-by SLA (~21 %), fix top lanes (~20 %) - sized in [`reports/impact_scenarios.csv`](reports/impact_scenarios.csv) |

Full write-up: [`reports/insights_and_recommendations.md`](reports/insights_and_recommendations.md)

## What I did
1. **Collected, cleaned & validated** 9 relational tables with Python and SQL - fixed duplicates (261k geolocation rows, 551 reviews), missing values, impossible date sequences, corrupt coordinates, ZIP codes that lose leading zeros; 10 automated assertions guard the master table.
   → [`src/01_data_cleaning.py`](src/01_data_cleaning.py), [`sql/01_data_quality_checks.sql`](sql/01_data_quality_checks.sql), [`reports/data_quality_log.md`](reports/data_quality_log.md)
2. **Wrote SQL** (joins, CTEs, window functions: `RANK`, `NTILE`, `LAG`, moving averages, cumulative Pareto) for on-time %, average delay and freight cost by region, state, route and seller. Python and SQL KPIs are reconciled automatically.
   → [`sql/`](sql/) (11 queries), results in [`outputs/sql_results/`](outputs/sql_results/)
3. **Applied statistical analysis** - 9 hypothesis tests with effect sizes, robust anomaly detection (modified z-score; binomial tests with Benjamini-Hochberg FDR for routes & sellers), logistic regression with bootstrap CIs cross-checked by gradient-boosting permutation importance.
   → [`src/04_statistical_analysis.py`](src/04_statistical_analysis.py), [`reports/hypothesis_tests.csv`](reports/hypothesis_tests.csv)
4. **Built KPI tracking in Excel and Power BI** - a formula-driven Excel tracker (target, RAG status, seller tiers, route watchlist) and a 4-page Power BI dashboard (Executive KPIs, Regional Delay, Seller Drill-down, Root Cause & Anomalies) with a full DAX measure library.
   → [`excel/Last_Mile_KPI_Tracker.xlsx`](excel/Last_Mile_KPI_Tracker.xlsx), [`powerbi/`](powerbi/)

## Selected visuals
| Late % by state | Where time is lost |
|---|---|
| ![](images/02_late_pct_by_state.png) | ![](images/06_stage_durations.png) |
| **Anomalous days** | **Drivers (logistic regression)** |
| ![](images/10_anomaly_daily.png) | ![](images/12_driver_odds_ratios.png) |

<!-- After building the Power BI file, add screenshots and uncomment:
## Power BI dashboard
![Executive overview](images/dashboard_page1_overview.png)
![Regional delay](images/dashboard_page2_regional.png)
![Seller drill-down](images/dashboard_page3_sellers.png)
-->

## Key definitions
- **On-time** = delivered *date* ≤ estimated delivery *date* (date-level; the estimate is stamped 00:00). **OTD %** = on-time ÷ delivered orders.
- **Avg days late** = mean of `delay_days` over late orders only. **Handling** = purchase → carrier pickup; **transit** = pickup → delivery.
- **Seller ship-by missed** = carrier pickup after the item's `shipping_limit_date`.
- The **95 % OTD target** in Excel/Power BI is an **assumption** (Olist publishes no SLA) and is editable.

## Repository structure
```
├── data/            raw (not in Git) · processed · powerbi (star schema) · sample
├── notebooks/       4 executed notebooks (cleaning · SQL · KPI/EDA · statistics) - outputs visible on GitHub
├── src/             the same analysis as runnable scripts (+ Excel / Power BI export / scenarios)
├── sql/             11 analysis queries (SQLite-compatible, standard window-function SQL)
├── outputs/         SQL result sets (CSV)
├── powerbi/         theme.json · dax_measures.md · powerbi_build_guide.md · (add your .pbix after building)
├── excel/           Last_Mile_KPI_Tracker.xlsx (formula-driven)
├── images/          charts used in README and reports
├── reports/         insights & recommendations · data-quality log · test results · scenarios
├── tools/           notebook builder
└── run_all.sh       rebuild everything from raw data
```

## Run it
```bash
git clone <Last-Mile-Delivery-Performance-Delay-Analytics-> && cd <Last-Mile-Delivery-Performance-Delay-Analytics->
pip install -r requirements.txt
# download the Olist dataset from Kaggle into data/raw/ (unzip the geolocation file)
./run_all.sh          # ≈ 1 minute
```
Open `notebooks/` for the narrated analysis, or `excel/Last_Mile_KPI_Tracker.xlsx` for the tracker. To rebuild the dashboard follow
[`powerbi/powerbi_build_guide.md`](powerbi/powerbi_build_guide.md).

## Limitations
Associational (not causal) analysis of a single marketplace, 2016-2018; no carrier, weather or capacity fields; ZIP-prefix centroids make
distances approximate; multi-seller orders (1.3 %) cannot attribute delay to one seller; "late" is relative to Olist's promised date.

## Data
[Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) - CC BY-NC-SA 4.0. See [`data/README.md`](data/README.md).

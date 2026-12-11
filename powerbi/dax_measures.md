# DAX Measures

Paste these into **Modeling → New measure**. Create a table called `_Measures` (Home → Enter data, one blank column) and
keep all measures there, grouped with display folders (`1 KPIs`, `2 Comparison`, `3 Seller`, `4 Anomaly`).

Tables used: `fact_orders`, `fact_order_seller`, `dim_date`, `dim_state`, `dim_seller`, `seller_scorecard`, `route_watchlist`
(see `powerbi_build_guide.md` for the relationships). `is_late` is a 0/1 whole number.

> These measures were written to match the SQL/pandas definitions exactly, but they were **not executed inside Power BI Desktop**
> when this project was generated. After building, check the cards against the *Validation targets* table in the build guide.

## 1 · Core KPIs

```dax
Delivered Orders = COUNTROWS ( fact_orders )

Late Orders = CALCULATE ( COUNTROWS ( fact_orders ), fact_orders[is_late] = 1 )

On-Time Orders = [Delivered Orders] - [Late Orders]

OTD % = DIVIDE ( [On-Time Orders], [Delivered Orders] )

Late % = DIVIDE ( [Late Orders], [Delivered Orders] )

Avg Days Late =
CALCULATE ( AVERAGE ( fact_orders[days_late] ), fact_orders[is_late] = 1 )

Avg Delay Days (all orders) = AVERAGE ( fact_orders[delay_days] )     -- negative = early

Avg Delivery Days = AVERAGE ( fact_orders[delivery_days] )

Avg Promised Days = AVERAGE ( fact_orders[estimated_days] )

Avg Freight per Order = AVERAGE ( fact_orders[freight_total] )

Freight % of Item Value =
DIVIDE ( SUM ( fact_orders[freight_total] ), SUM ( fact_orders[items_value] ) )

Avg Review Score = AVERAGE ( fact_orders[review_score] )

Pct 1-2 Star Reviews =
DIVIDE (
    CALCULATE ( COUNTROWS ( fact_orders ), fact_orders[review_score] <= 2 ),
    CALCULATE ( COUNTROWS ( fact_orders ), NOT ISBLANK ( fact_orders[review_score] ) )
)
```

## 2 · Targets & comparisons

Create a **What-if parameter** (Modeling → New parameter): name `OTD Target`, Decimal, min 0.80, max 1.00, step 0.01,
default 0.95. Power BI generates `[OTD Target Value]`. It is an *assumption* - Olist publishes no SLA.

```dax
OTD vs Target (pp) = ( [OTD %] - [OTD Target Value] ) * 100

OTD Status =
SWITCH (
    TRUE (),
    [OTD %] >= [OTD Target Value], "On target",
    [OTD %] >= [OTD Target Value] - 0.03, "Watch",
    "Breach"
)

OTD Status Color =                                     -- use in Conditional formatting → Field value
SWITCH ( [OTD Status], "On target", "#008A17", "Watch", "#F2A600", "#EC4647" )

National Late % =
CALCULATE (
    [Late %],
    REMOVEFILTERS ( dim_state ),
    REMOVEFILTERS ( dim_seller ),
    REMOVEFILTERS ( fact_orders )
)

Gap vs National (pp) = ( [Late %] - [National Late %] ) * 100

Share of All Late Orders =
DIVIDE ( [Late Orders], CALCULATE ( [Late Orders], ALLSELECTED ( dim_state ) ) )

OTD % Prev Month =
CALCULATE ( [OTD %], DATEADD ( dim_date[date], -1, MONTH ) )

OTD MoM Change (pp) = ( [OTD %] - [OTD % Prev Month] ) * 100
```

## 3 · Seller drill-down (uses `fact_order_seller`, grain = order × seller)

```dax
Seller Orders = COUNTROWS ( fact_order_seller )

Seller Late Orders = CALCULATE ( COUNTROWS ( fact_order_seller ), fact_order_seller[is_late] = 1 )

Seller Late % = DIVIDE ( [Seller Late Orders], [Seller Orders] )

Seller OTD % = 1 - [Seller Late %]

Seller Avg Days Late =
CALCULATE ( AVERAGE ( fact_order_seller[delay_days] ), fact_order_seller[is_late] = 1 )

Seller Avg Handling Days = AVERAGE ( fact_order_seller[handling_days] )

Seller Missed Ship-by % = AVERAGE ( fact_order_seller[seller_missed_ship_limit] )

Seller Avg Freight = AVERAGE ( fact_order_seller[freight] )

Seller GMV = SUM ( fact_order_seller[price] )

Network Seller Late % =
CALCULATE ( [Seller Late %], REMOVEFILTERS ( dim_seller ), REMOVEFILTERS ( dim_state ), REMOVEFILTERS ( dim_date ) )

Seller Tier =
VAR _late = [Seller Late %]
VAR _net  = [Network Seller Late %]
RETURN
    IF ( [Seller Orders] < 30, "Low volume (<30)",
        SWITCH ( TRUE (), _late >= 2 * _net, "Critical", _late > _net, "Watch", "Healthy" ) )

Seller Late % vs Network (pp) = ( [Seller Late %] - [Network Seller Late %] ) * 100

-- Pareto: cumulative share of late orders when sellers are ranked by late orders (use in a line + column chart on dim_seller[seller_id])
Seller Late Rank =
RANKX ( ALL ( dim_seller[seller_id] ), [Seller Late Orders], , DESC, Dense )

Cumulative % of Late Orders =
VAR _rank = [Seller Late Rank]
VAR _cum =
    CALCULATE (
        [Seller Late Orders],
        FILTER ( ALL ( dim_seller[seller_id] ), [Seller Late Rank] <= _rank )
    )
RETURN DIVIDE ( _cum, CALCULATE ( [Seller Late Orders], ALL ( dim_seller[seller_id] ) ) )
```

> Tip: the Pareto measure is expensive across 3k sellers - put a **Top N = 300 sellers by Seller Late Orders** filter on that visual.

## 4 · Anomaly flag (robust z-score on monthly late %)

Put `dim_date[year_month]` on the axis and add a page filter `year_month` between `2017-01` and `2018-08`
(months with 300+ orders - same rule as the Python analysis).

```dax
Monthly Late % Median =
MEDIANX ( ALLSELECTED ( dim_date[year_month] ), [Late %] )

Monthly Late % MAD =
VAR _med = [Monthly Late % Median]
RETURN MEDIANX ( ALLSELECTED ( dim_date[year_month] ), ABS ( [Late %] - _med ) )

Monthly Modified Z =
DIVIDE ( 0.6745 * ( [Late %] - [Monthly Late % Median] ), [Monthly Late % MAD] )

Anomaly Flag = IF ( [Monthly Modified Z] > 3, "Anomaly", "Normal" )
```
Expected result with the 2017-01…2018-08 filter: **2017-11, 2018-02, 2018-03** flagged (matches `src/04_statistical_analysis.py`).

## 5 · Root cause

```dax
Late % - Seller Missed Ship-by =
CALCULATE ( [Late %], fact_orders[seller_missed_ship_limit] = 1 )

Late % - Seller On Time =
CALCULATE ( [Late %], fact_orders[seller_missed_ship_limit] = 0 )

Avg Handling Days = AVERAGE ( fact_orders[handling_days] )

Avg Transit Days = AVERAGE ( fact_orders[transit_days] )

Excess Late Orders vs National =        -- late orders above what the national rate would predict
[Late Orders] - [Delivered Orders] * [National Late %]
```

## 6 · Navigation helper

```dax
Selected Region Label =
IF ( ISFILTERED ( dim_state[region] ), SELECTEDVALUE ( dim_state[region], "Multiple regions" ), "All regions" )
```

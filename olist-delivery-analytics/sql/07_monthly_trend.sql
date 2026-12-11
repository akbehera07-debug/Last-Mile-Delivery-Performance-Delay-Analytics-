-- 07_monthly_trend.sql
-- Month-over-month trend using LAG, a 3-month moving average and a running yearly total (window functions).
-- Months with < 300 delivered orders (the 2016 pilot months, Sep/Oct 2018 tail) are excluded.
WITH monthly AS (
    SELECT strftime('%Y-%m', order_purchase_timestamp)       AS year_month,
           COUNT(*)                                          AS orders,
           SUM(is_late)                                      AS late_orders,
           100.0 * (1 - AVG(is_late))                        AS otd_pct,
           AVG(CASE WHEN is_late = 1 THEN days_late END)     AS avg_days_late,
           AVG(delivery_days)                                AS avg_delivery_days,
           AVG(freight_total)                                AS avg_freight
    FROM delivery_master
    WHERE in_scope = 1
    GROUP BY year_month
    HAVING COUNT(*) >= 300
)
SELECT year_month, orders, late_orders,
       ROUND(otd_pct, 2)                                                                  AS otd_pct,
       ROUND(otd_pct - LAG(otd_pct) OVER (ORDER BY year_month), 2)                        AS mom_change_pp,
       ROUND(AVG(otd_pct) OVER (ORDER BY year_month ROWS BETWEEN 2 PRECEDING AND CURRENT ROW), 2)
                                                                                          AS otd_3m_moving_avg,
       SUM(late_orders) OVER (PARTITION BY substr(year_month, 1, 4) ORDER BY year_month)  AS ytd_late_orders,
       ROUND(avg_days_late, 2)                                                            AS avg_days_late,
       ROUND(avg_delivery_days, 2)                                                        AS avg_delivery_days,
       ROUND(avg_freight, 2)                                                              AS avg_freight,
       ROUND(100.0 * (orders - LAG(orders) OVER (ORDER BY year_month))
             / LAG(orders) OVER (ORDER BY year_month), 1)                                 AS order_growth_pct
FROM monthly
ORDER BY year_month;

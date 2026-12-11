-- 03_region_performance.sql
-- On-time %, delay and freight by CUSTOMER macro-region, with share-of-late and gap vs national (window functions).
WITH region_kpi AS (
    SELECT customer_region,
           COUNT(*)                                                   AS orders,
           SUM(is_late)                                               AS late_orders,
           100.0 * SUM(is_late) / COUNT(*)                            AS late_pct,
           AVG(CASE WHEN is_late = 1 THEN days_late END)              AS avg_days_late,
           AVG(delay_days)                                            AS avg_delay_days_all,
           AVG(delivery_days)                                         AS avg_delivery_days,
           AVG(freight_total)                                         AS avg_freight,
           100.0 * SUM(freight_total) / SUM(items_value)              AS freight_pct_of_value,
           AVG(review_score)                                          AS avg_review
    FROM delivery_master
    WHERE in_scope = 1
    GROUP BY customer_region
),
national AS (
    SELECT 100.0 * SUM(is_late) / COUNT(*) AS nat_late_pct FROM delivery_master WHERE in_scope = 1
)
SELECT r.customer_region,
       r.orders,
       r.late_orders,
       ROUND(100 - r.late_pct, 2)                                      AS on_time_pct,
       ROUND(r.late_pct, 2)                                            AS late_pct,
       ROUND(r.late_pct - n.nat_late_pct, 2)                           AS gap_vs_national_pp,
       ROUND(100.0 * r.late_orders / SUM(r.late_orders) OVER (), 2)    AS share_of_all_late_orders,
       ROUND(100.0 * r.orders / SUM(r.orders) OVER (), 2)              AS share_of_all_orders,
       RANK() OVER (ORDER BY r.late_pct DESC)                          AS late_rank,
       ROUND(r.avg_days_late, 2)                                       AS avg_days_late,
       ROUND(r.avg_delivery_days, 2)                                   AS avg_delivery_days,
       ROUND(r.avg_freight, 2)                                         AS avg_freight,
       ROUND(r.freight_pct_of_value, 2)                                AS freight_pct_of_item_value,
       ROUND(r.avg_review, 2)                                          AS avg_review
FROM region_kpi r CROSS JOIN national n
ORDER BY late_rank;

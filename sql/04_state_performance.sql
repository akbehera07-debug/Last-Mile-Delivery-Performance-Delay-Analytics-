-- 04_state_performance.sql
-- State-level scorecard. Window functions: national rank, rank inside region, Pareto (cumulative share of late orders).
-- low_volume = 1 flags states with < 300 orders, where percentages are unstable.
WITH state_kpi AS (
    SELECT customer_region, customer_state,
           COUNT(*)                                          AS orders,
           SUM(is_late)                                      AS late_orders,
           100.0 * SUM(is_late) / COUNT(*)                   AS late_pct,
           AVG(CASE WHEN is_late = 1 THEN days_late END)     AS avg_days_late,
           AVG(delivery_days)                                AS avg_delivery_days,
           AVG(freight_total)                                AS avg_freight,
           AVG(review_score)                                 AS avg_review
    FROM delivery_master
    WHERE in_scope = 1
    GROUP BY customer_region, customer_state
),
national AS (
    SELECT 100.0 * SUM(is_late) / COUNT(*) AS nat_late_pct, SUM(is_late) AS nat_late
    FROM delivery_master WHERE in_scope = 1
)
SELECT s.customer_region,
       s.customer_state,
       s.orders,
       s.late_orders,
       ROUND(100 - s.late_pct, 2)                                                   AS on_time_pct,
       ROUND(s.late_pct, 2)                                                         AS late_pct,
       ROUND(s.late_pct - n.nat_late_pct, 2)                                        AS gap_vs_national_pp,
       RANK() OVER (ORDER BY s.late_pct DESC)                                       AS national_late_rank,
       RANK() OVER (PARTITION BY s.customer_region ORDER BY s.late_pct DESC)        AS rank_in_region,
       ROUND(100.0 * s.late_orders / n.nat_late, 2)                                 AS share_of_all_late,
       ROUND(100.0 * SUM(s.late_orders) OVER (ORDER BY s.late_orders DESC
                                              ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) / n.nat_late, 2)
                                                                                    AS cumulative_share_of_late,
       ROUND(s.avg_days_late, 2)                                                    AS avg_days_late,
       ROUND(s.avg_delivery_days, 2)                                                AS avg_delivery_days,
       ROUND(s.avg_freight, 2)                                                      AS avg_freight,
       ROUND(s.avg_review, 2)                                                       AS avg_review,
       CASE WHEN s.orders < 300 THEN 1 ELSE 0 END                                   AS low_volume
FROM state_kpi s CROSS JOIN national n
ORDER BY s.late_pct DESC;

-- 05_seller_scorecard.sql
-- Seller drill-down: on-time %, avg delay, freight, ship-by-date compliance. Sellers with >= 30 delivered orders.
-- Grain = order x seller, so every seller is judged on every order they shipped (also multi-seller orders).
WITH seller_orders AS (
    SELECT seller_id, seller_state, seller_region, order_id, is_late, delay_days,
           freight, price, seller_missed_ship_limit, handling_days, review_score
    FROM order_seller
    WHERE in_scope = 1 AND is_late IS NOT NULL
),
national AS (
    SELECT 100.0 * SUM(is_late) / COUNT(*) AS nat_late_pct FROM seller_orders
),
seller_kpi AS (
    SELECT seller_id, seller_state, seller_region,
           COUNT(*)                                          AS orders,
           SUM(is_late)                                      AS late_orders,
           100.0 * SUM(is_late) / COUNT(*)                   AS late_pct,
           AVG(CASE WHEN is_late = 1 THEN delay_days END)    AS avg_days_late,
           AVG(handling_days)                                AS avg_handling_days,
           100.0 * AVG(seller_missed_ship_limit)             AS missed_ship_by_pct,
           SUM(freight)                                      AS total_freight,
           AVG(freight)                                      AS avg_freight,
           SUM(price)                                        AS gmv,
           AVG(review_score)                                 AS avg_review
    FROM seller_orders
    GROUP BY seller_id, seller_state, seller_region
    HAVING COUNT(*) >= 30
),
ranked AS (
    SELECT k.*,
           RANK()   OVER (ORDER BY late_pct DESC)                                 AS late_rank,
           NTILE(4) OVER (ORDER BY late_pct)                                      AS late_quartile_1best,
           RANK()   OVER (PARTITION BY seller_state ORDER BY late_pct DESC)       AS rank_in_state,
           AVG(late_pct) OVER (PARTITION BY seller_state)                         AS state_avg_late_pct
    FROM seller_kpi k
)
SELECT r.seller_id, r.seller_state, r.seller_region, r.orders, r.late_orders,
       ROUND(100 - r.late_pct, 2)                  AS on_time_pct,
       ROUND(r.late_pct, 2)                        AS late_pct,
       ROUND(r.avg_days_late, 2)                   AS avg_days_late,
       ROUND(r.avg_handling_days, 2)               AS avg_handling_days,
       ROUND(r.missed_ship_by_pct, 2)              AS missed_ship_by_pct,
       ROUND(r.avg_freight, 2)                     AS avg_freight,
       ROUND(r.total_freight, 2)                   AS total_freight,
       ROUND(r.gmv, 2)                             AS gmv,
       ROUND(r.avg_review, 2)                      AS avg_review,
       r.late_rank, r.late_quartile_1best, r.rank_in_state,
       ROUND(r.late_pct - r.state_avg_late_pct, 2) AS late_pct_vs_state_avg_pp,
       CASE WHEN r.late_pct >= 2 * n.nat_late_pct THEN 'Critical'
            WHEN r.late_pct >  n.nat_late_pct     THEN 'Watch'
            ELSE 'Healthy' END                     AS seller_tier
FROM ranked r CROSS JOIN national n
ORDER BY r.late_rank;

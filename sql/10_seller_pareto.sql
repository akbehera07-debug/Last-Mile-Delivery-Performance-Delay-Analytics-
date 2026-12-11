-- 10_seller_pareto.sql
-- Pareto of late orders: how few sellers account for most late deliveries? (cumulative window sum)
WITH seller_totals AS (
    SELECT seller_id, seller_state,
           COUNT(*) AS orders, SUM(is_late) AS late_orders
    FROM order_seller
    WHERE in_scope = 1 AND is_late IS NOT NULL
    GROUP BY seller_id, seller_state
),
ranked AS (
    SELECT *,
           ROW_NUMBER() OVER (ORDER BY late_orders DESC, orders DESC)                 AS seller_rank,
           SUM(late_orders) OVER (ORDER BY late_orders DESC, orders DESC
                                  ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)   AS cum_late,
           SUM(late_orders) OVER ()                                                   AS total_late,
           COUNT(*) OVER ()                                                           AS n_sellers
    FROM seller_totals
)
SELECT seller_rank, seller_id, seller_state, orders, late_orders,
       ROUND(100.0 * late_orders / orders, 2)       AS late_pct,
       ROUND(100.0 * seller_rank / n_sellers, 2)    AS cum_pct_of_sellers,
       ROUND(100.0 * cum_late / total_late, 2)      AS cum_pct_of_late_orders
FROM ranked
WHERE late_orders > 0
ORDER BY seller_rank;

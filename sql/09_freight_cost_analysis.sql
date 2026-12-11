-- 09_freight_cost_analysis.sql
-- Freight cost by customer region x distance band: absolute cost, % of basket, per-kg cost and the late-order premium.
WITH base AS (
    SELECT customer_region, distance_band, freight_total, items_value, total_weight_g, is_late
    FROM delivery_master
    WHERE in_scope = 1 AND distance_band IS NOT NULL AND items_value > 0
)
SELECT customer_region,
       distance_band,
       COUNT(*)                                                                           AS orders,
       ROUND(AVG(freight_total), 2)                                                       AS avg_freight,
       ROUND(100.0 * SUM(freight_total) / SUM(items_value), 2)                            AS freight_pct_of_item_value,
       ROUND(SUM(freight_total) / (SUM(CASE WHEN total_weight_g > 0 THEN total_weight_g END) / 1000.0), 2)
                                                                                          AS freight_per_kg,
       ROUND(AVG(CASE WHEN is_late = 1 THEN freight_total END), 2)                        AS avg_freight_late_orders,
       ROUND(AVG(CASE WHEN is_late = 0 THEN freight_total END), 2)                        AS avg_freight_ontime_orders,
       ROUND(100.0 * SUM(is_late) / COUNT(*), 2)                                          AS late_pct,
       ROUND(100.0 * SUM(freight_total) / SUM(SUM(freight_total)) OVER (), 2)             AS share_of_total_freight
FROM base
GROUP BY customer_region, distance_band
HAVING COUNT(*) >= 30
ORDER BY customer_region, MIN(CASE distance_band WHEN '<100 km' THEN 1 WHEN '100-300' THEN 2 WHEN '300-600' THEN 3
                                                  WHEN '600-1,000' THEN 4 WHEN '1,000-2,000' THEN 5 ELSE 6 END);

-- 06_route_analysis.sql
-- Route = seller state -> customer state. Routes with >= 50 delivered orders.
-- Ranks routes by late %, and compares each route with the average of routes into the same destination.
WITH route_kpi AS (
    SELECT route, seller_state, customer_state, route_type,
           COUNT(*)                                       AS orders,
           SUM(is_late)                                   AS late_orders,
           100.0 * SUM(is_late) / COUNT(*)                AS late_pct,
           AVG(distance_km)                               AS avg_distance_km,
           AVG(handling_days)                             AS avg_handling_days,
           AVG(transit_days)                              AS avg_transit_days,
           AVG(estimated_days)                            AS avg_promised_days,
           AVG(freight_total)                             AS avg_freight
    FROM delivery_master
    WHERE in_scope = 1 AND seller_state IS NOT NULL
    GROUP BY route, seller_state, customer_state, route_type
    HAVING COUNT(*) >= 50
)
SELECT route, seller_state, customer_state, route_type, orders, late_orders,
       ROUND(late_pct, 2)                                                                AS late_pct,
       RANK()       OVER (ORDER BY late_pct DESC)                                        AS late_rank,
       ROUND(late_pct - AVG(late_pct) OVER (PARTITION BY customer_state), 2)            AS vs_dest_state_avg_pp,
       ROUND(avg_distance_km, 0)                                                         AS avg_distance_km,
       ROUND(avg_handling_days, 2)                                                       AS avg_handling_days,
       ROUND(avg_transit_days, 2)                                                        AS avg_transit_days,
       ROUND(avg_promised_days, 2)                                                       AS avg_promised_days,
       ROUND(avg_freight, 2)                                                             AS avg_freight
FROM route_kpi
ORDER BY late_pct DESC;

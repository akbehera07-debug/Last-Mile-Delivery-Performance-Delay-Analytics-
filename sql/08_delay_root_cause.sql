-- 08_delay_root_cause.sql
-- Where does lateness start? Split orders by whether the seller handed the parcel to the carrier before the
-- promised ship-by date. If the seller was on time yet the order is late, the delay arose in carrier transit.
WITH classified AS (
    SELECT CASE WHEN seller_missed_ship_limit = 1 THEN '1. Seller missed ship-by date'
                WHEN seller_missed_ship_limit = 0 THEN '2. Seller shipped on time'
                ELSE '3. Unknown (timestamp issue)' END      AS handoff_status,
           is_late, days_late, handling_days, transit_days, estimated_days, delivery_days
    FROM delivery_master
    WHERE in_scope = 1
)
SELECT handoff_status,
       COUNT(*)                                                        AS orders,
       SUM(is_late)                                                    AS late_orders,
       ROUND(100.0 * SUM(is_late) / COUNT(*), 2)                       AS late_pct,
       ROUND(100.0 * SUM(is_late) / SUM(SUM(is_late)) OVER (), 2)      AS share_of_all_late_orders,
       ROUND(AVG(CASE WHEN is_late = 1 THEN days_late END), 2)         AS avg_days_late,
       ROUND(AVG(handling_days), 2)                                    AS avg_handling_days,
       ROUND(AVG(transit_days), 2)                                     AS avg_transit_days,
       ROUND(AVG(estimated_days), 2)                                   AS avg_promised_days
FROM classified
GROUP BY handoff_status
ORDER BY handoff_status;

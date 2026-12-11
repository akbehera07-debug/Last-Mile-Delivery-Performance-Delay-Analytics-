-- 02_kpi_overview.sql
-- Headline delivery KPIs for the delivered-order population (in_scope = 1).
-- delay_days < 0 means delivered EARLY; is_late = 1 when delivered date > estimated date.
WITH base AS (
    SELECT * FROM delivery_master WHERE in_scope = 1
)
SELECT COUNT(*)                                                         AS delivered_orders,
       ROUND(100.0 * SUM(1 - is_late) / COUNT(*), 2)                    AS on_time_delivery_pct,
       ROUND(100.0 * SUM(is_late) / COUNT(*), 2)                        AS late_pct,
       ROUND(AVG(delay_days), 2)                                        AS avg_delay_days_all_orders,
       ROUND(AVG(CASE WHEN is_late = 1 THEN days_late END), 2)          AS avg_days_late_when_late,
       ROUND(AVG(delivery_days), 2)                                     AS avg_delivery_days,
       ROUND(AVG(estimated_days), 2)                                    AS avg_promised_days,
       ROUND(AVG(freight_total), 2)                                     AS avg_freight_per_order,
       ROUND(100.0 * SUM(freight_total) / SUM(items_value), 2)          AS freight_pct_of_item_value,
       ROUND(AVG(review_score), 2)                                      AS avg_review_score
FROM base;

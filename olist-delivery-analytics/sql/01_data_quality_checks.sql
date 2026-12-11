-- 01_data_quality_checks.sql
-- Validation of the RAW tables (raw_*): run before cleaning to quantify every issue.
-- Each row = one check; issue_rows = number of rows violating the rule.
SELECT 'orders: duplicate order_id' AS check_name,
       COUNT(*) - COUNT(DISTINCT order_id) AS issue_rows
FROM raw_orders
UNION ALL
SELECT 'orders: delivered but delivery date missing', COUNT(*)
FROM raw_orders WHERE order_status = 'delivered' AND order_delivered_customer_date IS NULL
UNION ALL
SELECT 'orders: delivery date present but status <> delivered', COUNT(*)
FROM raw_orders WHERE order_status <> 'delivered' AND order_delivered_customer_date IS NOT NULL
UNION ALL
SELECT 'orders: carrier pickup before purchase', COUNT(*)
FROM raw_orders WHERE order_delivered_carrier_date < order_purchase_timestamp
UNION ALL
SELECT 'orders: customer delivery before carrier pickup', COUNT(*)
FROM raw_orders WHERE order_delivered_customer_date < order_delivered_carrier_date
UNION ALL
SELECT 'orders: approval timestamp missing', COUNT(*)
FROM raw_orders WHERE order_approved_at IS NULL
UNION ALL
SELECT 'orders: estimated date before purchase', COUNT(*)
FROM raw_orders WHERE order_estimated_delivery_date < order_purchase_timestamp
UNION ALL
SELECT 'orders: no matching order_items row', COUNT(*)
FROM raw_orders o WHERE NOT EXISTS (SELECT 1 FROM raw_order_items i WHERE i.order_id = o.order_id)
UNION ALL
SELECT 'order_items: order_id not in orders (orphans)', COUNT(*)
FROM raw_order_items i WHERE NOT EXISTS (SELECT 1 FROM raw_orders o WHERE o.order_id = i.order_id)
UNION ALL
SELECT 'order_items: price <= 0', COUNT(*) FROM raw_order_items WHERE price <= 0
UNION ALL
SELECT 'order_items: freight = 0', COUNT(*) FROM raw_order_items WHERE freight_value = 0
UNION ALL
SELECT 'order_items: orders served by more than one seller', COUNT(*)
FROM (SELECT order_id FROM raw_order_items GROUP BY order_id HAVING COUNT(DISTINCT seller_id) > 1)
UNION ALL
SELECT 'reviews: extra reviews for an order already reviewed', COUNT(*) - COUNT(DISTINCT order_id)
FROM raw_order_reviews
UNION ALL
SELECT 'reviews: score outside 1-5', COUNT(*) FROM raw_order_reviews WHERE review_score NOT BETWEEN 1 AND 5
UNION ALL
SELECT 'products: category missing', COUNT(*) FROM raw_products WHERE product_category_name IS NULL
UNION ALL
SELECT 'products: weight missing', COUNT(*) FROM raw_products WHERE product_weight_g IS NULL
UNION ALL
SELECT 'customers: duplicate customer_id', COUNT(*) - COUNT(DISTINCT customer_id) FROM raw_customers
UNION ALL
SELECT 'customers: repeat buyers (customer_unique_id > 1 order)', COUNT(*) - COUNT(DISTINCT customer_unique_id)
FROM raw_customers
UNION ALL
SELECT 'sellers: duplicate seller_id', COUNT(*) - COUNT(DISTINCT seller_id) FROM raw_sellers;

-- 11_review_impact.sql
-- Customer-experience cost of lateness: review score and share of 1-2 star reviews by delay bucket.
WITH base AS (
    SELECT delay_bucket, review_score
    FROM delivery_master
    WHERE in_scope = 1 AND review_score IS NOT NULL
)
SELECT delay_bucket,
       COUNT(*)                                                          AS reviewed_orders,
       ROUND(AVG(review_score), 2)                                       AS avg_review_score,
       ROUND(100.0 * SUM(CASE WHEN review_score <= 2 THEN 1 ELSE 0 END) / COUNT(*), 2) AS pct_1_2_star,
       ROUND(100.0 * SUM(CASE WHEN review_score = 5 THEN 1 ELSE 0 END) / COUNT(*), 2)  AS pct_5_star,
       ROUND(AVG(review_score) - AVG(AVG(review_score)) OVER (), 2)      AS vs_avg_of_buckets
FROM base
GROUP BY delay_bucket
ORDER BY CASE delay_bucket WHEN 'Early' THEN 1 WHEN 'On time (due day)' THEN 2 WHEN 'Late 1-3d' THEN 3
                           WHEN 'Late 4-7d' THEN 4 ELSE 5 END;

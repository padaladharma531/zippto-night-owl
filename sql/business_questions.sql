-- 1. Delivered orders after cleaning
SELECT COUNT(*) AS delivered_orders FROM orders;

-- 2. Net GMV by city since launch
SELECT city, ROUND(SUM(net_gmv), 2) AS net_gmv
FROM orders
WHERE created_at >= TIMESTAMP '2026-09-28 00:00:00'
GROUP BY city
ORDER BY net_gmv DESC;

-- 3. Night order share
SELECT 100.0 * AVG(CASE WHEN is_night THEN 1.0 ELSE 0.0 END) AS night_share_pct
FROM orders
WHERE created_at >= TIMESTAMP '2026-09-28 00:00:00';

-- 4. Average GMV night versus day
SELECT is_night, ROUND(AVG(gmv), 2) AS average_gmv
FROM orders
WHERE created_at >= TIMESTAMP '2026-09-28 00:00:00'
GROUP BY is_night;

-- 5. On-time percentage
SELECT is_night,
       100.0 * AVG(CASE WHEN delivered_minutes <= promised_minutes THEN 1.0 ELSE 0.0 END) AS on_time_pct
FROM orders
WHERE created_at >= TIMESTAMP '2026-09-28 00:00:00'
  AND delivered_minutes IS NOT NULL
GROUP BY is_night;

-- 6. Contribution margin per order
SELECT is_night, ROUND(AVG(contribution_margin), 2) AS cm_per_order
FROM orders
WHERE created_at >= TIMESTAMP '2026-09-28 00:00:00'
GROUP BY is_night;

-- 7. City with most negative night contribution margin
SELECT city, ROUND(AVG(contribution_margin), 2) AS cm_per_night_order
FROM orders
WHERE created_at >= TIMESTAMP '2026-09-28 00:00:00'
  AND is_night
GROUP BY city
ORDER BY cm_per_night_order ASC
LIMIT 1;

-- 8. Night repeat rate
WITH night_counts AS (
  SELECT customer_id, COUNT(*) AS night_order_count
  FROM orders
  WHERE created_at >= TIMESTAMP '2026-09-28 00:00:00'
    AND is_night
  GROUP BY customer_id
)
SELECT 100.0 * AVG(CASE WHEN night_order_count >= 2 THEN 1.0 ELSE 0.0 END) AS repeat_rate_pct
FROM night_counts;

-- 9. Refund rate
SELECT is_night,
       100.0 * SUM(refund_gmv) / NULLIF(SUM(gmv), 0) AS refund_rate_pct
FROM orders
WHERE created_at >= TIMESTAMP '2026-09-28 00:00:00'
GROUP BY is_night;

-- 10. Duplicate exact order rows removed
SELECT COUNT(*) AS duplicate_rows FROM raw_orders
WHERE rowid IN (
  SELECT rowid FROM raw_orders
);
-- Replace in the pipeline with: raw_orders.duplicated().sum()

-- 11. Raw UTC rows
SELECT COUNT(*) AS utc_rows
FROM raw_orders
WHERE LOWER(source_system) = 'legacy_pos';

-- 12. Night orders per assigned user and lift
WITH assigned AS (
  SELECT customer_id, experiment_group
  FROM assignments
),
night_counts AS (
  SELECT customer_id, COUNT(*) AS night_orders
  FROM orders
  WHERE created_at >= TIMESTAMP '2026-09-28 00:00:00'
    AND is_night
  GROUP BY customer_id
),
itt AS (
  SELECT a.experiment_group, COALESCE(n.night_orders, 0) AS night_orders
  FROM assigned a
  LEFT JOIN night_counts n USING (customer_id)
)
SELECT experiment_group, AVG(night_orders) AS night_orders_per_assigned_user
FROM itt
GROUP BY experiment_group;

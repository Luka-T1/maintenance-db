-- Q02: Mean time to repair (MTTR) by plant and fault severity
-- Business question: How long does it take to bring a machine back, and which plants or severity
--   levels have slow or highly variable repairs?
-- Method: MTTR = resolved_at - detected_at over resolved faults; reports mean, median and p90.
SELECT p.code                                                                   AS plant,
       f.severity,
       count(*)                                                                 AS faults,
       round(avg(extract(epoch FROM f.resolved_at - f.detected_at) / 3600)::numeric, 1) AS mttr_hours,
       round((percentile_cont(0.5) WITHIN GROUP (
              ORDER BY extract(epoch FROM f.resolved_at - f.detected_at) / 3600))::numeric, 1) AS median_hours,
       round((percentile_cont(0.9) WITHIN GROUP (
              ORDER BY extract(epoch FROM f.resolved_at - f.detected_at) / 3600))::numeric, 1) AS p90_hours
FROM faults f
JOIN machines m USING (machine_id)
JOIN plants p USING (plant_id)
WHERE f.resolved_at IS NOT NULL
GROUP BY p.code, f.severity
ORDER BY p.code, f.severity;

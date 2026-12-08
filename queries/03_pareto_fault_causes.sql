-- Q03: Pareto of fault root causes
-- Business question: Which few root causes explain most of the failures (the "vital few"),
--   and how much downtime does each one cost?
-- Method: share and cumulative share ordered by fault count (window SUM); causes up to 80 %
--   cumulative share are flagged as vital_few. Open faults count downtime until the data cut-off.
WITH cutoff AS (
    SELECT max(measured_at) AS ts FROM measurements
), per_cause AS (
    SELECT c.code,
           c.name,
           c.category,
           count(*) AS faults,
           round(sum(extract(epoch FROM coalesce(f.resolved_at, (SELECT ts FROM cutoff)) - f.detected_at)
                     / 3600)::numeric, 1) AS downtime_hours
    FROM faults f
    JOIN fault_causes c ON c.cause_id = f.root_cause_id
    GROUP BY c.code, c.name, c.category
)
SELECT code,
       name,
       category,
       faults,
       downtime_hours,
       round(100.0 * faults / sum(faults) OVER (), 1) AS share_pct,
       round(100.0 * sum(faults) OVER (ORDER BY faults DESC, code) / sum(faults) OVER (), 1) AS cumulative_pct,
       (sum(faults) OVER (ORDER BY faults DESC, code) - faults) * 1.0 / sum(faults) OVER () < 0.8 AS vital_few
FROM per_cause
ORDER BY faults DESC, code;

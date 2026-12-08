-- Q20: Early-warning lead time of a simple threshold alarm
-- Business question: If we alarmed whenever a sensor left its nominal band, how many hours before
--   the fault was detected would we have been warned, per root cause? This is the baseline any
--   predictive model must beat.
-- Method: for every fault, find the first out-of-band reading (quality >= 80) in the 20 days before
--   detection on sensors in the same slot of the same machine; lead time = detection - first breach.
WITH fault_sensor AS (
    SELECT f.fault_id, f.root_cause_id, f.detected_at, s.sensor_id, st.nominal_min, st.nominal_max
    FROM faults f
    JOIN components fc ON fc.component_id = f.component_id
    JOIN sensors s ON s.machine_id = f.machine_id
    JOIN components sc ON sc.component_id = s.component_id AND sc.position = fc.position
    JOIN sensor_types st ON st.sensor_type_id = s.sensor_type_id
), first_breach AS (
    SELECT fs.fault_id,
           fs.root_cause_id,
           fs.detected_at,
           (SELECT min(m.measured_at)
              FROM measurements m
             WHERE m.sensor_id = fs.sensor_id
               AND m.measured_at BETWEEN fs.detected_at - interval '20 days' AND fs.detected_at
               AND m.quality >= 80
               AND (m.value > fs.nominal_max OR m.value < fs.nominal_min)) AS breach_at
    FROM fault_sensor fs
), per_fault AS (
    SELECT fault_id, root_cause_id, min(breach_at) AS first_breach, max(detected_at) AS detected_at
    FROM first_breach
    GROUP BY fault_id, root_cause_id
)
SELECT c.code                                                         AS cause,
       count(*)                                                       AS faults,
       count(pf.first_breach)                                         AS warned,
       round(100.0 * count(pf.first_breach) / count(*), 0)            AS warned_pct,
       round(avg(extract(epoch FROM pf.detected_at - pf.first_breach) / 3600)::numeric, 1) AS avg_lead_hours,
       round(min(extract(epoch FROM pf.detected_at - pf.first_breach) / 3600)::numeric, 1) AS min_lead_hours
FROM per_fault pf
JOIN fault_causes c ON c.cause_id = pf.root_cause_id
GROUP BY c.code
ORDER BY avg_lead_hours DESC NULLS LAST, cause;

-- Q07: Downtime and availability per machine
-- Business question: What share of the observed period was each machine unavailable because of
--   faults, and where is the largest downtime concentrated?
-- Method: downtime = sum of (resolved_at or data cut-off) - detected_at, clipped to the observation
--   window of the measurements; availability = 1 - downtime / window.
WITH win AS (
    SELECT min(measured_at) AS t0, max(measured_at) AS t1 FROM measurements
), down AS (
    SELECT f.machine_id,
           count(*) AS faults,
           sum(extract(epoch FROM least(coalesce(f.resolved_at, w.t1), w.t1)
                                  - greatest(f.detected_at, w.t0)) / 3600) AS downtime_hours
    FROM faults f, win w
    WHERE f.detected_at <= w.t1
    GROUP BY f.machine_id
)
SELECT p.code                                                   AS plant,
       m.serial_no                                              AS machine,
       coalesce(d.faults, 0)                                    AS faults,
       round(coalesce(d.downtime_hours, 0)::numeric, 1)         AS downtime_hours,
       round((100.0 * (1 - coalesce(d.downtime_hours, 0) * 3600
                         / extract(epoch FROM w.t1 - w.t0)))::numeric, 2) AS availability_pct
FROM machines m
JOIN plants p USING (plant_id)
CROSS JOIN win w
LEFT JOIN down d USING (machine_id)
ORDER BY availability_pct, machine;

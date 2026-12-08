-- Q18: Sensor data gaps
-- Business question: Where is telemetry missing (cable faults, gateway outages) outside of
--   machine downtime, so data-quality problems are fixed before they distort analytics?
-- Method: LEAD over each sensor's readings in the last 30 days; a gap is a pause longer than three
--   sampling intervals that does not overlap a fault's downtime window.
WITH cutoff AS (
    SELECT max(measured_at) AS ts FROM measurements
), seq AS (
    SELECT m.sensor_id,
           m.measured_at AS gap_start,
           lead(m.measured_at) OVER (PARTITION BY m.sensor_id ORDER BY m.measured_at) AS gap_end
    FROM measurements m, cutoff
    WHERE m.measured_at >= cutoff.ts - interval '30 days'
)
SELECT ma.serial_no                                               AS machine,
       se.serial_no                                               AS sensor,
       q.gap_start,
       q.gap_end,
       round(extract(epoch FROM q.gap_end - q.gap_start) / 3600::numeric, 1) AS gap_hours
FROM seq q
JOIN sensors se USING (sensor_id)
JOIN machines ma USING (machine_id)
WHERE q.gap_end - q.gap_start > se.sampling_interval_s * 3 * interval '1 second'
  AND NOT EXISTS (
        SELECT 1 FROM faults f
        WHERE f.machine_id = se.machine_id
          AND f.detected_at <= q.gap_end
          AND coalesce(f.resolved_at, 'infinity'::timestamptz) >= q.gap_start)
ORDER BY gap_hours DESC, machine, sensor
LIMIT 25;

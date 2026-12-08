-- Q01: Mean time between failures (MTBF) per machine
-- Business question: Which machines run the shortest time between repairs and fail the most
--   often, so reliability engineering can prioritise them?
-- Method: uptime = gap between the previous repair completion and the next detected fault
--   (LAG over the machine's fault history). Machines with fewer than two faults are skipped.
WITH ordered AS (
    SELECT machine_id,
           detected_at,
           lag(resolved_at) OVER (PARTITION BY machine_id ORDER BY detected_at) AS prev_resolved
    FROM faults
)
SELECT p.code                                                                     AS plant,
       m.serial_no                                                                AS machine,
       count(*)                                                                   AS uptime_intervals,
       round(avg(extract(epoch FROM o.detected_at - o.prev_resolved) / 86400)::numeric, 1) AS mtbf_days,
       round(min(extract(epoch FROM o.detected_at - o.prev_resolved) / 86400)::numeric, 1) AS shortest_run_days
FROM ordered o
JOIN machines m USING (machine_id)
JOIN plants p USING (plant_id)
WHERE o.prev_resolved IS NOT NULL
GROUP BY p.code, m.serial_no
ORDER BY mtbf_days, machine;

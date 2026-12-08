-- Q09: Repeat failures on the same component
-- Business question: Which repairs did not hold, i.e. the same component failed again within
--   60 days of being repaired, pointing to wrong diagnoses or poor parts?
-- Method: LAG over each machine+component fault history; flags a repeat when the next fault starts
--   within 60 days of the previous one's resolution.
WITH history AS (
    SELECT f.fault_id,
           f.machine_id,
           f.root_cause_id,
           f.detected_at,
           lag(f.root_cause_id) OVER w AS prev_cause_id,
           lag(f.resolved_at)   OVER w AS prev_resolved
    FROM faults f
    JOIN components c USING (component_id)
    WINDOW w AS (PARTITION BY f.machine_id, c.position ORDER BY f.detected_at)
)
SELECT m.serial_no                               AS machine,
       cur.code                                  AS cause,
       prv.code                                  AS previous_cause,
       h.prev_resolved,
       h.detected_at                             AS failed_again_at,
       round(extract(epoch FROM h.detected_at - h.prev_resolved) / 86400)::int AS days_after_repair,
       (h.root_cause_id = h.prev_cause_id)       AS same_cause
FROM history h
JOIN machines m USING (machine_id)
JOIN fault_causes cur ON cur.cause_id = h.root_cause_id
JOIN fault_causes prv ON prv.cause_id = h.prev_cause_id
WHERE h.prev_resolved IS NOT NULL
  AND h.detected_at - h.prev_resolved <= interval '60 days'
ORDER BY days_after_repair, machine;

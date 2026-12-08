-- Q17: First-time fix rate per technician
-- Business question: Which technicians' repairs hold, i.e. the same component does not fail again
--   within 30 days, and who may need coaching or a second pair of eyes?
-- Method: for each corrective work order take the next fault on the same component (LEAD); a
--   first-time fix is one with no such fault within 30 days of completion.
WITH next_fault AS (
    SELECT f.fault_id,
           lead(f.detected_at) OVER (PARTITION BY f.component_id ORDER BY f.detected_at) AS next_detected
    FROM faults f
)
SELECT t.full_name                                                    AS technician,
       t.skill_level,
       count(*)                                                       AS completed_repairs,
       count(*) FILTER (WHERE nf.next_detected IS NULL
                           OR nf.next_detected - wo.completed_at > interval '30 days') AS first_time_fixes,
       round(100.0 * count(*) FILTER (WHERE nf.next_detected IS NULL
                           OR nf.next_detected - wo.completed_at > interval '30 days') / count(*), 1) AS ftf_rate_pct
FROM work_orders wo
JOIN next_fault nf USING (fault_id)
JOIN technicians t USING (technician_id)
WHERE wo.wo_type = 'corrective' AND wo.status = 'completed'
GROUP BY t.technician_id, t.full_name, t.skill_level
ORDER BY ftf_rate_pct, completed_repairs DESC, technician;

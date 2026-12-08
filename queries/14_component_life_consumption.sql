-- Q14: Component life consumption (remaining-useful-life proxy)
-- Business question: Which installed components are closest to their rated life, so replacement
--   can be planned before they fail?
-- Method: elapsed hours since installation (to the data cut-off) divided by the rated life of the
--   component. A crude RUL proxy; real RUL models would add condition data (see Q10).
WITH cutoff AS (
    SELECT max(measured_at) AS ts FROM measurements
)
SELECT p.code                                                    AS plant,
       m.serial_no                                               AS machine,
       c.position,
       pt.part_number,
       c.expected_life_hours,
       round((extract(epoch FROM cutoff.ts - c.installed_at) / 3600)::numeric, 0) AS hours_in_service,
       round((100 * extract(epoch FROM cutoff.ts - c.installed_at) / 3600 / c.expected_life_hours)::numeric, 1) AS life_used_pct,
       round((c.expected_life_hours - extract(epoch FROM cutoff.ts - c.installed_at) / 3600)::numeric, 0) AS hours_remaining
FROM components c
JOIN machines m USING (machine_id)
JOIN plants p USING (plant_id)
JOIN parts pt USING (part_id), cutoff
WHERE c.removed_at IS NULL
ORDER BY life_used_pct DESC
LIMIT 20;

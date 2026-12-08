-- Q10: Sensor degradation before faults (predictive-maintenance signal)
-- Business question: By how much do the monitored signals move in the 24 hours before a failure
--   compared with the machine's healthy baseline, per root cause? A large, consistent shift means a
--   cause can be predicted early.
-- Method: for each fault, take sensors in the same slot (position) of the same machine; compare the
--   mean over the last 24 h before detection with the mean of days -40..-20 (baseline).
WITH fault_sensor AS (
    SELECT f.fault_id, f.root_cause_id, f.detected_at, s.sensor_id, st.code AS sensor_type
    FROM faults f
    JOIN components fc ON fc.component_id = f.component_id
    JOIN sensors s ON s.machine_id = f.machine_id
    JOIN components sc ON sc.component_id = s.component_id AND sc.position = fc.position
    JOIN sensor_types st ON st.sensor_type_id = s.sensor_type_id
), shifts AS (
    SELECT fs.fault_id, fs.root_cause_id, fs.sensor_type,
           (SELECT avg(m.value) FROM measurements m
             WHERE m.sensor_id = fs.sensor_id
               AND m.measured_at BETWEEN fs.detected_at - interval '24 hours' AND fs.detected_at) AS pre_mean,
           (SELECT avg(m.value) FROM measurements m
             WHERE m.sensor_id = fs.sensor_id
               AND m.measured_at BETWEEN fs.detected_at - interval '40 days'
                                     AND fs.detected_at - interval '20 days') AS base_mean
    FROM fault_sensor fs
)
SELECT c.code                                                    AS cause,
       sh.sensor_type,
       count(*)                                                  AS faults,
       round(avg(sh.base_mean)::numeric, 2)                      AS baseline_mean,
       round(avg(sh.pre_mean)::numeric, 2)                       AS pre_fault_mean,
       round((100 * avg((sh.pre_mean - sh.base_mean) / nullif(sh.base_mean, 0)))::numeric, 1) AS shift_pct
FROM shifts sh
JOIN fault_causes c ON c.cause_id = sh.root_cause_id
WHERE sh.pre_mean IS NOT NULL AND sh.base_mean IS NOT NULL
GROUP BY c.code, sh.sensor_type
ORDER BY abs(avg((sh.pre_mean - sh.base_mean) / nullif(sh.base_mean, 0))) DESC;

-- Q05: Sensor anomalies by rolling z-score
-- Business question: Which readings in the last 30 days deviate sharply from the sensor's own
--   recent behaviour and should be reviewed, whether spike or early sign of degradation?
-- Method: z-score of each reading against the previous 168 readings (7 days at hourly sampling)
--   using window functions; low-quality readings (quality < 80) are ignored. Top 25 by |z|.
WITH cutoff AS (
    SELECT max(measured_at) AS ts FROM measurements
), recent AS (
    SELECT m.sensor_id, m.measured_at, m.value
    FROM measurements m, cutoff
    WHERE m.measured_at >= cutoff.ts - interval '37 days'
      AND m.quality >= 80
), scored AS (
    SELECT sensor_id,
           measured_at,
           value,
           avg(value)         OVER w AS roll_mean,
           stddev_samp(value) OVER w AS roll_sd,
           count(*)           OVER w AS n
    FROM recent
    WINDOW w AS (PARTITION BY sensor_id ORDER BY measured_at ROWS BETWEEN 168 PRECEDING AND 1 PRECEDING)
)
SELECT ma.serial_no                              AS machine,
       st.code                                   AS sensor_type,
       s.measured_at,
       round(s.value::numeric, 2)                AS value,
       round(s.roll_mean::numeric, 2)            AS rolling_mean,
       round(((s.value - s.roll_mean) / s.roll_sd)::numeric, 1) AS z_score
FROM scored s
JOIN sensors se USING (sensor_id)
JOIN sensor_types st USING (sensor_type_id)
JOIN machines ma USING (machine_id)
WHERE s.n >= 100
  AND s.roll_sd > 0
  AND s.measured_at >= (SELECT ts FROM cutoff) - interval '30 days'
  AND abs((s.value - s.roll_mean) / s.roll_sd) > 4
ORDER BY abs((s.value - s.roll_mean) / s.roll_sd) DESC
LIMIT 25;

-- Q13: Daily sensor trend with moving average
-- Business question: Is any vibration signal drifting upward over the last two weeks, even if no
--   alarm has fired yet?
-- Method: daily mean of vibration readings (quality >= 80) per sensor, a 3-day moving average and
--   the day-over-day change (LAG), for the last 14 days of data.
WITH cutoff AS (
    SELECT max(measured_at) AS ts FROM measurements
), daily AS (
    SELECT m.sensor_id,
           date_trunc('day', m.measured_at) AS day,
           avg(m.value)                     AS mean_value
    FROM measurements m
    JOIN sensors s USING (sensor_id)
    JOIN sensor_types st USING (sensor_type_id), cutoff
    WHERE st.code = 'vibration_mm_s'
      AND m.quality >= 80
      AND m.measured_at >= cutoff.ts - interval '14 days'
    GROUP BY m.sensor_id, date_trunc('day', m.measured_at)
)
SELECT ma.serial_no                                                       AS machine,
       s.serial_no                                                        AS sensor,
       d.day::date                                                        AS day,
       round(d.mean_value::numeric, 3)                                    AS daily_mean,
       round(avg(d.mean_value) OVER w::numeric, 3)                        AS moving_avg_3d,
       round((d.mean_value - lag(d.mean_value) OVER (PARTITION BY d.sensor_id ORDER BY d.day))::numeric, 3) AS change_vs_prev_day
FROM daily d
JOIN sensors s USING (sensor_id)
JOIN machines ma USING (machine_id)
WINDOW w AS (PARTITION BY d.sensor_id ORDER BY d.day ROWS BETWEEN 2 PRECEDING AND CURRENT ROW)
ORDER BY machine, sensor, day;

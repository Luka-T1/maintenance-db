-- Q12: Open work-order backlog and aging
-- Business question: How much unfinished work is waiting, how old is it, and are the highest
--   priorities being served first?
-- Method: open and in-progress work orders aged against the data cut-off, bucketed by age.
WITH cutoff AS (
    SELECT max(measured_at) AS ts FROM measurements
)
SELECT wo.priority,
       CASE WHEN c.ts - wo.opened_at < interval '1 day'  THEN '0-1 day'
            WHEN c.ts - wo.opened_at < interval '3 days' THEN '1-3 days'
            WHEN c.ts - wo.opened_at < interval '7 days' THEN '3-7 days'
            ELSE '7+ days' END                              AS age_bucket,
       wo.wo_type,
       count(*)                                             AS orders,
       round(avg(extract(epoch FROM c.ts - wo.opened_at) / 3600)::numeric, 1) AS avg_age_hours,
       count(*) FILTER (WHERE wo.technician_id IS NULL)     AS unassigned
FROM work_orders wo, cutoff c
WHERE wo.status IN ('open', 'in_progress')
GROUP BY wo.priority, age_bucket, wo.wo_type
ORDER BY wo.priority DESC, age_bucket, wo.wo_type;

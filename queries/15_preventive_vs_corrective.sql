-- Q15: Preventive versus corrective maintenance mix
-- Business question: Are we shifting from firefighting to planned maintenance? What share of work
--   orders each month is corrective?
-- Method: counts work orders by type and month with conditional aggregation, plus corrective share.
SELECT date_trunc('month', opened_at)::date                         AS month,
       count(*)                                                     AS work_orders,
       count(*) FILTER (WHERE wo_type = 'corrective')               AS corrective,
       count(*) FILTER (WHERE wo_type = 'preventive')               AS preventive,
       count(*) FILTER (WHERE wo_type = 'predictive')               AS predictive,
       round(100.0 * count(*) FILTER (WHERE wo_type = 'corrective') / count(*), 1) AS corrective_pct
FROM work_orders
GROUP BY 1
ORDER BY 1;

-- Q04: Monthly spare-part consumption with a rolling average
-- Business question: How many parts of each category do we consume per month, what does it cost,
--   and is consumption trending up (useful for budgeting and safety-stock sizing)?
-- Method: aggregates work_order_parts by month of work-order opening; 3-month moving average
--   of quantity per category via a window function.
WITH monthly AS (
    SELECT date_trunc('month', wo.opened_at)::date AS month,
           pt.category,
           sum(wop.quantity)                        AS quantity,
           sum(wop.quantity * wop.unit_cost)        AS cost
    FROM work_order_parts wop
    JOIN work_orders wo USING (work_order_id)
    JOIN parts pt USING (part_id)
    GROUP BY 1, 2
)
SELECT month,
       category,
       quantity,
       round(cost, 2) AS cost,
       round(avg(quantity) OVER (PARTITION BY category ORDER BY month
                                 ROWS BETWEEN 2 PRECEDING AND CURRENT ROW), 1) AS qty_3m_avg
FROM monthly
ORDER BY category, month;

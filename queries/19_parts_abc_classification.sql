-- Q19: ABC classification of spare parts by consumed value
-- Business question: Which parts account for most of the spend, so stock policy (tight control
--   versus bulk buying) can differ by class?
-- Method: consumption value per part, cumulative share via window SUM; class A up to 80 %,
--   B up to 95 %, C the rest.
WITH consumption AS (
    SELECT pt.part_number,
           pt.name,
           pt.category,
           sum(wop.quantity)                  AS quantity,
           sum(wop.quantity * wop.unit_cost)  AS value
    FROM work_order_parts wop
    JOIN parts pt USING (part_id)
    GROUP BY pt.part_id, pt.part_number, pt.name, pt.category
), ranked AS (
    SELECT *,
           sum(value) OVER (ORDER BY value DESC, part_number) / sum(value) OVER () AS cum_share
    FROM consumption
)
SELECT part_number,
       name,
       category,
       quantity,
       round(value, 2)                    AS value,
       round(100 * cum_share, 1)          AS cumulative_pct,
       CASE WHEN cum_share - value / sum(value) OVER () < 0.80 THEN 'A'
            WHEN cum_share - value / sum(value) OVER () < 0.95 THEN 'B'
            ELSE 'C' END                  AS abc_class
FROM ranked
ORDER BY value DESC, part_number;

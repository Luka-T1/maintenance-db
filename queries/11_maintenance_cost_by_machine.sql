-- Q11: Total maintenance cost per machine
-- Business question: Which machines cost the most to keep running (spare parts plus labour), and
--   how do they rank inside their plant, to support repair-or-replace decisions?
-- Method: parts cost = quantity * unit_cost snapshot; labour = booked hours at an assumed rate of
--   45 per hour (edit the CTE). Rank within plant via a window function.
WITH rate AS (
    SELECT 45.0 AS labor_rate_per_hour
), parts_cost AS (
    SELECT wo.machine_id, sum(wop.quantity * wop.unit_cost) AS parts
    FROM work_order_parts wop
    JOIN work_orders wo USING (work_order_id)
    GROUP BY wo.machine_id
), labor_cost AS (
    SELECT wo.machine_id, sum(wo.labor_hours) * (SELECT labor_rate_per_hour FROM rate) AS labor
    FROM work_orders wo
    GROUP BY wo.machine_id
)
SELECT p.code                                                   AS plant,
       m.serial_no                                              AS machine,
       m.model,
       round(coalesce(pc.parts, 0), 2)                          AS parts_cost,
       round(coalesce(lc.labor, 0), 2)                          AS labor_cost,
       round(coalesce(pc.parts, 0) + coalesce(lc.labor, 0), 2)  AS total_cost,
       rank() OVER (PARTITION BY p.code ORDER BY coalesce(pc.parts, 0) + coalesce(lc.labor, 0) DESC) AS rank_in_plant
FROM machines m
JOIN plants p USING (plant_id)
LEFT JOIN parts_cost pc USING (machine_id)
LEFT JOIN labor_cost lc USING (machine_id)
ORDER BY total_cost DESC, machine;

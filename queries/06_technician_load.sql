-- Q06: Technician workload and balance
-- Business question: Is maintenance work spread fairly across technicians, and who is overloaded
--   with open work?
-- Method: per technician work orders, open orders, booked labour hours, share of plant labour and
--   a rank within the plant (window functions).
SELECT p.code                                                            AS plant,
       t.full_name                                                       AS technician,
       t.specialty,
       t.skill_level,
       count(wo.work_order_id)                                           AS work_orders,
       count(*) FILTER (WHERE wo.status IN ('open', 'in_progress'))      AS open_orders,
       coalesce(sum(wo.labor_hours), 0)                                  AS labor_hours,
       round(100.0 * coalesce(sum(wo.labor_hours), 0)
             / nullif(sum(sum(wo.labor_hours)) OVER (PARTITION BY p.code), 0), 1) AS share_of_plant_labor_pct,
       rank() OVER (PARTITION BY p.code ORDER BY coalesce(sum(wo.labor_hours), 0) DESC) AS load_rank
FROM technicians t
JOIN plants p USING (plant_id)
LEFT JOIN work_orders wo ON wo.technician_id = t.technician_id
GROUP BY p.code, t.technician_id, t.full_name, t.specialty, t.skill_level
ORDER BY p.code, load_rank, technician;

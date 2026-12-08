-- Q08: Spare-part reorder alerts with days of cover
-- Business question: Which parts are at or below their reorder point in each plant store, and how
--   many days could we keep running at the recent consumption rate?
-- Method: compares quantity_on_hand with reorder_level; consumption rate = parts used in the last
--   90 days of work orders (per plant) divided by 90. Ordered by urgency.
WITH cutoff AS (
    SELECT max(measured_at) AS ts FROM measurements
), usage AS (
    SELECT m.plant_id, wop.part_id, sum(wop.quantity) AS qty_90d
    FROM work_order_parts wop
    JOIN work_orders wo USING (work_order_id)
    JOIN machines m USING (machine_id), cutoff
    WHERE wo.opened_at >= cutoff.ts - interval '90 days'
    GROUP BY m.plant_id, wop.part_id
)
SELECT p.code                       AS plant,
       pt.part_number,
       pt.name,
       i.quantity_on_hand,
       i.reorder_level,
       pt.lead_time_days,
       coalesce(u.qty_90d, 0)       AS used_last_90d,
       CASE WHEN coalesce(u.qty_90d, 0) = 0 THEN NULL
            ELSE round(i.quantity_on_hand * 90.0 / u.qty_90d, 0) END AS days_of_cover,
       (i.quantity_on_hand = 0)     AS stocked_out
FROM inventory i
JOIN plants p USING (plant_id)
JOIN parts pt USING (part_id)
LEFT JOIN usage u ON u.plant_id = i.plant_id AND u.part_id = i.part_id
WHERE i.quantity_on_hand <= i.reorder_level
ORDER BY stocked_out DESC, days_of_cover NULLS LAST, plant, part_number;

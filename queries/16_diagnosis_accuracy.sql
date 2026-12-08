-- Q16: Diagnosis accuracy, automated versus manual
-- Business question: Do the self-healing machines diagnose faults as well as technicians, and is
--   their stated confidence trustworthy (calibrated)?
-- Method: a diagnosis is correct when suspected_cause_id equals the fault's confirmed root cause.
--   Reports accuracy, mean stated confidence and time-to-diagnose per method.
SELECT d.method,
       count(*)                                                        AS diagnoses,
       round(100.0 * avg((d.suspected_cause_id = f.root_cause_id)::int), 1) AS accuracy_pct,
       round(100 * avg(d.confidence), 1)                               AS mean_confidence_pct,
       round(100 * avg(d.confidence) - 100.0 * avg((d.suspected_cause_id = f.root_cause_id)::int), 1)
                                                                       AS overconfidence_pts,
       round(avg(extract(epoch FROM d.diagnosed_at - f.detected_at) / 60)::numeric, 0) AS avg_minutes_to_diagnose
FROM diagnoses d
JOIN faults f USING (fault_id)
WHERE f.root_cause_id IS NOT NULL
GROUP BY d.method
ORDER BY d.method;

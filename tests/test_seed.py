def one(db, sql):
    return db.execute(sql).fetchone()[0]


def test_row_counts(db):
    assert one(db, "SELECT count(*) FROM plants") == 2
    assert one(db, "SELECT count(*) FROM machines") == 8
    assert one(db, "SELECT count(*) FROM sensors") == 8 * 7
    assert one(db, "SELECT count(*) FROM measurements") > 100_000
    assert one(db, "SELECT count(*) FROM faults") >= 10
    assert one(db, "SELECT count(*) FROM work_orders WHERE wo_type = 'preventive'") > 0


def test_every_fault_has_corrective_work_order_and_diagnosis(db):
    assert (
        one(
            db,
            "SELECT count(*) FROM faults f WHERE NOT EXISTS"
            " (SELECT 1 FROM work_orders w WHERE w.fault_id = f.fault_id"
            "  AND w.wo_type = 'corrective')",
        )
        == 0
    )
    assert (
        one(
            db,
            "SELECT count(*) FROM faults f WHERE NOT EXISTS"
            " (SELECT 1 FROM diagnoses d WHERE d.fault_id = f.fault_id)",
        )
        == 0
    )


def test_open_repair_exists(db):
    assert one(db, "SELECT count(*) FROM faults WHERE resolved_at IS NULL") >= 1


def test_machines_are_silent_while_down(db):
    n = one(
        db,
        "SELECT count(*) FROM faults f JOIN sensors s ON s.machine_id = f.machine_id"
        " JOIN measurements m ON m.sensor_id = s.sensor_id"
        " AND m.measured_at BETWEEN f.detected_at AND coalesce(f.resolved_at, 'infinity')",
    )
    assert n == 0


def test_signals_degrade_in_the_direction_of_the_fault(db):
    """Vibration/temperature/current rise and pressure/voltage fall in the 24 h before a fault."""
    rows = db.execute(
        """
        SELECT st.code,
               avg((pre.v - base.v) / base.v) AS rel_shift
        FROM faults f
        JOIN components fc ON fc.component_id = f.component_id
        JOIN sensors s ON s.machine_id = f.machine_id
        JOIN components sc ON sc.component_id = s.component_id AND sc.position = fc.position
        JOIN sensor_types st USING (sensor_type_id)
        CROSS JOIN LATERAL (SELECT avg(value) v FROM measurements m WHERE m.sensor_id = s.sensor_id
            AND m.measured_at BETWEEN f.detected_at - interval '24 hours' AND f.detected_at) pre
        CROSS JOIN LATERAL (SELECT avg(value) v FROM measurements m WHERE m.sensor_id = s.sensor_id
            AND m.measured_at BETWEEN f.detected_at - interval '40 days'
                                  AND f.detected_at - interval '20 days') base
        JOIN fault_causes c ON c.cause_id = f.root_cause_id
        WHERE pre.v IS NOT NULL AND base.v IS NOT NULL
          AND c.code IN ('BRG_WEAR', 'MOT_WIND', 'MOT_OVLD', 'GBX_GEAR', 'PMP_LEAK', 'CTL_PSU')
        GROUP BY st.code
        """
    ).fetchall()
    assert rows, "expected at least one fault with a monitored signal"
    for code, shift in rows:
        if code in ("pressure_bar", "voltage_v"):
            assert shift < 0, code
        else:
            assert shift > 0, code

import psycopg
import pytest

EXPECTED_TABLES = {
    "plants", "machines", "parts", "components", "sensor_types", "sensors", "measurements",
    "technicians", "fault_causes", "faults", "diagnoses", "work_orders", "work_order_parts",
    "inventory",
}  # fmt: skip


def one(db, sql, *params):
    return db.execute(sql, params).fetchone()[0]


def test_all_tables_exist(db):
    rows = db.execute(
        "SELECT relname FROM pg_class WHERE relnamespace = current_schema()::regnamespace"
        " AND relkind IN ('r', 'p') AND NOT relispartition"
    ).fetchall()
    assert {r[0] for r in rows} >= EXPECTED_TABLES


def test_every_table_has_a_comment(db):
    missing = db.execute(
        "SELECT c.relname FROM pg_class c WHERE c.relnamespace = current_schema()::regnamespace"
        " AND c.relkind IN ('r', 'p') AND NOT c.relispartition"
        " AND obj_description(c.oid, 'pg_class') IS NULL"
    ).fetchall()
    assert not missing


def test_measurements_are_partitioned_by_month(db):
    assert one(db, "SELECT relkind FROM pg_class WHERE oid = 'measurements'::regclass") == "p"
    n = one(
        db,
        "SELECT count(*) FROM pg_inherits WHERE inhparent = 'measurements'::regclass",
    )
    assert n >= 5  # 4 monthly partitions + default


def test_partition_pruning_touches_one_month(db):
    plan = "\n".join(
        r[0]
        for r in db.execute(
            "EXPLAIN SELECT * FROM measurements WHERE measured_at >= '2025-02-03'"
            " AND measured_at < '2025-02-04'"
        ).fetchall()
    )
    assert "measurements_2025_02" in plan
    assert "measurements_2025_03" not in plan
    assert "measurements_2025_01" not in plan


def test_no_measurement_landed_in_default_partition(db):
    assert one(db, "SELECT count(*) FROM measurements_default") == 0


def test_create_measurement_partitions_is_idempotent(db):
    assert one(db, "SELECT create_measurement_partitions('2025-01-01', 4)") == 0
    assert one(db, "SELECT create_measurement_partitions('2030-01-01', 2)") == 2


def test_resolved_before_detected_is_rejected(db):
    mid = one(db, "SELECT machine_id FROM machines LIMIT 1")
    with pytest.raises(psycopg.errors.CheckViolation):
        db.execute(
            "INSERT INTO faults (machine_id, severity, detected_by, detected_at, resolved_at)"
            " VALUES (%s, 1, 'sensor', '2025-01-02', '2025-01-01')",
            (mid,),
        )


def test_corrective_work_order_requires_fault(db):
    mid = one(db, "SELECT machine_id FROM machines LIMIT 1")
    with pytest.raises(psycopg.errors.CheckViolation):
        db.execute(
            "INSERT INTO work_orders (machine_id, wo_type, opened_at)"
            " VALUES (%s, 'corrective', now())",
            (mid,),
        )


def test_manual_diagnosis_requires_technician(db):
    fid, cid = db.execute("SELECT fault_id, root_cause_id FROM faults LIMIT 1").fetchone()
    with pytest.raises(psycopg.errors.CheckViolation):
        db.execute(
            "INSERT INTO diagnoses (fault_id, method, suspected_cause_id, confidence, diagnosed_at)"
            " VALUES (%s, 'manual', %s, 0.5, now())",
            (fid, cid),
        )


def test_negative_stock_is_rejected(db):
    with pytest.raises(psycopg.errors.CheckViolation):
        db.execute("UPDATE inventory SET quantity_on_hand = -1")


def test_duplicate_plant_code_is_rejected(db):
    code = one(db, "SELECT code FROM plants LIMIT 1")
    with pytest.raises(psycopg.errors.UniqueViolation):
        db.execute("INSERT INTO plants (code, name, country) VALUES (%s, 'Dup', 'RS')", (code,))


def test_measurement_requires_existing_sensor(db):
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        db.execute("INSERT INTO measurements (sensor_id, measured_at, value) VALUES (-1, now(), 1)")

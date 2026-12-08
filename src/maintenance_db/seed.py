"""Seed generator: fills the maintenance-db schema with synthetic but realistic data.

Highlights
- Faults arrive as a renewal process (exponential inter-arrival times) per machine.
- Before every fault the relevant sensors follow an exponential degradation curve
  (drift grows slowly, then accelerates), so the data is usable for predictive
  maintenance and remaining-useful-life experiments.
- During downtime a machine reports no measurements; after repair, signals return to baseline.
- Everything is deterministic for a given --random-seed.

Usage:  python -m maintenance_db.seed --dsn postgresql://user:pw@host:5432/db
"""

from __future__ import annotations

import argparse
import math
import os
import random
import sys
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone

import psycopg

from .catalog import (
    CAUSES,
    COMPONENT_LAYOUT,
    FIRST_NAMES,
    LAST_NAMES,
    MACHINE_MODELS,
    PARTS,
    PLANT_NAMES,
    SENSOR_TYPES,
    SPECIALTY_FOR_CATEGORY,
    CauseModel,
)

UTC = timezone.utc
SPAN = {code: hi - lo for code, _n, _u, lo, hi in SENSOR_TYPES}
MID = {code: (lo + hi) / 2 for code, _n, _u, lo, hi in SENSOR_TYPES}


@dataclass
class Config:
    plants: int = 3
    machines_per_plant: int = 8
    days: int = 180
    start: date = date(2025, 1, 1)
    random_seed: int = 42
    interval_minutes: int = 60


@dataclass
class FaultEvent:
    cause: CauseModel
    position: str
    ramp_start: datetime
    detected_at: datetime
    resolved_at: datetime | None
    severity: int
    k: float
    scale: float
    drift: dict[str, float] = field(default_factory=dict)


def ramp(p: float, k: float) -> float:
    """Exponential degradation curve: 0 at p=0, 1 at p=1, slow start and steep end."""
    return (math.exp(k * p) - 1.0) / (math.exp(k) - 1.0)


def insert_id(cur: psycopg.Cursor, table: str, pk: str, cols: dict) -> int:
    names = ", ".join(cols)
    marks = ", ".join(["%s"] * len(cols))
    sql = f"INSERT INTO {table} ({names}) VALUES ({marks}) RETURNING {pk}"
    cur.execute(sql, tuple(cols.values()))
    return cur.fetchone()[0]


def _simulate_events(
    rng: random.Random,
    machine_mtbf: float,
    start: datetime,
    end: datetime,
    force_open: bool = False,
):
    """Renewal process of faults for one machine; yields events (may extend past `end`)."""
    weights = [c.weight for c in CAUSES]
    t = start + timedelta(days=rng.uniform(8, machine_mtbf * 0.9))
    horizon = end + timedelta(days=14)
    events: list[FaultEvent] = []
    while t < horizon:
        cause = rng.choices(CAUSES, weights)[0]
        lead = rng.uniform(*cause.lead_days)
        severity = rng.choices([1, 2, 3, 4], [30, 35, 25, 10])[0]
        repair_h = cause.repair_hours * rng.lognormvariate(0, 0.45) * (0.7 + 0.2 * severity)
        wait_h = rng.lognormvariate(math.log(1.5), 0.7)
        resolved = t + timedelta(hours=wait_h + repair_h)
        ev = FaultEvent(
            cause=cause,
            position=cause.position,
            ramp_start=t - timedelta(days=lead),
            detected_at=t,
            resolved_at=resolved if resolved <= end else None,
            severity=severity,
            k=rng.uniform(2.5, 4.0),
            scale=rng.uniform(0.9, 1.3),
        )
        events.append(ev)
        t = resolved + timedelta(days=rng.expovariate(1.0 / machine_mtbf))
    if force_open:
        # Guarantee a repair still in progress at the data cut-off (for backlog analytics).
        events = [e for e in events if e.detected_at < end - timedelta(days=4)]
        cause = rng.choices(CAUSES, weights)[0]
        detected = end - timedelta(hours=rng.uniform(2, 20))
        lead = rng.uniform(*cause.lead_days)
        events.append(
            FaultEvent(
                cause=cause,
                position=cause.position,
                ramp_start=detected - timedelta(days=lead),
                detected_at=detected,
                resolved_at=None,
                severity=rng.choice([2, 3, 4]),
                k=rng.uniform(2.5, 4.0),
                scale=rng.uniform(0.9, 1.3),
            )
        )
    return events


def _sensor_series(
    rng, sensor_offset, type_code, events, position, ts_start, n, step, downtimes, outages
):
    """Yield (timestamp, value, quality) rows for one sensor."""
    span = SPAN[type_code]
    base = MID[type_code] + sensor_offset * span
    sd = 0.03 * span
    season = 0.04 * span if type_code == "temperature_c" else 0.01 * span
    effects = []
    for ev in events:
        if ev.position != position:
            continue
        for stype, frac in ev.cause.effects:
            if stype == type_code:
                effects.append((ev, frac * span * ev.scale))
    for i in range(n):
        ts = ts_start + i * step
        if any(a <= ts <= b for a, b in downtimes) or any(a <= ts <= b for a, b in outages):
            continue
        if rng.random() < 0.002:  # random dropout
            continue
        drift = 0.0
        for ev, amp in effects:
            if ev.ramp_start <= ts <= ev.detected_at:
                p = (ts - ev.ramp_start) / (ev.detected_at - ev.ramp_start)
                drift += amp * ramp(p, ev.k)
        hour = ts.hour + ts.minute / 60
        value = base + drift + season * math.sin(2 * math.pi * hour / 24) + rng.gauss(0, sd)
        if rng.random() < 0.0005:  # isolated spike
            value += rng.choice([-1, 1]) * rng.uniform(5, 8) * sd
        quality = 100
        r = rng.random()
        if r < 0.002:
            quality = rng.randint(10, 49)
        elif r < 0.03:
            quality = rng.randint(60, 95)
        yield ts, round(value, 4), quality


def generate(conn: psycopg.Connection, cfg: Config) -> dict[str, int]:
    rng = random.Random(cfg.random_seed)
    start = datetime.combine(cfg.start, datetime.min.time(), tzinfo=UTC)
    end = start + timedelta(days=cfg.days)
    step = timedelta(minutes=cfg.interval_minutes)
    n_samples = int(cfg.days * 24 * 60 / cfg.interval_minutes)
    counts = {"machines": 0, "faults": 0, "work_orders": 0, "measurements": 0}

    with conn.cursor() as cur:
        months = (end.year - start.year) * 12 + end.month - start.month + 1
        cur.execute("SELECT create_measurement_partitions(%s, %s)", (cfg.start, months))

        st_id = {}
        for code, name, unit, lo, hi in SENSOR_TYPES:
            st_id[code] = insert_id(
                cur,
                "sensor_types",
                "sensor_type_id",
                dict(code=code, name=name, unit=unit, nominal_min=lo, nominal_max=hi),
            )
        cause_id = {}
        for c in CAUSES:
            cause_id[c.code] = insert_id(
                cur, "fault_causes", "cause_id", dict(code=c.code, name=c.name, category=c.category)
            )
        parts_by_cat: dict[str, list[tuple[int, float]]] = {}
        for pn, name, cat, cost, lead in PARTS:
            pid = insert_id(
                cur,
                "parts",
                "part_id",
                dict(part_number=pn, name=name, category=cat, unit_cost=cost, lead_time_days=lead),
            )
            parts_by_cat.setdefault(cat, []).append((pid, cost))

        for p_idx in range(cfg.plants):
            code, pname, country, tz = PLANT_NAMES[p_idx % len(PLANT_NAMES)]
            if p_idx >= len(PLANT_NAMES):
                code, pname = f"{code[:2]}-{p_idx + 1:02d}", f"{pname} {p_idx + 1}"
            plant_id = insert_id(
                cur, "plants", "plant_id", dict(code=code, name=pname, country=country, timezone=tz)
            )

            techs = []
            for t_idx in range(max(4, cfg.machines_per_plant // 2)):
                spec = ["mechanical", "electrical", "hydraulic", "controls"][t_idx % 4]
                skill = rng.choices([1, 2, 3, 4, 5], [10, 20, 30, 25, 15])[0]
                tid = insert_id(
                    cur,
                    "technicians",
                    "technician_id",
                    dict(
                        plant_id=plant_id,
                        full_name=f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}",
                        specialty=spec,
                        skill_level=skill,
                        hired_on=cfg.start - timedelta(days=rng.randint(200, 4000)),
                    ),
                )
                techs.append((tid, spec, skill))

            for m_idx in range(cfg.machines_per_plant):
                _seed_machine(
                    cur,
                    rng,
                    cfg,
                    counts,
                    plant_id,
                    code,
                    m_idx,
                    techs,
                    st_id,
                    cause_id,
                    parts_by_cat,
                    start,
                    end,
                    step,
                    n_samples,
                    conn,
                )

            for cat_parts in parts_by_cat.values():
                for pid, _cost in cat_parts:
                    level = rng.randint(2, 6)
                    qty = rng.choice([0, 1, 2, 3, 6, 8, 12, 15])
                    cur.execute(
                        "INSERT INTO inventory (plant_id, part_id, quantity_on_hand, reorder_level,"
                        " reorder_quantity, updated_at) VALUES (%s, %s, %s, %s, %s, %s)",
                        (plant_id, pid, qty, level, level * 2 + 2, end),
                    )
    conn.commit()
    return counts


def _seed_machine(
    cur,
    rng,
    cfg,
    counts,
    plant_id,
    plant_code,
    m_idx,
    techs,
    st_id,
    cause_id,
    parts_by_cat,
    start,
    end,
    step,
    n_samples,
    conn,
):
    serial = f"{plant_code}-M{m_idx + 1:03d}"
    self_healing = rng.random() < 0.85
    machine_id = insert_id(
        cur,
        "machines",
        "machine_id",
        dict(
            plant_id=plant_id,
            serial_no=serial,
            model=rng.choice(MACHINE_MODELS),
            production_line=f"L{m_idx % 3 + 1}",
            self_healing=self_healing,
            commissioned_on=cfg.start - timedelta(days=rng.randint(300, 2500)),
        ),
    )
    counts["machines"] += 1

    # Components and sensors
    comp_id: dict[str, int] = {}
    sensors = []  # (sensor_id, type_code, position, offset)
    for position, cat, life, stypes in COMPONENT_LAYOUT:
        part_id, _ = rng.choice(parts_by_cat[cat])
        comp_id[position] = insert_id(
            cur,
            "components",
            "component_id",
            dict(
                machine_id=machine_id,
                part_id=part_id,
                position=position,
                installed_at=start - timedelta(days=rng.randint(30, 700)),
                expected_life_hours=int(life * rng.uniform(0.9, 1.1)),
            ),
        )
        for si, stype in enumerate(stypes):
            sid = insert_id(
                cur,
                "sensors",
                "sensor_id",
                dict(
                    machine_id=machine_id,
                    component_id=comp_id[position],
                    sensor_type_id=st_id[stype],
                    serial_no=f"{serial}-{position[:3].upper()}{si}",
                    sampling_interval_s=cfg.interval_minutes * 60,
                    installed_at=start - timedelta(days=365),
                ),
            )
            sensors.append((sid, stype, position, rng.uniform(-0.05, 0.05)))

    # Fault timeline
    mtbf = rng.uniform(35, 70)
    events = _simulate_events(rng, mtbf, start, end, force_open=(m_idx % 3 == 0))
    downtimes = [
        (e.detected_at, e.resolved_at or end + timedelta(days=1))
        for e in events
        if e.detected_at < end
    ]

    for ev in events:
        if ev.detected_at >= end:
            continue
        cause = ev.cause
        cid = cause_id[cause.code]
        detected_by = (
            "operator"
            if rng.random() < 0.10
            else rng.choices(["sensor", "self_diagnosis"], [55, 35 if self_healing else 0])[0]
        )
        fault_id = insert_id(
            cur,
            "faults",
            "fault_id",
            dict(
                machine_id=machine_id,
                component_id=comp_id[ev.position],
                root_cause_id=cid,
                severity=ev.severity,
                detected_by=detected_by,
                detected_at=ev.detected_at,
                resolved_at=ev.resolved_at,
                description=cause.name,
            ),
        )
        counts["faults"] += 1

        # Technician: prefer matching specialty, bias to higher skill
        spec = SPECIALTY_FOR_CATEGORY[cause.category]
        pool = [t for t in techs if t[1] == spec] or techs
        tech = rng.choices(pool, [t[2] for t in pool])[0]
        skill = tech[2]

        # Diagnoses
        others = [c for c in CAUSES if c.code != cause.code]
        if self_healing:
            conf = rng.uniform(0.5, 0.97)
            ok = rng.random() < conf * 0.9
            sus = cid if ok else cause_id[rng.choice(others).code]
            cur.execute(
                "INSERT INTO diagnoses (fault_id, technician_id, method, suspected_cause_id,"
                " confidence, diagnosed_at, notes) VALUES (%s, NULL, 'automated', %s, %s, %s, %s)",
                (
                    fault_id,
                    sus,
                    round(conf, 3),
                    ev.detected_at + timedelta(minutes=rng.randint(1, 15)),
                    "On-board diagnostic model",
                ),
            )
        ok = rng.random() < 0.6 + 0.07 * skill
        sus = cid if ok else cause_id[rng.choice(others).code]
        cur.execute(
            "INSERT INTO diagnoses (fault_id, technician_id, method, suspected_cause_id,"
            " confidence, diagnosed_at, notes) VALUES (%s, %s, 'manual', %s, %s, %s, %s)",
            (
                fault_id,
                tech[0],
                sus,
                round(rng.uniform(0.6, 0.98), 3),
                ev.detected_at + timedelta(minutes=rng.randint(20, 180)),
                "On-site inspection",
            ),
        )

        # Corrective work order
        opened = ev.detected_at + timedelta(minutes=rng.randint(3, 30))
        started = opened + timedelta(hours=rng.lognormvariate(math.log(1.2), 0.6))
        completed = ev.resolved_at
        if completed is None:
            status = "in_progress" if started < end else "open"
            started = started if started < end else None
            labor = None
        else:
            status = "completed"
            started = min(started, completed - timedelta(minutes=30))
            hours = (completed - started).total_seconds() / 3600
            labor = round(hours * rng.uniform(1.0, 1.6) * (1.35 - 0.1 * skill), 2)
        wo_id = insert_id(
            cur,
            "work_orders",
            "work_order_id",
            dict(
                machine_id=machine_id,
                fault_id=fault_id,
                technician_id=tech[0],
                wo_type="corrective",
                priority=ev.severity,
                status=status,
                opened_at=opened,
                started_at=started,
                completed_at=completed,
                labor_hours=labor,
                description=f"Repair: {cause.name}",
            ),
        )
        counts["work_orders"] += 1
        for cat, qty in cause.parts:
            pid, cost = rng.choice(parts_by_cat[cat])
            cur.execute(
                "INSERT INTO work_order_parts (work_order_id, part_id, quantity, unit_cost)"
                " VALUES (%s, %s, %s, %s) ON CONFLICT DO NOTHING",
                (wo_id, pid, qty, round(cost * rng.uniform(0.95, 1.05), 2)),
            )

        # Component renewal: close old row, install new one
        if cause.replaces_component and ev.resolved_at is not None:
            old = comp_id[ev.position]
            cur.execute(
                "SELECT part_id, expected_life_hours FROM components WHERE component_id=%s", (old,)
            )
            part_id, life = cur.fetchone()
            cur.execute(
                "UPDATE components SET removed_at = %s WHERE component_id = %s",
                (ev.resolved_at, old),
            )
            comp_id[ev.position] = insert_id(
                cur,
                "components",
                "component_id",
                dict(
                    machine_id=machine_id,
                    part_id=part_id,
                    position=ev.position,
                    installed_at=ev.resolved_at,
                    expected_life_hours=life,
                ),
            )

    # Preventive maintenance every 45-60 days
    t = start + timedelta(days=rng.randint(5, 30), hours=8)
    while t < end:
        if not any(a <= t <= b for a, b in downtimes):
            tech = rng.choice(techs)
            done = t + timedelta(hours=rng.uniform(2, 4))
            completed = done if done <= end else None
            wo_id = insert_id(
                cur,
                "work_orders",
                "work_order_id",
                dict(
                    machine_id=machine_id,
                    fault_id=None,
                    technician_id=tech[0],
                    wo_type="preventive",
                    priority=2,
                    status="completed" if completed else "in_progress",
                    opened_at=t,
                    started_at=t + timedelta(minutes=30),
                    completed_at=completed,
                    labor_hours=round(rng.uniform(1.5, 4), 2) if completed else None,
                    description="Scheduled inspection, filter and lubricant change",
                ),
            )
            counts["work_orders"] += 1
            for cat, qty in (("filter", 1), ("lubricant", rng.randint(1, 2))):
                pid, cost = rng.choice(parts_by_cat[cat])
                cur.execute(
                    "INSERT INTO work_order_parts (work_order_id, part_id, quantity, unit_cost)"
                    " VALUES (%s, %s, %s, %s) ON CONFLICT DO NOTHING",
                    (wo_id, pid, qty, cost),
                )
        t += timedelta(days=rng.randint(45, 60))

    # Sensors follow the component currently installed in each slot
    for sid, _stype, position, _off in sensors:
        cur.execute(
            "UPDATE sensors SET component_id = %s WHERE sensor_id = %s", (comp_id[position], sid)
        )
    open_fault = any(e.detected_at < end and e.resolved_at is None for e in events)
    cur.execute(
        "UPDATE machines SET status = %s WHERE machine_id = %s",
        ("down" if open_fault else "running", machine_id),
    )

    # Telemetry outages (gateway or cable problems) hit every sensor of the machine at once
    outages = []
    for _ in range(rng.randint(2, 4) * max(1, cfg.days // 60)):
        o_start = start + timedelta(hours=rng.uniform(0, cfg.days * 24))
        outages.append((o_start, o_start + timedelta(hours=rng.uniform(5, 30))))

    # Measurements via COPY
    with cur.copy("COPY measurements (sensor_id, measured_at, value, quality) FROM STDIN") as cp:
        for sid, stype, position, offset in sensors:
            for ts, value, quality in _sensor_series(
                rng, offset, stype, events, position, start, n_samples, step, downtimes, outages
            ):
                cp.write_row((sid, ts, value, quality))
                counts["measurements"] += 1


def default_dsn() -> str:
    if os.getenv("DATABASE_URL"):
        return os.environ["DATABASE_URL"]
    return "postgresql://{u}:{p}@{h}:{port}/{d}".format(
        u=os.getenv("POSTGRES_USER", "maint"),
        p=os.getenv("POSTGRES_PASSWORD", "maint"),
        h=os.getenv("POSTGRES_HOST", "localhost"),
        port=os.getenv("POSTGRES_PORT", "5432"),
        d=os.getenv("POSTGRES_DB", "maintenance"),
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Seed maintenance-db with synthetic data.")
    ap.add_argument("--dsn", default=default_dsn())
    ap.add_argument("--plants", type=int, default=int(os.getenv("SEED_PLANTS", 3)))
    ap.add_argument(
        "--machines-per-plant", type=int, default=int(os.getenv("SEED_MACHINES_PER_PLANT", 8))
    )
    ap.add_argument("--days", type=int, default=int(os.getenv("SEED_DAYS", 180)))
    ap.add_argument(
        "--start",
        type=date.fromisoformat,
        default=date.fromisoformat(os.getenv("SEED_START", "2025-01-01")),
    )
    ap.add_argument("--random-seed", type=int, default=int(os.getenv("SEED_RANDOM", 42)))
    ap.add_argument("--interval-minutes", type=int, default=60)
    ap.add_argument("--force", action="store_true", help="seed even if plants already exist")
    args = ap.parse_args(argv)

    with psycopg.connect(args.dsn) as conn:
        existing = conn.execute("SELECT count(*) FROM plants").fetchone()[0]
        if existing and not args.force:
            print("Database already seeded; use --force to seed anyway.")
            return 0
        cfg = Config(
            args.plants,
            args.machines_per_plant,
            args.days,
            args.start,
            args.random_seed,
            args.interval_minutes,
        )
        counts = generate(conn, cfg)
    print("Seeded:", ", ".join(f"{k}={v}" for k, v in counts.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())

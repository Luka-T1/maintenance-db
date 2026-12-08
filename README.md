# maintenance-db

An ER model and PostgreSQL schema for a factory of self-healing machines, with a synthetic data generator that produces degradation-before-failure signals and 20 analytical SQL queries.

[![CI](https://github.com/Luka-T1/maintenance-db/actions/workflows/ci.yml/badge.svg)](https://github.com/Luka-T1/maintenance-db/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
![PostgreSQL 14+](https://img.shields.io/badge/PostgreSQL-14%2B-336791)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)
![Version](https://img.shields.io/badge/version-v0.1.0-informational)

## ER diagram

![ER diagram](docs/assets/er-diagram.svg)

<details>
<summary>Mermaid source (renders natively on GitHub)</summary>

```mermaid
erDiagram
    PLANTS ||--o{ MACHINES : hosts
    PLANTS ||--o{ TECHNICIANS : employs
    PLANTS ||--o{ INVENTORY : stocks
    PARTS ||--o{ INVENTORY : "stocked as"
    MACHINES ||--o{ COMPONENTS : "is built from"
    PARTS ||--o{ COMPONENTS : "defines"
    MACHINES ||--o{ SENSORS : carries
    COMPONENTS |o--o{ SENSORS : monitors
    SENSOR_TYPES ||--o{ SENSORS : classifies
    SENSORS ||--o{ MEASUREMENTS : "records (monthly partitions)"
    MACHINES ||--o{ FAULTS : suffers
    COMPONENTS |o--o{ FAULTS : "affected by"
    FAULT_CAUSES |o--o{ FAULTS : "confirmed root cause"
    FAULTS ||--o{ DIAGNOSES : "is diagnosed by"
    FAULT_CAUSES ||--o{ DIAGNOSES : "suspected cause"
    TECHNICIANS |o--o{ DIAGNOSES : makes
    FAULTS |o--o{ WORK_ORDERS : "is repaired by"
    MACHINES ||--o{ WORK_ORDERS : "is serviced by"
    TECHNICIANS |o--o{ WORK_ORDERS : "is assigned"
    WORK_ORDERS ||--o{ WORK_ORDER_PARTS : consumes
    PARTS ||--o{ WORK_ORDER_PARTS : "is used in"

    PLANTS {
        int plant_id PK
        text code UK
        text name
        char2 country
    }
    MACHINES {
        int machine_id PK
        int plant_id FK
        text serial_no UK
        text model
        text status
        bool self_healing
    }
    PARTS {
        int part_id PK
        text part_number UK
        text category
        numeric unit_cost
        int lead_time_days
    }
    COMPONENTS {
        int component_id PK
        int machine_id FK
        int part_id FK
        text position
        timestamptz installed_at
        timestamptz removed_at
        int expected_life_hours
    }
    SENSOR_TYPES {
        int sensor_type_id PK
        text code UK
        text unit
        float nominal_min
        float nominal_max
    }
    SENSORS {
        int sensor_id PK
        int machine_id FK
        int component_id FK
        int sensor_type_id FK
        int sampling_interval_s
    }
    MEASUREMENTS {
        int sensor_id PK
        timestamptz measured_at PK
        float value
        smallint quality
    }
    TECHNICIANS {
        int technician_id PK
        int plant_id FK
        text specialty
        smallint skill_level
    }
    FAULT_CAUSES {
        int cause_id PK
        text code UK
        text category
    }
    FAULTS {
        int fault_id PK
        int machine_id FK
        int component_id FK
        int root_cause_id FK
        smallint severity
        timestamptz detected_at
        timestamptz resolved_at
    }
    DIAGNOSES {
        int diagnosis_id PK
        int fault_id FK
        int technician_id FK
        int suspected_cause_id FK
        text method
        numeric confidence
    }
    WORK_ORDERS {
        int work_order_id PK
        int machine_id FK
        int fault_id FK
        int technician_id FK
        text wo_type
        text status
        numeric labor_hours
    }
    WORK_ORDER_PARTS {
        int work_order_id PK
        int part_id PK
        int quantity
        numeric unit_cost
    }
    INVENTORY {
        int plant_id PK
        int part_id PK
        int quantity_on_hand
        int reorder_level
    }
```

</details>

The SVG is generated from the same source by `python docs/render_er.py`.

## Why this is interesting

Predictive maintenance and remaining-useful-life (RUL) estimation need more than a model: they need a
data foundation that links **condition data** (sensor time series) to **events** (faults, diagnoses,
repairs) and **logistics** (parts, technicians). Public benchmarks such as NASA C-MAPSS and the IMS bearing
data sets ship as flat files; real plants keep this information in relational systems. This project
provides a realistic relational model for it:

- Measurements are partitioned by month, so months of high-frequency data stay cheap to query and to drop.
- The generator injects an exponential degradation curve before every fault, with a cause-specific sensor signature, so you
  can train or test detectors and RUL estimators against known ground truth (Q10, Q14, Q20).
- Diagnoses record both the machine's own hypothesis and the technician's, so you can measure how
  trustworthy automated, self-healing diagnosis is (Q16).
- Classical maintenance KPIs (MTBF, MTTR, availability, Pareto of causes) are the baseline any learned model must beat.

## Quick start

```bash
git clone https://github.com/Luka-T1/maintenance-db.git && cd maintenance-db
docker compose up --build        # starts Postgres 16, applies schema.sql, seeds ~700k measurements
psql postgresql://maint:maint@localhost:5432/maintenance -f queries/03_pareto_fault_causes.sql
```

Without Docker, point the generator at any Postgres after loading `schema.sql`:

```bash
pip install -e ".[dev]" && psql "$DATABASE_URL" -f schema.sql && maintenance-db-seed --dsn "$DATABASE_URL"
```

## How it works

| Path | Purpose |
| --- | --- |
| `schema.sql` | 14 tables with primary/foreign keys, CHECK constraints, partial and BRIN indexes, and comments on every table. |
| `src/maintenance_db/seed.py`, `catalog.py` | Deterministic generator (`--random-seed`). Faults follow a renewal process per machine; sensors drift along an exponential curve before each fault, go silent during downtime, and have dropouts, spikes and outages. Corrective and preventive work orders, parts, diagnoses and component replacements are derived from each fault. |
| `queries/` | 20 documented analytical queries (each starts with its business question). Time-relative queries use the data cut-off, not `now()`. |
| `tests/` | pytest: schema constraints, partition pruning, seed invariants, and every query runs and returns rows. |
| `docker-compose.yml` | Postgres plus a one-shot seeding container. |

Tests need a PostgreSQL server. They use `TEST_DATABASE_URL` if set (CI does), else a disposable
testcontainers Postgres if Docker is running, else the database tests are skipped with a clear message.
Each run works in a throw-away schema and drops it afterwards.

```bash
pytest            # uses TEST_DATABASE_URL, Docker or skips
ruff check . && ruff format --check .
```

### Queries

| # | Business question |
| --- | --- |
| 01 | MTBF per machine |
| 02 | MTTR by plant and severity (mean, median, p90) |
| 03 | Pareto of fault root causes with downtime |
| 04 | Monthly parts consumption with rolling average |
| 05 | Sensor anomalies by rolling z-score |
| 06 | Technician workload and balance |
| 07 | Downtime and availability per machine |
| 08 | Reorder alerts with days of cover |
| 09 | Repeat failures on the same component |
| 10 | Sensor shift before faults, per cause |
| 11 | Maintenance cost (parts + labour) per machine |
| 12 | Open work-order backlog and aging |
| 13 | Daily vibration trend with moving average |
| 14 | Component life consumption (RUL proxy) |
| 15 | Preventive versus corrective mix |
| 16 | Diagnosis accuracy and calibration, machine versus technician |
| 17 | First-time fix rate per technician |
| 18 | Sensor data gaps outside downtime |
| 19 | ABC classification of spare parts |
| 20 | Lead time of a simple threshold alarm before faults |

## Example results

Default seed (3 plants, 24 machines, 180 days, ~690k measurements, 111 faults).

**Q03: Pareto of fault causes**

| cause | faults | downtime_hours | share_pct | cumulative_pct |
| --- | ---: | ---: | ---: | ---: |
| PMP_LEAK | 23 | 184.8 | 20.7 | 20.7 |
| BRG_LUBE | 21 | 138.2 | 18.9 | 39.6 |
| BRG_WEAR | 13 | 179.1 | 11.7 | 51.4 |
| MOT_WIND | 12 | 159.4 | 10.8 | 62.2 |
| PMP_CONT | 11 | 87.5 | 9.9 | 72.1 |
| GBX_GEAR | 9 | 100.0 | 8.1 | 80.2 |

**Q16: Diagnosis accuracy**

| method | diagnoses | accuracy_pct | mean_confidence_pct | overconfidence_pts | avg_minutes_to_diagnose |
| --- | ---: | ---: | ---: | ---: | ---: |
| automated | 96 | 55.2 | 72.6 | 17.3 | 7 |
| manual | 111 | 87.4 | 81.0 | -6.4 | 101 |

**Q20: Warning given by a nominal-band threshold alarm**

| cause | faults | warned_pct | avg_lead_hours | min_lead_hours |
| --- | ---: | ---: | ---: | ---: |
| BRG_LUBE | 21 | 100 | 93.2 | 5.2 |
| BRG_WEAR | 13 | 100 | 82.4 | 28.6 |
| GBX_GEAR | 9 | 100 | 49.7 | 24.0 |
| MOT_OVLD | 9 | 100 | 9.7 | 1.3 |
| CTL_SW | 8 | 88 | 5.2 | 0.8 |

Results are synthetic and depend on the generator's parameters; they illustrate the queries, not real plants.

## References

- A. Saxena, K. Goebel, D. Simon, N. Eklund, "Damage propagation modeling for aircraft engine run-to-failure simulation", PHM 2008 (NASA C-MAPSS).
- J. Lee, H. Qiu, G. Yu, J. Lin, "Bearing Data Set", NASA Prognostics Data Repository (IMS, University of Cincinnati), 2007.
- Y. Lei et al., "Machinery health prognostics: A systematic review from data acquisition to RUL prediction", Mechanical Systems and Signal Processing 104, 2018.
- ISO 14224, Collection and exchange of reliability and maintenance data for equipment.
- ISO 13381-1, Condition monitoring and diagnostics of machines: Prognostics.
- PostgreSQL documentation: Table Partitioning; BRIN indexes.

## Future ideas

- Replace the threshold baseline (Q20) with a learned RUL model and compare lead time and false alarms.
- Supplier and purchase-order tables, with stock movements instead of a stock snapshot.
- Shift calendars so technician availability and wait time can be modelled.
- Continuous aggregates or downsampled rollup tables for long-horizon measurements.
- Row-level security per plant and a read-only analytics role.
- Optional TimescaleDB profile for compression and retention policies.

## Roadmap / Releases

- **v0.1.0 (current)**: schema, seed generator, 20 queries, tests, Docker Compose, CI.
- v0.2.0 (planned): purchasing and stock movements, shift calendars.
- v0.3.0 (planned): RUL baseline notebook against the seeded ground truth.

## License

MIT, see [LICENSE](LICENSE). Copyright (c) 2026 Luka Tomašević.

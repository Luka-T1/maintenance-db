# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] - 2026-12-09

### Added

- PostgreSQL schema for plants, machines, parts, components, sensors, monthly-partitioned
  measurements, faults, diagnoses, technicians, work orders and spare-part inventory.
- Synthetic data generator with pre-fault degradation curves, telemetry outages and guaranteed
  open repairs.
- 20 analytical queries covering reliability, cost, sensor analytics and maintenance operations.
- pytest suite for the schema, seed data and every query.
- `docker-compose.yml` that starts Postgres and loads the schema and seed data.
- README with an ER diagram (Mermaid and rendered SVG) and its renderer script.
- CI running ruff and pytest against a Postgres service container.

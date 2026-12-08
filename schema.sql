-- maintenance-db: PostgreSQL schema for a factory of self-healing machines.
-- Target: PostgreSQL 14+ (tested on 16). Idempotent only on an empty schema.
--
-- Sections:
--   1. Organisation and assets  (plants, machines, parts catalogue, components)
--   2. Sensing                  (sensor types, sensors, measurements [partitioned])
--   3. Maintenance              (faults, diagnoses, technicians, work orders, inventory)

-- ---------------------------------------------------------------------------
-- 1. Organisation and assets
-- ---------------------------------------------------------------------------

CREATE TABLE plants (
    plant_id    integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code        text NOT NULL UNIQUE CHECK (code ~ '^[A-Z0-9-]{2,12}$'),
    name        text NOT NULL,
    country     char(2) NOT NULL CHECK (country ~ '^[A-Z]{2}$'),
    timezone    text NOT NULL DEFAULT 'UTC'
);
COMMENT ON TABLE  plants IS 'A physical factory site that hosts machines, technicians and a spare-part store.';
COMMENT ON COLUMN plants.code IS 'Short unique site code, e.g. NS-01.';
COMMENT ON COLUMN plants.country IS 'ISO 3166-1 alpha-2 country code.';

CREATE TABLE machines (
    machine_id       integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    plant_id         integer NOT NULL REFERENCES plants (plant_id),
    serial_no        text NOT NULL UNIQUE,
    model            text NOT NULL,
    production_line  text NOT NULL,
    status           text NOT NULL DEFAULT 'running'
                     CHECK (status IN ('running', 'degraded', 'down', 'maintenance', 'retired')),
    self_healing     boolean NOT NULL DEFAULT true,
    commissioned_on  date NOT NULL
);
COMMENT ON TABLE  machines IS 'A production machine. Self-healing machines can raise faults and request repairs on their own.';
COMMENT ON COLUMN machines.status IS 'Current operational state; history is derived from faults and work orders.';
COMMENT ON COLUMN machines.self_healing IS 'True if the machine has an on-board controller that can raise its own faults.';
CREATE INDEX machines_plant_idx ON machines (plant_id);

CREATE TABLE parts (
    part_id         integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    part_number     text NOT NULL UNIQUE,
    name            text NOT NULL,
    category        text NOT NULL
                    CHECK (category IN ('bearing', 'motor', 'pump', 'gearbox', 'electronics',
                                        'seal', 'filter', 'belt', 'lubricant', 'sensor')),
    unit_cost       numeric(12, 2) NOT NULL CHECK (unit_cost >= 0),
    lead_time_days  integer NOT NULL DEFAULT 7 CHECK (lead_time_days >= 0)
);
COMMENT ON TABLE  parts IS 'Catalogue of purchasable parts. Used both as the definition of installed components and as spare-part SKUs.';
COMMENT ON COLUMN parts.lead_time_days IS 'Typical supplier delivery time; drives reorder levels.';

CREATE TABLE components (
    component_id         integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    machine_id           integer NOT NULL REFERENCES machines (machine_id) ON DELETE CASCADE,
    part_id              integer NOT NULL REFERENCES parts (part_id),
    position             text NOT NULL,
    installed_at         timestamptz NOT NULL,
    removed_at           timestamptz,
    expected_life_hours  integer NOT NULL CHECK (expected_life_hours > 0),
    CHECK (removed_at IS NULL OR removed_at > installed_at),
    UNIQUE (machine_id, position, installed_at)
);
COMMENT ON TABLE  components IS 'A concrete part instance installed on a machine. Replacing a part closes the row (removed_at) and inserts a new one.';
COMMENT ON COLUMN components.position IS 'Logical slot on the machine, e.g. spindle-bearing or main-motor.';
COMMENT ON COLUMN components.expected_life_hours IS 'Manufacturer rated life in operating hours; basis for remaining-useful-life estimates.';
CREATE INDEX components_machine_idx ON components (machine_id);
CREATE INDEX components_part_idx ON components (part_id);

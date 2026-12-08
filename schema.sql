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

-- ---------------------------------------------------------------------------
-- 2. Sensing
-- ---------------------------------------------------------------------------

CREATE TABLE sensor_types (
    sensor_type_id  integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code            text NOT NULL UNIQUE,
    name            text NOT NULL,
    unit            text NOT NULL,
    nominal_min     double precision NOT NULL,
    nominal_max     double precision NOT NULL,
    CHECK (nominal_min < nominal_max)
);
COMMENT ON TABLE  sensor_types IS 'Physical quantity a sensor measures (vibration, temperature, ...), with its normal operating band.';
COMMENT ON COLUMN sensor_types.nominal_min IS 'Lower bound of the healthy operating range, in the sensor unit.';
COMMENT ON COLUMN sensor_types.nominal_max IS 'Upper bound of the healthy operating range, in the sensor unit.';

CREATE TABLE sensors (
    sensor_id              integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    machine_id             integer NOT NULL REFERENCES machines (machine_id) ON DELETE CASCADE,
    component_id           integer REFERENCES components (component_id) ON DELETE SET NULL,
    sensor_type_id         integer NOT NULL REFERENCES sensor_types (sensor_type_id),
    serial_no              text NOT NULL UNIQUE,
    sampling_interval_s    integer NOT NULL CHECK (sampling_interval_s > 0),
    installed_at           timestamptz NOT NULL,
    active                 boolean NOT NULL DEFAULT true
);
COMMENT ON TABLE  sensors IS 'A sensor mounted on a machine, optionally attached to one specific component.';
COMMENT ON COLUMN sensors.component_id IS 'Monitored component, if the sensor is dedicated to one; NULL for machine-level sensors.';
CREATE INDEX sensors_machine_idx ON sensors (machine_id);
CREATE INDEX sensors_component_idx ON sensors (component_id) WHERE component_id IS NOT NULL;
CREATE INDEX sensors_type_idx ON sensors (sensor_type_id);

-- Time series, range-partitioned by month on measured_at.
CREATE TABLE measurements (
    sensor_id    integer NOT NULL REFERENCES sensors (sensor_id) ON DELETE CASCADE,
    measured_at  timestamptz NOT NULL,
    value        double precision NOT NULL,
    quality      smallint NOT NULL DEFAULT 100 CHECK (quality BETWEEN 0 AND 100),
    PRIMARY KEY (sensor_id, measured_at)
) PARTITION BY RANGE (measured_at);
COMMENT ON TABLE  measurements IS 'Sensor readings. Partitioned by month; use create_measurement_partitions() to add months.';
COMMENT ON COLUMN measurements.quality IS 'Signal quality 0-100 reported by the acquisition layer; low values should be excluded from analysis.';

-- BRIN suits append-only time series: tiny index, effective range pruning inside a partition.
CREATE INDEX measurements_measured_at_brin ON measurements USING brin (measured_at);

-- Catch-all so that out-of-range inserts never fail; monitor it and move rows into real partitions.
CREATE TABLE measurements_default PARTITION OF measurements DEFAULT;

CREATE FUNCTION create_measurement_partitions(first_month date, n_months integer)
RETURNS integer
LANGUAGE plpgsql AS $$
DECLARE
    m      date := date_trunc('month', first_month)::date;
    made   integer := 0;
    pname  text;
BEGIN
    FOR i IN 0 .. n_months - 1 LOOP
        pname := format('measurements_%s', to_char(m, 'YYYY_MM'));
        IF to_regclass(pname) IS NULL THEN
            EXECUTE format(
                'CREATE TABLE %I PARTITION OF measurements FOR VALUES FROM (%L) TO (%L)',
                pname,
                (m::timestamp AT TIME ZONE 'UTC'),
                ((m + interval '1 month')::timestamp AT TIME ZONE 'UTC'));
            made := made + 1;
        END IF;
        m := (m + interval '1 month')::date;
    END LOOP;
    RETURN made;
END;
$$;
COMMENT ON FUNCTION create_measurement_partitions(date, integer) IS
    'Creates monthly partitions of measurements starting at first_month; skips existing ones. Returns the number created.';

-- ---------------------------------------------------------------------------
-- 3. Maintenance
-- ---------------------------------------------------------------------------

CREATE TABLE technicians (
    technician_id  integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    plant_id       integer NOT NULL REFERENCES plants (plant_id),
    full_name      text NOT NULL,
    specialty      text NOT NULL CHECK (specialty IN ('mechanical', 'electrical', 'hydraulic', 'controls')),
    skill_level    smallint NOT NULL CHECK (skill_level BETWEEN 1 AND 5),
    hired_on       date NOT NULL,
    active         boolean NOT NULL DEFAULT true
);
COMMENT ON TABLE  technicians IS 'Maintenance staff assigned to a plant.';
COMMENT ON COLUMN technicians.skill_level IS '1 = apprentice, 5 = senior specialist.';
CREATE INDEX technicians_plant_idx ON technicians (plant_id) WHERE active;

CREATE TABLE fault_causes (
    cause_id   integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code       text NOT NULL UNIQUE,
    name       text NOT NULL,
    category   text NOT NULL
               CHECK (category IN ('wear', 'electrical', 'hydraulic', 'lubrication', 'software', 'contamination'))
);
COMMENT ON TABLE fault_causes IS 'Controlled vocabulary of root causes, used for Pareto analysis and diagnosis accuracy.';

CREATE TABLE faults (
    fault_id       integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    machine_id     integer NOT NULL REFERENCES machines (machine_id),
    component_id   integer REFERENCES components (component_id),
    root_cause_id  integer REFERENCES fault_causes (cause_id),
    severity       smallint NOT NULL CHECK (severity BETWEEN 1 AND 4),
    detected_by    text NOT NULL CHECK (detected_by IN ('sensor', 'self_diagnosis', 'operator')),
    detected_at    timestamptz NOT NULL,
    resolved_at    timestamptz,
    description    text,
    CHECK (resolved_at IS NULL OR resolved_at >= detected_at)
);
COMMENT ON TABLE  faults IS 'A failure or abnormal condition. Time between detected_at and resolved_at is machine downtime.';
COMMENT ON COLUMN faults.root_cause_id IS 'Confirmed root cause; NULL while the fault is still being investigated.';
COMMENT ON COLUMN faults.severity IS '1 = minor, 2 = moderate, 3 = major, 4 = critical (line stop).';
COMMENT ON COLUMN faults.resolved_at IS 'NULL while the fault is open.';
CREATE INDEX faults_machine_time_idx ON faults (machine_id, detected_at);
CREATE INDEX faults_component_idx ON faults (component_id);
CREATE INDEX faults_cause_idx ON faults (root_cause_id);
CREATE INDEX faults_open_idx ON faults (detected_at) WHERE resolved_at IS NULL;

CREATE TABLE diagnoses (
    diagnosis_id        integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    fault_id            integer NOT NULL REFERENCES faults (fault_id) ON DELETE CASCADE,
    technician_id       integer REFERENCES technicians (technician_id),
    method              text NOT NULL CHECK (method IN ('automated', 'manual')),
    suspected_cause_id  integer NOT NULL REFERENCES fault_causes (cause_id),
    confidence          numeric(4, 3) NOT NULL CHECK (confidence BETWEEN 0 AND 1),
    diagnosed_at        timestamptz NOT NULL,
    notes               text,
    CHECK (method = 'automated' OR technician_id IS NOT NULL)
);
COMMENT ON TABLE  diagnoses IS 'A hypothesis about the cause of a fault, by the machine itself (automated) or by a technician (manual).';
COMMENT ON COLUMN diagnoses.confidence IS 'Probability 0-1 that the suspected cause is correct, as stated by the diagnoser.';
CREATE INDEX diagnoses_fault_idx ON diagnoses (fault_id);
CREATE INDEX diagnoses_technician_idx ON diagnoses (technician_id) WHERE technician_id IS NOT NULL;

CREATE TABLE work_orders (
    work_order_id  integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    machine_id     integer NOT NULL REFERENCES machines (machine_id),
    fault_id       integer REFERENCES faults (fault_id),
    technician_id  integer REFERENCES technicians (technician_id),
    wo_type        text NOT NULL CHECK (wo_type IN ('corrective', 'preventive', 'predictive')),
    priority       smallint NOT NULL DEFAULT 3 CHECK (priority BETWEEN 1 AND 4),
    status         text NOT NULL DEFAULT 'open'
                   CHECK (status IN ('open', 'in_progress', 'completed', 'cancelled')),
    opened_at      timestamptz NOT NULL,
    started_at     timestamptz,
    completed_at   timestamptz,
    labor_hours    numeric(6, 2) CHECK (labor_hours >= 0),
    description    text,
    CHECK (wo_type <> 'corrective' OR fault_id IS NOT NULL),
    CHECK (status <> 'completed' OR completed_at IS NOT NULL),
    CHECK (started_at IS NULL OR started_at >= opened_at),
    CHECK (completed_at IS NULL OR completed_at >= COALESCE(started_at, opened_at))
);
COMMENT ON TABLE  work_orders IS 'A repair or maintenance job. Corrective orders must reference a fault; preventive/predictive may not.';
COMMENT ON COLUMN work_orders.priority IS '1 = lowest, 4 = emergency.';
COMMENT ON COLUMN work_orders.labor_hours IS 'Hands-on technician hours booked against the order.';
CREATE INDEX work_orders_machine_idx ON work_orders (machine_id, opened_at);
CREATE INDEX work_orders_fault_idx ON work_orders (fault_id) WHERE fault_id IS NOT NULL;
CREATE INDEX work_orders_technician_idx ON work_orders (technician_id, opened_at);
CREATE INDEX work_orders_backlog_idx ON work_orders (priority DESC, opened_at) WHERE status IN ('open', 'in_progress');

CREATE TABLE work_order_parts (
    work_order_id  integer NOT NULL REFERENCES work_orders (work_order_id) ON DELETE CASCADE,
    part_id        integer NOT NULL REFERENCES parts (part_id),
    quantity       integer NOT NULL CHECK (quantity > 0),
    unit_cost      numeric(12, 2) NOT NULL CHECK (unit_cost >= 0),
    PRIMARY KEY (work_order_id, part_id)
);
COMMENT ON TABLE  work_order_parts IS 'Spare parts consumed by a work order. unit_cost is a snapshot of the price at consumption time.';
CREATE INDEX work_order_parts_part_idx ON work_order_parts (part_id);

CREATE TABLE inventory (
    plant_id          integer NOT NULL REFERENCES plants (plant_id),
    part_id           integer NOT NULL REFERENCES parts (part_id),
    quantity_on_hand  integer NOT NULL CHECK (quantity_on_hand >= 0),
    reorder_level     integer NOT NULL CHECK (reorder_level >= 0),
    reorder_quantity  integer NOT NULL CHECK (reorder_quantity > 0),
    updated_at        timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (plant_id, part_id)
);
COMMENT ON TABLE  inventory IS 'Spare-part stock per plant store. A row below reorder_level triggers procurement.';
COMMENT ON COLUMN inventory.reorder_level IS 'Reorder point: quantity_on_hand at or below this value should trigger a purchase.';
CREATE INDEX inventory_part_idx ON inventory (part_id);

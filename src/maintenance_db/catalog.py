"""Static reference data: sensor types, parts, and the fault-cause model.

The fault-cause model ties a root cause to the component it hits, how fast it
degrades the signals before failure, how long a repair takes and which spare
parts it consumes. The seed generator uses it to produce realistic data.
"""

from __future__ import annotations

from dataclasses import dataclass

# code, name, unit, nominal_min, nominal_max
SENSOR_TYPES = [
    ("vibration_mm_s", "Vibration velocity (RMS)", "mm/s", 0.5, 4.5),
    ("temperature_c", "Temperature", "degC", 30.0, 75.0),
    ("current_a", "Motor current", "A", 8.0, 22.0),
    ("pressure_bar", "Hydraulic pressure", "bar", 160.0, 200.0),
    ("voltage_v", "Supply voltage", "V", 225.0, 235.0),
]

# part_number, name, category, unit_cost, lead_time_days
PARTS = [
    ("BRG-7208", "Angular contact bearing 7208", "bearing", 148.00, 10),
    ("BRG-6310", "Deep groove bearing 6310", "bearing", 96.50, 7),
    ("MOT-3KW", "Induction motor 3 kW", "motor", 840.00, 21),
    ("MOT-5KW", "Induction motor 5.5 kW", "motor", 1290.00, 28),
    ("PMP-HYD-40", "Hydraulic gear pump 40 cc", "pump", 615.00, 14),
    ("GBX-R2", "Helical reduction gearbox R2", "gearbox", 1850.00, 30),
    ("PCB-CTL-A", "Controller board rev A", "electronics", 520.00, 18),
    ("PSU-24V", "Power supply 24 V / 10 A", "electronics", 135.00, 5),
    ("SEAL-KIT-H", "Hydraulic seal kit", "seal", 38.00, 3),
    ("SEAL-RAD-45", "Radial shaft seal 45 mm", "seal", 12.50, 3),
    ("FLT-HYD-10", "Hydraulic return filter 10 um", "filter", 41.00, 4),
    ("FLT-AIR-01", "Air filter element", "filter", 9.80, 2),
    ("BLT-V-XPZ", "V-belt XPZ set", "belt", 27.00, 3),
    ("LUB-ISO46", "Hydraulic oil ISO VG 46 (20 l)", "lubricant", 74.00, 4),
    ("LUB-GRS-2", "Bearing grease NLGI 2 (1 kg)", "lubricant", 18.50, 2),
    ("SNS-VIB-01", "Vibration sensor, spare", "sensor", 210.00, 12),
]

# Components installed on every machine: position, part category, rated life hours,
# and the sensors attached to it (sensor type code).
COMPONENT_LAYOUT = [
    ("spindle-bearing", "bearing", 18000, ["vibration_mm_s", "temperature_c"]),
    ("main-motor", "motor", 40000, ["current_a", "temperature_c"]),
    ("hydraulic-pump", "pump", 30000, ["pressure_bar"]),
    ("gearbox", "gearbox", 50000, ["vibration_mm_s"]),
    ("controller-board", "electronics", 60000, ["voltage_v"]),
]


@dataclass(frozen=True)
class CauseModel:
    code: str
    name: str
    category: str
    position: str  # component slot the fault hits
    weight: float  # relative frequency
    lead_days: tuple[float, float]  # degradation ramp before failure
    repair_hours: float  # median repair duration
    effects: tuple[tuple[str, float], ...]  # (sensor type, drift as fraction of nominal span)
    parts: tuple[tuple[str, int], ...]  # (part category, quantity)
    replaces_component: bool


CAUSES = [
    CauseModel(
        "BRG_WEAR",
        "Spindle bearing wear",
        "wear",
        "spindle-bearing",
        22,
        (6, 14),
        7.0,
        (("vibration_mm_s", 1.0), ("temperature_c", 0.5)),
        (("bearing", 1),),
        True,
    ),
    CauseModel(
        "BRG_LUBE",
        "Insufficient bearing lubrication",
        "lubrication",
        "spindle-bearing",
        12,
        (3, 8),
        3.0,
        (("temperature_c", 0.9), ("vibration_mm_s", 0.35)),
        (("lubricant", 2), ("seal", 1)),
        False,
    ),
    CauseModel(
        "MOT_WIND",
        "Motor winding insulation breakdown",
        "electrical",
        "main-motor",
        9,
        (4, 10),
        9.0,
        (("current_a", 0.6), ("temperature_c", 0.7)),
        (("motor", 1),),
        True,
    ),
    CauseModel(
        "MOT_OVLD",
        "Motor overload / belt slip",
        "wear",
        "main-motor",
        8,
        (2, 6),
        4.0,
        (("current_a", 0.7),),
        (("belt", 1),),
        False,
    ),
    CauseModel(
        "PMP_LEAK",
        "Hydraulic seal leakage",
        "hydraulic",
        "hydraulic-pump",
        14,
        (5, 12),
        5.0,
        (("pressure_bar", -0.7),),
        (("seal", 2), ("lubricant", 1)),
        False,
    ),
    CauseModel(
        "PMP_CONT",
        "Hydraulic fluid contamination",
        "contamination",
        "hydraulic-pump",
        8,
        (4, 9),
        4.0,
        (("pressure_bar", -0.6),),
        (("filter", 2), ("lubricant", 3)),
        False,
    ),
    CauseModel(
        "GBX_GEAR",
        "Gear tooth wear",
        "wear",
        "gearbox",
        7,
        (7, 14),
        10.0,
        (("vibration_mm_s", 0.9),),
        (("gearbox", 1),),
        True,
    ),
    CauseModel(
        "CTL_SW",
        "Controller firmware crash",
        "software",
        "controller-board",
        6,
        (0.5, 2),
        1.5,
        (("voltage_v", -0.6),),
        (),
        False,
    ),
    CauseModel(
        "CTL_PSU",
        "Power supply degradation",
        "electrical",
        "controller-board",
        6,
        (3, 8),
        3.0,
        (("voltage_v", -0.8),),
        (("electronics", 1),),
        True,
    ),
]

CAUSE_BY_CODE = {c.code: c for c in CAUSES}

# Technician specialty best suited to each cause category.
SPECIALTY_FOR_CATEGORY = {
    "wear": "mechanical",
    "lubrication": "mechanical",
    "electrical": "electrical",
    "hydraulic": "hydraulic",
    "contamination": "hydraulic",
    "software": "controls",
}

PLANT_NAMES = [
    ("NS-01", "Novi Sad Assembly", "RS", "Europe/Belgrade"),
    ("GR-02", "Graz Precision Works", "AT", "Europe/Vienna"),
    ("BR-03", "Brno Drive Systems", "CZ", "Europe/Prague"),
    ("GD-04", "Gdansk Fabrication", "PL", "Europe/Warsaw"),
    ("SZ-05", "Szeged Packaging", "HU", "Europe/Budapest"),
]

FIRST_NAMES = [
    "Marko",
    "Ana",
    "Stefan",
    "Ivana",
    "Nikola",
    "Jelena",
    "Petar",
    "Milica",
    "Luka",
    "Tamara",
    "Dusan",
    "Sara",
    "Filip",
    "Katarina",
    "Andrej",
    "Mina",
]
LAST_NAMES = [
    "Petrovic",
    "Jovanovic",
    "Nikolic",
    "Horvat",
    "Kovac",
    "Novak",
    "Popovic",
    "Kral",
    "Markovic",
    "Varga",
    "Ilic",
    "Dvorak",
    "Stojanovic",
    "Bauer",
    "Savic",
    "Nagy",
]

MACHINE_MODELS = ["CNC-Mill X5", "Press-Hydra 80", "Lathe-T300", "Pack-Line P2"]

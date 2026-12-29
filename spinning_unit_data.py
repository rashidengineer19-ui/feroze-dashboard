from __future__ import annotations

import ast
import csv
import math
import operator
import random
from collections import deque
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

STATUS_OPTIONS = (
    "In Production",
    "Stop",
    "Elec Fault",
    "Mech Fault",
    "Preventive Maint",
    "Off Line",
    "Count Change Stop",
)

STATUS_WEIGHTS = (80, 5, 3, 3, 4, 3, 2)
DEFAULT_PRODUCTION_FORMULA = "rpm * run_hours * correction_factor"
PRODUCTION_FORMULA_VARIABLES = {"rpm", "run_hours", "correction_factor"}
_FORMULA_BINARY_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_FORMULA_UNARY_OPERATORS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}
_FORMULA_NODE_TYPES = (
    ast.Expression,
    ast.BinOp,
    ast.UnaryOp,
    ast.Constant,
    ast.Name,
    ast.Load,
    *tuple(_FORMULA_BINARY_OPERATORS),
    *tuple(_FORMULA_UNARY_OPERATORS),
)

LOG_FIELDS = (
    "Timestamp",
    "Machine ID",
    "Serial no",
    "Unit",
    "Section",
    "Machine Name",
    "Machine Status",
    *STATUS_OPTIONS,
    "RPM/Speed",
    "KW/h",
    "Vibration 1",
    "Vibration 2",
    "Temp 2",
    "Temp 1",
    "Run Hours",
    "Production kg",
    "Efficiency %",
    "Correction Factor",
    "Data Source",
)


@dataclass(frozen=True)
class Machine:
    machine_id: str
    serial_no: str
    unit: str
    section: str
    machine_name: str
    has_rpm_speed: bool
    correction_factor: float
    production_formula: str = DEFAULT_PRODUCTION_FORMULA


def _required_value(row: Mapping[str, str | None], field: str, row_number: int) -> str:
    value = (row.get(field) or "").strip()
    if not value:
        raise ValueError(f"Machine master row {row_number} has an empty {field!r}.")
    return value


def _parse_production_formula(formula: str) -> ast.Expression:
    normalized_formula = formula.strip()
    if not normalized_formula:
        raise ValueError("Production formula cannot be empty.")
    if len(normalized_formula) > 256:
        raise ValueError("Production formula cannot exceed 256 characters.")
    try:
        expression = ast.parse(normalized_formula, mode="eval")
    except SyntaxError as exc:
        raise ValueError("Production formula has invalid syntax.") from exc

    for node in ast.walk(expression):
        if not isinstance(node, _FORMULA_NODE_TYPES):
            raise ValueError(
                "Production formula may use only arithmetic operators and "
                "the variables rpm, run_hours, and correction_factor."
            )
        if isinstance(node, ast.Name) and node.id not in PRODUCTION_FORMULA_VARIABLES:
            raise ValueError(
                f"Production formula uses unsupported variable {node.id!r}."
            )
        if isinstance(node, ast.Constant) and type(node.value) not in {int, float}:
            raise ValueError("Production formula constants must be numbers.")

    return expression


def validate_production_formula(formula: str) -> str:
    _parse_production_formula(formula)
    normalized_formula = formula.strip()
    return normalized_formula


def _evaluate_formula_node(
    node: ast.expr,
    values: Mapping[str, float],
) -> float:
    if isinstance(node, ast.Constant):
        return float(node.value)
    if isinstance(node, ast.Name):
        return values[node.id]
    if isinstance(node, ast.UnaryOp):
        operation = _FORMULA_UNARY_OPERATORS[type(node.op)]
        return operation(_evaluate_formula_node(node.operand, values))
    if isinstance(node, ast.BinOp):
        operation = _FORMULA_BINARY_OPERATORS[type(node.op)]
        return operation(
            _evaluate_formula_node(node.left, values),
            _evaluate_formula_node(node.right, values),
        )
    if isinstance(node, ast.Expression):
        return _evaluate_formula_node(node.body, values)
    raise ValueError("Production formula contains an unsupported expression.")


def load_machine_master(path: Path) -> tuple[Machine, ...]:
    required_fields = {
        "machine_id",
        "serial_no",
        "unit",
        "section",
        "machine_name",
        "has_rpm_speed",
        "correction_factor",
    }
    machines: list[Machine] = []
    seen_ids: set[str] = set()

    with path.open("r", newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        if reader.fieldnames is None:
            raise ValueError(f"Machine master {path.name!r} has no header row.")
        reader.fieldnames = [field.strip() for field in reader.fieldnames]
        missing_fields = required_fields.difference(reader.fieldnames)
        if missing_fields:
            raise ValueError(
                f"Machine master is missing columns: {', '.join(sorted(missing_fields))}."
            )

        for row_number, row in enumerate(reader, start=2):
            machine_id = _required_value(row, "machine_id", row_number)
            if machine_id in seen_ids:
                raise ValueError(
                    f"Machine master row {row_number} repeats ID {machine_id!r}."
                )
            seen_ids.add(machine_id)

            rpm_value = _required_value(row, "has_rpm_speed", row_number).casefold()
            if rpm_value not in {"true", "false"}:
                raise ValueError(
                    f"Machine master row {row_number} has invalid "
                    f"has_rpm_speed value {rpm_value!r}."
                )

            correction_factor_text = _required_value(
                row, "correction_factor", row_number
            )
            try:
                correction_factor = float(correction_factor_text)
            except ValueError as exc:
                raise ValueError(
                    f"Machine master row {row_number} has invalid "
                    f"correction_factor value {correction_factor_text!r}."
                ) from exc
            if not math.isfinite(correction_factor) or correction_factor < 0:
                raise ValueError(
                    f"Machine master row {row_number} has invalid "
                    f"correction_factor value {correction_factor_text!r}."
                )

            formula_text = (
                (row.get("production_formula") or "").strip()
                or DEFAULT_PRODUCTION_FORMULA
            )
            try:
                production_formula = validate_production_formula(formula_text)
            except ValueError as exc:
                raise ValueError(
                    f"Machine master row {row_number} has invalid "
                    f"production_formula: {exc}"
                ) from exc

            machines.append(
                Machine(
                    machine_id=machine_id,
                    serial_no=_required_value(row, "serial_no", row_number),
                    unit=_required_value(row, "unit", row_number),
                    section=_required_value(row, "section", row_number),
                    machine_name=_required_value(row, "machine_name", row_number),
                    has_rpm_speed=rpm_value == "true",
                    correction_factor=correction_factor,
                    production_formula=production_formula,
                )
            )

    if not machines:
        raise ValueError(f"Machine master {path.name!r} has no machine rows.")
    return tuple(machines)


def calculate_production(
    rpm_speed: object,
    run_hours: object,
    correction_factor: float,
    formula: str = DEFAULT_PRODUCTION_FORMULA,
) -> float | str:
    expression = _parse_production_formula(formula)
    formula_variables = {
        node.id for node in ast.walk(expression) if isinstance(node, ast.Name)
    }
    if "rpm" in formula_variables and (rpm_speed == "" or rpm_speed is None):
        return ""
    if "run_hours" in formula_variables and (run_hours == "" or run_hours is None):
        return ""
    try:
        rpm = float(rpm_speed) if "rpm" in formula_variables else 0.0
        hours = float(run_hours) if "run_hours" in formula_variables else 0.0
    except (TypeError, ValueError):
        return ""
    if (
        ("rpm" in formula_variables and not math.isfinite(rpm))
        or ("run_hours" in formula_variables and not math.isfinite(hours))
        or not math.isfinite(correction_factor)
    ):
        return ""
    if (
        ("rpm" in formula_variables and rpm < 0)
        or ("run_hours" in formula_variables and hours < 0)
        or correction_factor < 0
    ):
        return ""
    try:
        production = _evaluate_formula_node(
            expression,
            {
                "rpm": rpm,
                "run_hours": hours,
                "correction_factor": correction_factor,
            },
        )
    except (ArithmeticError, ValueError):
        return ""
    if (
        not isinstance(production, (int, float))
        or not math.isfinite(production)
        or production < 0
    ):
        return ""
    return round(production, 2)


def calculate_efficiency(run_hours: object) -> float | str:
    if run_hours == "" or run_hours is None:
        return ""
    try:
        hours = float(run_hours)
    except (TypeError, ValueError):
        return ""
    if not math.isfinite(hours) or hours < 0:
        return ""
    return round(min(hours / 8 * 100, 100), 2)


def generate_demo_snapshot(
    machines: Sequence[Machine],
    *,
    generated_at: datetime | None = None,
    rng: random.Random | None = None,
) -> list[dict[str, object]]:
    sample_time = generated_at or datetime.now().astimezone()
    random_source = rng or random.Random()
    timestamp = sample_time.isoformat(timespec="seconds")
    readings: list[dict[str, object]] = []

    for machine in machines:
        status = random_source.choices(STATUS_OPTIONS, weights=STATUS_WEIGHTS, k=1)[0]
        rpm_speed: object = (
            random_source.randint(300, 2500) if machine.has_rpm_speed else ""
        )
        run_hours = round(random_source.uniform(0.0, 23.9), 1)
        reading: dict[str, object] = {
            "Timestamp": timestamp,
            "Machine ID": machine.machine_id,
            "Serial no": machine.serial_no,
            "Unit": machine.unit,
            "Section": machine.section,
            "Machine Name": machine.machine_name,
            "Machine Status": status,
            "KW/h": round(random_source.uniform(10.0, 120.0), 1),
            "Vibration 1": round(random_source.uniform(0.1, 9.9), 2),
            "Vibration 2": round(random_source.uniform(0.1, 9.9), 2),
            "Temp 2": round(random_source.uniform(20.0, 85.0), 1),
            "Temp 1": round(random_source.uniform(20.0, 85.0), 1),
            "Run Hours": run_hours,
            "Production kg": calculate_production(
                rpm_speed,
                run_hours,
                machine.correction_factor,
                machine.production_formula,
            ),
            "Efficiency %": calculate_efficiency(run_hours),
            "Correction Factor": machine.correction_factor,
            "Data Source": "SIMULATED",
        }
        reading["RPM/Speed"] = rpm_speed
        reading.update(
            {option: int(option == status) for option in STATUS_OPTIONS}
        )
        readings.append(reading)

    return readings


def read_latest_machine_record(path: Path, machine_id: str) -> dict[str, str] | None:
    if not path.exists():
        return None

    with path.open("r", newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        if reader.fieldnames is None:
            raise ValueError(f"Machine data file {path.name!r} has no header row.")

        required_fields = {
            "Timestamp",
            "Machine_ID",
            "Device_ID",
            "Production",
            "Electrical_Fault",
            "Mechanical_Fault",
            "Preventive_Maintenance",
            "Running_Hours",
            "Status",
            "Active_Reasons",
        }
        missing_fields = required_fields.difference(reader.fieldnames)
        if missing_fields:
            raise ValueError(
                f"Machine data file is missing columns: "
                f"{', '.join(sorted(missing_fields))}."
            )
        if not {"Count_Change_Stop", "Laydown_Change"}.intersection(
            reader.fieldnames
        ):
            raise ValueError(
                "Machine data file is missing columns: "
                "Count_Change_Stop or Laydown_Change."
            )

        latest_record = None
        for row in reader:
            if row.get("Machine_ID") == machine_id:
                latest_record = row
        return latest_record



def build_esp32_reading(
    machine: Machine,
    record: Mapping[str, str] | None,
    *,
    now: datetime | None = None,
    stale_after: timedelta = timedelta(seconds=30),
) -> dict[str, object]:

    reading: dict[str, object] = {
        "Timestamp": "",
        "Machine ID": machine.machine_id,
        "Serial no": machine.serial_no,
        "Unit": machine.unit,
        "Section": machine.section,
        "Machine Name": machine.machine_name,
        "Machine Status": "Off Line",
        "RPM/Speed": "",
        "KW/h": "",
        "Vibration 1": "",
        "Vibration 2": "",
        "Temp 2": "",
        "Temp 1": "",
        "Run Hours": "",
        "Production kg": "",
        "Efficiency %": "",
        "Correction Factor": machine.correction_factor,
        "Data Source": "ESP32",
        "ESP32 Status": "No data received",
        "Active Reasons": "",
        "Data Age Seconds": None,
    }

    if record is None:
        reading.update({
            option: int(option == "Off Line")
            for option in STATUS_OPTIONS
        })
        return reading

    def parse_bool(field: str) -> bool:
        value = (record.get(field) or "").strip().casefold()

        if value in {"true", "1", "yes"}:
            return True

        if value in {"false", "0", "no"}:
            return False

        raise ValueError(
            f"ESP32 record has invalid {field!r} value {value!r}."
        )

    timestamp = (record.get("Timestamp") or "").strip()

    if not timestamp:
        raise ValueError("ESP32 record has an empty 'Timestamp'.")

    sample_time = datetime.fromisoformat(timestamp).astimezone()
    current_time = (now or datetime.now().astimezone()).astimezone()

    age_seconds = max(
        0.0,
        (current_time - sample_time).total_seconds()
    )

    electrical_fault = parse_bool("Electrical_Fault")
    mechanical_fault = parse_bool("Mechanical_Fault")
    preventive_maintenance = parse_bool("Preventive_Maintenance")
    count_change_field = (
        "Count_Change_Stop"
        if "Count_Change_Stop" in record
        else "Laydown_Change"
    )
    count_change_stop = parse_bool(count_change_field)
    production = parse_bool("Production")

    if electrical_fault:
        status = "Elec Fault"
    elif mechanical_fault:
        status = "Mech Fault"
    elif preventive_maintenance:
        status = "Preventive Maint"
    elif count_change_stop:
        status = "Count Change Stop"
    elif production:
        status = "In Production"
    else:
        status = "Stop"

    running_hours_value = (
        record.get("Running_Hours") or ""
    ).strip()

    try:
        running_hours: object = (
            float(running_hours_value)
            if running_hours_value else ""
        )
    except ValueError as exc:
        raise ValueError(
            f"ESP32 record has invalid 'Running_Hours' value "
            f"{running_hours_value!r}."
        ) from exc

    # ======================================
    # RPM FROM ESP32 RECEIVER
    # ======================================

    rpm_value = (record.get("RPM") or "").strip()

    try:
        rpm_speed: object = (
            float(rpm_value) if rpm_value else ""
        )
    except ValueError as exc:
        raise ValueError(
            f"ESP32 record has invalid 'RPM' value {rpm_value!r}."
        ) from exc

    if age_seconds > stale_after.total_seconds():
        status = "Off Line"

    reading.update({
        "Timestamp": timestamp,
        "Machine Status": status,
        "RPM/Speed": rpm_speed,
        "Run Hours": running_hours,
        "Production kg": calculate_production(
            rpm_speed,
            running_hours,
            machine.correction_factor,
            machine.production_formula,
        ),
        "Efficiency %": calculate_efficiency(running_hours),
        "ESP32 Status": (record.get("Status") or "").strip(),
        "Active Reasons": (
            record.get("Active_Reasons") or ""
        ).strip(),
        "Data Age Seconds": age_seconds,
    })

    reading.update({
        option: int(option == status)
        for option in STATUS_OPTIONS
    })

    return reading

def append_snapshot(path: Path, readings: Sequence[Mapping[str, object]]) -> int:
    if not readings:
        raise ValueError("Cannot record an empty machine snapshot.")

    has_header = path.exists() and path.stat().st_size > 0
    if has_header:
        with path.open("r", newline="", encoding="utf-8-sig") as file:
            reader = csv.DictReader(file)
            existing_fields = reader.fieldnames or []
            existing_rows = list(reader)
        if "Snapshot ID" in existing_fields or existing_fields != list(LOG_FIELDS):
            migration_path = path.with_name(f"{path.stem}.migration.tmp")
            with migration_path.open("w", newline="", encoding="utf-8-sig") as file:
                writer = csv.DictWriter(
                    file,
                    fieldnames=LOG_FIELDS,
                    extrasaction="ignore",
                )
                writer.writeheader()
                migrated_rows = []
                for row in existing_rows:
                    migrated_row = dict(row)
                    if "Count Change Stop" not in migrated_row:
                        migrated_row["Count Change Stop"] = (
                            migrated_row.pop("Laydown Change", "")
                        )
                    migrated_rows.append(migrated_row)
                writer.writerows(migrated_rows)
            migration_path.replace(path)
    encoding = "utf-8" if has_header else "utf-8-sig"
    with path.open("a", newline="", encoding=encoding) as file:
        writer = csv.DictWriter(file, fieldnames=LOG_FIELDS, extrasaction="ignore")
        if not has_header:
            writer.writeheader()
        writer.writerows(
            {field: reading.get(field, "") for field in LOG_FIELDS}
            for reading in readings
        )
    return len(readings)


def update_machine_correction_factor(
    path: Path,
    machine_id: str,
    correction_factor: float,
) -> None:
    if not math.isfinite(correction_factor) or correction_factor < 0:
        raise ValueError("Correction factor must be a finite number of 0 or greater.")
    if not path.exists():
        raise OSError(f"Machine roster does not exist: {path}")

    with path.open("r", newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        if reader.fieldnames is not None:
            reader.fieldnames = [field.strip() for field in reader.fieldnames]
        fieldnames = reader.fieldnames
        rows = list(reader)

    if fieldnames is None or "correction_factor" not in fieldnames:
        raise ValueError("Machine roster does not contain a correction_factor column.")

    found = False
    for row in rows:
        if row.get("machine_id") == machine_id:
            row["correction_factor"] = str(correction_factor)
            found = True
            break
    if not found:
        raise ValueError(f"Machine ID {machine_id!r} does not exist.")

    with path.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def update_machine_production_formula(
    path: Path,
    machine_id: str,
    formula: str,
) -> None:
    formula = validate_production_formula(formula)
    if not path.exists():
        raise OSError(f"Machine roster does not exist: {path}")

    with path.open("r", newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        if reader.fieldnames is None:
            raise ValueError(f"Machine roster {path.name!r} has no header row.")
        fieldnames = [field.strip() for field in reader.fieldnames]
        if "production_formula" not in fieldnames:
            fieldnames.append("production_formula")
        reader.fieldnames = fieldnames
        rows = list(reader)

    found = False
    for row in rows:
        if row.get("machine_id") == machine_id:
            row["production_formula"] = formula
            found = True
            break
    if not found:
        raise ValueError(f"Machine ID {machine_id!r} does not exist.")

    with path.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def read_recent_records(path: Path, limit: int = 100) -> list[dict[str, str]]:
    if limit < 1:
        raise ValueError("The recent-record limit must be at least one.")
    if not path.exists():
        return []

    with path.open("r", newline="", encoding="utf-8-sig") as file:
        records = deque(csv.DictReader(file), maxlen=limit)
    return list(records)

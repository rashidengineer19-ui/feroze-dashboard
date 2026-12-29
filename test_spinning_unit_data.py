import csv
import random
import tempfile
import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

from spinning_unit_data import (
    Machine,
    build_esp32_reading,
    calculate_efficiency,
    calculate_production,
    generate_demo_snapshot,
    load_machine_master,
    read_latest_machine_record,
    update_machine_correction_factor,
    update_machine_production_formula,
)


ESP32_FIELDS = (
    "Timestamp",
    "Machine_ID",
    "Device_ID",
    "Production",
    "Electrical_Fault",
    "Mechanical_Fault",
    "Preventive_Maintenance",
    "Laydown_Change",
    "Running_Hours",
    "Status",
    "Active_Reasons",
)


class ESP32ReadingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.machine = Machine(
            machine_id="U03-001",
            serial_no="1",
            unit="Unit 03",
            section="Ring Multi",
            machine_name="Ring Frame G-33 # 1",
            has_rpm_speed=True,
            correction_factor=1.25,
        )
        self.now = datetime(2026, 12, 5, 23, 0, tzinfo=timezone.utc)

    def record(self, **overrides: str) -> dict[str, str]:
        record = {
            "Timestamp": self.now.isoformat(timespec="seconds"),
            "Machine_ID": self.machine.machine_id,
            "Device_ID": "ESP32-U03-001",
            "Production": "True",
            "Electrical_Fault": "False",
            "Mechanical_Fault": "False",
            "Preventive_Maintenance": "False",
            "Laydown_Change": "False",
            "Running_Hours": "0.5",
            "Status": "In Production",
            "Active_Reasons": "",
        }
        record.update(overrides)
        return record

    def test_reads_latest_record_for_requested_machine(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "machine_data.csv"
            with path.open("w", newline="", encoding="utf-8") as file:
                writer = csv.DictWriter(file, fieldnames=ESP32_FIELDS)
                writer.writeheader()
                writer.writerow(self.record(Running_Hours="0.4"))
                writer.writerow(
                    self.record(
                        Machine_ID="U03-002",
                        Running_Hours="99",
                    )
                )
                writer.writerow(self.record(Running_Hours="0.6"))

            result = read_latest_machine_record(path, "U03-001")

        self.assertIsNotNone(result)
        self.assertEqual(result["Running_Hours"], "0.6")

    def test_builds_live_status_and_leaves_unavailable_sensors_blank(self) -> None:
        reading = build_esp32_reading(
            self.machine,
            self.record(
                Mechanical_Fault="True",
                Status="INPUT CONFLICT",
                Active_Reasons="Mechanical Fault",
            ),
            now=self.now,
        )

        self.assertEqual(reading["Machine Status"], "Mech Fault")
        self.assertEqual(reading["Run Hours"], 0.5)
        self.assertEqual(reading["RPM/Speed"], "")
        self.assertEqual(reading["Vibration 1"], "")
        self.assertEqual(reading["ESP32 Status"], "INPUT CONFLICT")
        self.assertEqual(reading["Data Source"], "ESP32")

    def test_loads_machine_master_with_whitespace_padded_headers(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "machine_master.csv"
            with path.open("w", newline="", encoding="utf-8") as file:
                writer = csv.DictWriter(
                    file,
                    fieldnames=[
                        "machine_id",
                        " serial_no ",
                        " unit ",
                        " section ",
                        " machine_name ",
                        " has_rpm_speed ",
                        " correction_factor ",
                    ],
                )
                writer.writeheader()
                writer.writerow(
                    {
                        "machine_id": "U03-001",
                        " serial_no ": "1",
                        " unit ": "Unit 03",
                        " section ": "Ring Multi",
                        " machine_name ": "Ring Frame G-33 # 1",
                        " has_rpm_speed ": "true",
                        " correction_factor ": "1.25",
                    }
                )

            machines = load_machine_master(path)

        self.assertEqual(machines, (self.machine,))

    def test_calculates_production_and_efficiency(self) -> None:
        self.assertEqual(calculate_production(1200, 8, 1.25), 12000)
        self.assertEqual(
            calculate_production(1200, 8, 1.25, "rpm * run_hours / correction_factor"),
            7680,
        )
        self.assertEqual(calculate_efficiency(4), 50)
        self.assertEqual(calculate_efficiency(8), 100)
        self.assertEqual(calculate_efficiency(12), 100)
        self.assertEqual(calculate_production("", 8, 1.25), "")
        self.assertEqual(calculate_efficiency(""), "")
        with self.assertRaises(ValueError):
            calculate_production(1200, 8, 1.25, "__import__('os')")
        self.assertEqual(calculate_production("", 8, 1.25, "run_hours * 2"), 16)
        self.assertEqual(calculate_production("", 8, 1.25, "(-1) ** 0.5"), "")

    def test_applies_machine_correction_factor_to_esp32_reading(self) -> None:
        record = self.record(Running_Hours="8", RPM="1200")
        reading = build_esp32_reading(
            self.machine,
            record,
            now=self.now,
        )

        self.assertEqual(reading["Production kg"], 12000)
        self.assertEqual(reading["Efficiency %"], 100)
        self.assertEqual(reading["Correction Factor"], 1.25)

    def test_applies_machine_production_formula_to_esp32_reading(self) -> None:
        machine = replace(
            self.machine,
            production_formula="rpm * run_hours + correction_factor",
        )
        reading = build_esp32_reading(
            machine,
            self.record(Running_Hours="8", RPM="1200"),
            now=self.now,
        )

        self.assertEqual(reading["Production kg"], 9601.25)

    def test_demo_uses_machine_formula_without_rpm_input(self) -> None:
        machine = replace(
            self.machine,
            has_rpm_speed=False,
            production_formula="run_hours * correction_factor",
        )
        reading = generate_demo_snapshot(
            [machine],
            rng=random.Random(1),
        )[0]

        self.assertEqual(reading["RPM/Speed"], "")
        self.assertEqual(
            reading["Production kg"],
            round(float(reading["Run Hours"]) * machine.correction_factor, 2),
        )

    def test_reads_laydown_change_as_count_change_stop(self) -> None:
        reading = build_esp32_reading(
            self.machine,
            self.record(
                Production="False",
                Laydown_Change="True",
                Status="Count Change Stop",
            ),
            now=self.now,
        )

        self.assertEqual(reading["Machine Status"], "Count Change Stop")
        self.assertEqual(reading["Count Change Stop"], 1)

    def test_marks_old_and_missing_packets_offline(self) -> None:
        stale = build_esp32_reading(
            self.machine,
            self.record(
                Timestamp=(self.now - timedelta(seconds=31)).isoformat(),
            ),
            now=self.now,
        )
        missing = build_esp32_reading(self.machine, None, now=self.now)

        self.assertEqual(stale["Machine Status"], "Off Line")
        self.assertEqual(missing["Machine Status"], "Off Line")
        self.assertEqual(missing["ESP32 Status"], "No data received")

    def test_updates_machine_correction_factor(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "machine_master.csv"
            with path.open("w", newline="", encoding="utf-8") as file:
                writer = csv.DictWriter(
                    file,
                    fieldnames=[
                        "machine_id",
                        " serial_no ",
                        " unit ",
                        " section ",
                        " machine_name ",
                        " has_rpm_speed ",
                        " correction_factor ",
                    ],
                )
                writer.writeheader()
                writer.writerow(
                    {
                        "machine_id": "U03-001",
                        " serial_no ": "1",
                        " unit ": "Unit 03",
                        " section ": "Ring Multi",
                        " machine_name ": "Ring Frame G-33 # 1",
                        " has_rpm_speed ": "true",
                        " correction_factor ": "1.0",
                    }
                )

            update_machine_correction_factor(path, "U03-001", 0.5)

            with path.open("r", newline="", encoding="utf-8") as file:
                row = next(csv.DictReader(file))

        self.assertEqual(row["correction_factor"], "0.5")

    def test_saves_and_loads_per_machine_production_formula(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "machine_master.csv"
            with path.open("w", newline="", encoding="utf-8") as file:
                writer = csv.DictWriter(
                    file,
                    fieldnames=[
                        "machine_id",
                        "serial_no",
                        "unit",
                        "section",
                        "machine_name",
                        "has_rpm_speed",
                        "correction_factor",
                    ],
                )
                writer.writeheader()
                writer.writerow(
                    {
                        "machine_id": "U03-001",
                        "serial_no": "1",
                        "unit": "Unit 03",
                        "section": "Ring Multi",
                        "machine_name": "Ring Frame G-33 # 1",
                        "has_rpm_speed": "true",
                        "correction_factor": "1.25",
                    }
                )

            update_machine_production_formula(
                path,
                "U03-001",
                "rpm * run_hours + correction_factor",
            )
            machine = load_machine_master(path)[0]

        self.assertEqual(
            machine.production_formula,
            "rpm * run_hours + correction_factor",
        )
        self.assertEqual(
            calculate_production(
                1200,
                8,
                machine.correction_factor,
                machine.production_formula,
            ),
            9601.25,
        )

if __name__ == "__main__":
    unittest.main()

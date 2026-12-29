import json
import tempfile
import unittest
from pathlib import Path

from dashboard_permissions import (
    kpi_machines_for_selection,
    load_permissions,
    save_permissions,
    visible_fields_for_machine,
)


class DashboardPermissionsTests(unittest.TestCase):
    def test_machine_fields_inherit_defaults_until_overridden(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "dashboard_permissions.json"
            path.write_text(
                json.dumps(
                    {
                        "visible_fields": ["Run Hours", "Production kg"],
                        "visible_controls": ["Machine filter"],
                    }
                ),
                encoding="utf-8",
            )

            permissions = load_permissions(path)
            self.assertEqual(
                visible_fields_for_machine(permissions, "machine-a"),
                ["Run Hours", "Production kg"],
            )

            permissions["machine_visible_fields"]["machine-a"] = ["Run Hours"]
            save_permissions(path, permissions)
            reloaded = load_permissions(path)

        self.assertEqual(
            visible_fields_for_machine(reloaded, "machine-a"),
            ["Run Hours"],
        )
        self.assertEqual(
            visible_fields_for_machine(reloaded, "machine-b"),
            ["Run Hours", "Production kg"],
        )

    def test_empty_machine_override_hides_all_fields(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "dashboard_permissions.json"
            permissions = load_permissions(path)
            permissions["machine_visible_fields"]["machine-a"] = []

            self.assertEqual(
                visible_fields_for_machine(permissions, "machine-a"),
                [],
            )

    def test_kpi_machine_selection_defaults_and_overrides_are_independent(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "dashboard_permissions.json"
            permissions = load_permissions(path)
            available_machine_ids = ["U01-001", "U01-002", "U03-001"]

            self.assertEqual(
                kpi_machines_for_selection(
                    permissions,
                    "calculated_production",
                    ["U01-001", "U01-002"],
                    available_machine_ids,
                ),
                ["U01-001", "U01-002"],
            )
            self.assertEqual(
                kpi_machines_for_selection(
                    permissions,
                    "average_efficiency",
                    available_machine_ids,
                    available_machine_ids,
                ),
                available_machine_ids,
            )

            permissions["kpi_machine_ids"]["calculated_production"] = [
                "U03-001",
                "unknown-machine",
            ]
            permissions["kpi_machine_ids"]["average_efficiency"] = []
            save_permissions(path, permissions)
            reloaded = load_permissions(path)

        self.assertEqual(
            kpi_machines_for_selection(
                reloaded,
                "calculated_production",
                ["U01-001", "U01-002"],
                available_machine_ids,
            ),
            ["U03-001"],
        )
        self.assertEqual(
            kpi_machines_for_selection(
                reloaded,
                "average_efficiency",
                available_machine_ids,
                available_machine_ids,
            ),
            [],
        )


if __name__ == "__main__":
    unittest.main()

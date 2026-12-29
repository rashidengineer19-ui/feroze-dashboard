from __future__ import annotations

import json
from pathlib import Path
from typing import Literal, TypedDict

VISIBLE_FIELD_OPTIONS = (
    "RPM/Speed",
    "KW/h",
    "Vibration 1",
    "Vibration 2",
    "Temp 1",
    "Temp 2",
    "Run Hours",
    "Production kg",
    "Efficiency",
    "Correction Factor",
)
VISIBLE_CONTROL_OPTIONS = (
    "Unit filter",
    "Section filter",
    "Machine status filter",
    "Machine filter",
    "Automatic logging",
    "Record current snapshot",
    "Recorded readings log",
)
KPI_MACHINE_SELECTIONS = (
    "calculated_production",
    "average_efficiency",
)

KpiMachineSelection = Literal[
    "calculated_production",
    "average_efficiency",
]


class DashboardPermissions(TypedDict):
    visible_fields: list[str]
    visible_controls: list[str]
    machine_visible_fields: dict[str, list[str]]
    kpi_machine_ids: dict[str, list[str]]


def _default_permissions() -> DashboardPermissions:
    return {
        "visible_fields": list(VISIBLE_FIELD_OPTIONS),
        "visible_controls": [
            "Unit filter",
            "Section filter",
            "Machine status filter",
            "Machine filter",
        ],
        "machine_visible_fields": {},
        "kpi_machine_ids": {},
    }


def _validated_options(value: object, options: tuple[str, ...]) -> list[str]:
    if not isinstance(value, list):
        return []
    return [
        item
        for item in value
        if isinstance(item, str) and item in options
    ]


def load_permissions(path: Path) -> DashboardPermissions:
    if not path.exists():
        return _default_permissions()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return _default_permissions()
    if not isinstance(data, dict):
        return _default_permissions()

    raw_machine_fields = data.get("machine_visible_fields", {})
    machine_visible_fields: dict[str, list[str]] = {}
    if isinstance(raw_machine_fields, dict):
        for machine_id, fields in raw_machine_fields.items():
            if isinstance(machine_id, str):
                machine_visible_fields[machine_id] = _validated_options(
                    fields,
                    VISIBLE_FIELD_OPTIONS,
                )

    raw_kpi_machine_ids = data.get("kpi_machine_ids", {})
    kpi_machine_ids: dict[str, list[str]] = {}
    if isinstance(raw_kpi_machine_ids, dict):
        for selection, machine_ids in raw_kpi_machine_ids.items():
            if (
                selection in KPI_MACHINE_SELECTIONS
                and isinstance(machine_ids, list)
            ):
                kpi_machine_ids[selection] = [
                    machine_id
                    for machine_id in machine_ids
                    if isinstance(machine_id, str)
                ]

    return {
        "visible_fields": _validated_options(
            data.get("visible_fields"),
            VISIBLE_FIELD_OPTIONS,
        ),
        "visible_controls": _validated_options(
            data.get("visible_controls"),
            VISIBLE_CONTROL_OPTIONS,
        ),
        "machine_visible_fields": machine_visible_fields,
        "kpi_machine_ids": kpi_machine_ids,
    }


def save_permissions(
    path: Path,
    permissions: DashboardPermissions,
) -> None:
    path.write_text(
        json.dumps(permissions, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def visible_fields_for_machine(
    permissions: DashboardPermissions,
    machine_id: str,
) -> list[str]:
    return permissions["machine_visible_fields"].get(
        machine_id,
        permissions["visible_fields"],
    )


def kpi_machines_for_selection(
    permissions: DashboardPermissions,
    selection: KpiMachineSelection,
    default_machine_ids: list[str],
    available_machine_ids: list[str],
) -> list[str]:
    configured_ids = permissions["kpi_machine_ids"].get(
        selection,
        default_machine_ids,
    )
    available_ids = set(available_machine_ids)
    return list(
        dict.fromkeys(
            machine_id
            for machine_id in configured_ids
            if machine_id in available_ids
        )
    )

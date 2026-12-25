from __future__ import annotations

import csv
import hmac
import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Literal

import pandas as pd
import streamlit as st

from spinning_unit_data import (
    STATUS_OPTIONS,
    Machine,
    append_snapshot,
    build_esp32_reading,
    generate_demo_snapshot,
    load_machine_master,
    read_latest_machine_record,
    read_recent_records,
    update_machine_correction_factor,
)

APP_DIR = Path(__file__).resolve().parent
MACHINE_MASTER_PATH = APP_DIR / "machine_master.csv"
READINGS_LOG_PATH = APP_DIR / "spinning_unit_readings.csv"
ESP32_DATA_PATH = APP_DIR / "machine_data.csv"
ESP32_MACHINE_ID = "U03-001"
REFRESH_SECONDS = 15
PERMISSIONS_PATH = APP_DIR / "dashboard_permissions.json"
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
DEFAULT_PERMISSIONS = {
    "visible_fields": list(VISIBLE_FIELD_OPTIONS),
    "visible_controls": [
        "Unit filter",
        "Section filter",
        "Machine status filter",
        "Machine filter",
    ],
}


def load_permissions() -> dict[str, list[str]]:
    if not PERMISSIONS_PATH.exists():
        return DEFAULT_PERMISSIONS.copy()
    try:
        data = json.loads(PERMISSIONS_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return DEFAULT_PERMISSIONS.copy()

    visible_fields = [
        field
        for field in data.get("visible_fields", [])
        if field in VISIBLE_FIELD_OPTIONS
    ]
    visible_controls = [
        control
        for control in data.get("visible_controls", [])
        if control in VISIBLE_CONTROL_OPTIONS
    ]
    return {
        "visible_fields": visible_fields,
        "visible_controls": visible_controls,
    }


def save_permissions(permissions: dict[str, list[str]]) -> None:
    PERMISSIONS_PATH.write_text(
        json.dumps(permissions, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
LOG_INTERVALS = {
    "1 minute": 60,
    "5 minutes": 300,
    "15 minutes": 900,
}
STATUS_COLORS: dict[str, Literal["green", "gray", "red", "orange", "blue"]] = {
    "In Production": "green",
    "Stop": "gray",
    "Elec Fault": "red",
    "Mech Fault": "red",
    "Preventive Maint": "orange",
    "Off Line": "gray",
    "Count Change Stop": "blue",
}
MACHINE_STATUS_FILTER_OPTIONS = (*STATUS_OPTIONS, "Closed")

st.set_page_config(
    page_title="FEROZE 1888 Mills | Spinning Unit Hub",
    page_icon=":material/settings:",
    layout="wide",
)

st.session_state.setdefault("dashboard_authenticated", False)
st.session_state.setdefault("dashboard_role", "viewer")

if not st.session_state["dashboard_authenticated"]:
    st.title("FEROZE 1888 Mills")
    st.subheader("Spinning Unit Hub")

    with st.container(border=True):
        login_password = st.text_input(
            "Password",
            type="password",
            key="dashboard_login_password",
        )
        login_submitted = st.button(
            "Log in",
            icon=":material/login:",
            type="primary",
            width="stretch",
        )

    if login_submitted:
        try:
            admin_password = str(st.secrets["admin_password"])
        except (KeyError, FileNotFoundError):
            admin_password = ""
        try:
            viewer_password = str(st.secrets["viewer_password"])
        except (KeyError, FileNotFoundError):
            viewer_password = ""

        if admin_password and hmac.compare_digest(login_password, admin_password):
            st.session_state["dashboard_authenticated"] = True
            st.session_state["dashboard_role"] = "admin"
            st.session_state["is_admin"] = True
            st.rerun()
        elif viewer_password and hmac.compare_digest(login_password, viewer_password):
            st.session_state["dashboard_authenticated"] = True
            st.session_state["dashboard_role"] = "viewer"
            st.session_state["is_admin"] = False
            st.rerun()
        else:
            st.error("Incorrect password.")
    st.stop()

try:
    MACHINES = load_machine_master(MACHINE_MASTER_PATH)
except (OSError, ValueError, csv.Error) as exc:
    st.error(f"Could not load the machine roster: {exc}")
    st.stop()
MACHINES_BY_ID: dict[str, Machine] = {
    machine.machine_id: machine for machine in MACHINES
}
if ESP32_MACHINE_ID not in MACHINES_BY_ID:
    st.error(
        f"ESP32 machine {ESP32_MACHINE_ID!r} is missing from the machine roster."
    )
    st.stop()

st.html(
    """
    <style>
    .st-key-dashboard-title-right {
        text-align: right;
    }
    .st-key-dashboard-title-right h2,
    .st-key-dashboard-title-right h3,
    .st-key-dashboard-title-right p {
        text-align: right;
        margin-block: 0;
    }
    .st-key-dashboard-title-right h2 {
        white-space: nowrap;
        margin-bottom: 4px;
    }
    .st-key-dashboard-title-right p {
        display: block;
        line-height: 1.25;
        margin-top: 2px;
        margin-bottom: 0;
    }
    [class*="st-key-status-left-"] {
        border-right: 2px solid #4b5563;
        padding-right: 16px;
        height: 100%;
    }
    </style>
    """
)
title_column, details_column = st.columns([2, 1], gap="large")
with title_column:
    st.title("FEROZE 1888 Mills")
with details_column:
    with st.container(
        horizontal_alignment="right",
        gap="xxsmall",
        key="dashboard-title-right",
    ):
        st.header("Spinning Unit Hub")
        st.markdown(
            "Machine Monitoring System  \nDesigned by M. Rashid Khan PE Hub",
            text_alignment="right",
            width="stretch",
        )

with st.sidebar:
    if st.button("Log out", icon=":material/logout:", width="stretch"):
        st.session_state["dashboard_authenticated"] = False
        st.session_state["dashboard_role"] = "viewer"
        st.session_state["is_admin"] = False
        st.rerun()
    st.header("Machine filters")
    units = sorted({machine.unit for machine in MACHINES})
    permissions = load_permissions()
    visible_controls = permissions["visible_controls"]
    st.session_state.setdefault("is_admin", False)

    with st.expander("Administration", expanded=st.session_state["is_admin"]):
        if not st.session_state["is_admin"]:
            admin_password = st.text_input(
                "Admin password",
                type="password",
                key="admin_password",
            )
            if st.button("Unlock", icon=":material/lock_open:", width="stretch"):
                try:
                    configured_password = str(st.secrets["admin_password"])
                except (KeyError, FileNotFoundError):
                    st.error("Admin password is not configured.")
                    configured_password = ""
                if configured_password and hmac.compare_digest(
                    admin_password,
                    configured_password,
                ):
                    st.session_state["is_admin"] = True
                    st.success("Admin access unlocked.")
                    st.rerun()
                else:
                    st.error("Incorrect admin password.")
        else:
            st.success("Admin access active")
            if st.button("Lock dashboard", icon=":material/lock:", width="stretch"):
                st.session_state["is_admin"] = False
                st.rerun()

            selected_visible_fields = st.pills(
                "Visible data fields",
                VISIBLE_FIELD_OPTIONS,
                selection_mode="multi",
                default=permissions["visible_fields"],
                key="visible_data_fields",
            )
            selected_visible_controls = st.pills(
                "Visible options",
                VISIBLE_CONTROL_OPTIONS,
                selection_mode="multi",
                default=visible_controls,
                key="visible_dashboard_controls",
            )
            if st.button("Save dashboard options", icon=":material/save:", width="stretch"):
                save_permissions(
                    {
                        "visible_fields": list(selected_visible_fields),
                        "visible_controls": list(selected_visible_controls),
                    }
                )
                st.success("Dashboard options saved.")
                st.rerun()

            st.divider()
            st.subheader("Correction factor")
            correction_machine_name = st.selectbox(
                "Machine",
                [machine.machine_name for machine in MACHINES],
                key="correction_machine",
            )
            correction_machine = next(
                machine
                for machine in MACHINES
                if machine.machine_name == correction_machine_name
            )
            new_correction_factor = st.number_input(
                "New correction factor",
                min_value=0.0,
                value=float(correction_machine.correction_factor),
                step=0.05,
                format="%.2f",
                key="correction_factor_value",
            )
            if st.button(
                "Update correction factor",
                icon=":material/save:",
                width="stretch",
            ):
                try:
                    update_machine_correction_factor(
                        MACHINE_MASTER_PATH,
                        correction_machine.machine_id,
                        float(new_correction_factor),
                    )
                except (OSError, ValueError) as exc:
                    st.error(str(exc))
                else:
                    st.success(
                        f"{correction_machine.machine_name} updated to "
                        f"{float(new_correction_factor):.2f}."
                    )
                    st.rerun()

    if "Unit filter" in visible_controls:
        selected_units = st.multiselect(
            "Unit",
            units,
            default=[],
            placeholder="All units",
        )
    else:
        selected_units = []
    matching_units = [
        machine for machine in MACHINES
        if not selected_units or machine.unit in selected_units
    ]
    sections = sorted({machine.section for machine in matching_units})
    if "Section filter" in visible_controls:
        selected_sections = st.multiselect(
            "Section",
            sections,
            default=[],
            placeholder="All sections",
        )
    else:
        selected_sections = []
    if "Machine status filter" in visible_controls:
        selected_statuses = st.multiselect(
            "Machine status",
            MACHINE_STATUS_FILTER_OPTIONS,
            default=[],
            placeholder="All statuses",
        )
    else:
        selected_statuses = []
    machine_names = sorted({
        machine.machine_name
        for machine in matching_units
        if not selected_sections or machine.section in selected_sections
    })
    if "Machine filter" in visible_controls:
        selected_machines = st.multiselect(
            "Machine",
            machine_names,
            default=[],
            placeholder="All machines",
        )
    else:
        selected_machines = []

    if (
        "Automatic logging" in visible_controls
        or "Record current snapshot" in visible_controls
    ):
        st.divider()
        st.subheader("Recording")
    if "Automatic logging" in visible_controls:
        auto_log_enabled = st.toggle(
            "Automatically log dashboard readings",
            value=False,
            help="When enabled, one row per machine is appended at the selected interval.",
        )
        if auto_log_enabled:
            interval_label = st.selectbox(
                "Automatic logging interval",
                list(LOG_INTERVALS),
                index=1,
            )
            interval_seconds = LOG_INTERVALS[interval_label]
        else:
            interval_seconds = LOG_INTERVALS["5 minutes"]
    else:
        auto_log_enabled = False
        interval_seconds = LOG_INTERVALS["5 minutes"]
    st.caption(f"Machine roster: {len(MACHINES)} machines")


@st.cache_data(ttl="1m", max_entries=16)
def load_recent_log(path: str, size: int, modified_ns: int) -> list[dict[str, str]]:
    del size, modified_ns
    return read_recent_records(Path(path), limit=100)


@st.cache_data(ttl=f"{REFRESH_SECONDS}s", max_entries=8)
def load_latest_esp32_record(
    path: str,
    size: int,
    modified_ns: int,
    machine_id: str,
) -> dict[str, str] | None:
    del size, modified_ns
    return read_latest_machine_record(Path(path), machine_id)


@st.fragment(run_every=f"{REFRESH_SECONDS}s")
def render_live_dashboard(
    unit_filters: list[str],
    section_filters: list[str],
    status_filters: list[str],
    machine_filters: list[str],
    should_auto_log: bool,
    auto_log_interval_seconds: int,
    visible_fields: list[str],
    visible_controls: list[str],
) -> None:
    sample_time = datetime.now().astimezone()
    readings = generate_demo_snapshot(MACHINES, generated_at=sample_time)
    live_machine = MACHINES_BY_ID[ESP32_MACHINE_ID]
    try:
        if ESP32_DATA_PATH.exists():
            esp32_stat = ESP32_DATA_PATH.stat()
            esp32_record = load_latest_esp32_record(
                str(ESP32_DATA_PATH),
                esp32_stat.st_size,
                esp32_stat.st_mtime_ns,
                ESP32_MACHINE_ID,
            )
        else:
            esp32_record = None
        esp32_reading = build_esp32_reading(live_machine, esp32_record)
    except (OSError, csv.Error, ValueError) as exc:
        st.error(f"Could not read ESP32 data from {ESP32_DATA_PATH.name}: {exc}")
        esp32_reading = build_esp32_reading(live_machine, None)

    readings = [
        esp32_reading if reading["Machine ID"] == ESP32_MACHINE_ID else reading
        for reading in readings
    ]

    with st.container(horizontal=True, vertical_alignment="center"):
        st.caption(
            f"Dashboard refreshed at {sample_time.strftime('%Y-%m-%d %H:%M:%S %Z')} "
            f"· refreshes every {REFRESH_SECONDS} seconds"
        )
        record_now = (
            st.button(
                "Record current snapshot",
                icon=":material/save:",
                key="record_current_snapshot",
            )
            if "Record current snapshot" in visible_controls
            else False
        )

    last_logged_at = st.session_state.get("last_logged_at")
    interval_elapsed = (
        not isinstance(last_logged_at, datetime)
        or (sample_time - last_logged_at).total_seconds()
        >= auto_log_interval_seconds
    )
    if record_now or (should_auto_log and interval_elapsed):
        try:
            row_count = append_snapshot(READINGS_LOG_PATH, readings)
        except OSError as exc:
            st.error(f"Could not write the reading log: {exc}")
        else:
            st.session_state["last_logged_at"] = sample_time
            if record_now:
                st.success(
                    f"Recorded {row_count} machine readings in "
                    f"{READINGS_LOG_PATH.name}."
                )
            else:
                st.caption(
                    f"Automatic snapshot logged to {READINGS_LOG_PATH.name}."
                )

    machine_status_filters = [
        status for status in status_filters if status != "Closed"
    ]
    show_status_fields = "Closed" not in status_filters
    filtered_readings = [
        reading
        for reading in readings
        if (not unit_filters or reading["Unit"] in unit_filters)
        and (
            not section_filters
            or reading["Section"] in section_filters
        )
        and (
            not machine_status_filters
            or reading["Machine Status"] in machine_status_filters
        )
        and (
            not machine_filters
            or reading["Machine Name"] in machine_filters
        )
    ]

    if not filtered_readings:
        st.info("No machines match the selected filters.")
        return

    status_counts = {
        status: sum(reading["Machine Status"] == status for reading in filtered_readings)
        for status in STATUS_OPTIONS
    }
    running_count = status_counts["In Production"]
    stopped_count = sum(
        status_counts[status]
        for status in ("Stop", "Off Line")
    )
    fault_count = sum(
        status_counts[status]
        for status in ("Elec Fault", "Mech Fault")
    )

    if show_status_fields:
        with st.container(horizontal=True):
            st.metric("Machines shown", len(filtered_readings), border=True)
            st.metric("In production", running_count, border=True)
            st.metric("Stopped / off line", stopped_count, border=True)
            st.metric("Electrical / mechanical faults", fault_count, border=True)

    ring_frame_readings = [
        reading
        for reading in filtered_readings
        if MACHINES_BY_ID[str(reading["Machine ID"])].section
        in {"Ring", "Ring Multi"}
    ]
    production_values = [
        float(reading["Production kg"])
        for reading in ring_frame_readings
        if isinstance(reading["Production kg"], (int, float))
    ]
    efficiency_values = [
        float(reading["Efficiency %"])
        for reading in filtered_readings
        if isinstance(reading["Efficiency %"], (int, float))
    ]
    if production_values or efficiency_values:
        with st.container(horizontal=True):
            if production_values:
                st.metric(
                    "Calculated production",
                    f"{sum(production_values):,.2f} kg",
                    border=True,
                )
            if efficiency_values:
                st.metric(
                    "Average efficiency",
                    f"{sum(efficiency_values) / len(efficiency_values):.2f}%",
                    border=True,
                )

    grouped_readings: dict[str, dict[str, list[dict[str, object]]]] = {}
    for reading in filtered_readings:
        machine = MACHINES_BY_ID[str(reading["Machine ID"])]
        grouped_readings.setdefault(machine.unit, {}).setdefault(
            machine.section, []
        ).append(reading)

    section_status_titles = {
        "Blow Room": "Blow room status",
        "Carding": "Card Status",
        "Drawing": "Drawing Status",
        "Combing": "Combing Status",
        "Simplex": "Simplex Status",
        "Ring": "Ring Status",
        "Ring Multi": "Ring Multi Status",
        "Cone Winding": "Cone Winding Status",
    }
    if show_status_fields:
        for unit, sections_in_unit in grouped_readings.items():
            for section, section_readings in sections_in_unit.items():
                st.subheader(
                    section_status_titles.get(section, f"{section} Status")
                )
                left_count = (len(section_readings) + 1) // 2
                left_readings = section_readings[:left_count]
                right_readings = section_readings[left_count:]
                left_column, right_column = st.columns(2, gap="medium")
                with left_column:
                    with st.container(key=f"status-left-{unit}-{section}"):
                        for reading in left_readings:
                            status = str(reading["Machine Status"])
                            with st.container(
                                horizontal=True,
                                vertical_alignment="center",
                                gap="small",
                            ):
                                st.markdown(
                                    f"**{reading['Machine Name']}**",
                                    wrap=False,
                                    width="stretch",
                                )
                                st.badge(
                                    status,
                                    color=STATUS_COLORS[status],
                                    width="content",
                                )
                with right_column:
                    for reading in right_readings:
                        status = str(reading["Machine Status"])
                        with st.container(
                            horizontal=True,
                            vertical_alignment="center",
                            gap="small",
                        ):
                            st.markdown(
                                f"**{reading['Machine Name']}**",
                                wrap=False,
                                width="stretch",
                            )
                            st.badge(
                                status,
                                color=STATUS_COLORS[status],
                                width="content",
                            )

    for unit, sections_in_unit in grouped_readings.items():
        st.header(unit)
        for section, section_readings in sections_in_unit.items():
            st.subheader(section)
            with st.grid("auto", min_column_width=300, gap="small"):
                for reading in section_readings:
                    machine = MACHINES_BY_ID[str(reading["Machine ID"])]
                    with st.container(
                        border=True,
                        key=f"machine-{machine.machine_id}",
                    ):
                        status = str(reading["Machine Status"])
                        with st.container(
                            horizontal=True,
                            horizontal_alignment="distribute",
                            vertical_alignment="center",
                            wrap=False,
                        ):
                            st.markdown(
                                f"**{machine.machine_name}**",
                                wrap=False,
                                width="stretch",
                            )
                            if show_status_fields:
                                st.badge(
                                    f"**Machine Status: {status}**",
                                    color=STATUS_COLORS[status],
                                    width="content",
                                )

                        if reading["Data Source"] == "ESP32":
                            timestamp = str(reading["Timestamp"])
                            if timestamp:
                                age = reading["Data Age Seconds"]
                                st.caption(
                                    f"ESP32 · last packet {timestamp} "
                                    f"({float(age):.0f}s ago)"
                                )
                            else:
                                st.caption("ESP32 · waiting for the first reading")
                            esp32_status = str(reading["ESP32 Status"])
                            if (
                                show_status_fields
                                and esp32_status
                                and esp32_status != reading["Machine Status"]
                                and esp32_status != "No data received"
                            ):
                                st.caption(f"ESP32 status: {esp32_status}")
                            active_reasons = str(reading["Active Reasons"])
                            if active_reasons:
                                st.caption(f"Active reasons: {active_reasons}")

                        metric_items = [
                            ("KW/h", "KW/h", 1),
                            ("Vibration 1", "Vibration 1", 2),
                            ("Vibration 2", "Vibration 2", 2),
                            ("Temp 2", "Temp 2", 1),
                            ("Temp 1", "Temp 1", 1),
                            ("Run Hours", "Run Hours", 1),
                            ("Production kg", "Production kg", 2),
                            ("Efficiency", "Efficiency %", 2),
                            ("Correction Factor", "Correction Factor", 2),
                        ]
                        if machine.has_rpm_speed:
                            metric_items.insert(0, ("RPM/Speed", "RPM/Speed", 0))
                        metric_items = [
                            item
                            for item in metric_items
                            if item[0] in visible_fields
                        ]

                        for start in range(0, len(metric_items), 3):
                            row_items = metric_items[start : start + 3]
                            metric_columns = st.columns(len(row_items))
                            for column, (label, field, precision) in zip(
                                metric_columns, row_items
                            ):
                                value = reading[field]
                                if value == "" or value is None:
                                    display_value = "—"
                                elif isinstance(value, (int, float)):
                                    display_value = f"{value:.{precision}f}"
                                else:
                                    display_value = str(value)
                                if label == "Efficiency":
                                    display_value = f"{display_value}%"
                                column.metric(label, display_value)

    if "Recorded readings log" in visible_controls:
        log_expander = st.expander("Recent recorded readings", on_change="rerun")
        if log_expander.open:
            if READINGS_LOG_PATH.exists():
                log_stat = READINGS_LOG_PATH.stat()
                recent_records = load_recent_log(
                    str(READINGS_LOG_PATH),
                    log_stat.st_size,
                    log_stat.st_mtime_ns,
                )
                if recent_records:
                    st.dataframe(
                        pd.DataFrame(recent_records),
                        hide_index=True,
                        alt="Most recent recorded machine readings",
                    )
                else:
                    st.info("The CSV log does not contain any reading rows yet.")
            else:
                st.info(
                    "No readings have been recorded yet. Use Record current snapshot "
                    "or enable automatic logging."
                )

    if READINGS_LOG_PATH.exists():
        st.caption(
            f"Recorded data is saved locally in {READINGS_LOG_PATH.name}. "
            "The pilot machine is marked ESP32; other machines are marked SIMULATED."
        )
    elif not should_auto_log:
        st.caption(
            "Automatic logging is off. Record a snapshot to create the local CSV log."
        )


render_live_dashboard(
    selected_units,
    selected_sections,
    selected_statuses,
    selected_machines,
    auto_log_enabled,
    interval_seconds,
    permissions["visible_fields"],
    visible_controls,
)

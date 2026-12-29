# FEROZE 1888 Mills DIGITAL SPINNING

## Login

The public dashboard requires a password before any machine data is displayed.
Configure these values in Streamlit Community Cloud secrets:

```toml
admin_password = "your-admin-password"
viewer_password = "your-viewer-password"
```

The admin password unlocks the dashboard as an administrator. The viewer
password provides normal dashboard access with the options selected in the
Administration panel.

## Run the dashboard

From this project folder in PowerShell:

```powershell
py -3 -m pip install -r requirements.txt
py -3 -m streamlit run .\spinning_unit_dashboard.py
```

The machine roster is stored in `machine_master.csv` and can be edited without
changing the dashboard code. It currently contains the 70 machines listed in
the supplied workbook, including the workbook's per-machine RPM/Speed field.

The machine roster now includes a `correction_factor` column. Set each machine's
approved factor in this column; the initial value is `1.0`. The dashboard
uses the default per-machine production formula:

- Production (kg) = `rpm * run_hours * correction_factor`

After unlocking Administration with the admin password, choose a machine and
save its production formula. Formulas are stored in the machine roster and
support the variables `rpm`, `run_hours`, and `correction_factor`, numeric
constants, parentheses, and the arithmetic operators `+`, `-`, `*`, `/`, `//`,
`%`, and `**`. The same formula is used for demo and ESP32 readings.

In Administration, use the **Machine** tab under visible data fields to set
machine-specific fields. Machines inherit the default field selection until
you save an override; **Use default fields** removes that override.

The **Summary KPI machines** controls let an admin choose separate machine
sets for Calculated production and Average efficiency. By default, production
includes Ring and Ring Multi machines, while efficiency includes all machines.
KPI selections are still limited by the active dashboard filters.

- Efficiency (%) = Run Hours ÷ 8 × 100 (capped at 100%)
- The "Calculated production" KPI defaults to Ring and Ring Multi machines;
  admins can select a different machine set.

## Demo readings and logs

The dashboard currently generates simulated readings every 15 seconds. These
are explicitly marked as demo data and are not connected to a PLC or sensors.
Selecting `Closed` in the Machine status filter hides the status summaries and
per-machine status badges without filtering out machine cards. The ESP32 input
currently has no field that identifies a machine as closed.
Use **Record current snapshot** to append one reading per machine to
`spinning_unit_readings.csv`, or enable automatic logging in the sidebar and
choose an interval. Automatic logging is off by default. The log includes the
machine-status categories and condition-monitoring fields.

When PLC details are available, replace the demo snapshot source in
`spinning_unit_data.py` with the approved read-only PLC integration. No machine
protection limits or control actions are implemented by this dashboard.

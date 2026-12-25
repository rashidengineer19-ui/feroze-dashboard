
import time
import random
import csv
from datetime import datetime
from pathlib import Path

# File locations
folder = Path(__file__).resolve().parent

readings_file = folder / "machine_readings.csv"
alarms_file = folder / "alarm_history.csv"

# Actual Unit-I machine master list
# Machine ID: Actual Machine Name

machines = {
    "RF-001": "Ring Frame K45",
    "RF-002": "Ring Frame K45",
    "RF-003": "Ring Frame K45",
    "RF-004": "Ring Frame K45",
    "RF-005": "Ring Frame K45",
    "RF-006": "Ring Frame K45",
    "RF-007": "Ring Frame G33",
    "RF-008": "Ring Frame G34",
    "RF-009": "Ring Frame G35",
    "RF-010": "Ring Frame G36",
    "RF-011": "Ring Frame G37",
    "RF-012": "Ring Frame G38",
    "RF-013": "Ring Frame G39",
    "RF-014": "Ring Frame G40",

    "CW-001": "Cone winding 21C",
    "CW-002": "Cone winding 21C",
    "CW-003": "Cone winding 21C",
    "CW-004": "Cone winding 21C",
    "CW-005": "Cone winding 21C",
    "CW-006": "Cone winding 21C",
    "CW-007": "Cone winding 21C",
    "CW-008": "Cone winding 21C",

    "CD-01": "Carding C-60",
    "CD-02": "Carding C-60",
    "CD-03": "Carding C-60",
    "CD-04": "Carding C-60",
    "CD-05": "Carding C-60",
    "CD-06": "Carding C-60",
    "CD-07": "Carding C-60",
    "CD-08": "Carding C-60",
    "CD-09": "Carding C-60",
    "CD-10": "Carding C-60",
    "CD-11": "Carding C-60",
    "CD-12": "Carding C-60",

    "DR-01": "Draw Frame",
    "DR-02": "Draw Frame",
    "DR-03": "Draw Frame",
    "DR-04": "Draw Frame",
    "DR-05": "Draw Frame",
    "DR-06": "Draw Frame",
    "DR-07": "Draw Frame",
    "DR-08": "Draw Frame",
    "DR-09": "Draw Frame",
    "DR-10": "Draw Frame",

    "SP-001": "Simplex",
    "SP-002": "Simplex",
    "SP-003": "Simplex",
    "SP-004": "Simplex",
    "SP-005": "Simplex",
    "SP-006": "Simplex",
    "SP-007": "Simplex",
    "SP-008": "Simplex",

    "BR-001": "Uni Flock A-11",
    "BR-002": "Multi Mixture",
    "BR-003": "A-79",
    "BR-004": "B-11",
    "BR-005": "Jossi vision shield",
    "BR-006": "Uni Control"
}

# Demonstration alarm limits only.
# These are NOT approved machine protection settings.
TEMP_LIMIT = 70
VIBRATION_LIMIT = 4.5

reading_fields = [
    "Date",
    "Time",
    "Machine_ID",
    "Machine_Name",
    "Machine",
    "Temperature_C",
    "Vibration_mm_s",
    "RPM",
    "Status",
    "Alarm"
]

alarm_fields = reading_fields.copy()

# Track previous alarm state of each machine
previous_alarm = {
    machine_id: "Normal" for machine_id in machines
}

# Check whether files already contain data
readings_exist = (
    readings_file.exists()
    and readings_file.stat().st_size > 0
)

alarms_exist = (
    alarms_file.exists()
    and alarms_file.stat().st_size > 0
)

print("UNIT-I MACHINE MONITORING SYSTEM")
print("--------------------------------------")
print(f"Total registered machines: {len(machines)}")
print("Sensor readings: SIMULATED")
print("Machine RPM: Awaiting PLC data")
print("--------------------------------------")

with open(readings_file, "a", newline="") as rf, \
     open(alarms_file, "a", newline="") as af:

    reading_writer = csv.DictWriter(
        rf, fieldnames=reading_fields
    )

    alarm_writer = csv.DictWriter(
        af, fieldnames=alarm_fields
    )

    if not readings_exist:
        reading_writer.writeheader()

    if not alarms_exist:
        alarm_writer.writeheader()

    try:
        while True:

            for machine_id, machine_name in machines.items():

                # Demonstration sensor values only
                temperature = round(
                    random.uniform(35, 85), 1
                )

                vibration = round(
                    random.uniform(1.0, 5.0), 2
                )

                status = random.choices(
                    ["Running", "Stopped"],
                    weights=[95, 5]
                )[0]

                # RPM is blank until actual PLC data
                rpm = ""

                alarms = []

                if temperature >= TEMP_LIMIT:
                    alarms.append("HIGH TEMPERATURE")

                if vibration >= VIBRATION_LIMIT:
                    alarms.append("HIGH VIBRATION")

                current_alarm = (
                    " | ".join(alarms)
                    if alarms else "Normal"
                )

                now = datetime.now()

                record = {
                    "Date": now.strftime("%Y-%m-%d"),
                    "Time": now.strftime("%H:%M:%S"),
                    "Machine_ID": machine_id,
                    "Machine_Name": machine_name,
                    "Machine": f"{machine_id} - {machine_name}",
                    "Temperature_C": temperature,
                    "Vibration_mm_s": vibration,
                    "RPM": rpm,
                    "Status": status,
                    "Alarm": current_alarm
                }

                # Save every machine reading
                reading_writer.writerow(record)
                rf.flush()

                # Save new alarm events only
                if (
                    current_alarm != "Normal"
                    and current_alarm != previous_alarm[machine_id]
                ):

                    alarm_writer.writerow(record)
                    af.flush()

                    print(
                        f"NEW ALARM: {machine_id} - "
                        f"{machine_name} | {current_alarm}"
                    )

                previous_alarm[machine_id] = current_alarm

                print(
                    f"{machine_id} - {machine_name} | "
                    f"Temp: {temperature} C | "
                    f"Vibration: {vibration} mm/s | "
                    f"RPM: Awaiting PLC | "
                    f"Status: {status} | "
                    f"Alarm: {current_alarm}"
                )

            print("--------------------------------------")
            print("Unit-I monitoring cycle completed.")
            time.sleep(2)

    except KeyboardInterrupt:
        print("\nMonitoring stopped.")

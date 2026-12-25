
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import csv
import os
from datetime import datetime

PC_IP = "0.0.0.0"
PORT = 8000

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CSV_FILE = os.path.join(BASE_DIR, "machine_data.csv")

MACHINE_ID = "U03-001"

CSV_COLUMNS = [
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
    "Active_Reasons"
]


class ESP32Handler(BaseHTTPRequestHandler):

    def do_POST(self):

        if self.path != "/machine-data":
            self.send_response(404)
            self.end_headers()
            return

        try:
            content_length = int(self.headers["Content-Length"])
            body = self.rfile.read(content_length)
            data = json.loads(body.decode("utf-8"))

            if not isinstance(data, dict):
                raise ValueError("JSON must contain an object")

            if data.get("machine_id") != MACHINE_ID:
                raise ValueError("Unexpected machine ID")

            timestamp = datetime.now().strftime(
                "%Y-%m-%d %H:%M:%S"
            )

            record = {
                "Timestamp": timestamp,
                "Machine_ID": data.get("machine_id", ""),
                "Device_ID": data.get("device_id", ""),
                "Production": data.get("production", ""),
                "Electrical_Fault": data.get("electrical_fault", ""),
                "Mechanical_Fault": data.get("mechanical_fault", ""),
                "Preventive_Maintenance": data.get(
                    "preventive_maintenance", ""
                ),
                "Laydown_Change": data.get("laydown_change", ""),
                "Running_Hours": data.get("running_hours", ""),
                "Status": data.get("status", ""),
                "Active_Reasons": data.get("active_reasons", "")
            }

            file_exists = (
                os.path.exists(CSV_FILE)
                and os.path.getsize(CSV_FILE) > 0
            )

            with open(
                CSV_FILE,
                "a",
                newline="",
                encoding="utf-8-sig"
            ) as csvfile:

                writer = csv.DictWriter(
                    csvfile,
                    fieldnames=CSV_COLUMNS
                )

                if not file_exists:
                    writer.writeheader()

                writer.writerow(record)

            print("\n========== ESP32 LIVE DATA ==========")
            print("Received:", timestamp)
            print(json.dumps(data, indent=4))
            print("CSV record saved successfully.")
            print("File:", CSV_FILE)
            print("=====================================")

            response = {
                "success": True,
                "message": "Data received and saved",
                "machine_id": MACHINE_ID
            }

            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(response).encode("utf-8"))

        except Exception as error:

            print("Receiver error:", error)

            self.send_response(400)
            self.end_headers()
            self.wfile.write(b"Invalid data")


print("ESP32 Machine Monitoring Receiver")
print("Pilot Machine:", MACHINE_ID)
print("Listening on port:", PORT)
print("CSV storage:", CSV_FILE)
print("Waiting for ESP32 data...")

server = HTTPServer((PC_IP, PORT), ESP32Handler)

try:
    server.serve_forever()
except KeyboardInterrupt:
    print("\nReceiver stopped.")
    server.server_close()

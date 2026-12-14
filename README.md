# Smart Agriculture Advisor Using AI + IoT

**Modular, Scalable Smart Farming Monitoring, Alerting & AI Advisory Platform**

> **System Scope:** This is an **advisory and monitoring platform**. It does **not** perform automatic irrigation, pump actuation, or valve control.

---

## 1. Project Overview

**Smart Agriculture Advisor Using AI + IoT** collects real-time soil and ambient environmental telemetry from a **NodeMCU V3 (ESP8266)** hardware node (or a hardware-free simulation engine for offline demonstration), stores time-series data in **SQLite** via **SQLAlchemy**, provides live monitoring, configurable alerts (RGB LED + 3V active buzzer), historical **Chart.js** analytics, and delivers **Random Forest** crop recommendations with strict data-provenance guarantees.

---

## 2. System Architecture

```mermaid
flowchart LR
    MCU["NodeMCU V3 ESP8266 (ESP32_01)\nResistive Soil (A0) | DHT11 (D2) | FC-37 (D5)"] -->|"POST /api/sensor-data\n(JSON + X-Device-Token)"| API["Flask Universal Pipeline\n(SensorDataService)"]
    API -->|"HTTP 201 + indicator_command\n(RGB & Buzzer Pattern)"| MCU
    SIM["SensorSimulator\n(Singleton Background Thread)"] -->|"Simulated Batch\n(Tagged SIMULATED)"| API
    API --> REG["Central Sensor Registry\n& Calibration Engine"]
    API --> ALT["AlertEngine\n(Cooldown, Mute, Sound State)"]
    API --> DB[("SQLite (WAL Mode)\nDevices | Sensors | Readings | Alerts")]
    DB --> ADV["AdvisoryService\n(Irrigation, Soil, Weather)"]
    DB --> ML["RandomForestClassifier\n(ml/crop_model.pkl)"]
    DB --> UI["12-Page Web Dashboard\n(Bootstrap 5 + Chart.js + CSV)"]
```

---

## 3. Hardware Components

- **Controller:** NodeMCU V3 (ESP8266 / ESP-12E)
- **Soil Moisture Sensor:** Resistive soil moisture sensor with comparator module (`VCC`, `GND`, `AO`, `DO`)
- **Temperature & Humidity Sensor:** DHT11 module
- **Rain / Wetness Sensor:** FC-37 rain sensing plate + MH-RD comparator module
- **Visual Alert Output (pending verification):** 4-pin RGB LED + three `220 Ω` current-limiting resistors
- **Audible Alert Output (pending verification):** `3V` active buzzer (digital ON/OFF control; verify current draw / NPN transistor driver before enabling)
- **Prototyping:** Breadboard, jumper wires, USB data cable

---

## 4. Wiring & Centralized ESP8266 Pin Mapping

### Verified Sensor Connections

| Sensor | Module Pins | NodeMCU V3 Pin | ESP8266 GPIO | Notes |
| :--- | :--- | :--- | :--- | :--- |
| **Resistive Soil Moisture** | `VCC` / `GND` / `AO` | `3V3` / `GND` / `A0` | `ADC0` | `DO` not connected. Sends raw ADC (`0–1024`) until calibrated. |
| **DHT11 Temp & Humidity** | `VCC` / `OUT` / `GND` | `3V3` / `D2` / `GND` | `GPIO4` | Ambient temperature (`°C`) and relative humidity (`%`). |
| **FC-37 Rain Sensor (MH-RD)** | `VCC` / `GND` / `DO` | `3V3` / `GND` / `D5` | `GPIO14` | `AO` not connected. Active LOW (`LOW` = Rain detected, `HIGH` = No rain). |

### Output Pin Assignment

| Output | Channel | NodeMCU V3 Pin | ESP8266 GPIO | Notes |
| :--- | :--- | :--- | :--- | :--- |
| **RGB LED (Red)** | Via `220 Ω` resistor | `D1` | `GPIO5` | Yellow (`R+G`) on rain detected |
| **RGB LED (Green)** | Via `220 Ω` resistor | `D6` | `GPIO12` | Green on dry / no rain |
| **RGB LED (Blue)** | Via `220 Ω` resistor | `D7` | `GPIO13` | Common Cathode (`GND`) |
| **3V Active Buzzer** | `(+)` to `D0`, `(-)` to `GND` | `D0` | `GPIO16` | Digital ON/OFF (`ENABLE_BUZZER = true`); verify `<= 12 mA` or use NPN driver |

See [firmware/esp8266/README.md](firmware/esp8266/README.md) for the complete electrical safety verification checklist.

---

## 5. Software Requirements & Installation

- Python 3.10+ (tested on Python 3.14)
- Arduino IDE (with **ESP8266 Boards** package) for flashing the NodeMCU V3

Install Python dependencies:

```bash
pip install -r requirements.txt
```

(Optional) Retrain the Random Forest model:

```bash
python ml/train_model.py
```

---

## 6. Running the Backend & Accessing the Dashboard

Start the Flask server (preserves existing `smart_agriculture.db` records and non-destructively synchronizes hardware metadata):

```bash
python app.py
```

Open the dashboard in a modern browser:

```text
http://127.0.0.1:5000
```

> **Note on Device ID Compatibility:** The primary NodeMCU ESP8266 retains `device_id = "ESP32_01"` in the database and API payloads so existing sensor links (`soil_moisture_01`, `temperature_01`, `humidity_01`, `rain_01`), historical readings, and tokens continue working seamlessly.

---

## 7. Firmware Upload (`firmware/esp8266/smart_agri_esp8266.ino`)

1. Open [firmware/esp8266/smart_agri_esp8266.ino](firmware/esp8266/smart_agri_esp8266.ino) in Arduino IDE.
2. Select **Tools → Board → NodeMCU 1.0 (ESP-12E Module)**.
3. Install required libraries: `ESP8266WiFi`, `ESP8266HTTPClient`, `Adafruit DHT sensor library`, `Adafruit Unified Sensor`, `ArduinoJson`.
4. Replace the placeholder configuration values locally (never commit real passwords or tokens):
   - `WIFI_SSID` / `WIFI_PASSWORD`
   - `SERVER_URL` (e.g., `http://<your-pc-lan-ip>:5000/api/sensor-data`)
   - `DEVICE_TOKEN` (from **Device Management** in the dashboard)
5. Keep `ENABLE_RGB_LED_HARDWARE = false` and `ENABLE_BUZZER_HARDWARE = false` until you have verified the RGB LED common type/pinout and 3V buzzer current/driver circuit.
6. Flash via USB data cable and monitor output at `115200` baud.

---

## 8. Soil Moisture Calibration Procedure

When `raw_dry` and `raw_wet` are `null`, the dashboard displays `--`, marks the sensor **Not calibrated**, and shows the raw ADC reading separately (never inventing moisture percentages).

To calibrate:
1. Place the resistive soil probe in **dry soil** (or dry air baseline) and note the **Raw ADC** value displayed on the dashboard (e.g., `~1024`).
2. Place the probe in **wet/saturated soil** and wait for the Raw ADC value to stabilize.
3. Open **Sensor Management** (`/sensors`) and click **Calibrate** on **Resistive Soil Moisture Sensor (`soil_moisture_01`)**.
4. Enter `raw_dry` and `raw_wet` (both normal `dry > wet` and inverted `wet > dry` curves are supported; equal values are rejected to prevent division by zero) and save.
5. Verify the dashboard immediately computes and clamps soil moisture (`0–100%`).

---

## 9. Running Tests

```bash
python -m pytest -v
```

---

## 10. Troubleshooting & Final Demonstration Procedure

### Troubleshooting
- **HTTP `401` from `POST /api/sensor-data`**: Verify `X-Device-Token` in firmware matches the token shown in **Device Management** for `ESP32_01`.
- **No hardware readings appearing**: Confirm `ESP32_01` is set to `HARDWARE` mode in **Device Management**, the PC firewall allows TCP port `5000`, and both NodeMCU and PC share the same LAN/hotspot.
- **Soil moisture shows `--` (`Not calibrated`)**: Expected until both `raw_dry` and `raw_wet` reference values are calibrated in **Sensor Management**.
- **DHT11 NaN warnings**: Check `3V3`, `GND`, and `D2` jumper continuity; DHT11 requires ~2 seconds between reads (`SEND_INTERVAL_MS = 10000` satisfies this).

### Demonstration Flow
1. Start `python app.py` and open `http://127.0.0.1:5000`.
2. Show **Overview Dashboard** KPIs, **Live Sensor Cards**, and **Hardware Status** panel.
3. Open **Device Management** (`/devices`) to confirm `ESP32_01` (NodeMCU V3 ESP8266) status and token auth.
4. Show live raw ADC (`A0`), DHT11 temperature/humidity (`D2`), and FC-37 rain detection (`D5`) updates (or use **Live Monitoring** simulation controls when demonstrating without hardware).
5. Open **Sensor Management** (`/sensors`) to demonstrate **Calibrate Soil** and alert threshold configuration.
6. Open **Historical Analytics** (`/analytics`) for Temperature, Humidity, Soil Moisture, Raw Soil ADC, and Rain history charts + CSV export.
7. Open **AI Crop Recommendation** (`/crop-recommendation`) to prefill live sensor values, optionally add soil type/season/location, and generate Random Forest crop recommendations with honest soil-moisture provenance notes.
8. Open **Alerts & Notifications** (`/alerts`) to demonstrate alert acknowledgment, buzzer mute/unmute, and sound enable/disable controls.

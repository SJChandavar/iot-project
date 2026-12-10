# Smart Agriculture Advisor Using AI + IoT

**Modular, Scalable, and Future-Expandable Smart Farming Platform**

---

## 1. Introduction

**Smart Agriculture Advisor Using AI + IoT** is a modular, locally hosted smart-farming monitoring, simulation, and decision-support platform built with Python (Flask + SQLAlchemy + SQLite), Scikit-learn (Random Forest Classifier), and a responsive HTML5/CSS3/JavaScript + Chart.js dashboard.

Unlike single-purpose dashboards hardcoded to two or three sensors, this project implements a **central Sensor Registry**, a **universal multi-sensor ingestion API**, and a **data-driven dynamic widget system** so new agricultural sensors can be integrated through configuration, registration, and ESP32 firmware support without rewriting the core application.

---

## 2. Problem Statement

Conventional academic IoT agriculture prototypes hardcode sensor pins, database columns, and dashboard cards for a fixed hardware kit. When farmers or engineering teams later add a soil pH probe, BH1750 light sensor, ultrasonic tank-level module, or NPK probe, the entire stack has to be rewritten. Additionally, many student projects silently mix simulated numbers with real sensor values or invent missing agronomic inputs.

---

## 3. Objectives

1. Support real-time and historical monitoring of soil moisture, air temperature, humidity, rain/wetness detection, and future sensors (light intensity, soil pH, NPK, water level, water flow, soil temperature, air quality).
2. Clearly distinguish **CONNECTED** physical sensors, **SIMULATED** sensors, **PLANNED** future sensors, **DISCONNECTED** sensors, and **MANUAL** user inputs.
3. Provide a hardware-free **Sensor Simulation Engine** so the entire platform runs on a local laptop before physical ESP32 hardware is wired.
4. Deliver genuine Machine Learning crop recommendations (`RandomForestClassifier`) with strict data-provenance rules.
5. Provide configurable alerts, irrigation advisories, soil/weather views, CSV export, and a Future Expansion integration wizard.

---

## 4. Features

- **12 Working Pages**: Overview Dashboard, Live Monitoring, Sensor Management, Device Management, AI Crop Recommendation, Soil Analysis, Weather Monitoring, Irrigation Advisory, Historical Analytics, Alerts & Notifications, Future Expansion, and About Project.
- **Central Sensor Registry & Dynamic Widgets**: Any newly registered sensor automatically appears as a configured widget (gauge, percentage card, temperature card, status card, numeric card) with historical trend modal and reorder controls.
- **Future Expansion Catalogue (35+ Modules across 5 Categories)**: Soil Monitoring, Weather & Environment, Water Management, Agricultural Automation, and Advanced Agriculture, complete with a 9-step Sensor Integration Wizard.
- **Thread-Safe Simulation Engine**: Singleton background worker with configurable interval, smooth bounded drift, manual value overrides, per-sensor toggles, and 24-hour historical backfill.
- **Universal ESP32 REST Pipeline**: Batch ingestion (`POST /api/sensor-data`) with `X-Device-Token` authentication, ISO-8601 timestamp validation, unit normalization, raw-to-calibrated ADC conversion, duplicate prevention, and safe unknown-sensor rejection.
- **AI Crop Recommendation**: Random Forest Classifier (`crop_model.pkl`) with sensor prefill (never inventing NPK or mm rainfall), top-3 alternatives, suitability explanations, and transparent model/dataset disclaimers.
- **Configurable Alert Engine & Hardware Indicator Logic**: Threshold alerts with duplicate cooldown suppression, SQLite alert history, RGB LED state (`Green`/`Yellow`/`Red`), and buzzer safety cooldown + mute control.

---

## 5. Technology Stack

- **Frontend**: HTML5, CSS3, JavaScript (ES6), Bootstrap 5, Chart.js, Font Awesome
- **Backend**: Python 3, Flask, Flask-CORS
- **Database**: SQLite (WAL mode) + SQLAlchemy ORM
- **Machine Learning**: Pandas, NumPy, Scikit-learn (`RandomForestClassifier`)
- **IoT Communication**: HTTP / JSON REST APIs over ESP32 Wi-Fi

---

## 6. System Architecture

```mermaid
flowchart LR
    ESP["ESP32 Hardware Nodes\n(Soil, DHT11, FC-37, Future I2C/UART)"] -->|"POST /api/sensor-data\n(JSON + X-Device-Token)"| API["Flask Universal Data Pipeline\n(SensorDataService)"]
    SIM["SensorSimulator\n(Singleton Background Thread)"] -->|"Simulated Batch\n(Tagged SIMULATED)"| API
    API --> REG["SensorRegistry & SensorManager"]
    API --> CAL["Calibration & Validation"]
    API --> ALT["AlertEngine\n(Cooldown + RGB/Buzzer State)"]
    API --> DB[("SQLite Database\nDevices | Sensors | Readings | Alerts")]
    DB --> ADV["AdvisoryService\n(Irrigation, Soil, Weather)"]
    DB --> ML["RandomForestClassifier\n(crop_model.pkl)"]
    DB --> UI["Dynamic Web Dashboard\n(12 Pages + Chart.js + CSV)"]
```

---

## 7. Hardware List (Initial Purchased Kit)

1. ESP32 DevKit
2. Capacitive Soil Moisture Sensor v1.2 (Suggested: `GPIO 34` / ADC1)
3. DHT11 Temperature and Humidity Sensor (Suggested: `GPIO 4`)
4. FC-37 Rain Sensor Module (Suggested: `GPIO 27` digital output; detects wetness, not rainfall depth)
5. Breadboard & Male-to-Female Jumper Wires
6. Buzzer (Suggested: `GPIO 25` via transistor driver if current > 12 mA)
7. 4-Pin RGB LED (Suggested: `GPIO 18` Red, `GPIO 19` Green, `GPIO 21` Blue with 220–330 Ohm resistors)
8. USB Data Cable

> **Electrical Safety**: Always power modules at **3.3V** when connecting outputs directly to ESP32 GPIOs. ESP32 pins are not 5V tolerant.

---

## 8. Software Requirements

- Python 3.10+ (tested on Python 3.14)
- `pip` package manager
- Modern web browser (Chrome, Edge, Firefox)
- Optional for hardware flashing: Arduino IDE or PlatformIO with `ArduinoJson` and `DHT sensor library`

---

## 9. Installation Steps

```bash
cd Smart_Agriculture_Advisor
pip install -r requirements.txt
```

Train (or retrain) the AI Crop Recommendation model:

```bash
python ml/train_model.py
```

---

## 10. How to Run

Start the Flask server locally:

```bash
python app.py
```

Open your browser to:

```text
http://127.0.0.1:5000
```

No physical ESP32 hardware is required to launch or demonstrate the application.

---

## 11. Simulation Instructions

1. On startup, `ESP32_01` runs in `SIMULATION` mode with `soil_moisture_01`, `temperature_01`, `humidity_01`, and `rain_01` tagged **SIMULATED**.
2. Open **Live Monitoring** (`/monitoring`) to:
   - Start / Stop the background simulation loop.
   - Change the tick interval (in seconds).
   - Trigger single steps for all sensors or an individual sensor.
   - Inject manual simulated values (e.g., set soil moisture to `18%` to verify **Critical Low Soil Moisture** alerts and Red LED / Buzzer preview).
   - Backfill 24 hours of realistic diurnal simulated data.

---

## 12. AI Model Training

- Model script: `ml/train_model.py`
- Saved artifact: `ml/crop_model.pkl`
- Inference service: `services/crop_recommendation.py`
- Features: `N`, `P`, `K`, `temperature`, `humidity`, `ph`, `rainfall`
- If `ml/dataset/Crop_recommendation.csv` is placed in `ml/dataset/`, `train_model.py` trains on that public dataset. Otherwise, it trains on a clearly labelled **synthetic development fallback** dataset and marks `scientifically_validated: False` in model metadata and UI disclaimers.

---

## 13. Database Structure

SQLite (`smart_agriculture.db`) managed via SQLAlchemy (`models.py`):

- `devices`: `device_id`, `name`, `location`, `device_type`, `status`, `operating_mode`, `firmware_version`, `auth_token`, `last_seen`, `metadata_json`
- `sensors`: `sensor_id`, `catalog_key`, `name`, `category`, `role`, `measurement_type`, `unit`, `device_id`, `interface`, `pin_config`, `configuration` (JSON thresholds/calibration/display/sim), `enabled`, `status`, `data_source`, `current_value`, `current_raw_value`, `last_updated`
- `sensor_readings`: `id`, `sensor_id`, `device_id`, `value`, `raw_value`, `text_value`, `unit`, `timestamp`, `data_source`, `quality_status`
- `alerts`: `id`, `sensor_id`, `device_id`, `alert_type`, `severity`, `message`, `value_snapshot`, `timestamp`, `acknowledged`, `acknowledged_at`
- `crop_recommendations`: `id`, `input_data`, `data_sources`, `predicted_crop`, `confidence`, `alternatives`, `model_metadata`, `timestamp`
- `system_settings`: persistent key-value JSON store for irrigation thresholds and buzzer cooldown state.

---

## 14. API Documentation

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/api/dashboard/summary` | Overview KPIs, sensors, devices, alerts, indicators, advisory |
| `GET` | `/api/sensors` | List registered sensors (supports `?category=`, `?enabled_only=`, `?device_id=`) |
| `POST` | `/api/sensors/register` | Register a new sensor or actuator in the Sensor Registry |
| `GET` | `/api/sensors/<sensor_id>` | Get single sensor details |
| `PUT` | `/api/sensors/<sensor_id>/config` | Update thresholds, calibration, pin, device, or unit |
| `POST` | `/api/sensors/<sensor_id>/enable` | Enable sensor |
| `POST` | `/api/sensors/<sensor_id>/disable` | Disable sensor |
| `GET` | `/api/sensors/<sensor_id>/history` | Retrieve sensor time-series readings |
| `POST` | `/api/sensors/reorder` | Persist dashboard widget order |
| `POST` | `/api/sensor-data` | Universal ESP32 batch ingestion (`X-Device-Token` authenticated) |
| `GET` | `/api/sensor-data/latest` | Latest reading for all enabled sensors |
| `GET` | `/api/sensor-data/history` | Filterable multi-sensor history |
| `GET` | `/api/sensor-data/export` | Download filtered readings as CSV |
| `GET` | `/api/devices` | List ESP32 devices |
| `POST` | `/api/devices/register` | Register a new ESP32 controller |
| `GET` | `/api/devices/<device_id>` | Device details and assigned sensors |
| `PUT` | `/api/devices/<device_id>/mode` | Switch `SIMULATION` / `HARDWARE` / `OFFLINE` |
| `POST` | `/api/devices/<device_id>/rotate-token` | Rotate device auth token |
| `GET` | `/api/alerts` | List alerts + hardware indicator state |
| `POST` | `/api/alerts/<id>/acknowledge` | Acknowledge an alert |
| `POST` | `/api/crop-recommendation` | Run Random Forest crop prediction |
| `GET` | `/api/crop-recommendation/prefill` | Prefill temperature/humidity/pH from active sensors |
| `GET` | `/api/simulator/status` | Simulation engine status |
| `POST` | `/api/simulator/start` / `stop` / `step` / `interval` / `override` | Control simulation engine |
| `GET` | `/api/catalog` | Future Expansion 35+ sensor catalogue |

---

## 15. ESP32 Integration Guide

See [firmware/esp32/README.md](firmware/esp32/README.md) and [firmware/esp32/smart_agri_esp32.ino](firmware/esp32/smart_agri_esp32.ino).

---

## 16. Adding a New Sensor

See [ADDING_NEW_SENSORS.md](ADDING_NEW_SENSORS.md) for the complete hardware + firmware + registration workflow.

---

## 17. Future Expansion

The **Future Expansion** page catalogues 35+ modules across Soil, Weather, Water, Automation, and Advanced Agriculture, with per-sensor technical specifications and a 9-step configuration wizard.

---

## 18. Limitations

1. **No magic auto-discovery**: New sensors require ESP32 wiring, firmware driver support, calibration, and registry setup.
2. **ML fallback dataset**: Without an external `Crop_recommendation.csv`, the model uses a synthetic development dataset and is not scientifically validated for real farm advisory.
3. **Advisory-only irrigation**: No pump or solenoid valve is actuated without physical relay hardware and safety interlocks.
4. **FC-37 & Capacitive Moisture limits**: FC-37 detects wetness (boolean), not mm of rain; capacitive soil moisture does not measure NPK or pH.

---

## 19. Testing Instructions

Run the automated `pytest` test suite:

```bash
pytest -v
```

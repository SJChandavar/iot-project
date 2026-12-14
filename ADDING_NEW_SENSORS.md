# Adding New Sensors to Smart Agriculture Advisor

This guide explains how to integrate future hardware (e.g., BH1750 light intensity sensor, Soil pH probe, Ultrasonic water level sensor, NPK sensor, or Water Flow meter) **without rewriting the backend pipeline or redesigning the frontend dashboard**.

---

## Important Reality Check

Plug-and-play hardware auto-discovery is **not** possible for arbitrary analog, I2C, UART, or RS485 agricultural probes. Adding new hardware always requires:

1. **Physical wiring** within NodeMCU ESP8266 3.3V electrical limits (note GPIO availability when `A0`, `D2`, `D5` are used).
2. **Firmware driver logic** (`firmware/esp8266/smart_agri_esp8266.ino`) to read the sensor and format its reading.
3. **Sensor registration** in the dashboard (or via `POST /api/sensors/register`) with unit, calibration, and thresholds.

Once registered and supported in firmware, the backend ingestion pipeline, SQLite storage, alert engine, historical analytics, CSV export, and dynamic dashboard widgets handle the new sensor automatically.

---

## Step-by-Step Workflow (Example: Adding a BH1750 Light Intensity Sensor)

### Step 1: Select the Sensor in Future Expansion
1. Open the **Future Expansion** page (`/future-expansion`).
2. Locate **Light Intensity Sensor BH1750** under **Weather and Environment**.
3. Click **Details** to inspect its hardware requirements (`3.3V I2C`, default address `0x23`), expected JSON format, and dashboard widget type.

### Step 2: Connect Hardware Safely to NodeMCU ESP8266 / Expansion Node
- Wire `VCC -> 3.3V`, `GND -> GND`, `SDA` and `SCL` to free 3.3V I2C GPIOs (note: on `ESP32_01`, `D2` (`GPIO4`) is occupied by DHT11, so either use a dedicated expansion node `ESP32_02`, or pass `Wire.begin(sda_pin, scl_pin)` on free pins / reassign DHT11).

### Step 3: Add Firmware Driver Support (`firmware/esp8266/smart_agri_esp8266.ino`)
Install the `BH1750` Arduino library and append its reading to the `readings` JSON array:

```cpp
#include <Wire.h>
#include <BH1750.h>

BH1750 lightMeter;
// In setup(): Wire.begin(); lightMeter.begin();

// In loop(), inside the JSON payload builder:
JsonObject rLight = readings.createNestedObject();
rLight["sensor_id"]   = "bh1750_01";
rLight["measurement"] = "light_intensity";
rLight["value"]       = lightMeter.readLightLevel();
rLight["unit"]        = "lux";
```

### Step 4: Register the Sensor via the 9-Step Wizard
1. On **Future Expansion**, click **Configure** on **Light Intensity Sensor BH1750** (or open **Sensor Integration Wizard**).
2. Enter `sensor_id = bh1750_01`.
3. Assign it to `ESP32_01` (or `ESP32_02`).
4. Select interface `I2C` and pin/bus `SDA GPIO 21 / SCL GPIO 22 (0x23)`.
5. Confirm unit `lux`, calibration `{}` (or `{"scale": 1.0, "offset": 0.0}`), and thresholds (e.g. `{"warn_low": 1500, "warn_high": 85000}`).
6. Enable widget on dashboard and save.

Notice that the sensor immediately saves with status **NOT CONFIGURED** (never falsely claiming **CONNECTED**).

### Step 5: Stream Data to `POST /api/sensor-data`
When the ESP32 posts a reading for `bh1750_01` with a valid `X-Device-Token`:

- `SensorDataService` validates the device token, timestamp, registration, and unit (`lux`).
- The sensor status automatically transitions to **CONNECTED** (`data_source: "hardware"`).
- `SensorSimulator` will not overwrite devices in `HARDWARE` mode.
- The **Overview Dashboard** and **Live Monitoring** pages automatically render a dynamic gauge/card for `bh1750_01`, enable its history chart modal, evaluate alert thresholds, and include it in **Weather Monitoring** and **CSV Export**.

---

## What Happens if an Unregistered Sensor Sends Data?

If an ESP32 sends a `sensor_id` that has not been registered yet:

- The backend does **not** silently store it as a trusted reading.
- `POST /api/sensor-data` returns the unrecognized entry inside `"unknown_sensors"` (HTTP `422` if all readings are unknown, or `207` if mixed with valid readings) instructing the administrator to register it safely first.

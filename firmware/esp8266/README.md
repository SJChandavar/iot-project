# NodeMCU V3 (ESP8266) Hardware Wiring & Firmware Guide

This directory contains the Arduino/C++ firmware (`smart_agri_esp8266.ino`) for the **NodeMCU V3 (ESP8266)** controller communicating with the Flask backend (`POST /api/sensor-data`).

> **Device ID Compatibility:** The firmware uses `DEVICE_ID = "ESP32_01"` so all existing SQLite device rows, sensor mappings, historical readings, and authentication tokens remain intact.

---

## Verified Hardware Pin Mapping

| Component | Module / Channel | NodeMCU V3 Pin | ESP8266 GPIO | Notes |
| :--- | :--- | :--- | :--- | :--- |
| **Resistive Soil Moisture** | `VCC` / `GND` / `AO` (`DO` unused) | `3V3` / `GND` / `A0` | `ADC0` | Raw 10-bit ADC (`0–1024`) |
| **DHT11 Temp & Humidity** | `VCC` / `OUT` / `GND` | `3V3` / `D2` / `GND` | `GPIO4` | Temperature (`°C`) & Humidity (`%`) |
| **FC-37 Rain Sensor (MH-RD)** | `VCC` / `GND` / `DO` (`AO` unused) | `3V3` / `GND` / `D5` | `GPIO14` | Active LOW (`LOW` = Rain detected, `HIGH` = No rain) |
| **RGB LED (Red)** | Via `220 Ω` resistor | `D1` | `GPIO5` | Common Cathode (`GND`) |
| **RGB LED (Green)** | Via `220 Ω` resistor | `D6` | `GPIO12` | Common Cathode (`GND`) |
| **RGB LED (Blue)** | Via `220 Ω` resistor | `D7` | `GPIO13` | Common Cathode (`GND`) |
| **3V Active Buzzer** | `(+)` to `D0`, `(-)` to `GND` | `D0` | `GPIO16` | Enabled (`ENABLE_BUZZER = true`). Verify `<= 12 mA` GPIO draw (or use NPN driver); brief ~100 ms chirp at power-on/reset |

## RGB LED & Active Buzzer Behavior
- **RGB LED**:
  - Dry (`rainDetected == false`): Green (`D6 = HIGH`)
  - Wet (`rainDetected == true`): Yellow (`D1 = HIGH, D6 = HIGH`)
  - Temperature does **not** control the RGB LED.
- **3V Active Buzzer (`D0`)**:
  - Normal / Dry / Muted / Sound Disabled: `OFF`
  - Rain Detected or Warning Alert: Short intermittent beeps (`150 ms` ON / `2850 ms` OFF, non-blocking)
  - Critical Alert: Repeated warning beeps (`250 ms` ON / `750 ms` OFF, non-blocking)
  - Safety burst cap (`10 s`) + cooldown (`300 s`) + Dashboard Mute/Unmute and Sound Enable/Disable controls.

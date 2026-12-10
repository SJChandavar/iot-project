# ESP32 Hardware & Firmware Integration Guide

This directory contains the reference Arduino/C++ firmware structure for connecting an **ESP32 DevKit** to the Smart Agriculture Advisor backend (`POST /api/sensor-data`).

## 1. Initial Hardware Kit & Suggested GPIO Mapping

These pins are stored as configurable defaults in the application (not universal hardcodes):

| Component | ESP32 Pin | Interface | Notes |
| :--- | :--- | :--- | :--- |
| Capacitive Soil Moisture v1.2 | `GPIO 34` | `ADC1_CH6` | Analog input-only pin (safe for Wi-Fi active; ADC2 conflicts with Wi-Fi) |
| DHT11 Temp & Humidity | `GPIO 4` | `Digital` | Requires 10 kOhm pull-up resistor to 3.3V if bare sensor |
| FC-37 Rain Sensor (DO) | `GPIO 27` | `GPIO` | Power module at **3.3V only**; DO is typically active LOW |
| Buzzer Control | `GPIO 25` | `GPIO/PWM` | Use an NPN transistor (e.g., 2N2222) + base resistor + flyback diode if drawing > 12 mA |
| RGB LED (Red) | `GPIO 18` | `PWM` | Use 220–330 Ohm current-limiting resistor |
| RGB LED (Green) | `GPIO 19` | `PWM` | Use 220–330 Ohm current-limiting resistor |
| RGB LED (Blue) | `GPIO 21` | `PWM` | Note: if adding I2C sensors on `GPIO 21 (SDA)` / `GPIO 22 (SCL)`, reassign RGB Blue pin |

## 2. Electrical Safety Checklist

1. **Never exceed 3.3V on any ESP32 GPIO pin.** The ESP32 is NOT 5V tolerant.
2. Power the Capacitive Soil Moisture sensor, DHT11, and FC-37 comparator board from the **3.3V** pin on the ESP32 DevKit.
3. If integrating future 5V sensors (e.g., HC-SR04 ultrasonic `ECHO`, YF-S201 flow pulse, MQ-135 analog out), use a voltage divider or bidirectional logic level shifter before the ESP32 GPIO.
4. For the buzzer, verify whether it is an active 3.3V piezo buzzer (<10 mA) or a higher-current magnetic buzzer; drive magnetic buzzers through a transistor stage powered from `VIN/5V`.
5. Each RGB LED channel must have a series resistor (typically 220–330 Ohm).

## 3. Switching from Simulation to Physical Hardware

1. Open **Device Management** in the web dashboard and switch `ESP32_01` from `SIMULATION` to `HARDWARE`.
2. Copy the device `auth_token` (default: `esp32-01-dev-token`).
3. Update `WIFI_SSID`, `WIFI_PASSWORD`, `SERVER_URL` (your laptop's LAN IP, e.g., `http://192.168.1.50:5000/api/sensor-data`), and `DEVICE_TOKEN` in `smart_agri_esp32.ino`.
4. Flash via USB data cable using Arduino IDE or PlatformIO.
5. Verify live readings arrive tagged as **HARDWARE** (`CONNECTED`).

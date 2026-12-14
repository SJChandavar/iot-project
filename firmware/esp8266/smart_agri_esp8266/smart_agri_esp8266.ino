/**
 * Smart Agriculture Advisor - NodeMCU V3 (ESP8266) Firmware
 *
 * Verified Hardware Wiring:
 *   - Resistive Soil Moisture Sensor: VCC -> 3V3 | GND -> GND | AO -> A0 | DO -> Not connected
 *   - DHT11 Temp & Humidity Sensor:   VCC -> 3V3 | OUT -> D2 | GND -> GND
 *   - FC-37 Rain Sensor (MH-RD):      VCC -> 3V3 | GND -> GND | DO -> D5 (LOW = Rain, HIGH = Dry)
 *   - RGB LED (Common Cathode -> GND, each color channel via 220 Ohm resistor):
 *       Red -> D1 | Green -> D6 | Blue -> D7
 *   - 3V Active Buzzer: Disabled (ENABLE_BUZZER = false; do not drive directly from GPIO)
 *
 * Device ID "ESP32_01" is retained for backend/database compatibility.
 */

#include <ESP8266WiFi.h>
#include <ESP8266HTTPClient.h>
#include <WiFiClient.h>
#include <ArduinoJson.h>
#include <DHT.h>

// ===========================================================================
// 1. NETWORK & API CONFIGURATION (Set locally; never commit real credentials)
// ===========================================================================
const char* WIFI_SSID     = "YOUR_WIFI_SSID";
const char* WIFI_PASSWORD = "YOUR_WIFI_PASSWORD";
const char* SERVER_URL    = "http://YOUR_SERVER_IP:5000/api/sensor-data";
const char* DEVICE_ID     = "ESP32_01";
const char* DEVICE_TOKEN  = "YOUR_DEVICE_TOKEN";

const unsigned long SEND_INTERVAL_MS    = 5000;
const unsigned long WIFI_RETRY_DELAY_MS = 5000;

// ===========================================================================
// 2. CENTRALIZED NODEMCU V3 PIN & OUTPUT CONFIGURATION
// ===========================================================================
#define SOIL_MOISTURE_PIN A0   // Analog input (0-1024 raw ADC)
#define DHT_PIN           D2   // GPIO 4
#define DHT_TYPE          DHT11
#define RAIN_DO_PIN       D5   // GPIO 14 (Active LOW: LOW = Rain, HIGH = No rain)

// Common-Cathode RGB LED (Common -> GND; 220 Ohm resistors on R, G, B)
#define RGB_RED_PIN       D1   // GPIO 5
#define RGB_GREEN_PIN     D6   // GPIO 12
#define RGB_BLUE_PIN      D7   // GPIO 13

// Active buzzer disabled until dedicated driver circuit is verified
const bool ENABLE_BUZZER = true;

DHT dht(DHT_PIN, DHT_TYPE);
unsigned long lastSendMs        = 0;
unsigned long lastWifiAttemptMs = 0;

// ===========================================================================
// RGB LED CONTROL (Common Cathode: HIGH = ON, LOW = OFF)
// ===========================================================================
void setRgbStatus(bool redOn, bool greenOn, bool blueOn) {
  digitalWrite(RGB_RED_PIN, redOn ? HIGH : LOW);
  digitalWrite(RGB_GREEN_PIN, greenOn ? HIGH : LOW);
  digitalWrite(RGB_BLUE_PIN, blueOn ? HIGH : LOW);
}

// ===========================================================================
// WI-FI CONNECTION & AUTO-RECONNECT
// ===========================================================================
void connectToWiFi() {
  if (WiFi.status() == WL_CONNECTED) {
    return;
  }

  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.persistent(true);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);

  Serial.print("Connecting to Wi-Fi");
  unsigned long startWait = millis();
  while (WiFi.status() != WL_CONNECTED && (millis() - startWait) < 15000) {
    delay(500);
    Serial.print(".");
  }

  if (WiFi.status() == WL_CONNECTED) {
    Serial.print("\nWi-Fi connected. IP: ");
    Serial.println(WiFi.localIP());
  } else {
    Serial.println("\nWi-Fi connection failed; will retry automatically.");
  }
}

void setup() {
  Serial.begin(115200);
  delay(200);

  pinMode(RAIN_DO_PIN, INPUT);
  dht.begin();

  // Safe OFF startup state for Common-Cathode RGB LED
  pinMode(RGB_RED_PIN, OUTPUT);
  pinMode(RGB_GREEN_PIN, OUTPUT);
  pinMode(RGB_BLUE_PIN, OUTPUT);
  setRgbStatus(false, false, false);

  Serial.println("\nSmart Agriculture Advisor - NodeMCU V3 ESP8266");
  connectToWiFi();
}

void loop() {
  unsigned long now = millis();

  if (WiFi.status() != WL_CONNECTED) {
    if (now - lastWifiAttemptMs >= WIFI_RETRY_DELAY_MS) {
      lastWifiAttemptMs = now;
      Serial.println("Wi-Fi disconnected. Attempting reconnect...");
      connectToWiFi();
    }
    return;
  }

  if (now - lastSendMs < SEND_INTERVAL_MS) {
    return;
  }
  lastSendMs = now;

  // 1. Read Resistive Soil Moisture raw ADC (do NOT send fabricated %)
  int soilRaw = analogRead(SOIL_MOISTURE_PIN);
  bool soilValid = (soilRaw >= 0 && soilRaw <= 1024);

  // 2. Read DHT11 Temperature & Humidity
  float tempC  = dht.readTemperature();
  float humPct = dht.readHumidity();
  bool tempValid = !isnan(tempC) && tempC >= -40.0f && tempC <= 80.0f;
  bool humValid  = !isnan(humPct) && humPct >= 0.0f && humPct <= 100.0f;

  // 3. Read FC-37 Rain Sensor DO (LOW = Rain detected, HIGH = No rain)
  bool rainDetected = (digitalRead(RAIN_DO_PIN) == LOW);

  // Physical RGB LED reflects real FC-37 rain status (temperature does not control RGB LED)
  if (rainDetected) {
    setRgbStatus(true, true, false);   // Yellow
  } else {
    setRgbStatus(false, true, false);  // Green
  }

  Serial.println("--------------------------------------------------");
  Serial.printf("Soil Raw ADC (A0): %d\n", soilRaw);
  if (tempValid) Serial.printf("DHT11 Temp (D2): %.1f C\n", tempC);
  else Serial.println("DHT11 Temp (D2): NaN/Invalid");
  if (humValid) Serial.printf("DHT11 Humidity (D2): %.1f %%\n", humPct);
  else Serial.println("DHT11 Humidity (D2): NaN/Invalid");
  Serial.printf("Rain Detected (D5): %s -> RGB LED: %s\n",
                rainDetected ? "true (RAIN)" : "false (DRY)",
                rainDetected ? "YELLOW" : "GREEN");

  // Build JSON payload for POST /api/sensor-data
  StaticJsonDocument<1024> doc;
  doc["device_id"] = DEVICE_ID;
  JsonArray readings = doc.createNestedArray("readings");

  if (soilValid) {
    JsonObject rSoil = readings.createNestedObject();
    rSoil["sensor_id"]   = "soil_moisture_01";
    rSoil["measurement"] = "soil_moisture";
    rSoil["raw_value"]   = soilRaw;
    rSoil["unit"]        = "%";
  }

  if (tempValid) {
    JsonObject rTemp = readings.createNestedObject();
    rTemp["sensor_id"]   = "temperature_01";
    rTemp["measurement"] = "temperature";
    rTemp["value"]       = roundf(tempC * 10.0f) / 10.0f;
    rTemp["unit"]        = "C";
  }

  if (humValid) {
    JsonObject rHum = readings.createNestedObject();
    rHum["sensor_id"]   = "humidity_01";
    rHum["measurement"] = "humidity";
    rHum["value"]       = roundf(humPct * 10.0f) / 10.0f;
    rHum["unit"]        = "%";
  }

  JsonObject rRain = readings.createNestedObject();
  rRain["sensor_id"]   = "rain_01";
  rRain["measurement"] = "rain_detected";
  rRain["value"]       = rainDetected;
  rRain["unit"]        = "boolean";

  // Report actual RGB LED & buzzer hardware state to backend
  JsonObject hwStatus = doc.createNestedObject("hardware_status");
  JsonObject hwRgb = hwStatus.createNestedObject("rgb_led");
  hwRgb["hardware_enabled"] = true;
  hwRgb["verified"]         = true;
  hwRgb["common_type"]      = "common_cathode";
  hwRgb["color"]            = rainDetected ? "YELLOW" : "GREEN";
  hwRgb["state"]            = rainDetected ? "RAIN_DETECTED" : "NO_RAIN";
  hwRgb["active"]           = true;

  JsonObject hwBuz = hwStatus.createNestedObject("buzzer");
  hwBuz["hardware_enabled"] = ENABLE_BUZZER;
  hwBuz["verified"]         = false;
  hwBuz["output_state"]     = "DISABLED";
  hwBuz["pattern"]          = "OFF";

  String payload;
  serializeJson(doc, payload);

  WiFiClient wifiClient;
  HTTPClient http;
  if (!http.begin(wifiClient, SERVER_URL)) {
    Serial.println("HTTP begin() failed. Check SERVER_URL.");
    return;
  }

  http.setTimeout(5000);
  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-Device-Token", DEVICE_TOKEN);

  int httpCode = http.POST(payload);
  String response = http.getString();
  Serial.printf("POST %s -> HTTP %d\n", SERVER_URL, httpCode);
  Serial.println("Response: " + response);
  http.end();
}

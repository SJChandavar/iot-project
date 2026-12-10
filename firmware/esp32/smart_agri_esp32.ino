/**
 * Smart Agriculture Advisor - Modular ESP32 Firmware Template
 *
 * Libraries required in Arduino IDE / PlatformIO:
 *   - WiFi (ESP32 core)
 *   - HTTPClient (ESP32 core)
 *   - ArduinoJson (v6/v7)
 *   - DHT sensor library (Adafruit)
 *
 * Electrical Safety:
 *   Power sensors at 3.3V so no ESP32 GPIO input exceeds 3.3V.
 */

#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include <DHT.h>

// ---------------------------------------------------------------------------
// Configuration (Edit for your local network)
// ---------------------------------------------------------------------------
const char* WIFI_SSID     = "YOUR_WIFI_SSID";
const char* WIFI_PASSWORD = "YOUR_WIFI_PASSWORD";
const char* SERVER_URL    = "http://192.168.1.100:5000/api/sensor-data";
const char* DEVICE_ID     = "ESP32_01";
const char* DEVICE_TOKEN  = "esp32-01-dev-token";

const unsigned long SEND_INTERVAL_MS = 10000;

// ---------------------------------------------------------------------------
// Configurable Pin Mapping (Matches initial kit profile)
// ---------------------------------------------------------------------------
#define SOIL_MOISTURE_PIN 34   // ADC1_CH6
#define DHT_PIN           4    // Digital
#define DHT_TYPE          DHT11
#define RAIN_DO_PIN       27   // FC-37 digital output (active LOW on most modules)
#define BUZZER_PIN        25
#define RGB_RED_PIN       18
#define RGB_GREEN_PIN     19
#define RGB_BLUE_PIN      21

// Calibration constants for Capacitive Soil Moisture Sensor v1.2
const int SOIL_RAW_DRY = 3200;
const int SOIL_RAW_WET = 1350;

DHT dht(DHT_PIN, DHT_TYPE);
unsigned long lastSendMs = 0;

float readSoilMoisturePercent(int& rawOut) {
  rawOut = analogRead(SOIL_MOISTURE_PIN);
  float pct = ((float)(SOIL_RAW_DRY - rawOut) / (float)(SOIL_RAW_DRY - SOIL_RAW_WET)) * 100.0f;
  if (pct < 0.0f) pct = 0.0f;
  if (pct > 100.0f) pct = 100.0f;
  return pct;
}

void setRgbLed(bool r, bool g, bool b) {
  digitalWrite(RGB_RED_PIN, r ? HIGH : LOW);
  digitalWrite(RGB_GREEN_PIN, g ? HIGH : LOW);
  digitalWrite(RGB_BLUE_PIN, b ? HIGH : LOW);
}

void setup() {
  Serial.begin(115200);
  pinMode(RAIN_DO_PIN, INPUT);
  pinMode(BUZZER_PIN, OUTPUT);
  pinMode(RGB_RED_PIN, OUTPUT);
  pinMode(RGB_GREEN_PIN, OUTPUT);
  pinMode(RGB_BLUE_PIN, OUTPUT);
  digitalWrite(BUZZER_PIN, LOW);

  dht.begin();

  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  Serial.print("Connecting to Wi-Fi");
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println("\nWi-Fi connected.");
  setRgbLed(false, true, false); // Green = normal
}

void loop() {
  unsigned long now = millis();
  if (now - lastSendMs < SEND_INTERVAL_MS) {
    return;
  }
  lastSendMs = now;

  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("Wi-Fi disconnected; skipping upload.");
    setRgbLed(true, true, false); // Yellow = warning
    return;
  }

  int soilRaw = 0;
  float soilPct = readSoilMoisturePercent(soilRaw);
  float tempC = dht.readTemperature();
  float humPct = dht.readHumidity();
  bool rainDetected = (digitalRead(RAIN_DO_PIN) == LOW);

  StaticJsonDocument<1024> doc;
  doc["device_id"] = DEVICE_ID;
  JsonArray readings = doc.createNestedArray("readings");

  // 1. Soil moisture (sending both calibrated % and raw_value)
  JsonObject rSoil = readings.createNestedObject();
  rSoil["sensor_id"] = "soil_moisture_01";
  rSoil["measurement"] = "soil_moisture";
  rSoil["value"] = roundf(soilPct * 10.0f) / 10.0f;
  rSoil["raw_value"] = soilRaw;
  rSoil["unit"] = "%";

  // 2 & 3. DHT11 Temperature & Humidity (skip if NaN)
  if (!isnan(tempC)) {
    JsonObject rTemp = readings.createNestedObject();
    rTemp["sensor_id"] = "temperature_01";
    rTemp["measurement"] = "temperature";
    rTemp["value"] = roundf(tempC * 10.0f) / 10.0f;
    rTemp["unit"] = "C";
  }
  if (!isnan(humPct)) {
    JsonObject rHum = readings.createNestedObject();
    rHum["sensor_id"] = "humidity_01";
    rHum["measurement"] = "humidity";
    rHum["value"] = roundf(humPct * 10.0f) / 10.0f;
    rHum["unit"] = "%";
  }

  // 4. FC-37 Rain detection (boolean wetness status, NOT mm rainfall)
  JsonObject rRain = readings.createNestedObject();
  rRain["sensor_id"] = "rain_01";
  rRain["measurement"] = "rain_detected";
  rRain["value"] = rainDetected;
  rRain["unit"] = "boolean";

  // Future Sensor Extension Point:
  // Example: BH1750 light sensor registered as "bh1750_01"
  // JsonObject rLight = readings.createNestedObject();
  // rLight["sensor_id"] = "bh1750_01";
  // rLight["measurement"] = "light_intensity";
  // rLight["value"] = lightMeter.readLightLevel();
  // rLight["unit"] = "lux";

  String body;
  serializeJson(doc, body);

  HTTPClient http;
  http.begin(SERVER_URL);
  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-Device-Token", DEVICE_TOKEN);

  int httpCode = http.POST(body);
  String response = http.getString();
  Serial.printf("POST /api/sensor-data -> %d: %s\n", httpCode, response.c_str());
  http.end();
}

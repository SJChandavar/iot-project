/**
 * Smart Agriculture Advisor - NodeMCU V3 (ESP8266) Firmware
 *
 * Verified Hardware Wiring:
 *   - Resistive Soil Moisture Sensor: VCC -> 3V3 | GND -> GND | AO -> A0 | DO -> Not connected
 *   - DHT11 Temp & Humidity Sensor:   VCC -> 3V3 | OUT -> D2 | GND -> GND
 *   - FC-37 Rain Sensor (MH-RD):      VCC -> 3V3 | GND -> GND | DO -> D5 (LOW = Rain, HIGH = Dry)
 *   - RGB LED (Common Cathode -> GND, each color channel via 220 Ohm resistor):
 *       Red -> D1 | Green -> D6 | Blue -> D7
 *   - 2-Pin 3V Active Buzzer (Active HIGH, verify <= 12 mA GPIO draw or use NPN driver):
 *       (+) -> D0 (GPIO16) | (-) -> GND
 *     Note: D0 briefly pulses HIGH at power-on/reset (~100 ms chirp) and avoids boot lockup.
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

// 3V Active Buzzer (Digital ON/OFF only — never tone())
#define BUZZER_PIN        D0   // GPIO 16
const bool ENABLE_BUZZER      = true;
const bool BUZZER_ACTIVE_HIGH = true;

// Non-blocking buzzer timing patterns
const unsigned long WARN_ON_MS          = 150;     // Short intermittent beep (Warning / Rain)
const unsigned long WARN_OFF_MS         = 2850;
const unsigned long CRIT_ON_MS          = 250;     // Repeated warning beeps (Critical)
const unsigned long CRIT_OFF_MS         = 750;
const unsigned long BUZZER_BURST_MAX_MS = 10000;   // Safety max continuous burst
const unsigned long DEFAULT_COOLDOWN_MS = 300000;  // 5-minute default cooldown

DHT dht(DHT_PIN, DHT_TYPE);
unsigned long lastSendMs        = 0;
unsigned long lastWifiAttemptMs = 0;

// Indicator & buzzer state synchronized with local rain sensor + Flask backend
bool   latestRainDetected     = false;
String backendBuzzerPattern   = "OFF";  // OFF | WARNING_BEEP | CRITICAL_BEEP
String activeBuzzerPattern    = "OFF";
bool   buzzerMuted            = false;
bool   soundEnabled           = true;
unsigned long buzzerCooldownMs = DEFAULT_COOLDOWN_MS;

// Non-blocking buzzer timer state
bool          buzzerPhysicalOn = false;
unsigned long buzzerPhaseMs      = 0;
unsigned long burstStartMs       = 0;
unsigned long lastBurstEndMs     = 0;
String        lastPattern        = "OFF";
bool          inBurst            = false;

// ===========================================================================
// RGB LED CONTROL (Common Cathode: HIGH = ON, LOW = OFF)
// ===========================================================================
void setRgbStatus(bool redOn, bool greenOn, bool blueOn) {
  digitalWrite(RGB_RED_PIN, redOn ? HIGH : LOW);
  digitalWrite(RGB_GREEN_PIN, greenOn ? HIGH : LOW);
  digitalWrite(RGB_BLUE_PIN, blueOn ? HIGH : LOW);
}

// ===========================================================================
// 3V ACTIVE BUZZER CONTROL (Non-Blocking Digital ON/OFF)
// ===========================================================================
void writeBuzzerPin(bool on) {
  if (!ENABLE_BUZZER) {
    buzzerPhysicalOn = false;
    digitalWrite(BUZZER_PIN, BUZZER_ACTIVE_HIGH ? LOW : HIGH);
    return;
  }
  buzzerPhysicalOn = on;
  uint8_t level = BUZZER_ACTIVE_HIGH ? (on ? HIGH : LOW) : (on ? LOW : HIGH);
  digitalWrite(BUZZER_PIN, level);
}

String computeEffectiveBuzzerPattern() {
  if (!ENABLE_BUZZER || !soundEnabled || buzzerMuted) {
    return "OFF";
  }
  if (backendBuzzerPattern == "CRITICAL_BEEP") {
    return "CRITICAL_BEEP";
  }
  if (latestRainDetected || backendBuzzerPattern == "WARNING_BEEP") {
    return "WARNING_BEEP";
  }
  return "OFF";
}

void updateBuzzerNonBlocking(unsigned long now) {
  activeBuzzerPattern = computeEffectiveBuzzerPattern();

  if (activeBuzzerPattern == "OFF") {
    if (buzzerPhysicalOn || inBurst) {
      writeBuzzerPin(false);
      inBurst = false;
    }
    lastPattern = "OFF";
    return;
  }

  // Trigger immediately on state change or once cooldown expires
  if (activeBuzzerPattern != lastPattern) {
    inBurst = true;
    burstStartMs = now;
    buzzerPhaseMs = now;
    writeBuzzerPin(true);
    lastPattern = activeBuzzerPattern;
    return;
  }

  if (!inBurst) {
    if (lastBurstEndMs == 0 || (now - lastBurstEndMs) >= buzzerCooldownMs) {
      inBurst = true;
      burstStartMs = now;
      buzzerPhaseMs = now;
      writeBuzzerPin(true);
    }
    return;
  }

  if ((now - burstStartMs) >= BUZZER_BURST_MAX_MS) {
    writeBuzzerPin(false);
    inBurst = false;
    lastBurstEndMs = now;
    return;
  }

  unsigned long onDur  = (activeBuzzerPattern == "CRITICAL_BEEP") ? CRIT_ON_MS  : WARN_ON_MS;
  unsigned long offDur = (activeBuzzerPattern == "CRITICAL_BEEP") ? CRIT_OFF_MS : WARN_OFF_MS;

  if (buzzerPhysicalOn && (now - buzzerPhaseMs) >= onDur) {
    writeBuzzerPin(false);
    buzzerPhaseMs = now;
  } else if (!buzzerPhysicalOn && (now - buzzerPhaseMs) >= offDur) {
    writeBuzzerPin(true);
    buzzerPhaseMs = now;
  }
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

  // Safe OFF startup state for Common-Cathode RGB LED & 3V Active Buzzer
  pinMode(RGB_RED_PIN, OUTPUT);
  pinMode(RGB_GREEN_PIN, OUTPUT);
  pinMode(RGB_BLUE_PIN, OUTPUT);
  setRgbStatus(false, false, false);

  pinMode(BUZZER_PIN, OUTPUT);
  writeBuzzerPin(false);

  Serial.println("\nSmart Agriculture Advisor - NodeMCU V3 ESP8266");
  Serial.printf("3V Active Buzzer (D0): %s\n", ENABLE_BUZZER ? "ENABLED" : "DISABLED");
  connectToWiFi();
}

void loop() {
  unsigned long now = millis();

  // Keep non-blocking buzzer pattern responsive without delaying sensors
  updateBuzzerNonBlocking(now);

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
  latestRainDetected = rainDetected;

  // Physical RGB LED reflects real FC-37 rain status (temperature does not control RGB LED)
  if (rainDetected) {
    setRgbStatus(true, true, false);   // Yellow
  } else {
    setRgbStatus(false, true, false);  // Green
  }

  // Immediately evaluate buzzer pattern on updated rain state
  updateBuzzerNonBlocking(millis());

  Serial.println("--------------------------------------------------");
  Serial.printf("Soil Raw ADC (A0): %d\n", soilRaw);
  if (tempValid) Serial.printf("DHT11 Temp (D2): %.1f C\n", tempC);
  else Serial.println("DHT11 Temp (D2): NaN/Invalid");
  if (humValid) Serial.printf("DHT11 Humidity (D2): %.1f %%\n", humPct);
  else Serial.println("DHT11 Humidity (D2): NaN/Invalid");
  Serial.printf("Rain Detected (D5): %s -> RGB LED: %s | Buzzer: %s\n",
                rainDetected ? "true (RAIN)" : "false (DRY)",
                rainDetected ? "YELLOW" : "GREEN",
                activeBuzzerPattern.c_str());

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
  hwBuz["verified"]         = ENABLE_BUZZER;
  hwBuz["output_state"]     = ENABLE_BUZZER ? (buzzerPhysicalOn ? "ON" : "OFF") : "DISABLED";
  hwBuz["pattern"]          = activeBuzzerPattern;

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

  // Synchronize mute, sound toggle, and backend Critical/Warning alert pattern
  if (httpCode >= 200 && httpCode < 300) {
    StaticJsonDocument<1536> respDoc;
    DeserializationError err = deserializeJson(respDoc, response);
    if (!err && respDoc.containsKey("indicator_command")) {
      JsonObject cmd = respDoc["indicator_command"];
      backendBuzzerPattern = cmd["buzzer_pattern"] | "OFF";
      buzzerMuted          = cmd["buzzer_muted"]   | false;
      soundEnabled         = cmd["sound_enabled"]  | true;
      unsigned long cdSec  = cmd["cooldown_seconds"] | 300;
      buzzerCooldownMs     = cdSec * 1000UL;
      updateBuzzerNonBlocking(millis());
    }
  }
}

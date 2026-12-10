# MASTER PROJECT PROMPT

# SMART AGRICULTURE ADVISOR USING AI + IoT

## Modular, Scalable and Future-Expandable Smart Farming Platform

Act as a senior software architect, full-stack developer, AI/ML
engineer, IoT systems engineer, database designer, and professional
UI/UX designer.

Build a complete, functional, professional college engineering project
named:

**SMART AGRICULTURE ADVISOR USING ARTIFICIAL INTELLIGENCE AND IoT**

This is not just a dashboard for a few currently available sensors.
Design it as a modular, scalable, future-expandable agricultural
monitoring and AI advisory platform.

The system must support additional agricultural sensors and IoT modules
in the future without requiring the entire application to be redesigned.

The application should have:

-   A modular sensor management system.
-   A reusable sensor data architecture.
-   Configurable device management.
-   Dynamic dashboard widgets.
-   A flexible database structure.
-   Reusable REST APIs.
-   A future-ready ESP32 integration architecture.
-   An AI crop recommendation system.
-   A sensor simulation environment.

When a new supported sensor is connected to an ESP32 and configured, the
software should receive its readings and display them in the appropriate
dashboard module without rewriting the core application.

**Important technical distinction:** New hardware will not automatically
identify itself in every case. The ESP32 firmware must support the
sensor, read it correctly, and send data in the agreed format. Design
the software so that adding a supported sensor generally requires
configuration, registration, and firmware support rather than rebuilding
the application.

Build the actual application, not just a UI prototype. Implement the
frontend, backend, database, simulation engine, AI functionality, sensor
architecture, documentation, and tests.

------------------------------------------------------------------------

# 1. Project Objectives

Develop an intelligent agricultural platform that helps farmers monitor
agricultural conditions and make better farming decisions.

The platform should support:

1.  Soil moisture monitoring.
2.  Temperature monitoring.
3.  Humidity monitoring.
4.  Rain detection.
5.  Light intensity monitoring.
6.  Soil pH monitoring.
7.  NPK monitoring.
8.  Water-level monitoring.
9.  Water-flow monitoring.
10. Soil temperature monitoring.
11. Air quality and environmental monitoring.
12. Irrigation advisory.
13. AI-based crop recommendations.
14. Historical analytics.
15. Alerts and notifications.
16. Future integration of additional sensors.

Not all sensors will be physically available initially.

The application must distinguish clearly between:

-   Connected physical sensors.
-   Simulated sensors.
-   Planned future sensors.
-   Manually entered agricultural information.
-   External data sources, if added later.

Never display simulated or manually entered data as actual physical
sensor readings.

# 2. Technology Stack

Use the following technologies.

## Frontend

-   HTML5
-   CSS3
-   JavaScript
-   Bootstrap 5 or custom responsive CSS
-   Chart.js
-   Lucide or Font Awesome icons

## Backend

-   Python
-   Flask
-   Flask-CORS where necessary

## Database

-   SQLite
-   SQLAlchemy

## Machine Learning

-   Pandas
-   NumPy
-   Scikit-learn
-   Random Forest Classifier

## Communication

-   REST APIs
-   JSON
-   HTTP
-   ESP32 Wi-Fi communication

## Development

-   VS Code compatible project
-   Local laptop hosting
-   No paid cloud services required

Do not use React, Next.js, Firebase, or unnecessary paid services.

# 3. Professional User Interface

Design a modern, attractive, professional agricultural technology
dashboard.

## Visual identity

-   Forest green.
-   Emerald green.
-   White.
-   Light grey.
-   Subtle agricultural design elements.

## Design requirements

-   Responsive sidebar.
-   Modern cards.
-   Rounded corners.
-   Clean typography.
-   Attractive charts.
-   Professional icons.
-   Smooth transitions.
-   Consistent colors.
-   Desktop and mobile support.

Create the following navigation:

1.  Overview Dashboard
2.  Live Monitoring
3.  Sensor Management
4.  Device Management
5.  AI Crop Recommendation
6.  Soil Analysis
7.  Weather Monitoring
8.  Irrigation Advisory
9.  Historical Analytics
10. Alerts & Notifications
11. Future Expansion
12. About Project

Every navigation item must work. Avoid placeholder buttons and
unfinished pages.

# 4. Extensible Sensor Architecture --- Most Important Requirement

Design the entire application around a modular sensor architecture.

The software must not be hardcoded for only the sensors currently
available.

Create a central **Sensor Registry**.

Every supported sensor should be registered with information such as:

-   Sensor ID.
-   Sensor name.
-   Sensor category.
-   Measurement type.
-   Measurement unit.
-   Device ID.
-   GPIO or communication interface.
-   Current value.
-   Last updated timestamp.
-   Connection status.
-   Data source.
-   Display configuration.
-   Alert thresholds.
-   Simulation availability.
-   Calibration settings.

Example sensor registry object:

``` json
{
  "sensor_id": "soil_moisture_01",
  "name": "Soil Moisture Sensor",
  "category": "soil",
  "measurement": "soil_moisture",
  "unit": "%",
  "device_id": "ESP32_01",
  "status": "connected",
  "data_source": "hardware",
  "enabled": true
}
```

Create reusable backend services:

-   `SensorRegistry`
-   `SensorManager`
-   `SensorDataService`
-   `DeviceManager`
-   `SensorSimulator`
-   `AlertEngine`

The frontend must obtain the list of available sensors dynamically from
the backend.

Do not manually create a separate hardcoded frontend card for every
possible sensor.

Create a reusable sensor widget that displays different sensor types
based on their configuration.

Examples:

-   Temperature widget.
-   Humidity widget.
-   Soil moisture widget.
-   Soil pH widget.
-   Light intensity widget.
-   Water-level widget.
-   Water-flow widget.
-   NPK widget.

When a supported sensor is registered and sends valid data, its widget
should become available automatically.

When a sensor is disabled or disconnected, show the correct status.

Support automatic processing of registered sensor types. Do not promise
automatic hardware discovery for every sensor. Some devices require
firmware support, pin configuration, calibration, and registration
before their data can be interpreted.

# 5. Future Sensor Expansion System

Create a dedicated page named **Future Expansion**.

This page is essential for demonstrating the scalability of the project.

Display a catalogue of current, optional, and planned sensors. Organize
sensors into categories.

## A. Soil Monitoring

-   Capacitive Soil Moisture Sensor.
-   Soil Temperature Sensor.
-   Soil pH Sensor.
-   NPK Sensor.
-   Soil EC Sensor.
-   Soil Salinity Sensor.

## B. Weather and Environment

-   DHT11.
-   DHT22.
-   BME280.
-   Temperature Sensor.
-   Humidity Sensor.
-   Rain Sensor FC-37.
-   Light Intensity Sensor BH1750.
-   UV Sensor.
-   Wind Speed Sensor.
-   Wind Direction Sensor.
-   Atmospheric Pressure Sensor.

## C. Water Management

-   Water Level Sensor.
-   Ultrasonic Water Level Sensor.
-   Water Flow Sensor.
-   Water Quality Sensor.
-   Turbidity Sensor.
-   TDS Sensor.
-   Water pH Sensor.

## D. Agricultural Automation

-   Relay Module.
-   Water Pump.
-   Solenoid Valve.
-   Servo Motor.
-   Automated Irrigation Controller.

## E. Advanced Agriculture

-   CO2 Sensor.
-   Gas Sensor.
-   Leaf Wetness Sensor.
-   Plant Health Monitoring Camera.
-   Solar Power Monitoring.
-   GPS Module.

For each sensor display:

-   Sensor name.
-   Category.
-   What it measures.
-   Measurement unit.
-   Purpose in agriculture.
-   Integration status.
-   Example use case.

Use these integration statuses:

1.  CONNECTED
2.  SIMULATED
3.  PLANNED
4.  NOT CONFIGURED
5.  DISCONNECTED

Use clear visual labels. Do not show planned sensors as connected.

Provide an option to open a sensor detail page with:

-   Description.
-   Measurement unit.
-   Hardware requirements.
-   Supported interfaces.
-   Example ESP32 integration information.
-   Expected data format.
-   Dashboard visualization type.

Create a sensor integration wizard or configuration interface that
allows an administrator to:

1.  Select a sensor from the catalogue.
2.  Select its category.
3.  Enter a sensor ID.
4.  Assign it to an ESP32 device.
5.  Select its interface, such as ADC, GPIO, I2C, UART, or another
    supported digital protocol.
6.  Enter the appropriate pin or bus configuration.
7.  Configure its unit and calibration information.
8.  Configure warning thresholds.
9.  Enable or disable the sensor.

Save the configuration to the database.

The wizard must not falsely claim that the physical sensor has been
detected or tested. Show a pending connection status until real data
arrives.

# 6. Current Hardware Configuration

The currently purchased hardware is:

1.  ESP32 DevKit.
2.  Capacitive Soil Moisture Sensor v1.2.
3.  DHT11 Temperature and Humidity Sensor.
4.  FC-37 Rain Sensor Module.
5.  Breadboard.
6.  Male-to-female jumper wires.
7.  Buzzer.
8.  Four-pin RGB LED.

A USB data cable is available.

The ESP32 is not currently available for development and testing.

Therefore:

-   Build the entire application using simulation mode.
-   Create sensor profiles for the currently purchased hardware.
-   Prepare backend APIs for ESP32 integration.
-   Prepare the expected data schema.
-   Do not require physical hardware to launch the application.

Suggested initial GPIO mapping:

-   Soil moisture analog output: GPIO 34.
-   DHT11 data: GPIO 4.
-   FC-37 digital output: GPIO 27.
-   Buzzer control: GPIO 25, subject to electrical requirements.
-   RGB LED red: GPIO 18.
-   RGB LED green: GPIO 19.
-   RGB LED blue: GPIO 21.

Do not hardcode these as universal hardware requirements. Store them as
configurable example settings.

Check electrical compatibility and ensure ESP32 GPIO inputs never exceed
3.3V. The buzzer may require a transistor driver depending on its type
and current draw. RGB LED channels require suitable current-limiting
resistors.

The application must distinguish between raw sensor values and
calibrated engineering values.

# 7. Dynamic Dashboard Widget System

Create a reusable, data-driven dashboard widget architecture.

The dashboard should automatically display widgets for enabled sensors.

Examples:

-   If soil moisture, DHT11, and rain sensor are connected, display soil
    moisture, temperature, humidity, and rain status.
-   If a BH1750 light sensor is added later, display light intensity.
-   If a water-level sensor is added later, display water level.
-   If a soil pH sensor is added later, display soil pH.

The application should not need a complete dashboard redesign for each
additional supported sensor.

Provide:

-   Enable/disable widget.
-   Rearrange widgets.
-   Filter by category.
-   View sensor details.
-   View historical graph.
-   View connection status.

Create generic data-driven widgets rather than one-off components.

Use suitable display formats depending on sensor type:

-   Percentage card.
-   Temperature card.
-   Gauge.
-   Line graph.
-   Status indicator.
-   Numeric reading.
-   Historical chart.

# 8. Sensor Simulation Engine

Create `simulator.py` or an equivalent simulation service.

The application must run without physical sensors.

Implement realistic simulation for supported sensor categories.

Initially simulate:

-   Soil moisture.
-   Temperature.
-   Humidity.
-   Rain detection.

Allow optional simulation for future sensors:

-   Light intensity.
-   Soil pH.
-   NPK.
-   Water level.
-   Soil temperature.
-   Water flow.

Every simulated sensor must be labelled **SIMULATED**.

Requirements:

1.  Start simulation.
2.  Stop simulation.
3.  Configure simulation interval.
4.  Generate realistic values.
5.  Avoid unrealistic sudden jumps.
6.  Support manual value adjustment.
7.  Generate historical data.
8.  Save readings to SQLite.
9.  Update the dashboard automatically.
10. Allow individual sensor simulation.
11. Allow all-sensor simulation.
12. Enable or disable individual simulated sensors.

Simulation must not create duplicate background loops when the user
refreshes the page or starts it multiple times. Use a safe background
task architecture.

# 9. Device Management

Create a Device Management page.

Support multiple devices.

Examples:

-   ESP32_01 --- Main Field Monitoring Unit.
-   ESP32_02 --- Greenhouse Monitoring Unit.
-   ESP32_03 --- Water Management Unit.

Each device should have:

-   Device ID.
-   Device name.
-   Location.
-   Device type.
-   Connection status.
-   Firmware version.
-   Last communication time.
-   Registered sensors.
-   Operating mode.

Device modes:

-   SIMULATION.
-   HARDWARE.
-   OFFLINE.

Allow future addition of multiple ESP32 devices.

Prepare device authentication using configurable credentials or device
tokens for future real deployments.

# 10. AI Crop Recommendation

Create a genuine Machine Learning crop recommendation system.

Use:

-   Random Forest Classifier.
-   Scikit-learn.
-   Pandas.
-   NumPy.

Use an appropriate public crop recommendation dataset when available.

Input features:

-   Nitrogen.
-   Phosphorus.
-   Potassium.
-   Temperature.
-   Humidity.
-   Soil pH.
-   Rainfall.

Output:

-   Recommended crop.
-   Prediction confidence.
-   Top alternative crops.
-   Suitability explanation.

Create:

-   `train_model.py`
-   `crop_recommendation.py`

Save the trained model as `crop_model.pkl`.

Create a dedicated AI Crop Recommendation page.

Allow manual data entry. Also allow relevant environmental values to be
prefilled from connected sensors.

Important data rules:

-   The capacitive soil moisture sensor does not measure NPK.
-   DHT11 does not measure rainfall quantity.
-   FC-37 detects wetness or rain, not rainfall in millimetres.
-   Soil pH must come from an appropriate pH sensor or manual input.
-   NPK must come from an appropriate NPK measurement source or manual
    input.

Never invent missing sensor measurements.

Clearly distinguish actual readings, manual inputs, and estimates.

Do not claim model confidence guarantees crop success.

Explain the dataset and model limitations. If a dataset cannot be
obtained, provide a clearly labelled development fallback and do not
claim that a model trained on synthetic data is scientifically
validated.

# 11. Soil Analysis

Create a dedicated soil analysis module.

Display, when available:

-   Soil moisture.
-   Soil temperature.
-   Soil pH.
-   Nitrogen, phosphorus, and potassium.
-   Soil EC.
-   Soil salinity.

If a measurement is unavailable, show **Sensor not connected** or
**Manual input required**.

Do not fill missing fields with invented values.

Provide:

-   Historical trends.
-   Configurable thresholds.
-   Soil condition interpretation.
-   Suitable recommendations.

Explain that sensor calibration and soil-specific interpretation are
necessary.

# 12. Weather Monitoring

Create a weather and environment page.

Display available measurements:

-   Temperature.
-   Humidity.
-   Rain detection.
-   Light intensity.
-   UV index.
-   Atmospheric pressure.
-   Wind speed.
-   Wind direction.

Only display values when their sensor or a clearly identified data
source is available.

The FC-37 should report rain detection status, not rainfall quantity.

Do not present simulated values as real weather observations.

# 13. Irrigation Advisory

Create an intelligent irrigation advisory system.

Use:

-   Soil moisture.
-   Temperature.
-   Humidity.
-   Rain detection.
-   Soil characteristics where available.

Display recommendations such as:

-   Soil moisture is low. Irrigation may be required.
-   Soil moisture is adequate.
-   Rain has been detected. Review irrigation requirements.
-   Conditions require monitoring.

Allow configurable thresholds.

Initially, this is an advisory-only system. Do not assume a water pump
or relay is installed.

Prepare the architecture for future irrigation automation using relay
modules, water pumps, and solenoid valves.

Never claim to have physically activated a pump when no compatible
hardware is connected.

# 14. Buzzer and RGB LED

Prepare dashboard logic for future physical alerts.

RGB LED states:

-   Green: Normal.
-   Yellow: Warning.
-   Red: Critical.

Buzzer:

-   Critical low moisture.
-   Configurable critical conditions.

Display expected alert output in the dashboard.

Keep physical hardware commands separate from simulation.

Add a safety mechanism so repeated alerts do not cause continuous
unnecessary buzzer activation.

# 15. Alert System

Create a configurable alert engine.

Alert types:

-   Low soil moisture.
-   High temperature.
-   Low humidity.
-   Rain detected.
-   Low water level.
-   Abnormal soil pH.
-   Sensor disconnected.
-   Device offline.
-   Outdated sensor data.

Use severity levels:

-   Critical.
-   Warning.
-   Information.

Allow sensor-specific thresholds.

Prevent repeated duplicate alerts.

Store alert history in SQLite.

# 16. Historical Analytics

Store all sensor readings using a flexible database architecture.

The system must support new sensor types without redesigning the
database.

Recommended data structures:

## Sensor

-   sensor_id
-   name
-   category
-   measurement_type
-   unit
-   device_id
-   interface
-   configuration
-   enabled
-   status

## SensorReading

-   id
-   sensor_id
-   device_id
-   value
-   unit
-   timestamp
-   data_source
-   quality_status

## Device

-   device_id
-   name
-   location
-   status
-   firmware_version
-   last_seen

## Alert

-   id
-   sensor_id
-   alert_type
-   severity
-   message
-   timestamp
-   acknowledged

## CropRecommendation

-   id
-   input_data
-   predicted_crop
-   confidence
-   timestamp

Use a flexible schema for sensor configurations. Do not store every
possible sensor as a separate hardcoded database column.

Create:

-   Sensor history.
-   Device history.
-   Date filters.
-   Trend charts.
-   CSV export.
-   Alert history.

# 17. ESP32 Communication Architecture

Create a universal sensor-data API.

## Main endpoint

`POST /api/sensor-data`

Support multiple sensor readings in a single payload.

Example:

``` json
{
  "device_id": "ESP32_01",
  "timestamp": "2026-12-10T12:00:00Z",
  "readings": [
    {
      "sensor_id": "soil_moisture_01",
      "measurement": "soil_moisture",
      "value": 45.5,
      "unit": "%"
    },
    {
      "sensor_id": "temperature_01",
      "measurement": "temperature",
      "value": 29.5,
      "unit": "C"
    },
    {
      "sensor_id": "humidity_01",
      "measurement": "humidity",
      "value": 68,
      "unit": "%"
    },
    {
      "sensor_id": "rain_01",
      "measurement": "rain_detected",
      "value": false,
      "unit": "boolean"
    }
  ]
}
```

Build these APIs:

-   `GET /api/dashboard/summary`
-   `GET /api/sensors`
-   `POST /api/sensors/register`
-   `GET /api/sensors/<sensor_id>`
-   `PUT /api/sensors/<sensor_id>/config`
-   `POST /api/sensors/<sensor_id>/enable`
-   `POST /api/sensors/<sensor_id>/disable`
-   `GET /api/sensors/<sensor_id>/history`
-   `POST /api/sensor-data`
-   `GET /api/sensor-data/latest`
-   `GET /api/sensor-data/history`
-   `GET /api/devices`
-   `POST /api/devices/register`
-   `GET /api/devices/<device_id>`
-   `GET /api/alerts`
-   `POST /api/crop-recommendation`

Implement:

-   Input validation.
-   Device authentication.
-   Timestamp validation.
-   Sensor registration validation.
-   Unit validation.
-   Unknown sensor handling.
-   Database persistence.
-   Error handling.
-   Duplicate prevention where appropriate.

The backend should accept multiple sensor types through the same common
data pipeline.

Unknown or unregistered sensor readings must not silently appear as
trusted measurements. Return a meaningful response and provide a safe
registration workflow.

Create a sample ESP32 integration guide and sample Arduino/C++ firmware
structure.

# 18. Future Hardware Integration Workflow

Document this workflow clearly:

1.  Select a new sensor from the Future Expansion catalogue.
2.  Connect it to a compatible ESP32 pin or interface.
3.  Configure its GPIO, ADC, I2C, UART, or other supported interface.
4.  Add its sensor mapping and driver logic to ESP32 firmware.
5.  Register the sensor in the dashboard.
6.  Send its readings to the universal sensor-data API.
7.  Validate the incoming data.
8.  Automatically display the registered sensor widget.
9.  Store readings in the database.
10. Enable graphs and alerts for that sensor.

The system must be modular so adding a supported sensor does not require
rebuilding the entire frontend or rewriting the core backend.

Be honest about hardware-specific drivers, calibration, and firmware
changes.

# 19. About Project Page

Create a professional About Project page containing:

-   Project name: Smart Agriculture Advisor Using AI + IoT.
-   Project objective.
-   Problem statement.
-   Proposed solution.
-   Technology stack.
-   Hardware components.
-   Software architecture.
-   AI/ML methodology.
-   IoT communication.
-   Future scope.
-   Team information section with editable placeholders for student
    names.

Add a system architecture diagram.

Explain the modular sensor expansion concept.

# 20. Project Structure

Use a clean and maintainable structure such as:

``` text
smart-agriculture-advisor/
│
├── app.py
├── config.py
├── database.py
├── models.py
├── requirements.txt
├── README.md
│
├── services/
│   ├── sensor_registry.py
│   ├── sensor_manager.py
│   ├── sensor_data_service.py
│   ├── simulator.py
│   ├── device_manager.py
│   ├── alert_engine.py
│   └── crop_recommendation.py
│
├── ml/
│   ├── train_model.py
│   ├── crop_model.pkl
│   └── dataset/
│
├── api/
│   ├── sensor_routes.py
│   ├── device_routes.py
│   ├── dashboard_routes.py
│   ├── alert_routes.py
│   └── crop_routes.py
│
├── templates/
│   ├── base.html
│   ├── index.html
│   ├── monitoring.html
│   ├── sensors.html
│   ├── devices.html
│   ├── crop_recommendation.html
│   ├── soil_analysis.html
│   ├── weather.html
│   ├── irrigation.html
│   ├── analytics.html
│   ├── alerts.html
│   ├── future_expansion.html
│   └── about.html
│
├── static/
│   ├── css/
│   │   └── style.css
│   ├── js/
│   │   ├── dashboard.js
│   │   ├── sensor_manager.js
│   │   ├── charts.js
│   │   ├── simulator.js
│   │   └── crop.js
│   └── images/
│
├── tests/
│   ├── test_api.py
│   ├── test_sensors.py
│   ├── test_simulator.py
│   └── test_crop_model.py
│
└── firmware/
    └── esp32/
        └── README.md
```

You may improve the structure when necessary.

# 21. Documentation

Create a comprehensive `README.md`.

Include:

1.  Introduction.
2.  Problem statement.
3.  Objectives.
4.  Features.
5.  Technology stack.
6.  System architecture.
7.  Hardware list.
8.  Software requirements.
9.  Installation steps.
10. How to run.
11. Simulation instructions.
12. AI model training.
13. Database structure.
14. API documentation.
15. ESP32 integration guide.
16. Adding a new sensor.
17. Future expansion.
18. Limitations.
19. Testing instructions.

Also include a Mermaid architecture diagram.

Create a separate document called `ADDING_NEW_SENSORS.md`.

This must explain exactly how to add future hardware and register its
data in the application.

# 22. Testing

Actually test the application.

Test:

-   Flask startup.
-   Database initialization.
-   Sensor registration.
-   Sensor enable/disable.
-   Sensor simulation.
-   Universal sensor API.
-   Multiple sensor readings.
-   Unknown sensor handling.
-   Device registration.
-   Device status.
-   Crop recommendation.
-   Alerts.
-   CSV export.
-   Dashboard data retrieval.
-   Historical data.
-   Frontend navigation.

Fix errors before finishing.

Do not claim that a test passed unless it was actually executed.

# 23. Important Development Rules

1.  Do not build only a static UI.
2.  Do not hardcode sensor readings.
3.  Do not hardcode only the currently available sensors.
4.  Do not display planned sensors as connected.
5.  Do not invent missing data.
6.  Do not claim simulation is real hardware.
7.  Do not require physical ESP32 hardware to start the project.
8.  Do not require paid APIs.
9.  Do not leave important features as TODO comments.
10. Do not create buttons that do nothing.
11. Keep the software modular.
12. Keep the code readable for college students.
13. Use reusable components and services.
14. Ensure future sensors can be integrated using configuration and
    firmware support rather than rewriting the whole project.
15. Test the application before declaring it complete.

If an external dataset is unavailable, provide a documented fallback and
explain its limitations.

Make reasonable decisions without repeatedly asking for approval.

# 24. Final Expected Deliverable

Deliver a complete working Smart Agriculture Advisor application.

It must include:

-   Professional responsive dashboard.
-   Sensor registry.
-   Dynamic sensor widgets.
-   Sensor management.
-   Device management.
-   Simulation engine.
-   AI crop recommendation.
-   Soil analysis.
-   Weather monitoring.
-   Irrigation advisory.
-   Alert system.
-   Historical analytics.
-   SQLite database.
-   Universal sensor API.
-   Future ESP32 integration.
-   Future sensor expansion catalogue.
-   Sensor configuration workflow.
-   Documentation.
-   Automated tests.

The software must work locally without physical hardware.

The architecture must be ready to expand when additional sensors and
modules are purchased.

The final project should be suitable for a college engineering
demonstration and should clearly demonstrate scalability, modularity,
artificial intelligence, and IoT integration.

## Development Execution Instructions

Follow these steps:

1.  Inspect the existing workspace.
2.  Create the complete project structure.
3.  Implement the Flask backend and SQLite database.
4.  Implement the sensor registry and management services.
5.  Implement sensor simulation.
6.  Implement the AI crop recommendation system.
7.  Build all frontend pages.
8.  Connect the frontend to backend APIs.
9.  Implement charts, analytics, alerts, and CSV export.
10. Implement the future ESP32 integration layer.
11. Write documentation.
12. Run tests, fix bugs, and verify the application.
13. Provide clear instructions to launch and demonstrate the
    application.

Do not stop and ask for permission after every file. Make reasonable
technical decisions and complete the project.

Do not merely say tests passed. Actually run the available tests and
report which ones were executed and their results.

## Final Report Required from Antigravity

After implementation, report:

1.  What files were created.
2.  What features work.
3.  How to install dependencies.
4.  How to start the application.
5.  How to test simulation mode.
6.  How to add a new sensor.
7.  How to integrate the ESP32.
8.  Which tests were actually executed and their results.

**BUILD THE COMPLETE APPLICATION NOW.**

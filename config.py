"""Central configuration for the Smart Agriculture Advisor application."""

import os


BASE_DIR = os.path.abspath(os.path.dirname(__file__))


class Config:
    """Base application configuration."""

    SECRET_KEY = os.environ.get("SECRET_KEY", "smart-agri-dev-secret-key")
    DATABASE_PATH = os.environ.get(
        "DATABASE_PATH", os.path.join(BASE_DIR, "smart_agriculture.db")
    )
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL", f"sqlite:///{DATABASE_PATH}"
    )

    # Simulation settings
    SIMULATION_DEFAULT_INTERVAL = int(os.environ.get("SIMULATION_INTERVAL", "5"))
    SIMULATION_AUTO_START = (
        os.environ.get("SIMULATION_AUTO_START", "false").lower() == "true"
    )

    # Device communication & freshness
    REQUIRE_DEVICE_AUTH = (
        os.environ.get("REQUIRE_DEVICE_AUTH", "true").lower() == "true"
    )
    SENSOR_STALE_SECONDS = int(os.environ.get("SENSOR_STALE_SECONDS", "30"))
    MAX_FUTURE_TIMESTAMP_SECONDS = 300

    # Alert & hardware indicator safety settings
    ALERT_COOLDOWN_SECONDS = int(os.environ.get("ALERT_COOLDOWN_SECONDS", "180"))
    BUZZER_COOLDOWN_SECONDS = int(os.environ.get("BUZZER_COOLDOWN_SECONDS", "300"))
    BUZZER_MAX_ON_SECONDS = 10

    # Machine Learning model paths
    ML_DIR = os.path.join(BASE_DIR, "ml")
    DATASET_DIR = os.path.join(ML_DIR, "dataset")
    MODEL_PATH = os.environ.get(
        "CROP_MODEL_PATH", os.path.join(ML_DIR, "crop_model.pkl")
    )

    # Default hardware pin profile for NodeMCU V3 ESP8266 (configurable, not hardcoded globally)
    DEFAULT_HARDWARE_PIN_PROFILE = {
        "soil_moisture_adc": "A0",
        "dht11_data": "D2 (GPIO4)",
        "fc37_digital": "D5 (GPIO14)",
        "rgb_red": "D1 (GPIO5)",
        "rgb_green": "D6 (GPIO12)",
        "rgb_blue": "D7 (GPIO13)",
        "buzzer_digital": "D0 (GPIO16)",
    }
    DEFAULT_ESP32_PIN_PROFILE = DEFAULT_HARDWARE_PIN_PROFILE


class TestConfig(Config):
    """Testing configuration using an isolated database."""

    TESTING = True
    SIMULATION_AUTO_START = False

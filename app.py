"""Flask application factory and page routes for Smart Agriculture Advisor."""

import os
from flask import Flask, jsonify, render_template
from flask_cors import CORS

import database
from api.alert_routes import alert_bp
from api.crop_routes import crop_bp
from api.dashboard_routes import dashboard_bp
from api.device_routes import device_bp
from api.sensor_routes import sensor_bp
from config import Config
from services.seed import seed_initial_data
from services.simulator import simulator


def create_app(
    config_object=Config,
    *,
    seed_db: bool = True,
    with_history: bool = True,
    auto_start_simulator: bool | None = None,
) -> Flask:
    """Create and configure the Flask application instance."""
    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.config.from_object(config_object)

    CORS(app, resources={r"/api/*": {"origins": "*"}})

    database.init_engine(app.config["SQLALCHEMY_DATABASE_URI"])
    database.create_tables()

    if seed_db:
        with database.session_scope() as session:
            seed_initial_data(session, with_history=with_history)

    # Register REST API Blueprints
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(sensor_bp)
    app.register_blueprint(device_bp)
    app.register_blueprint(alert_bp)
    app.register_blueprint(crop_bp)

    @app.teardown_appcontext
    def _shutdown_session(_exception=None):
        if database.db_session is not None:
            database.db_session.remove()

    # ------------------------------------------------------------------
    # Frontend Page Routes (All 12 Navigation Items)
    # ------------------------------------------------------------------
    @app.get("/")
    def page_overview():
        return render_template("index.html", active_page="overview", page_title="Overview Dashboard")

    @app.get("/monitoring")
    def page_monitoring():
        return render_template("monitoring.html", active_page="monitoring", page_title="Live Monitoring")

    @app.get("/sensors")
    def page_sensors():
        return render_template("sensors.html", active_page="sensors", page_title="Sensor Management")

    @app.get("/devices")
    def page_devices():
        return render_template("devices.html", active_page="devices", page_title="Device Management")

    @app.get("/crop-recommendation")
    def page_crop():
        return render_template("crop_recommendation.html", active_page="crop", page_title="AI Crop Recommendation")

    @app.get("/soil-analysis")
    def page_soil():
        return render_template("soil_analysis.html", active_page="soil", page_title="Soil Analysis")

    @app.get("/weather")
    def page_weather():
        return render_template("weather.html", active_page="weather", page_title="Weather Monitoring")

    @app.get("/irrigation")
    def page_irrigation():
        return render_template("irrigation.html", active_page="irrigation", page_title="Irrigation Advisory")

    @app.get("/analytics")
    def page_analytics():
        return render_template("analytics.html", active_page="analytics", page_title="Historical Analytics")

    @app.get("/alerts")
    def page_alerts():
        return render_template("alerts.html", active_page="alerts", page_title="Alerts & Notifications")

    @app.get("/future-expansion")
    def page_future_expansion():
        return render_template("future_expansion.html", active_page="expansion", page_title="Future Expansion")

    @app.get("/about")
    def page_about():
        return render_template("about.html", active_page="about", page_title="About Project")

    @app.get("/health")
    def health_check():
        return jsonify({"status": "ok", "service": "smart-agriculture-advisor"}), 200

    should_start = (
        auto_start_simulator
        if auto_start_simulator is not None
        else app.config.get("SIMULATION_AUTO_START", False)
    )
    if should_start and not app.config.get("TESTING", False):
        simulator.start(interval_seconds=app.config.get("SIMULATION_DEFAULT_INTERVAL", 5))

    return app


if __name__ == "__main__":
    # Start simulation automatically when launched directly, without Werkzeug reloader duplicating threads.
    application = create_app(Config, seed_db=True, with_history=True, auto_start_simulator=True)
    port = int(os.environ.get("PORT", "5000"))
    application.run(host="0.0.0.0", port=port, debug=False, use_reloader=False)

"""Thread-safe singleton SensorSimulator for hardware-free operation."""

import math
import random
import threading
from datetime import timedelta
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

import database
from config import Config
from models import Device, Sensor, utc_now
from services.sensor_data_service import SensorDataService

DEFAULT_SIM_PROFILES = {
    "soil_moisture": {"min": 18.0, "max": 82.0, "base": 48.0, "step": 1.6},
    "temperature": {"min": 16.0, "max": 41.0, "base": 28.5, "step": 0.55},
    "humidity": {"min": 28.0, "max": 92.0, "base": 64.0, "step": 1.4},
    "rain_detected": {"probability": 0.12},
    "light_intensity": {"min": 200.0, "max": 75000.0, "base": 24000.0, "step": 1600.0},
    "soil_ph": {"min": 4.8, "max": 8.4, "base": 6.5, "step": 0.06},
    "npk": {"min": 15.0, "max": 140.0, "base": 65.0, "step": 1.0},
    "water_level": {"min": 15.0, "max": 98.0, "base": 72.0, "step": 1.0},
    "soil_temperature": {"min": 14.0, "max": 35.0, "base": 24.0, "step": 0.35},
    "water_flow": {"min": 0.0, "max": 28.0, "base": 8.5, "step": 0.9},
}


class SensorSimulator:
    """Generates realistic bounded telemetry for simulated sensors."""

    _instance = None
    _instance_lock = threading.Lock()

    def __new__(cls):
        with cls._instance_lock:
            if cls._instance is None:
                cls._instance = super().__new__(cls)
                cls._instance._initialized = False
            return cls._instance

    def __init__(self):
        if self._initialized:
            return
        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._running = False
        self._interval = Config.SIMULATION_DEFAULT_INTERVAL
        self._last_tick_at = None
        self._ticks_completed = 0
        self._initialized = True

    def status(self, session: Session | None = None) -> dict:
        with self._lock:
            alive = self._thread is not None and self._thread.is_alive()
            data = {
                "running": self._running and alive,
                "interval_seconds": self._interval,
                "ticks_completed": self._ticks_completed,
                "last_tick_at": (
                    self._last_tick_at.isoformat() + "Z" if self._last_tick_at else None
                ),
                "thread_alive": alive,
            }
        if session is not None:
            sim_sensors = (
                session.query(Sensor)
                .filter(Sensor.enabled.is_(True))
                .order_by(Sensor.sensor_id.asc())
                .all()
            )
            data["sensors"] = [
                {
                    "sensor_id": s.sensor_id,
                    "name": s.name,
                    "measurement_type": s.measurement_type,
                    "unit": s.unit,
                    "status": s.status,
                    "data_source": s.data_source,
                    "current_value": s.to_dict()["current_value"],
                    "simulation_enabled": bool(
                        (s.configuration or {}).get("simulation", {}).get("enabled", False)
                    ),
                }
                for s in sim_sensors
            ]
        return data

    def start(self, interval_seconds: int | None = None) -> dict:
        with self._lock:
            if interval_seconds is not None:
                self._interval = max(1, min(int(interval_seconds), 3600))
            if self._running and self._thread is not None and self._thread.is_alive():
                return self.status()
            self._stop_event.clear()
            self._running = True
            self._thread = threading.Thread(
                target=self._run_loop, name="SmartAgriSimulator", daemon=True
            )
            self._thread.start()
            return self.status()

    def stop(self) -> dict:
        with self._lock:
            self._running = False
            self._stop_event.set()
            thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=2.0)
        with self._lock:
            self._thread = None
            return self.status()

    def set_interval(self, interval_seconds: int) -> dict:
        with self._lock:
            self._interval = max(1, min(int(interval_seconds), 3600))
            return self.status()

    def _run_loop(self):
        while not self._stop_event.is_set():
            try:
                session = database.get_session()
                try:
                    self.step_all(session)
                    session.commit()
                except Exception:
                    session.rollback()
                finally:
                    session.remove()
            except Exception:
                pass
            with self._lock:
                wait_s = self._interval
            if self._stop_event.wait(timeout=wait_s):
                break

    def _next_value(self, sensor: Sensor):
        cfg = sensor.configuration or {}
        sim_cfg = cfg.get("simulation") or {}
        profile = DEFAULT_SIM_PROFILES.get(
            sensor.measurement_type,
            {"min": 0.0, "max": 100.0, "base": 50.0, "step": 1.0},
        )

        if sensor.unit == "boolean":
            prob = float(sim_cfg.get("probability", profile.get("probability", 0.12)))
            current = bool(round(sensor.current_value)) if sensor.current_value is not None else False
            # Sticky Markov transition avoids rapid flickering
            if current:
                return random.random() < 0.65
            return random.random() < prob

        low = float(sim_cfg.get("min", profile.get("min", 0.0)))
        high = float(sim_cfg.get("max", profile.get("max", 100.0)))
        base = float(sim_cfg.get("base", profile.get("base", (low + high) / 2.0)))
        step = float(sim_cfg.get("step", profile.get("step", (high - low) * 0.03)))

        prev = sensor.current_value if sensor.current_value is not None else base
        # Mean-reverting smooth step
        pull = (base - prev) * 0.08
        delta = random.uniform(-step, step) + pull
        nxt = max(low, min(high, prev + delta))
        return round(nxt, 2)

    def _build_raw_equivalent(self, sensor: Sensor, calibrated_val) -> float | None:
        if sensor.measurement_type != "soil_moisture" or not isinstance(
            calibrated_val, (int, float)
        ):
            return None
        cal = (sensor.configuration or {}).get("calibration") or {}
        raw_dry = cal.get("raw_dry")
        raw_wet = cal.get("raw_wet")
        if raw_dry is None or raw_wet is None:
            return None
        dry_f = float(raw_dry)
        wet_f = float(raw_wet)
        if dry_f == wet_f:
            return None
        raw = dry_f - (float(calibrated_val) / 100.0) * (dry_f - wet_f)
        return round(raw, 0)

    def step_sensor(self, session: Session, sensor_id: str) -> dict:
        sensor = session.get(Sensor, sensor_id)
        if not sensor:
            raise LookupError(f"Sensor '{sensor_id}' not found.")
        if not sensor.enabled:
            raise ValueError(f"Sensor '{sensor_id}' is disabled.")

        device_id = sensor.device_id or "ESP32_01"
        device = session.get(Device, device_id)
        if device and device.operating_mode == "HARDWARE":
            raise ValueError(
                f"Device '{device_id}' is in HARDWARE mode; simulation will not overwrite real hardware."
            )

        val = self._next_value(sensor)
        raw_val = self._build_raw_equivalent(sensor, val)
        reading_item = {
            "sensor_id": sensor.sensor_id,
            "measurement": sensor.measurement_type,
            "value": val,
            "unit": sensor.unit,
        }
        if raw_val is not None:
            reading_item["raw_value"] = raw_val

        result = SensorDataService.ingest_batch(
            session,
            {
                "device_id": device_id,
                "timestamp": utc_now().isoformat() + "Z",
                "data_source": "simulated",
                "readings": [reading_item],
            },
            require_auth=False,
            default_data_source="simulated",
        )
        with self._lock:
            self._last_tick_at = utc_now()
            self._ticks_completed += 1
        return result

    def step_all(self, session: Session) -> dict:
        sensors = (
            session.query(Sensor)
            .filter(Sensor.enabled.is_(True), Sensor.role == "sensor")
            .all()
        )
        grouped: dict[str, list[dict]] = {}
        for sensor in sensors:
            sim_cfg = (sensor.configuration or {}).get("simulation") or {}
            if not sim_cfg.get("enabled", False):
                continue
            dev_id = sensor.device_id or "ESP32_01"
            device = session.get(Device, dev_id)
            if device and device.operating_mode != "SIMULATION":
                continue

            val = self._next_value(sensor)
            raw_val = self._build_raw_equivalent(sensor, val)
            item = {
                "sensor_id": sensor.sensor_id,
                "measurement": sensor.measurement_type,
                "value": val,
                "unit": sensor.unit,
            }
            if raw_val is not None:
                item["raw_value"] = raw_val
            grouped.setdefault(dev_id, []).append(item)

        ts_str = utc_now().isoformat() + "Z"
        results = []
        for dev_id, items in grouped.items():
            res = SensorDataService.ingest_batch(
                session,
                {
                    "device_id": dev_id,
                    "timestamp": ts_str,
                    "data_source": "simulated",
                    "readings": items,
                },
                require_auth=False,
                default_data_source="simulated",
            )
            results.append(res)

        with self._lock:
            self._last_tick_at = utc_now()
            self._ticks_completed += 1
        return {"devices_updated": len(results), "results": results}

    def set_manual_value(self, session: Session, sensor_id: str, value) -> dict:
        sensor = session.get(Sensor, sensor_id)
        if not sensor:
            raise LookupError(f"Sensor '{sensor_id}' not found.")
        device_id = sensor.device_id or "ESP32_01"
        raw_val = self._build_raw_equivalent(sensor, value)
        item = {
            "sensor_id": sensor.sensor_id,
            "measurement": sensor.measurement_type,
            "value": value,
            "unit": sensor.unit,
        }
        if raw_val is not None:
            item["raw_value"] = raw_val

        return SensorDataService.ingest_batch(
            session,
            {
                "device_id": device_id,
                "timestamp": utc_now().isoformat() + "Z",
                "data_source": "simulated",
                "readings": [item],
            },
            require_auth=False,
            default_data_source="simulated",
        )

    def set_sensor_simulation_enabled(
        self, session: Session, sensor_id: str, enabled: bool
    ) -> dict:
        sensor = session.get(Sensor, sensor_id)
        if not sensor:
            raise LookupError(f"Sensor '{sensor_id}' not found.")
        cfg = dict(sensor.configuration or {})
        sim = dict(cfg.get("simulation") or {})
        if not sim and sensor.measurement_type in DEFAULT_SIM_PROFILES:
            sim.update(DEFAULT_SIM_PROFILES[sensor.measurement_type])
        sim["enabled"] = bool(enabled)
        cfg["simulation"] = sim
        sensor.configuration = cfg
        flag_modified(sensor, "configuration")
        if enabled:
            sensor.status = "SIMULATED"
            sensor.data_source = "simulated"
        session.flush()
        return sensor.to_dict()

    def generate_historical_data(
        self, session: Session, hours: int = 24, step_minutes: int = 30
    ) -> dict:
        """Backfill smooth simulated historical points for enabled simulated sensors."""
        hours = max(1, min(int(hours), 168))
        step_minutes = max(5, min(int(step_minutes), 180))
        sensors = (
            session.query(Sensor)
            .filter(Sensor.enabled.is_(True), Sensor.role == "sensor")
            .all()
        )
        sim_sensors = [
            s
            for s in sensors
            if ((s.configuration or {}).get("simulation") or {}).get("enabled", False)
        ]
        if not sim_sensors:
            return {"inserted": 0}

        now = utc_now()
        points = max(1, (hours * 60) // step_minutes)
        inserted = 0

        for idx in range(points, 0, -1):
            ts = now - timedelta(minutes=idx * step_minutes)
            # Diurnal wave for realistic day/night temperature & humidity shifts
            phase = ((24 - ((idx * step_minutes) / 60.0) % 24) / 24.0) * 2.0 * math.pi
            diurnal = math.sin(phase - math.pi / 2)

            by_device: dict[str, list[dict]] = {}
            for s in sim_sensors:
                profile = DEFAULT_SIM_PROFILES.get(
                    s.measurement_type,
                    {"min": 0.0, "max": 100.0, "base": 50.0, "step": 1.0},
                )
                sim_cfg = (s.configuration or {}).get("simulation") or {}
                if s.unit == "boolean":
                    val = random.random() < float(sim_cfg.get("probability", 0.1))
                else:
                    low = float(sim_cfg.get("min", profile.get("min", 0.0)))
                    high = float(sim_cfg.get("max", profile.get("max", 100.0)))
                    base = float(sim_cfg.get("base", profile.get("base", (low + high) / 2)))
                    span = (high - low) * 0.18
                    if s.measurement_type == "temperature":
                        target = base + diurnal * 4.5 + random.uniform(-0.8, 0.8)
                    elif s.measurement_type == "humidity":
                        target = base - diurnal * 9.0 + random.uniform(-2.0, 2.0)
                    elif s.measurement_type == "light_intensity":
                        target = max(low, base + diurnal * 22000 + random.uniform(-1500, 1500))
                    else:
                        target = base + random.uniform(-span, span)
                    val = round(max(low, min(high, target)), 2)

                item = {
                    "sensor_id": s.sensor_id,
                    "measurement": s.measurement_type,
                    "value": val,
                    "unit": s.unit,
                }
                raw = self._build_raw_equivalent(s, val)
                if raw is not None:
                    item["raw_value"] = raw
                by_device.setdefault(s.device_id or "ESP32_01", []).append(item)

            ts_iso = ts.isoformat() + "Z"
            for dev_id, items in by_device.items():
                res = SensorDataService.ingest_batch(
                    session,
                    {
                        "device_id": dev_id,
                        "timestamp": ts_iso,
                        "data_source": "simulated",
                        "readings": items,
                    },
                    require_auth=False,
                    default_data_source="simulated",
                )
                inserted += res["accepted_count"]

        return {"inserted": inserted, "hours": hours, "step_minutes": step_minutes}


simulator = SensorSimulator()

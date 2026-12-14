"""Configurable AlertEngine with duplicate suppression and RGB/Buzzer state logic."""

from datetime import timedelta
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from config import Config
from models import Alert, Device, Sensor, SystemSetting, format_iso_utc, utc_now


class AlertEngine:
    """Evaluates telemetry against thresholds and manages hardware alert indicators."""

    @staticmethod
    def _recent_duplicate_exists(
        session: Session,
        sensor_id: str | None,
        alert_type: str,
        cooldown_seconds: int,
    ) -> bool:
        cutoff = utc_now() - timedelta(seconds=cooldown_seconds)
        query = session.query(Alert).filter(
            Alert.alert_type == alert_type,
            Alert.timestamp >= cutoff,
        )
        if sensor_id is not None:
            query = query.filter(Alert.sensor_id == sensor_id)
        else:
            query = query.filter(Alert.sensor_id.is_(None))
        return query.first() is not None

    @classmethod
    def create_alert(
        cls,
        session: Session,
        *,
        sensor_id: str | None,
        device_id: str | None,
        alert_type: str,
        severity: str,
        message: str,
        value_snapshot: str | None = None,
        cooldown_seconds: int = Config.ALERT_COOLDOWN_SECONDS,
    ) -> Alert | None:
        """Create an alert unless an identical alert occurred within cooldown."""
        if cls._recent_duplicate_exists(session, sensor_id, alert_type, cooldown_seconds):
            return None

        alert = Alert(
            sensor_id=sensor_id,
            device_id=device_id,
            alert_type=alert_type,
            severity=severity,
            message=message,
            value_snapshot=value_snapshot,
            timestamp=utc_now(),
            acknowledged=False,
        )
        session.add(alert)
        session.flush()
        return alert

    @classmethod
    def evaluate_reading(
        cls,
        session: Session,
        sensor: Sensor,
        value: float | bool | None,
        data_source: str,
    ) -> list[dict]:
        """Evaluate a sensor reading against configured thresholds."""
        if value is None or not sensor.enabled:
            return []

        thresholds = (sensor.configuration or {}).get("thresholds") or {}
        if not thresholds:
            return []

        created: list[dict] = []
        src_tag = "[SIMULATED]" if data_source == "simulated" else "[HARDWARE]"

        # Boolean sensors (e.g., rain_detected)
        if sensor.unit == "boolean":
            bool_val = bool(value)
            if thresholds.get("alert_on_true") and bool_val:
                alert_type = (
                    "Rain detected"
                    if sensor.measurement_type == "rain_detected"
                    else f"{sensor.name} triggered"
                )
                alert = cls.create_alert(
                    session,
                    sensor_id=sensor.sensor_id,
                    device_id=sensor.device_id,
                    alert_type=alert_type,
                    severity="Information",
                    message=f"{src_tag} {sensor.name} detected active wet/rain condition. Review irrigation schedule.",
                    value_snapshot="Detected",
                )
                if alert:
                    created.append(alert.to_dict())
                    cls._update_buzzer_latch(session, alert)
            return created

        # Numeric thresholds
        try:
            num = float(value)
        except (TypeError, ValueError):
            return []

        mtype = sensor.measurement_type
        crit_low = thresholds.get("crit_low")
        warn_low = thresholds.get("warn_low")
        crit_high = thresholds.get("crit_high")
        warn_high = thresholds.get("warn_high")

        triggered_severity = None
        triggered_direction = None

        if crit_low is not None and num <= float(crit_low):
            triggered_severity = "Critical"
            triggered_direction = "low"
        elif crit_high is not None and num >= float(crit_high):
            triggered_severity = "Critical"
            triggered_direction = "high"
        elif warn_low is not None and num <= float(warn_low):
            triggered_severity = "Warning"
            triggered_direction = "low"
        elif warn_high is not None and num >= float(warn_high):
            triggered_severity = "Warning"
            triggered_direction = "high"

        if not triggered_severity:
            return []

        alert_type = cls._map_alert_type(mtype, triggered_direction, sensor.name)
        limit_val = (
            crit_low
            if (triggered_severity == "Critical" and triggered_direction == "low")
            else crit_high
            if (triggered_severity == "Critical" and triggered_direction == "high")
            else warn_low
            if triggered_direction == "low"
            else warn_high
        )
        msg = (
            f"{src_tag} {sensor.name} ({sensor.sensor_id}) reported {num:.2f} {sensor.unit}, "
            f"breaching {triggered_severity.lower()} {triggered_direction} threshold ({limit_val} {sensor.unit})."
        )
        alert = cls.create_alert(
            session,
            sensor_id=sensor.sensor_id,
            device_id=sensor.device_id,
            alert_type=alert_type,
            severity=triggered_severity,
            message=msg,
            value_snapshot=f"{num:.2f} {sensor.unit}",
        )
        if alert:
            created.append(alert.to_dict())
            if triggered_severity in {"Critical", "Warning"}:
                cls._update_buzzer_latch(session, alert)
        return created

    @staticmethod
    def _map_alert_type(measurement_type: str, direction: str, sensor_name: str) -> str:
        mapping = {
            ("soil_moisture", "low"): "Low soil moisture",
            ("temperature", "high"): "High temperature",
            ("temperature", "low"): "Low temperature",
            ("humidity", "low"): "Low humidity",
            ("humidity", "high"): "High humidity",
            ("water_level", "low"): "Low water level",
            ("soil_ph", "low"): "Abnormal soil pH",
            ("soil_ph", "high"): "Abnormal soil pH",
        }
        return mapping.get(
            (measurement_type, direction),
            f"{direction.capitalize()} {sensor_name}",
        )

    @classmethod
    def check_stale_sensors(
        cls, session: Session, stale_seconds: int = Config.SENSOR_STALE_SECONDS
    ) -> list[dict]:
        """Mark stale hardware sensors as DISCONNECTED and raise alerts if needed."""
        cutoff = utc_now() - timedelta(seconds=stale_seconds)
        created: list[dict] = []

        hardware_sensors = (
            session.query(Sensor)
            .filter(
                Sensor.enabled.is_(True),
                Sensor.data_source == "hardware",
                Sensor.status == "CONNECTED",
            )
            .all()
        )
        for sensor in hardware_sensors:
            if sensor.last_updated and sensor.last_updated < cutoff:
                sensor.status = "DISCONNECTED"
                alert = cls.create_alert(
                    session,
                    sensor_id=sensor.sensor_id,
                    device_id=sensor.device_id,
                    alert_type="Outdated sensor data",
                    severity="Warning",
                    message=(
                        f"Hardware sensor {sensor.name} ({sensor.sensor_id}) has not sent data "
                        f"for over {stale_seconds}s and is now marked DISCONNECTED."
                    ),
                )
                if alert:
                    created.append(alert.to_dict())

        hardware_devices = (
            session.query(Device)
            .filter(Device.operating_mode == "HARDWARE", Device.status == "online")
            .all()
        )
        for device in hardware_devices:
            if device.last_seen and device.last_seen < cutoff:
                device.status = "offline"
                alert = cls.create_alert(
                    session,
                    sensor_id=None,
                    device_id=device.device_id,
                    alert_type="Device offline",
                    severity="Critical",
                    message=f"Device {device.device_id} ({device.name}) missed heartbeat window.",
                )
                if alert:
                    created.append(alert.to_dict())

        if created:
            session.flush()
        return created

    @staticmethod
    def _update_buzzer_latch(session: Session, alert: Alert):
        """Track buzzer cooldown so repeated alerts do not buzz continuously."""
        now = utc_now()
        setting = session.get(SystemSetting, "buzzer_state")
        state = dict(setting.value) if setting else {}
        last_triggered_iso = state.get("last_triggered_at")
        muted_until_iso = state.get("muted_until")

        if muted_until_iso:
            try:
                from datetime import datetime

                if datetime.fromisoformat(muted_until_iso.rstrip("Z")) > now:
                    return
            except ValueError:
                pass

        if last_triggered_iso:
            try:
                from datetime import datetime

                last_dt = datetime.fromisoformat(last_triggered_iso.rstrip("Z"))
                if (now - last_dt).total_seconds() < Config.BUZZER_COOLDOWN_SECONDS:
                    return
            except ValueError:
                pass

        new_state = {
            "last_triggered_at": format_iso_utc(now),
            "last_alert_id": alert.id,
            "last_reason": alert.alert_type,
            "muted_until": state.get("muted_until"),
            "sound_enabled": state.get("sound_enabled", True),
        }
        if setting:
            setting.value = new_state
            setting.updated_at = now
        else:
            session.add(SystemSetting(key="buzzer_state", value=new_state, updated_at=now))

    @staticmethod
    def record_reported_hardware_status(session: Session, device: Device, hw_status: dict) -> None:
        """Persist actual RGB LED & buzzer state reported by device firmware."""
        if not isinstance(hw_status, dict):
            return
        meta = dict(device.metadata_json or {})
        meta["reported_hardware_status"] = {
            "rgb_led": hw_status.get("rgb_led") if isinstance(hw_status.get("rgb_led"), dict) else {},
            "buzzer": hw_status.get("buzzer") if isinstance(hw_status.get("buzzer"), dict) else {},
            "reported_at": format_iso_utc(utc_now()),
        }
        device.metadata_json = meta
        flag_modified(device, "metadata_json")

    @staticmethod
    def get_hardware_indicator_state(session: Session) -> dict:
        """Compute alert indicator state, live rain status, and honest firmware-reported RGB/Buzzer status."""
        active_alerts = (
            session.query(Alert)
            .filter(Alert.acknowledged.is_(False))
            .order_by(Alert.timestamp.desc())
            .all()
        )
        critical_alerts = [a for a in active_alerts if a.severity == "Critical"]
        warning_alerts = [a for a in active_alerts if a.severity == "Warning"]

        rain_sensor = session.get(Sensor, "rain_01")
        rain_dict = rain_sensor.to_dict() if rain_sensor else None
        rain_status = (
            rain_dict.get("rain_status")
            if rain_dict and rain_dict.get("rain_status")
            else {"state": "DATA UNAVAILABLE", "color": "grey", "rain_detected": None}
        )
        is_raining = bool(rain_status.get("rain_detected") is True)

        if critical_alerts:
            rgb_color = "Red"
            rgb_label = "Critical"
            rgb_hex = "#dc2626"
            alert_mode = "CRITICAL"
            buzzer_pattern = "CRITICAL_BEEP"
        elif warning_alerts:
            rgb_color = "Yellow"
            rgb_label = "Warning"
            rgb_hex = "#eab308"
            alert_mode = "WARNING"
            buzzer_pattern = "WARNING_BEEP"
        elif is_raining:
            rgb_color = "Yellow"
            rgb_label = "Rain Detected"
            rgb_hex = "#eab308"
            alert_mode = "RAIN_DETECTED"
            buzzer_pattern = "WARNING_BEEP"
        else:
            rgb_color = "Green"
            rgb_label = "Normal"
            rgb_hex = "#16a34a"
            alert_mode = "NORMAL"
            buzzer_pattern = "OFF"

        buzzer_setting = session.get(SystemSetting, "buzzer_state")
        bstate = dict(buzzer_setting.value) if buzzer_setting else {}
        now = utc_now()
        sound_enabled = bool(bstate.get("sound_enabled", True))

        cooldown_remaining = 0
        last_trig = bstate.get("last_triggered_at")
        if last_trig:
            try:
                from datetime import datetime

                elapsed = (now - datetime.fromisoformat(last_trig.rstrip("Z"))).total_seconds()
                cooldown_remaining = max(0, int(Config.BUZZER_COOLDOWN_SECONDS - elapsed))
            except ValueError:
                pass

        is_muted = False
        if bstate.get("muted_until"):
            try:
                from datetime import datetime

                is_muted = datetime.fromisoformat(bstate["muted_until"].rstrip("Z")) > now
            except ValueError:
                pass

        if not sound_enabled or is_muted:
            effective_pattern = "OFF"
        else:
            effective_pattern = buzzer_pattern

        buzzer_recommended = bool(critical_alerts or warning_alerts or is_raining) and sound_enabled and not is_muted
        hardware_devices = (
            session.query(Device).filter(Device.operating_mode == "HARDWARE").count()
        )

        primary_dev = session.get(Device, "ESP32_01")
        reported = (
            (primary_dev.metadata_json or {}).get("reported_hardware_status")
            if primary_dev
            else None
        ) or {}
        rep_rgb = reported.get("rgb_led") or {}
        rep_buz = reported.get("buzzer") or {}
        reported_at = reported.get("reported_at")

        # Check whether firmware explicitly reported hardware_status recently
        has_rgb_report = bool(rep_rgb)
        has_buz_report = bool(rep_buz)

        rgb_hw_enabled = rep_rgb.get("hardware_enabled") if has_rgb_report else None
        rgb_verified = bool(rep_rgb.get("verified", False)) if has_rgb_report else False
        rgb_active = rep_rgb.get("active") if has_rgb_report else None
        rgb_reported_color = rep_rgb.get("color") if has_rgb_report else None
        rgb_reported_state = (
            rep_rgb.get("state", "REPORTED_BY_FIRMWARE")
            if has_rgb_report
            else "NOT_REPORTED"
        )

        buz_hw_enabled = rep_buz.get("hardware_enabled") if has_buz_report else None
        buz_verified = bool(rep_buz.get("verified", False)) if has_buz_report else False
        buz_reported_output = rep_buz.get("output_state", "OFF") if has_buz_report else "NOT_REPORTED"

        if not sound_enabled:
            effective_rgb_state = "Disabled" if not active_alerts and not is_raining else rgb_label
        else:
            effective_rgb_state = rgb_label

        if hardware_devices == 0:
            mode_note = "Advisory preview only — primary controller is in SIMULATION/OFFLINE mode."
        elif has_rgb_report:
            mode_note = "NodeMCU ESP8266 in HARDWARE mode with firmware-reported RGB LED state."
        else:
            mode_note = (
                "NodeMCU ESP8266 in HARDWARE mode. Firmware has not reported physical RGB LED state "
                "in telemetry; rain status is tracked separately from live rain_01 readings."
            )

        return {
            "rain_status": rain_status,
            "rgb_led": {
                "color": rgb_color,
                "state": effective_rgb_state,
                "alert_mode": alert_mode,
                "hex": rgb_hex,
                "hardware_enabled": rgb_hw_enabled,
                "verified": rgb_verified,
                "active": rgb_active,
                "common_type": rep_rgb.get("common_type", "common_cathode" if has_rgb_report else "unreported"),
                "reported_color": rgb_reported_color,
                "reported_state": rgb_reported_state,
                "reported_at": reported_at,
                "pins": {
                    "red": Config.DEFAULT_HARDWARE_PIN_PROFILE["rgb_red"],
                    "green": Config.DEFAULT_HARDWARE_PIN_PROFILE["rgb_green"],
                    "blue": Config.DEFAULT_HARDWARE_PIN_PROFILE["rgb_blue"],
                },
            },
            "buzzer": {
                "recommended_active": buzzer_recommended,
                "pattern": effective_pattern,
                "sound_enabled": sound_enabled,
                "hardware_enabled": bool(buz_hw_enabled),
                "verified": buz_verified,
                "hardware_command_dispatched": bool(hardware_devices > 0 and buz_hw_enabled and buzzer_recommended),
                "reported_output_state": buz_reported_output,
                "reported_pattern": rep_buz.get("pattern", "OFF"),
                "reported_at": reported_at,
                "pin": Config.DEFAULT_HARDWARE_PIN_PROFILE["buzzer_digital"],
                "cooldown_seconds": Config.BUZZER_COOLDOWN_SECONDS,
                "cooldown_remaining_seconds": cooldown_remaining,
                "max_pulse_seconds": Config.BUZZER_MAX_ON_SECONDS,
                "muted": is_muted,
                "muted_until": bstate.get("muted_until"),
                "last_triggered_at": last_trig,
                "last_reason": bstate.get("last_reason"),
            },
            "indicator_command": {
                "rgb_color": rgb_color.upper(),
                "alert_level": alert_mode,
                "buzzer_pattern": effective_pattern,
                "buzzer_muted": is_muted,
                "sound_enabled": sound_enabled,
                "cooldown_seconds": Config.BUZZER_COOLDOWN_SECONDS,
            },
            "active_critical_count": len(critical_alerts),
            "active_warning_count": len(warning_alerts),
            "mode_note": mode_note,
        }

    @staticmethod
    def get_hardware_status_panel(session: Session) -> dict:
        """Assemble full Hardware Status panel snapshot for NodeMCU, sensors, rain status, RGB LED, and buzzer."""
        dev = session.get(Device, "ESP32_01")
        sensors = (
            session.query(Sensor)
            .filter(Sensor.sensor_id.in_(["soil_moisture_01", "temperature_01", "humidity_01", "rain_01"]))
            .all()
        )
        by_id = {s.sensor_id: s.to_dict() for s in sensors}
        last_updates = [s["last_updated"] for s in by_id.values() if s.get("last_updated")]
        latest_update = max(last_updates) if last_updates else (format_iso_utc(dev.last_seen) if dev else None)
        indicators = AlertEngine.get_hardware_indicator_state(session)

        return {
            "controller": dev.to_dict(include_token=False) if dev else None,
            "sensors": {
                "soil_moisture": by_id.get("soil_moisture_01"),
                "temperature": by_id.get("temperature_01"),
                "humidity": by_id.get("humidity_01"),
                "rain": by_id.get("rain_01"),
            },
            "rain_status": indicators["rain_status"],
            "rgb_led": indicators["rgb_led"],
            "buzzer": indicators["buzzer"],
            "last_data_update": latest_update,
            "environment_status": indicators["rgb_led"]["state"],
            "active_critical_count": indicators["active_critical_count"],
            "active_warning_count": indicators["active_warning_count"],
            "mode_note": indicators["mode_note"],
        }

    @staticmethod
    def mute_buzzer(session: Session, minutes: int = 15) -> dict:
        now = utc_now()
        setting = session.get(SystemSetting, "buzzer_state")
        state = dict(setting.value) if setting else {}
        state["muted_until"] = format_iso_utc(now + timedelta(minutes=minutes))
        state.setdefault("sound_enabled", True)
        if setting:
            setting.value = state
            setting.updated_at = now
        else:
            session.add(SystemSetting(key="buzzer_state", value=state, updated_at=now))
        session.flush()
        return AlertEngine.get_hardware_indicator_state(session)

    @staticmethod
    def unmute_buzzer(session: Session) -> dict:
        now = utc_now()
        setting = session.get(SystemSetting, "buzzer_state")
        state = dict(setting.value) if setting else {}
        state["muted_until"] = None
        state.setdefault("sound_enabled", True)
        if setting:
            setting.value = state
            setting.updated_at = now
        else:
            session.add(SystemSetting(key="buzzer_state", value=state, updated_at=now))
        session.flush()
        return AlertEngine.get_hardware_indicator_state(session)

    @staticmethod
    def set_sound_enabled(session: Session, enabled: bool) -> dict:
        now = utc_now()
        setting = session.get(SystemSetting, "buzzer_state")
        state = dict(setting.value) if setting else {}
        state["sound_enabled"] = bool(enabled)
        if setting:
            setting.value = state
            setting.updated_at = now
        else:
            session.add(SystemSetting(key="buzzer_state", value=state, updated_at=now))
        session.flush()
        return AlertEngine.get_hardware_indicator_state(session)

    @staticmethod
    def list_alerts(
        session: Session,
        severity: str | None = None,
        acknowledged: bool | None = None,
        limit: int = 100,
    ) -> list[dict]:
        query = session.query(Alert)
        if severity and severity.lower() != "all":
            query = query.filter(Alert.severity == severity)
        if acknowledged is not None:
            query = query.filter(Alert.acknowledged.is_(acknowledged))
        alerts = query.order_by(Alert.timestamp.desc(), Alert.id.desc()).limit(limit).all()
        return [a.to_dict() for a in alerts]

    @staticmethod
    def acknowledge_alert(session: Session, alert_id: int) -> dict:
        alert = session.get(Alert, alert_id)
        if not alert:
            raise LookupError(f"Alert {alert_id} not found.")
        alert.acknowledged = True
        alert.acknowledged_at = utc_now()
        session.flush()
        return alert.to_dict()

    @staticmethod
    def acknowledge_all(session: Session) -> int:
        now = utc_now()
        unacked = session.query(Alert).filter(Alert.acknowledged.is_(False)).all()
        for a in unacked:
            a.acknowledged = True
            a.acknowledged_at = now
        session.flush()
        return len(unacked)

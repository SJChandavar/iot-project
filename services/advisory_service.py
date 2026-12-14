"""Advisory services for Irrigation, Soil Analysis, and Weather Monitoring."""

from sqlalchemy.orm import Session
from models import Sensor, SystemSetting, utc_now


DEFAULT_IRRIGATION_THRESHOLDS = {
    "moisture_critical_low": 25.0,
    "moisture_low": 35.0,
    "moisture_adequate_high": 75.0,
    "high_temp_boost": 34.0,
    "low_humidity_boost": 40.0,
}


class AdvisoryService:
    """Computes domain advisories strictly from real or clearly labelled simulated sensors."""

    @staticmethod
    def get_irrigation_thresholds(session: Session) -> dict:
        setting = session.get(SystemSetting, "irrigation_thresholds")
        if setting and isinstance(setting.value, dict):
            return {**DEFAULT_IRRIGATION_THRESHOLDS, **setting.value}
        return dict(DEFAULT_IRRIGATION_THRESHOLDS)

    @staticmethod
    def update_irrigation_thresholds(session: Session, updates: dict) -> dict:
        current = AdvisoryService.get_irrigation_thresholds(session)
        for key in DEFAULT_IRRIGATION_THRESHOLDS:
            if key in updates and updates[key] is not None:
                current[key] = float(updates[key])
        setting = session.get(SystemSetting, "irrigation_thresholds")
        if setting:
            setting.value = current
            setting.updated_at = utc_now()
        else:
            session.add(
                SystemSetting(
                    key="irrigation_thresholds", value=current, updated_at=utc_now()
                )
            )
        session.flush()
        return current

    @staticmethod
    def _latest_by_measurement(session: Session) -> dict[str, dict]:
        sensors = session.query(Sensor).filter(Sensor.enabled.is_(True)).all()
        mapping: dict[str, dict] = {}
        for s in sensors:
            data = s.to_dict()
            # Prefer real hardware over simulated if multiple exist
            existing = mapping.get(s.measurement_type)
            if not existing or (
                existing["data_source"] != "hardware" and data["data_source"] == "hardware"
            ):
                mapping[s.measurement_type] = data
        return mapping

    @classmethod
    def get_irrigation_advisory(cls, session: Session) -> dict:
        thresholds = cls.get_irrigation_thresholds(session)
        by_type = cls._latest_by_measurement(session)

        moisture = by_type.get("soil_moisture")
        temp = by_type.get("temperature")
        humidity = by_type.get("humidity")
        rain = by_type.get("rain_detected")
        soil_ph = by_type.get("soil_ph")

        actuators = (
            session.query(Sensor)
            .filter(Sensor.role == "actuator", Sensor.status == "CONNECTED")
            .all()
        )
        automation_ready = len(actuators) > 0

        m_val = moisture["numeric_value"] if moisture else None
        t_val = temp["numeric_value"] if temp else None
        h_val = humidity["numeric_value"] if humidity else None
        rain_val = bool(rain["current_value"]) if (rain and rain["current_value"] is not None) else None

        reasons = []
        status = "MONITORING"
        urgency = "info"
        recommendation = "Conditions require monitoring."

        if m_val is None:
            status = "UNAVAILABLE"
            urgency = "warning"
            if moisture and not moisture.get("is_calibrated", True):
                raw_adc = moisture.get("current_raw_value")
                raw_txt = f" (Raw ADC: {raw_adc})" if raw_adc is not None else ""
                recommendation = (
                    f"Soil moisture sensor is not calibrated yet{raw_txt}. "
                    "Calibrate dry and wet soil reference values to enable moisture-based irrigation advisories."
                )
                reasons.append("Resistive soil moisture sensor requires dry/wet reference calibration before % moisture can be computed.")
            else:
                recommendation = "Soil moisture reading unavailable. Connect or simulate a soil moisture sensor."
                reasons.append("No active soil moisture measurement found.")
        elif rain_val is True:
            status = "RAIN_HOLD"
            urgency = "info"
            recommendation = "Rain has been detected. Review irrigation requirements and hold watering."
            reasons.append("FC-37 rain/wetness sensor currently reports wet/rain conditions.")
            if m_val < thresholds["moisture_low"]:
                reasons.append(
                    f"Soil moisture is {m_val:.1f}%, but surface wetness is active — verify rainfall penetration before irrigating."
                )
        elif m_val <= thresholds["moisture_critical_low"]:
            status = "IRRIGATE_URGENT"
            urgency = "critical"
            recommendation = "Soil moisture is critically low. Irrigation is strongly advised."
            reasons.append(
                f"Soil moisture ({m_val:.1f}%) is at or below critical threshold ({thresholds['moisture_critical_low']}%)."
            )
        elif m_val <= thresholds["moisture_low"]:
            status = "IRRIGATE_RECOMMENDED"
            urgency = "warning"
            recommendation = "Soil moisture is low. Irrigation may be required."
            reasons.append(
                f"Soil moisture ({m_val:.1f}%) is below low threshold ({thresholds['moisture_low']}%)."
            )
        elif m_val > thresholds["moisture_adequate_high"]:
            status = "ADEQUATE_HIGH"
            urgency = "info"
            recommendation = "Soil moisture is high. Do not irrigate; check drainage."
            reasons.append(
                f"Soil moisture ({m_val:.1f}%) exceeds upper threshold ({thresholds['moisture_adequate_high']}%)."
            )
        else:
            status = "ADEQUATE"
            urgency = "success"
            recommendation = "Soil moisture is adequate. No immediate irrigation required."
            reasons.append(f"Soil moisture ({m_val:.1f}%) is within target band.")

        if t_val is not None and t_val >= thresholds["high_temp_boost"]:
            reasons.append(
                f"High ambient temperature ({t_val:.1f}°C) increases evapotranspiration; monitor moisture closely."
            )
        if h_val is not None and h_val <= thresholds["low_humidity_boost"]:
            reasons.append(
                f"Low relative humidity ({h_val:.1f}%) accelerates soil surface drying."
            )
        if soil_ph and soil_ph.get("numeric_value") is not None:
            reasons.append(
                f"Registered soil pH sensor reports {soil_ph['numeric_value']:.2f} pH."
            )

        data_sources = sorted(
            {
                item["data_source"]
                for item in (moisture, temp, humidity, rain)
                if item and item.get("data_source") not in (None, "none")
            }
        )

        return {
            "status": status,
            "urgency": urgency,
            "recommendation": recommendation,
            "reasons": reasons,
            "data_sources": data_sources,
            "inputs": {
                "soil_moisture": moisture,
                "temperature": temp,
                "humidity": humidity,
                "rain_detected": rain,
                "soil_ph": soil_ph,
            },
            "thresholds": thresholds,
            "automation": {
                "mode": "HARDWARE_READY" if automation_ready else "ADVISORY_ONLY",
                "connected_actuators": [a.to_dict() for a in actuators],
                "pump_activated": False,
                "note": (
                    "Advisory-only mode: no physical pump, relay, or solenoid valve is connected. "
                    "The platform has not activated any physical pump."
                    if not automation_ready
                    else "Compatible actuator hardware registered; safety interlocks required before automated actuation."
                ),
            },
        }

    @classmethod
    def get_soil_analysis(cls, session: Session) -> dict:
        by_type = cls._latest_by_measurement(session)
        expected_metrics = [
            ("soil_moisture", "Soil Moisture", "%", "Sensor not connected"),
            ("soil_temperature", "Soil Temperature", "C", "Sensor not connected"),
            ("soil_ph", "Soil pH", "pH", "Manual input required"),
            ("npk", "Soil NPK", "mg/kg", "Manual input required"),
            ("soil_ec", "Soil Electrical Conductivity (EC)", "mS/cm", "Sensor not connected"),
            ("soil_salinity", "Soil Salinity", "mg/L", "Sensor not connected"),
        ]

        metrics = []
        interpretations = []
        recommendations = []

        for mtype, label, unit, missing_msg in expected_metrics:
            sensor = by_type.get(mtype)
            if sensor and sensor.get("current_value") is not None:
                metrics.append(
                    {
                        "measurement_type": mtype,
                        "label": label,
                        "available": True,
                        "sensor_id": sensor["sensor_id"],
                        "value": sensor["current_value"],
                        "raw_value": sensor.get("current_raw_value"),
                        "is_calibrated": sensor.get("is_calibrated", True),
                        "calibration_status": sensor.get("calibration_status", "calibrated"),
                        "unit": sensor["unit"],
                        "status": sensor["status"],
                        "data_source": sensor["data_source"],
                        "thresholds": sensor.get("thresholds", {}),
                        "last_updated": sensor.get("last_updated"),
                    }
                )
            else:
                uncal_soil = (
                    mtype == "soil_moisture"
                    and sensor is not None
                    and not sensor.get("is_calibrated", True)
                )
                raw_adc = sensor.get("current_raw_value") if sensor else None
                eff_msg = (
                    f"Not calibrated (Raw ADC: {raw_adc})"
                    if uncal_soil and raw_adc is not None
                    else ("Not calibrated" if uncal_soil else missing_msg)
                )
                metrics.append(
                    {
                        "measurement_type": mtype,
                        "label": label,
                        "available": False,
                        "sensor_id": sensor["sensor_id"] if sensor else None,
                        "value": None,
                        "raw_value": raw_adc,
                        "is_calibrated": sensor.get("is_calibrated", False) if sensor else False,
                        "calibration_status": sensor.get("calibration_status", "not_calibrated") if sensor else "not_calibrated",
                        "unit": unit,
                        "status": sensor["status"] if sensor else "NOT CONFIGURED",
                        "data_source": sensor["data_source"] if sensor else "none",
                        "last_updated": sensor.get("last_updated") if sensor else None,
                        "unavailable_label": eff_msg,
                    }
                )

        sm = by_type.get("soil_moisture")
        if sm and not sm.get("is_calibrated", True):
            raw_txt = f" (latest raw ADC: {sm.get('current_raw_value')})" if sm.get("current_raw_value") is not None else ""
            interpretations.append(
                f"Resistive soil moisture sensor is currently NOT CALIBRATED{raw_txt}; percentage moisture is withheld to avoid fabricated values."
            )
            recommendations.append(
                "Collect dry-soil and wet-soil raw ADC readings from pin A0 and enter them in Sensor Management -> Calibrate Soil."
            )
        elif sm and sm.get("numeric_value") is not None:
            v = sm["numeric_value"]
            if v < 30:
                interpretations.append(f"Root-zone moisture ({v:.1f}%) is dry.")
                recommendations.append("Schedule irrigation and verify sensor calibration in local soil texture.")
            elif v > 75:
                interpretations.append(f"Root-zone moisture ({v:.1f}%) is near saturation.")
                recommendations.append("Check field drainage to avoid root hypoxia.")
            else:
                interpretations.append(f"Root-zone moisture ({v:.1f}%) is in a healthy moist range.")

        sph = by_type.get("soil_ph")
        if sph and sph.get("numeric_value") is not None:
            p = sph["numeric_value"]
            if p < 5.5:
                interpretations.append(f"Soil pH ({p:.2f}) is acidic.")
                recommendations.append("Consider agricultural lime after confirming with a lab soil test.")
            elif p > 7.8:
                interpretations.append(f"Soil pH ({p:.2f}) is alkaline.")
                recommendations.append("Monitor micronutrient availability (iron/zinc) and organic matter.")
            else:
                interpretations.append(f"Soil pH ({p:.2f}) is near neutral and favorable for most crops.")

        if not interpretations:
            interpretations.append("Limited soil telemetry available. Connect additional soil probes or enter lab values manually.")

        recommendations.append(
            "Calibration note: Resistive soil moisture raw ADC counts vary significantly between sandy, loamy, and clay soils. Calibrate dry and wet soil reference values per soil type."
        )

        return {
            "metrics": metrics,
            "interpretations": interpretations,
            "recommendations": recommendations,
        }

    @classmethod
    def get_weather_monitoring(cls, session: Session) -> dict:
        by_type = cls._latest_by_measurement(session)
        expected_weather = [
            ("temperature", "Ambient Temperature", "C"),
            ("humidity", "Relative Humidity", "%"),
            ("rain_detected", "Rain / Wetness Detection (FC-37)", "boolean"),
            ("light_intensity", "Light Intensity", "lux"),
            ("uv_index", "UV Index", "UVI"),
            ("pressure", "Atmospheric Pressure", "hPa"),
            ("wind_speed", "Wind Speed", "km/h"),
            ("wind_direction", "Wind Direction", "deg"),
        ]

        items = []
        for mtype, label, unit in expected_weather:
            sensor = by_type.get(mtype)
            if sensor and sensor.get("current_value") is not None and not sensor.get("is_stale", False):
                items.append(
                    {
                        "measurement_type": mtype,
                        "label": label,
                        "available": True,
                        "sensor_id": sensor["sensor_id"],
                        "value": sensor["current_value"],
                        "unit": sensor["unit"],
                        "status": sensor["status"],
                        "data_source": sensor["data_source"],
                        "last_updated": sensor.get("last_updated"),
                        "note": (
                            "FC-37 reports surface rain/wetness detection only, not rainfall depth in mm."
                            if mtype == "rain_detected"
                            else None
                        ),
                    }
                )
            else:
                is_stale = bool(sensor and sensor.get("is_stale", False))
                items.append(
                    {
                        "measurement_type": mtype,
                        "label": label,
                        "available": False,
                        "value": None,
                        "unit": unit,
                        "status": "DISCONNECTED" if is_stale else (sensor["status"] if sensor else "PLANNED"),
                        "data_source": sensor["data_source"] if is_stale else "none",
                        "unavailable_label": "Sensor offline (stale reading)" if is_stale else "Sensor not connected",
                    }
                )

        return {
            "measurements": items,
            "weather_note": "Simulated readings are explicitly labelled SIMULATED and must not be interpreted as real meteorological observations.",
        }

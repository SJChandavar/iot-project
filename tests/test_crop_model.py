"""Tests for AI Crop Recommendation Random Forest training, prefill, and prediction."""


def test_crop_prefill_never_invents_npk_or_rainfall(client):
    # Step simulation so temperature & humidity exist
    client.post("/api/simulator/step", json={})

    res = client.get("/api/crop-recommendation/prefill")
    assert res.status_code == 200
    body = res.get_json()
    fields = body["fields"]

    # Temperature and humidity can be prefilled from active sensors
    assert fields["temperature"]["value"] is not None
    assert fields["temperature"]["source"] == "simulated"
    assert fields["humidity"]["value"] is not None
    assert "soil_moisture_context" in body
    assert body["soil_moisture_context"]["limited_info"] is True

    # NPK, pH, and rainfall must NOT be invented when no sensor is connected
    assert fields["N"]["value"] is None
    assert fields["N"]["source"] == "manual_required"
    assert fields["P"]["value"] is None
    assert fields["K"]["value"] is None
    assert fields["ph"]["value"] is None
    assert fields["rainfall"]["value"] is None


def test_crop_prediction_and_validation(client):
    res = client.post(
        "/api/crop-recommendation",
        json={
            "N": 82,
            "P": 48,
            "K": 40,
            "temperature": 24.5,
            "humidity": 82.0,
            "ph": 6.4,
            "rainfall": 220.0,
            "soil_type": "Loamy",
            "season": "Kharif (Monsoon)",
            "location": "Plot A",
            "data_sources": {
                "N": "manual",
                "P": "manual",
                "K": "manual",
                "temperature": "simulated",
                "humidity": "simulated",
                "ph": "manual",
                "rainfall": "manual",
            },
        },
    )
    assert res.status_code == 200
    body = res.get_json()
    assert body["recommended_crop"]
    assert 0 < body["confidence"] <= 100
    assert len(body["alternatives"]) == 3
    assert len(body["suitability_explanation"]) >= 1
    assert len(body["agricultural_suggestions"]) >= 1
    assert body["soil_moisture_status"]["limited_info"] is True
    assert body["environmental_conditions"]["soil_type"] == "Loamy"
    assert "disclaimer" in body

    # Check history persisted
    hist = client.get("/api/crop-recommendation/history")
    assert hist.status_code == 200
    assert hist.get_json()["count"] == 1

    # Invalid pH rejected
    bad = client.post(
        "/api/crop-recommendation",
        json={
            "N": 80,
            "P": 40,
            "K": 40,
            "temperature": 25,
            "humidity": 60,
            "ph": 19.0,
            "rainfall": 100,
        },
    )
    assert bad.status_code == 400

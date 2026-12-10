from fastapi.testclient import TestClient
from app import app
import setup_local

setup_local.main() if hasattr(setup_local, "main") else None
client = TestClient(app)


def test_frontend_served():
    r = client.get("/")
    assert r.status_code == 200
    assert "Football Injuries" in r.text

    css = client.get("/static/style.css")
    assert css.status_code == 200

    js = client.get("/static/app.js")
    assert js.status_code == 200


def test_prediction_valid():
    r = client.get("/predictions/recovery", params={"injury": "Knock", "age": 25})
    assert r.status_code == 200
    data = r.json()
    assert isinstance(data["estimated_days"], (int, float))
    assert data["historical_min"] <= data["estimated_days"] <= data["historical_max"]
    assert 3 <= data["neighbours"] <= 5
    assert "KNN" in data["method"]
    assert "not medical advice" in data["warning"]


def test_prediction_insufficient_cases():
    r = client.get("/predictions/recovery", params={"injury": "LesionInventadaXYZ", "age": 25})
    assert r.status_code == 422


def test_prediction_invalid_age():
    r_low = client.get("/predictions/recovery", params={"injury": "Knock", "age": 10})
    assert r_low.status_code == 422

    r_high = client.get("/predictions/recovery", params={"injury": "Knock", "age": 80})
    assert r_high.status_code == 422


def test_frontend_api_endpoints():
    assert client.get("/injuries").status_code == 200
    assert client.get("/stats").status_code == 200
    assert client.get("/stats/injuries/top").status_code == 200
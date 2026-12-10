"""Deterministic model and frontend API contract tests (synthetic fixtures)."""
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

import db
from app import app
from evaluate_model import evaluate

client = TestClient(app)


@pytest.fixture(autouse=True)
def prediction_data():
    records = []
    for i, (age, days, games) in enumerate([(25, 10, 2), (25, 20, 4), (24, 30, 5), (26, 40, 6), (27, 50, 8), (40, 90, 12)]):
        records.append({"Season": "23/24", "Injury": "Knock", "Days": days, "Games missed": games,
                        "injury_from_parsed": "2023-01-01", "injury_until_parsed": "2023-06-01",
                        "player_name": f"Test Player {i}", "player_age": age,
                        "player_position": "Midfielder" if i < 5 else "Forward", "club": "Club Test", "league": "Liga Test"})
    with closing(db.connect()) as conn:
        db.replace_all(conn, records)


def test_frontend_served():
    response = client.get("/")
    assert response.status_code == 200 and "Football Injuries" in response.text
    assert client.get("/static/style.css").status_code == 200
    assert client.get("/static/app.js").status_code == 200


def test_prediction_valid():
    response = client.get("/predictions/recovery", params={"injury": "Knock", "age": 25})
    assert response.status_code == 200
    data = response.json()
    assert data["estimated_days"] == 30
    assert data["historical_min"] == 10 and data["historical_max"] == 50
    assert data["estimated_games"] == 5
    assert data["neighbours"] == 5 and data["eligible_cases"] == 6
    assert data["long_absence_cases"] == 3 and data["five_games_cases"] == 3
    assert data["estimated_end_date"] is None
    assert "KNN" in data["method"] and "not medical advice" in data["warning"]


def test_prediction_insufficient_cases():
    assert client.get("/predictions/estimate", params={"injury": "Unknown", "age": 25}).status_code == 422


@pytest.mark.parametrize("age", [10, 80])
def test_prediction_invalid_age(age):
    assert client.get("/predictions/estimate", params={"injury": "Knock", "age": age}).status_code == 422


def test_frontend_api_endpoints():
    for path in ("/injuries", "/stats", "/stats/injuries/top", "/stats/seasons", "/catalog", "/metadata", "/health"):
        assert client.get(path).status_code == 200
    assert client.get("/catalog").json()["injuries"] == ["Knock"]


def test_position_and_projected_date():
    data = client.get("/predictions/estimate", params={"injury": "knock", "age": 25,
                      "position": "Midfielder", "start_date": "2024-01-01"}).json()
    assert data["eligible_cases"] == 5
    assert data["estimated_end_date"] == "2024-01-31"
    assert data["training_cutoff"] == "2024-01-01"


def test_too_few_cases_for_position():
    assert client.get("/predictions/estimate", params={"injury": "Knock", "age": 25, "position": "Forward"}).status_code == 422


def test_no_training_on_future_outcomes():
    assert client.get("/predictions/estimate", params={"injury": "Knock", "age": 25, "start_date": "2023-04-01"}).status_code == 422


def test_evaluation_has_no_future_leakage():
    rows = []
    for i in range(10):
        rows.append({"id": i, "injury": "Knock", "player_age": 25, "days": 10 if i < 8 else 100,
                     "games_missed": 2 if i < 8 else 20, "injury_from_parsed": f"2023-{i + 1:02d}-01",
                     "injury_until_parsed": f"2023-{i + 1:02d}-11"})
    # An early injury with an outcome that would not be known at the split.
    rows[0]["injury_until_parsed"] = "2024-01-01"
    rows[0]["days"] = 365
    result = evaluate(rows)
    assert result["training_records"] == 7 and result["evaluated_records"] == 2
    assert result["knn_mae_days"] == 90 and result["knn_mae_games"] == 18

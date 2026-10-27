import os
from fastapi.testclient import TestClient

# SET ENVIRONMENT VARIABLE

os.environ["ADMIN_API_KEY"] = "test-secret"

from app import app



# INITIALIZE TEST CLIENT

client = TestClient(app)


# TEST HEALTH ENDPOINT

def test_health():
    response = client.get("/health")
    assert response.status_code == 200


# TEST GET SUCCESS

def test_get_injuries_success():
    response = client.get("/injuries?limit=2")
    assert response.status_code == 200
    assert "items" in response.json()


# TEST NOT FOUND 404

def test_get_injury_not_found():
    response = client.get("/injuries/999999")
    assert response.status_code == 404


# TEST VALIDATION ERROR 422

def test_pagination_limit_error():
    response = client.get("/injuries?limit=500")
    assert response.status_code == 422


# TEST UNAUTHORIZED POST 401

def test_create_injury_unauthorized():
    
    # PAYLOAD FOR POST
    
    payload = {
        "Season": "23/24",
        "Injury": "Knock",
        "Days": 5,
        "Games missed": 1,
        "injury_from_parsed": "2023-01-01",
        "injury_until_parsed": "2023-01-06",
        "player_name": "Test",
        "player_age": 25,
        "player_position": "FW",
        "club": "Test FC",
        "league": "Test League"
    }
    
    response = client.post("/injuries", json=payload)
    assert response.status_code == 401


# TEST AUTHORIZED POST 201

def test_create_injury_authorized():
    
    # PAYLOAD FOR POST
    
    payload = {
        "Season": "23/24",
        "Injury": "Knock",
        "Days": 5,
        "Games missed": 1,
        "injury_from_parsed": "2023-01-01",
        "injury_until_parsed": "2023-01-06",
        "player_name": "Test",
        "player_age": 25,
        "player_position": "FW",
        "club": "Test FC",
        "league": "Test League"
    }
    
    # POST WITH HEADER
    
    response = client.post(
        "/injuries", 
        json=payload, 
        headers={"api-key": "test-secret"}
    )
    assert response.status_code == 201
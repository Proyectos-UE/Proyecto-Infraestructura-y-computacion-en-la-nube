import os
import shutil
import tempfile
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient


# TEST ISOLATION
# The suite must never write to the dataset the group works with, so the API
# is pointed at a disposable copy before the application module is imported.

SOURCE_CSV = Path(__file__).parent / "data" / "dataset_injuries.csv"

if not SOURCE_CSV.exists():
    raise RuntimeError(
        f"Dataset not found at {SOURCE_CSV}. "
        "Run 'python ingest.py' once before running the tests."
    )

ORIGINAL_BYTES = SOURCE_CSV.read_bytes()

TEST_DIR = Path(
    tempfile.mkdtemp(prefix="injuries-tests-")
)

TEST_CSV = TEST_DIR / "dataset_injuries.csv"

shutil.copy(SOURCE_CSV, TEST_CSV)

os.environ["ADMIN_API_KEY"] = "test-secret"
os.environ["INJURIES_CSV"] = str(TEST_CSV)

import app as app_module  # noqa: E402
from app import app  # noqa: E402


client = TestClient(app)

ADMIN_HEADERS = {"api-key": "test-secret"}


# PAYLOAD USED BY THE WRITE TESTS

def injury_payload(**overrides):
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
    payload.update(overrides)
    return payload


# RESTORE THE DISPOSABLE DATASET BEFORE EACH TEST

@pytest.fixture(autouse=True)
def restore_dataset():
    shutil.copy(SOURCE_CSV, TEST_CSV)

    app_module.df = app_module.normalize_dataset(
        pd.read_csv(TEST_CSV)
    )

    yield


# TEST HEALTH ENDPOINT

def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


# TEST THE SUITE NEVER TOUCHES THE REAL DATASET

def test_real_dataset_is_never_modified():
    client.post(
        "/injuries",
        json=injury_payload(),
        headers=ADMIN_HEADERS
    )

    assert SOURCE_CSV.read_bytes() == ORIGINAL_BYTES


# TEST GET SUCCESS

def test_get_injuries_success():
    response = client.get("/injuries?limit=2")
    assert response.status_code == 200

    body = response.json()
    assert "items" in body
    assert body["limit"] == 2
    assert body["offset"] == 0
    assert len(body["items"]) <= 2


# TEST A VALID FILTER WITH NO MATCHES IS AN EMPTY PAGE, NOT A 404

def test_get_injuries_empty_result():
    response = client.get("/injuries?club=NoSuchClub")
    assert response.status_code == 200
    assert response.json()["items"] == []
    assert response.json()["total"] == 0


# TEST NOT FOUND 404

def test_get_injury_not_found():
    response = client.get("/injuries/999999")
    assert response.status_code == 404


# TEST DETAIL SUCCESS

def test_get_injury_success():
    response = client.get("/injuries/1")
    assert response.status_code == 200
    assert response.json()["id"] == 1


# TEST MALFORMED ID 422

def test_get_injury_malformed_id():
    response = client.get("/injuries/abc")
    assert response.status_code == 422


# TEST VALIDATION ERROR 422

def test_pagination_limit_error():
    response = client.get("/injuries?limit=500")
    assert response.status_code == 422


# TEST UNAUTHORIZED POST 401

def test_create_injury_unauthorized():
    response = client.post("/injuries", json=injury_payload())
    assert response.status_code == 401


# TEST POST WITH A WRONG KEY 401

def test_create_injury_wrong_key():
    response = client.post(
        "/injuries",
        json=injury_payload(),
        headers={"api-key": "not-the-key"}
    )
    assert response.status_code == 401


# TEST AUTHORIZED POST 201

def test_create_injury_authorized():
    response = client.post(
        "/injuries",
        json=injury_payload(),
        headers=ADMIN_HEADERS
    )
    assert response.status_code == 201

    created = response.json()
    assert created["player_name"] == "Test"

    # The new record must be retrievable afterwards.

    detail = client.get(f"/injuries/{created['id']}")
    assert detail.status_code == 200


# TEST POST REJECTS UNKNOWN FIELDS 422

def test_create_injury_extra_field():
    response = client.post(
        "/injuries",
        json=injury_payload(unexpected="value"),
        headers=ADMIN_HEADERS
    )
    assert response.status_code == 422


# TEST PUT REQUIRES THE COMPLETE REPRESENTATION 422

def test_put_rejects_partial_body():
    response = client.put(
        "/injuries/1",
        json={"club": "Only this field"},
        headers=ADMIN_HEADERS
    )
    assert response.status_code == 422


# TEST PUT REPLACES THE RECORD 200

def test_put_replaces_record():
    response = client.put(
        "/injuries/1",
        json=injury_payload(club="Replaced FC"),
        headers=ADMIN_HEADERS
    )
    assert response.status_code == 200
    assert response.json()["club"] == "Replaced FC"
    assert response.json()["id"] == 1


# TEST PUT ON A MISSING RECORD 404

def test_put_not_found():
    response = client.put(
        "/injuries/999999",
        json=injury_payload(),
        headers=ADMIN_HEADERS
    )
    assert response.status_code == 404


# TEST PATCH APPLIES ONLY THE FIELDS SENT 200

def test_patch_updates_single_field():
    before = client.get("/injuries/1").json()

    response = client.patch(
        "/injuries/1",
        json={"club": "Patched FC"},
        headers=ADMIN_HEADERS
    )
    assert response.status_code == 200

    after = response.json()
    assert after["club"] == "Patched FC"
    assert after["player_name"] == before["player_name"]


# TEST PATCH REJECTS AN EXPLICIT NULL 422

def test_patch_rejects_explicit_null():
    response = client.patch(
        "/injuries/1",
        json={"club": None},
        headers=ADMIN_HEADERS
    )
    assert response.status_code == 422


# TEST PATCH WITH AN EMPTY BODY 422

def test_patch_empty_body():
    response = client.patch(
        "/injuries/1",
        json={},
        headers=ADMIN_HEADERS
    )
    assert response.status_code == 422


# TEST PATCH WITHOUT CREDENTIALS 401

def test_patch_unauthorized():
    response = client.patch(
        "/injuries/1",
        json={"club": "Nope"}
    )
    assert response.status_code == 401


# TEST DELETE RETURNS 204 WITHOUT A BODY

def test_delete_injury():
    response = client.delete(
        "/injuries/1",
        headers=ADMIN_HEADERS
    )
    assert response.status_code == 204
    assert response.content == b""

    assert client.get("/injuries/1").status_code == 404


# TEST DELETE WITHOUT CREDENTIALS 401

def test_delete_unauthorized():
    response = client.delete("/injuries/1")
    assert response.status_code == 401


# TEST DELETE ON A MISSING RECORD 404

def test_delete_not_found():
    response = client.delete(
        "/injuries/999999",
        headers=ADMIN_HEADERS
    )
    assert response.status_code == 404


# TEST GENERAL STATISTICS

def test_stats():
    response = client.get("/stats")
    assert response.status_code == 200
    assert "total_injuries" in response.json()


# TEST STATISTICS FOR A MISSING PLAYER 404

def test_player_stats_not_found():
    response = client.get("/stats/player/Nobody")
    assert response.status_code == 404


# TEST TOP INJURIES

def test_top_injuries():
    response = client.get("/stats/injuries/top")
    assert response.status_code == 200
    assert isinstance(response.json(), list)

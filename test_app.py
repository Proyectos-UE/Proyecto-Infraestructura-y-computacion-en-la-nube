import logging

import pytest
from fastapi.testclient import TestClient

import db


# conftest.py configures a temporary database before collection.
REAL_DATABASE = db.DEFAULT_DATABASE_FILE
TEST_DATABASE = db.database_file()

SEED = [
    {
        "Season": "23/24",
        "Injury": "Hamstring Injury",
        "Days": 21,
        "Games missed": 4,
        "injury_from_parsed": "2023-09-15",
        "injury_until_parsed": "2023-10-06",
        "player_name": "Kevin De Bruyne",
        "player_age": 32,
        "player_position": "Midfielder",
        "club": "Manchester City",
        "league": "Premier League"
    },
    {
        "Season": "23/24",
        "Injury": "Ankle Sprain",
        "Days": 14,
        "Games missed": 2,
        "injury_from_parsed": "2023-11-01",
        "injury_until_parsed": "2023-11-15",
        "player_name": "Vinicius Junior",
        "player_age": 23,
        "player_position": "Forward",
        "club": "Real Madrid",
        "league": "La Liga"
    },
    {
        "Season": "22/23",
        "Injury": "Hamstring Injury",
        "Days": 7,
        "Games missed": 1,
        "injury_from_parsed": "2022-12-01",
        "injury_until_parsed": "2022-12-08",
        "player_name": "Pedri",
        "player_age": 21,
        "player_position": "Midfielder",
        "club": "FC Barcelona",
        "league": "La Liga"
    }
]


def seed_database():
    connection = db.connect(TEST_DATABASE)

    try:
        db.initialize(connection)
        db.replace_all(connection, SEED)

    finally:
        connection.close()


seed_database()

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


# RESTORE THE DISPOSABLE DATABASE BEFORE EACH TEST

@pytest.fixture(autouse=True)
def restore_database():
    seed_database()
    yield



def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}



def test_real_database_is_never_modified():
    before = (
        REAL_DATABASE.stat().st_mtime_ns
        if REAL_DATABASE.exists()
        else None
    )

    client.post(
        "/injuries",
        json=injury_payload(),
        headers=ADMIN_HEADERS
    )

    after = (
        REAL_DATABASE.stat().st_mtime_ns
        if REAL_DATABASE.exists()
        else None
    )

    assert before == after



def test_get_injuries_success():
    response = client.get("/injuries?limit=2")
    assert response.status_code == 200

    body = response.json()
    assert body["total"] == len(SEED)
    assert body["limit"] == 2
    assert body["offset"] == 0
    assert len(body["items"]) == 2



def test_pagination_offset():
    first = client.get("/injuries?limit=2&offset=0").json()
    second = client.get("/injuries?limit=2&offset=2").json()

    assert [item["id"] for item in first["items"]] == [1, 2]
    assert [item["id"] for item in second["items"]] == [3]
    assert second["total"] == len(SEED)



def test_get_injuries_empty_result():
    response = client.get("/injuries?club=NoSuchClub")
    assert response.status_code == 200
    assert response.json()["items"] == []
    assert response.json()["total"] == 0



def test_filter_is_case_insensitive_substring():
    response = client.get("/injuries?club=madrid")
    assert response.status_code == 200

    items = response.json()["items"]
    assert len(items) == 1
    assert items[0]["club"] == "Real Madrid"



def test_filter_escapes_wildcards():
    response = client.get("/injuries?club=%25")
    assert response.status_code == 200
    assert response.json()["total"] == 0



def test_season_filter_is_exact():
    assert client.get("/injuries?season=23/24").json()["total"] == 2
    assert client.get("/injuries?season=23").json()["total"] == 0



def test_combined_filters():
    response = client.get("/injuries?league=La Liga&season=23/24")
    assert response.json()["total"] == 1



def test_get_injury_not_found():
    response = client.get("/injuries/999999")
    assert response.status_code == 404



def test_get_injury_success():
    response = client.get("/injuries/1")
    assert response.status_code == 200
    assert response.json()["id"] == 1
    assert response.json()["player_name"] == "Kevin De Bruyne"



def test_contract_field_names():
    body = client.get("/injuries/1").json()

    assert set(body) == {
        "id",
        "Season",
        "Injury",
        "Days",
        "Games missed",
        "injury_from_parsed",
        "injury_until_parsed",
        "player_name",
        "player_age",
        "player_position",
        "club",
        "league"
    }



def test_get_injury_malformed_id():
    response = client.get("/injuries/abc")
    assert response.status_code == 422



def test_pagination_limit_error():
    response = client.get("/injuries?limit=500")
    assert response.status_code == 422



def test_create_injury_unauthorized():
    response = client.post("/injuries", json=injury_payload())
    assert response.status_code == 401



def test_create_injury_wrong_key():
    response = client.post(
        "/injuries",
        json=injury_payload(),
        headers={"api-key": "not-the-key"}
    )
    assert response.status_code == 401


# TEST A NON-ASCII KEY IS REFUSED INSTEAD OF CRASHING
# compare_digest raises on str arguments outside ASCII, so a key carrying an
# accent used to surface as an unhandled error rather than a 401. The header
# is sent as bytes because that is how it travels on the wire, and the server
# decodes it as latin-1.

def test_create_injury_non_ascii_key():
    response = client.post(
        "/injuries",
        json=injury_payload(),
        headers={b"api-key": "clavé-incorrecta".encode("latin-1")}
    )
    assert response.status_code == 401



def test_create_injury_authorized():
    response = client.post(
        "/injuries",
        json=injury_payload(),
        headers=ADMIN_HEADERS
    )
    assert response.status_code == 201
    assert response.headers["Location"] == f"/injuries/{response.json()['id']}"

    created = response.json()
    assert created["player_name"] == "Test"
    assert created["id"] == len(SEED) + 1

    detail = client.get(f"/injuries/{created['id']}")
    assert detail.status_code == 200



def test_ids_do_not_collide_after_delete():
    client.delete("/injuries/3", headers=ADMIN_HEADERS)

    created = client.post(
        "/injuries",
        json=injury_payload(),
        headers=ADMIN_HEADERS
    ).json()

    assert created["id"] == 4



def test_create_injury_extra_field():
    response = client.post(
        "/injuries",
        json=injury_payload(unexpected="value"),
        headers=ADMIN_HEADERS
    )
    assert response.status_code == 422



def test_create_injury_negative_days():
    response = client.post(
        "/injuries",
        json=injury_payload(Days=-1),
        headers=ADMIN_HEADERS
    )
    assert response.status_code == 422


# TEST THE TWO DATE FIELDS HOLD REAL DATES 422
# ingest.py already validates them as dates, so the write endpoints must not
# be a way to store something the ingestion would have refused.

@pytest.mark.parametrize(
    "value",
    [
        "patata",
        "31/02/2023",
        "2023-13-01",
        ""
    ]
)
def test_create_injury_rejects_an_invalid_date(value):
    response = client.post(
        "/injuries",
        json=injury_payload(injury_from_parsed=value),
        headers=ADMIN_HEADERS
    )
    assert response.status_code == 422



def test_create_injury_rejects_an_inverted_range():
    response = client.post(
        "/injuries",
        json=injury_payload(
            injury_from_parsed="2023-05-10",
            injury_until_parsed="2023-01-01"
        ),
        headers=ADMIN_HEADERS
    )
    assert response.status_code == 422


def test_put_rejects_an_inverted_range():
    response = client.put(
        "/injuries/1",
        json=injury_payload(
            injury_from_parsed="2023-05-10",
            injury_until_parsed="2023-01-01"
        ),
        headers=ADMIN_HEADERS
    )
    assert response.status_code == 422


# TEST PATCH IS VALIDATED AGAINST THE RESULTING RECORD 422
# The body alone looks valid: only the merged record shows the range is
# inverted, because the stored start date is 2023-09-15.

def test_patch_rejects_a_range_inverted_against_the_stored_record():
    response = client.patch(
        "/injuries/1",
        json={"injury_until_parsed": "2000-01-01"},
        headers=ADMIN_HEADERS
    )
    assert response.status_code == 422

    unchanged = client.get("/injuries/1").json()
    assert unchanged["injury_until_parsed"] == "2023-10-06"



def test_patch_accepts_a_valid_date_change():
    response = client.patch(
        "/injuries/1",
        json={"injury_until_parsed": "2023-10-20"},
        headers=ADMIN_HEADERS
    )
    assert response.status_code == 200
    assert response.json()["injury_until_parsed"] == "2023-10-20"



def test_dates_are_published_as_iso_strings():
    created = client.post(
        "/injuries",
        json=injury_payload(),
        headers=ADMIN_HEADERS
    ).json()

    stored = client.get(f"/injuries/{created['id']}").json()

    assert stored["injury_from_parsed"] == "2023-01-01"
    assert stored["injury_until_parsed"] == "2023-01-06"



def test_put_rejects_partial_body():
    response = client.put(
        "/injuries/1",
        json={"club": "Only this field"},
        headers=ADMIN_HEADERS
    )
    assert response.status_code == 422



def test_put_replaces_record():
    response = client.put(
        "/injuries/1",
        json=injury_payload(club="Replaced FC"),
        headers=ADMIN_HEADERS
    )
    assert response.status_code == 200
    assert response.json()["club"] == "Replaced FC"
    assert response.json()["player_name"] == "Test"
    assert response.json()["id"] == 1



def test_put_not_found():
    response = client.put(
        "/injuries/999999",
        json=injury_payload(),
        headers=ADMIN_HEADERS
    )
    assert response.status_code == 404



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
    assert after["Days"] == before["Days"]



def test_patch_rejects_explicit_null():
    response = client.patch(
        "/injuries/1",
        json={"club": None},
        headers=ADMIN_HEADERS
    )
    assert response.status_code == 422



def test_patch_empty_body():
    response = client.patch(
        "/injuries/1",
        json={},
        headers=ADMIN_HEADERS
    )
    assert response.status_code == 422



def test_patch_unauthorized():
    response = client.patch(
        "/injuries/1",
        json={"club": "Nope"}
    )
    assert response.status_code == 401



def test_patch_not_found():
    response = client.patch(
        "/injuries/999999",
        json={"club": "Nope"},
        headers=ADMIN_HEADERS
    )
    assert response.status_code == 404



def test_delete_injury():
    response = client.delete(
        "/injuries/1",
        headers=ADMIN_HEADERS
    )
    assert response.status_code == 204
    assert response.content == b""

    assert client.get("/injuries/1").status_code == 404



def test_delete_unauthorized():
    response = client.delete("/injuries/1")
    assert response.status_code == 401



def test_delete_not_found():
    response = client.delete(
        "/injuries/999999",
        headers=ADMIN_HEADERS
    )
    assert response.status_code == 404



def test_stats():
    response = client.get("/stats")
    assert response.status_code == 200

    body = response.json()
    assert body["total_injuries"] == 3
    assert body["total_days_lost"] == 42
    assert body["total_games_missed"] == 7
    assert body["most_common_injury"] == "Hamstring Injury"



def test_player_stats():
    response = client.get("/stats/player/Kevin De Bruyne")
    assert response.status_code == 200
    assert response.json()["total_days_lost"] == 21



def test_player_stats_not_found():
    response = client.get("/stats/player/Nobody")
    assert response.status_code == 404



def test_season_stats():
    response = client.get("/stats/season/23/24")
    assert response.status_code == 200
    assert response.json()["total_injuries"] == 2



def test_top_injuries():
    response = client.get("/stats/injuries/top")
    assert response.status_code == 200

    body = response.json()
    assert body[0] == {"injury": "Hamstring Injury", "count": 2}


# TEST THE REQUEST LOG CARRIES THE ROUTE AND NOT THE URL
# The template keeps player names out of the log files.

def test_request_log_uses_the_route_template(caplog):
    with caplog.at_level(logging.INFO, logger="uvicorn.error"):
        client.get("/stats/player/Pedri")

    assert "GET /stats/player/{player_name}" in caplog.text
    assert "Pedri" not in caplog.text



def test_unhandled_error_is_logged_with_its_traceback(caplog):
    def broken_connection():
        raise RuntimeError("the database went away")

    app.dependency_overrides[app_module.get_connection] = broken_connection
    failing_client = TestClient(app, raise_server_exceptions=False)

    try:
        with caplog.at_level(logging.ERROR, logger="uvicorn.error"):
            response = failing_client.get("/injuries")

    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 500
    assert "GET /injuries" in caplog.text
    assert "RuntimeError: the database went away" in caplog.text

def test_stats_ignore_injury_case():
    response = client.post(
        "/injuries",
        json=injury_payload(Injury="hamstring injury"),
        headers=ADMIN_HEADERS
    )
    assert response.status_code == 201

    stats = client.get("/stats").json()
    assert stats["most_common_injury"].lower() == "hamstring injury"


def test_player_stats_ignore_case():
    response = client.post(
        "/injuries",
        json=injury_payload(player_name="pedri"),
        headers=ADMIN_HEADERS
    )
    assert response.status_code == 201

    stats = client.get("/stats/player/Pedri").json()
    assert stats["total_injuries"] == 2


def test_top_injuries_ignore_case():
    response = client.post(
        "/injuries",
        json=injury_payload(Injury="hamstring injury"),
        headers=ADMIN_HEADERS
    )
    assert response.status_code == 201

    injuries = client.get("/stats/injuries/top").json()

    matches = [
        item for item in injuries
        if item["injury"].lower() == "hamstring injury"
    ]

    assert len(matches) == 1
    assert matches[0]["count"] == 3

def test_put_unauthorized():
    response = client.put(
        "/injuries/1",
        json=injury_payload(club="Replaced FC")
    )
    assert response.status_code == 401


def test_club_stats():
    response = client.post(
        "/injuries",
        json=injury_payload(club="Test Club FC"),
        headers=ADMIN_HEADERS
    )
    assert response.status_code == 201

    response = client.get("/stats/club/Test Club FC")
    assert response.status_code == 200
    assert response.json()["total_injuries"] == 1


def test_club_stats_not_found():
    response = client.get("/stats/club/ClubInexistente")
    assert response.status_code == 404


def test_season_stats_not_found():
    response = client.get("/stats/season/99/00")
    assert response.status_code == 404

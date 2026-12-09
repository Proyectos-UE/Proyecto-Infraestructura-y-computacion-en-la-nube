import httpx
import pytest

from ingest import fetch_all


def test_reintento_ingesta(monkeypatch):
    monkeypatch.setattr("ingest.time.sleep", lambda _: None)

    calls = []

    def handler(request):
        calls.append(request)

        if len(calls) < 3:
            return httpx.Response(503)

        return httpx.Response(200, json=[{
            "Season": "23/24",
            "Injury": "Ankle Sprain",
            "Days": 14,
            "Games missed": 2,
            "injury_from_parsed": "2023-11-01",
            "injury_until_parsed": "2023-11-15",
            "player_name": "Jugador de prueba",
            "player_age": 23,
            "player_position": "Forward",
            "club": "Club de prueba",
            "league": "Liga de prueba"
        }])

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        records = fetch_all(client)

    assert len(calls) == 3
    assert len(records) == 1


def test_limite_reintentos(monkeypatch):
    monkeypatch.setattr("ingest.time.sleep", lambda _: None)

    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(503)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(httpx.HTTPStatusError):
            fetch_all(client)

    assert len(calls) == 3


def test_error_sin_reintento():
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(401)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(httpx.HTTPStatusError):
            fetch_all(client)

    assert len(calls) == 1

import hashlib
import json

import httpx
import pytest

from ingest import fetch_all, save_raw, save_manifest, validate
from pydantic import ValidationError


# Utiliza una carpeta temporal para las pruebas.
@pytest.fixture(autouse=True)
def datos_temporales(monkeypatch, tmp_path):
    monkeypatch.setattr(
        "ingest.db.database_file",
        lambda: tmp_path / "injuries.db"
    )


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
        records, raw_path = fetch_all(client)

    assert len(calls) == 3
    assert len(records) == 1
    assert raw_path.exists()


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


def test_guardar_datos_originales():
    content = b'{"test": 1}'

    path = save_raw(content, "json")

    assert path.exists()
    assert path.read_bytes() == content
    assert path.stem == hashlib.sha256(content).hexdigest()
    assert save_raw(content, "json") == path


def test_manifiesto(tmp_path):
    records = [{"player_name": "Jugador de prueba"}]
    raw_path = save_raw(b'[{"player_name": "Jugador de prueba"}]', "json")
    target = tmp_path / "injuries.db"

    save_manifest("fuente de prueba", records, target, raw_path)

    manifest = json.loads(
        (tmp_path / "manifest.json").read_text(encoding="utf-8")
    )

    assert manifest["source"] == "fuente de prueba"
    assert manifest["records"] == 1
    assert manifest["raw_file"] == f"raw/{raw_path.name}"
    assert manifest["sha256"] == raw_path.stem
    assert manifest["database"] == "injuries.db"
    assert manifest["status"] == "success"

def registro_valido():
        return {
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
    }    


def test_ingesta_elimina_espacios():
    registro = registro_valido()
    registro["player_name"] = "  Pedri  "
    registro["club"] = "  Barcelona  "

    records = validate([registro])

    assert records[0]["player_name"] == "Pedri"
    assert records[0]["club"] == "Barcelona"


def test_ingesta_rechaza_fechas_invalidas():
    registro = registro_valido()
    registro["injury_until_parsed"] = "2023-10-01"

    with pytest.raises(ValidationError):
        validate([registro])


def test_ingesta_rechaza_textos_vacios():
    registro = registro_valido()
    registro["player_name"] = "   "

    with pytest.raises(ValidationError):
        validate([registro])

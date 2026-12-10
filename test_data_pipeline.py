"""Reproducible tests for real-format normalization, provenance and setup."""
import csv
import hashlib
import json
from contextlib import closing
from pathlib import Path

import pytest
from dotenv import dotenv_values
from fastapi.testclient import TestClient
from pydantic import ValidationError

import db
import ingest
import setup_local
from app import app


def example(**changes):
    return {"Season": "24/25", "Injury": "Knock", "Days": "35 days", "Games missed": "4 games",
            "injury_from_parsed": "7/31/2024", "injury_until_parsed": "9/3/2024",
            "player_name": "Test player", "player_age": "25", "player_position": "Forward",
            "club": "Test club", "league": "Test league", **changes}


def write_csv(path: Path, rows: list[dict]):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def load(path, target):
    records, raw_path = ingest.read_csv(path, target)
    ingest.publish(records, origin=path.name, raw_path=raw_path, dataset="real", target=target)
    return records, raw_path


def test_csv_normalization_and_hash(tmp_path):
    path = tmp_path / "lesiones_reales.csv"
    row = example()
    write_csv(path, [row, row])
    target = tmp_path / "db" / "injuries.db"
    records, raw_path = load(path, target)
    assert len(records) == 1 and records[0]["Days"] == 35 and records[0]["Games missed"] == 4
    assert records[0]["Season"] == "24/25" and records[0]["injury_from_parsed"] == "2024-07-31"
    assert records[0]["injury_until_parsed"] == "2024-09-03"
    assert raw_path.read_bytes() == path.read_bytes()
    manifest = json.loads((target.parent / "manifest.json").read_text())
    assert manifest["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert manifest["inserted"] == 1
    with closing(db.connect(target)) as conn:
        assert db.read_manifest(conn) == manifest


def test_reimport_preserves_edits_and_deletions(tmp_path):
    path, target = tmp_path / "source.csv", tmp_path / "injuries.db"
    one, two = example(), example(player_name="Another player")
    write_csv(path, [one, two]); load(path, target)
    with closing(db.connect(target)) as conn, conn:
        conn.execute("UPDATE injuries SET days=99 WHERE id=1")
        conn.execute("DELETE FROM injuries WHERE id=2")
    write_csv(path, [one, two, example(player_name="New player")]); load(path, target)
    with closing(db.connect(target)) as conn:
        rows = [tuple(row) for row in conn.execute("SELECT id, days FROM injuries ORDER BY id")]
        assert rows == [(1, 99), (3, 35)]
        assert db.read_manifest(conn)["inserted"] == 1


def test_invalid_batch_keeps_previous_snapshot(tmp_path):
    path, target = tmp_path / "source.csv", tmp_path / "injuries.db"
    write_csv(path, [example()]); load(path, target)
    write_csv(path, [example(), example(injury_until_parsed="1/1/2024")])
    with pytest.raises(ValidationError):
        load(path, target)
    with closing(db.connect(target)) as conn:
        assert conn.execute("SELECT COUNT(*) FROM injuries").fetchone()[0] == 1


@pytest.mark.parametrize("bad", ["unknown", "-3 days", "3 weeks"])
def test_unknown_days_rejected(tmp_path, bad):
    path = tmp_path / "source.csv"
    write_csv(path, [example(Days=bad)])
    with pytest.raises(ValueError, match="CSV line 2"):
        ingest.read_csv(path, tmp_path / "injuries.db")


def test_dataset_types_cannot_mix(tmp_path):
    path, target = tmp_path / "source.csv", tmp_path / "injuries.db"
    write_csv(path, [example()]); records, raw = load(path, target)
    with pytest.raises(ValueError, match="different"):
        ingest.publish(records, origin="demo", raw_path=raw, dataset="demo", target=target)
    with closing(db.connect(target)) as conn:
        assert db.read_manifest(conn)["dataset"] == "real"


def test_explicit_replacement_creates_backup(tmp_path):
    path, target = tmp_path / "source.csv", tmp_path / "injuries.db"
    write_csv(path, [example()]); records, raw = load(path, target)
    ingest.publish(records, origin="replacement", raw_path=raw, dataset="real", target=target, replace=True)
    backups = list((tmp_path / "backups").glob("*.db"))
    assert len(backups) == 1
    with closing(db.connect(backups[0])) as conn:
        assert conn.execute("SELECT id FROM injuries").fetchone()[0] == 1
    with closing(db.connect(target)) as conn:
        assert conn.execute("SELECT id FROM injuries").fetchone()[0] == 2


def test_setup_prefers_real_and_separates_demo(tmp_path, monkeypatch):
    monkeypatch.delenv("INJURIES_DB", raising=False)
    monkeypatch.delenv("ADMIN_API_KEY", raising=False)
    monkeypatch.setattr(setup_local, "ROOT", tmp_path)
    monkeypatch.setattr(db, "ROOT", tmp_path)
    monkeypatch.setattr(db, "REAL_CSV", tmp_path / "data/raw/lesiones_reales.csv")
    monkeypatch.setattr(db, "DEMO_CSV", tmp_path / "sample/demo.csv")
    monkeypatch.setattr(db, "REAL_DATABASE_FILE", tmp_path / "data/real/injuries.db")
    monkeypatch.setattr(db, "DEMO_DATABASE_FILE", tmp_path / "data/demo/injuries.db")
    write_csv(db.REAL_CSV, [example()]); write_csv(db.DEMO_CSV, [example(player_name="Synthetic")])
    env = tmp_path / ".env"; env.write_text("ADMIN_API_KEY=change-me\n")
    assert setup_local.prepare() == db.REAL_DATABASE_FILE
    config = dotenv_values(env); key = config["ADMIN_API_KEY"]
    assert key != "change-me" and db.database_file() == db.REAL_DATABASE_FILE
    assert setup_local.prepare() == db.REAL_DATABASE_FILE
    assert setup_local.prepare("demo") == db.DEMO_DATABASE_FILE
    assert dotenv_values(env)["ADMIN_API_KEY"] == key
    with closing(db.connect(db.REAL_DATABASE_FILE)) as real, closing(db.connect(db.DEMO_DATABASE_FILE)) as demo:
        assert real.execute("SELECT player_name FROM injuries").fetchone()[0] == "Test player"
        assert demo.execute("SELECT player_name FROM injuries").fetchone()[0] == "Synthetic"


def test_health_reports_missing_database(tmp_path, monkeypatch):
    target = tmp_path / "not-created.db"
    monkeypatch.setenv("INJURIES_DB", str(target))
    with TestClient(app) as client:
        assert client.get("/health").status_code == 503
        assert client.get("/injuries").status_code == 503
    assert not target.exists()


def test_metadata_exposes_dataset_not_private_path(tmp_path, monkeypatch):
    path, target = tmp_path / "private" / "source.csv", tmp_path / "injuries.db"
    write_csv(path, [example()]); load(path, target)
    monkeypatch.setenv("INJURIES_DB", str(target))
    data = TestClient(app).get("/metadata").json()
    assert data["dataset"] == "real" and data["total_records"] == 1 and data["last_inserted"] == 1
    assert "source" not in data and "raw_file" not in data

import sqlite3
from contextlib import closing

import pytest

from backup import create_backup


def test_backup_crea_copia(tmp_path, monkeypatch):
    source = tmp_path / "injuries.db"
    monkeypatch.setenv("INJURIES_DB", str(source))

    with closing(sqlite3.connect(source)) as conn:
        conn.execute("CREATE TABLE injuries (id INTEGER)")
        conn.execute("INSERT INTO injuries VALUES (1)")
        conn.commit()

    destination = create_backup()

    assert destination.exists()
    assert destination != source
    assert destination.parent.name == "backups"

    with closing(sqlite3.connect(destination)) as conn:
        result = conn.execute(
            "SELECT COUNT(*) FROM injuries"
        ).fetchone()

        assert result[0] == 1
        assert conn.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0] == "ok"


def test_backup_sin_base_de_datos(tmp_path, monkeypatch):
    source = tmp_path / "inexistente.db"
    monkeypatch.setenv("INJURIES_DB", str(source))

    with pytest.raises(FileNotFoundError):
        create_backup()

    assert not source.exists()

def test_backup_no_sobrescribe_copias(tmp_path, monkeypatch):
    source = tmp_path / "injuries.db"
    monkeypatch.setenv("INJURIES_DB", str(source))

    with closing(sqlite3.connect(source)) as conn:
        conn.execute("CREATE TABLE injuries (id INTEGER)")
        conn.commit()

    first = create_backup()
    second = create_backup()

    assert first != second
    assert first.exists()
    assert second.exists()


def test_backup_conserva_datos(tmp_path, monkeypatch):
    source = tmp_path / "injuries.db"
    monkeypatch.setenv("INJURIES_DB", str(source))

    with closing(sqlite3.connect(source)) as conn:
        conn.execute("CREATE TABLE injuries (player TEXT)")
        conn.execute("INSERT INTO injuries VALUES ('Pedri')")
        conn.execute("INSERT INTO injuries VALUES ('Gavi')")
        conn.commit()

    destination = create_backup()

    with closing(sqlite3.connect(destination)) as conn:
        rows = conn.execute(
            "SELECT player FROM injuries ORDER BY player"
        ).fetchall()

    assert rows == [("Gavi",), ("Pedri",)]


def test_backup_base_vacia(tmp_path, monkeypatch):
    source = tmp_path / "injuries.db"
    monkeypatch.setenv("INJURIES_DB", str(source))

    with closing(sqlite3.connect(source)) as conn:
        conn.execute("CREATE TABLE injuries (id INTEGER)")
        conn.commit()

    destination = create_backup()

    with closing(sqlite3.connect(destination)) as conn:
        result = conn.execute(
            "SELECT COUNT(*) FROM injuries"
        ).fetchone()

    assert result[0] == 0

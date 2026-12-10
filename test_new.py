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
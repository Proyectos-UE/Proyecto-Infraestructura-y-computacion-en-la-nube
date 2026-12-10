import sqlite3
from pathlib import Path
from datetime import datetime
from contextlib import closing

import db


def create_backup(source: Path | None = None) -> Path:
    source = source or db.database_file()

    if not source.is_file():
        raise FileNotFoundError(
            "No se encuentra la base de datos original"
        )

    backup_dir = source.parent / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    destination = backup_dir / f"injuries_{timestamp}.db"

    with closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)) as original:
        with closing(sqlite3.connect(destination)) as backup:
            original.backup(backup)

    return destination


if __name__ == "__main__":
    path = create_backup()
    print(f"Copia de seguridad creada: {path}")

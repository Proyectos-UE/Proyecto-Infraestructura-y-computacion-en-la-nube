"""SQLite storage for the injuries dataset.

Defines the schema, connection settings and transactional import operations.
The API and prediction module issue their own parameterized read queries.
"""

import os
import sqlite3
import hashlib
import json
from dotenv import dotenv_values
from pathlib import Path


ROOT = Path(__file__).resolve().parent
DEFAULT_DATABASE_FILE = ROOT / "data" / "injuries.db"  # Legacy/custom installations
DEMO_DATABASE_FILE = ROOT / "data" / "demo" / "injuries.db"
REAL_DATABASE_FILE = ROOT / "data" / "real" / "injuries.db"
REAL_CSV = ROOT / "data" / "raw" / "lesiones_reales.csv"
DEMO_CSV = ROOT / "sample" / "demo.csv"


def resolve_path(value: str | Path) -> Path:
    path = Path(value).expanduser()
    return path if path.is_absolute() else ROOT / path


def database_file() -> Path:
    """Environment overrides .env; relative paths are relative to the project."""
    value = os.getenv("INJURIES_DB") or dotenv_values(ROOT / ".env").get("INJURIES_DB")
    return resolve_path(value) if value else DEFAULT_DATABASE_FILE


# SCHEMA
# The column names are snake_case; the contract keys published by the API are
# not. COLUMN_TO_FIELD is the single place that maps one onto the other.

SCHEMA = """
CREATE TABLE IF NOT EXISTS injuries (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    season              TEXT    NOT NULL,
    injury              TEXT    NOT NULL,
    days                INTEGER NOT NULL CHECK (days >= 0),
    games_missed        INTEGER NOT NULL CHECK (games_missed >= 0),
    injury_from_parsed  TEXT    NOT NULL,
    injury_until_parsed TEXT    NOT NULL,
    player_name         TEXT    NOT NULL,
    player_age          INTEGER NOT NULL CHECK (player_age >= 0),
    player_position     TEXT    NOT NULL,
    club                TEXT    NOT NULL,
    league              TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS import_fingerprints (
    signature TEXT PRIMARY KEY
);

CREATE TABLE IF NOT EXISTS import_state (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    manifest TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_injuries_player   ON injuries (player_name);
CREATE INDEX IF NOT EXISTS idx_injuries_club     ON injuries (club);
CREATE INDEX IF NOT EXISTS idx_injuries_season   ON injuries (season);
CREATE INDEX IF NOT EXISTS idx_injuries_league   ON injuries (league);
CREATE INDEX IF NOT EXISTS idx_injuries_injury   ON injuries (injury);
CREATE INDEX IF NOT EXISTS idx_injuries_position ON injuries (player_position);
CREATE INDEX IF NOT EXISTS idx_injuries_prediction ON injuries (injury COLLATE NOCASE, player_age);
"""

COLUMN_TO_FIELD = {
    "id": "id",
    "season": "Season",
    "injury": "Injury",
    "days": "Days",
    "games_missed": "Games missed",
    "injury_from_parsed": "injury_from_parsed",
    "injury_until_parsed": "injury_until_parsed",
    "player_name": "player_name",
    "player_age": "player_age",
    "player_position": "player_position",
    "club": "club",
    "league": "league"
}

FIELD_TO_COLUMN = {
    field: column
    for column, field in COLUMN_TO_FIELD.items()
}

# Columns a client may write, in the order used by INSERT.

WRITABLE_COLUMNS = [
    column
    for column in COLUMN_TO_FIELD
    if column != "id"
]


def connect(path: Path | None = None) -> sqlite3.Connection:
    """Open a connection with the settings every caller expects."""

    target = path or database_file()
    target.parent.mkdir(parents=True, exist_ok=True)

    # check_same_thread is disabled because FastAPI runs the dependency that
    # opens the connection and the endpoint that uses it in different
    # threadpool threads. Each request still gets its own connection, and
    # only one thread ever touches it, so nothing is shared between requests.

    connection = sqlite3.connect(target, check_same_thread=False)
    connection.row_factory = sqlite3.Row

    # WAL lets readers work while a writer holds the database, and the busy
    # timeout makes concurrent writers wait instead of failing immediately.

    connection.execute("PRAGMA journal_mode = WAL")
    connection.execute("PRAGMA busy_timeout = 5000")
    connection.execute("PRAGMA foreign_keys = ON")

    return connection


def initialize(connection: sqlite3.Connection) -> None:
    """Create the table and its indexes when they do not exist yet."""

    connection.executescript(SCHEMA)
    connection.commit()


def row_to_record(row: sqlite3.Row) -> dict:
    """Translate a database row into the representation the API publishes."""

    return {
        COLUMN_TO_FIELD[column]: row[column]
        for column in row.keys()
    }


def record_to_columns(record: dict) -> dict:
    """Translate contract keys into database column names."""

    return {
        FIELD_TO_COLUMN[field]: value
        for field, value in record.items()
    }


def like_pattern(value: str) -> str:
    """Build a case-insensitive "contains" pattern with wildcards escaped.

    Without escaping, a client sending "100%" would match far more than it
    meant to, because % and _ are wildcards inside LIKE.
    """

    escaped = (
        value
        .replace("\\", "\\\\")
        .replace("%", "\\%")
        .replace("_", "\\_")
    )

    return f"%{escaped}%"


def replace_all(connection: sqlite3.Connection, records: list[dict]) -> None:
    """Replace the whole table inside one transaction.

    Either every record lands or none does: a failure part way through leaves
    the previous contents untouched.
    """

    if not records:
        raise ValueError("Refusing to publish an empty injury snapshot")

    columns = ", ".join(WRITABLE_COLUMNS)
    placeholders = ", ".join("?" for _ in WRITABLE_COLUMNS)

    rows = [
        tuple(
            record_to_columns(record)[column]
            for column in WRITABLE_COLUMNS
        )
        for record in records
    ]

    with connection:
        connection.execute("DELETE FROM injuries")
        connection.execute("DELETE FROM import_fingerprints")
        connection.execute("DELETE FROM import_state")

        # Restart the identifiers at 1, matching the previous CSV behaviour.

        connection.execute(
            "DELETE FROM sqlite_sequence WHERE name = 'injuries'"
        )

        connection.executemany(
            f"INSERT INTO injuries ({columns}) VALUES ({placeholders})",
            rows
        )



def fingerprint(record: dict) -> str:
    """Identity of the exact source record, not a medical episode identifier."""
    payload = {key: value for key, value in record.items() if key != "id"}
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def read_manifest(connection: sqlite3.Connection) -> dict | None:
    table = connection.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='import_state'").fetchone()
    if table is None:  # Older databases have no recorded provenance.
        return None
    row = connection.execute("SELECT manifest FROM import_state WHERE id = 1").fetchone()
    return json.loads(row[0]) if row else None


def import_records(connection: sqlite3.Connection, records: list[dict], manifest: dict,
                   *, replace: bool = False) -> dict:
    """Commit new rows and provenance together, preserving manual edits and IDs.

    Without a stable upstream ID, only exact repeated source records are skipped.
    An explicitly requested replacement is destructive and must be backed up first.
    """
    if not records:
        raise ValueError("Refusing an empty import")
    columns = ", ".join(WRITABLE_COLUMNS)
    placeholders = ", ".join("?" for _ in WRITABLE_COLUMNS)
    with connection:
        connection.execute("BEGIN IMMEDIATE")
        previous = read_manifest(connection)
        current = connection.execute("SELECT * FROM injuries").fetchall()
        if not replace and current and (not previous or previous["dataset"] != manifest["dataset"]):
            raise ValueError("Database has a different or unknown dataset. Select a separate database or use --replace with a backup.")
        if not replace and previous and previous["dataset"] != manifest["dataset"]:
            raise ValueError("Dataset mismatch; select a separate database")
        if replace:
            connection.execute("DELETE FROM injuries")
            connection.execute("DELETE FROM import_fingerprints")
            current = []
        existing = {fingerprint(row_to_record(row)) for row in current}
        inserted = 0
        for record in records:
            signature = fingerprint(record)
            result = connection.execute("INSERT OR IGNORE INTO import_fingerprints VALUES (?)", (signature,))
            if result.rowcount == 0 or signature in existing:
                continue
            values = record_to_columns(record)
            connection.execute(f"INSERT INTO injuries ({columns}) VALUES ({placeholders})",
                               [values[column] for column in WRITABLE_COLUMNS])
            inserted += 1
            existing.add(signature)
        result = {**manifest, "inserted": inserted, "mode": "replace" if replace else "append"}
        connection.execute("INSERT OR REPLACE INTO import_state VALUES (1, ?)",
                           (json.dumps(result, ensure_ascii=False),))
    return result

"""SQLite storage for the injuries dataset.

This module is the only place that knows SQL. The API layer in app.py works
with plain dictionaries whose keys are the ones published in the contract.
"""

import os
import sqlite3
from pathlib import Path


# DATABASE LOCATION
# Resolved from this file, not from the current working directory, so the API
# behaves the same no matter which folder it is started from. Tests and
# deployments point INJURIES_DB somewhere else.

DEFAULT_DATABASE_FILE = Path(__file__).parent / "data" / "injuries.db"


def database_file() -> Path:
    """Return the database path, honouring INJURIES_DB when it is set."""

    return Path(
        os.getenv("INJURIES_DB", DEFAULT_DATABASE_FILE)
    )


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

CREATE INDEX IF NOT EXISTS idx_injuries_player   ON injuries (player_name);
CREATE INDEX IF NOT EXISTS idx_injuries_club     ON injuries (club);
CREATE INDEX IF NOT EXISTS idx_injuries_season   ON injuries (season);
CREATE INDEX IF NOT EXISTS idx_injuries_league   ON injuries (league);
CREATE INDEX IF NOT EXISTS idx_injuries_injury   ON injuries (injury);
CREATE INDEX IF NOT EXISTS idx_injuries_position ON injuries (player_position);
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

        # Restart the identifiers at 1, matching the previous CSV behaviour.

        connection.execute(
            "DELETE FROM sqlite_sequence WHERE name = 'injuries'"
        )

        connection.executemany(
            f"INSERT INTO injuries ({columns}) VALUES ({placeholders})",
            rows
        )

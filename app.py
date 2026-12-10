import os
import sqlite3
from pathlib import Path
from typing import Annotated

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Query, Response
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, ConfigDict, Field, model_validator
import secrets
from datetime import date

import db
import logging
import time
from fastapi import Request
from fastapi.responses import FileResponse, JSONResponse
from contextlib import closing
from fastapi.staticfiles import StaticFiles
from prediction import router as prediction_router

# LOAD ENVIRONMENT VARIABLES
# The .env file is resolved from this file so the API behaves the same no
# matter which folder uvicorn is started from.

load_dotenv(
    Path(__file__).parent / ".env"
)

ADMIN_API_KEY = os.getenv("ADMIN_API_KEY")

if not ADMIN_API_KEY or ADMIN_API_KEY.strip().lower() in {"", "change-me", "change_me", "your-api-key"}:
    raise RuntimeError(
        "ADMIN_API_KEY is not configured. "
        "Copy .env.example to .env and set a value before starting the API."
    )


api_key_header = APIKeyHeader(
    name="api-key",
    auto_error=False
)


def verify_admin_api_key(
    api_key: str | None = Depends(api_key_header)
):
    if not api_key:
        raise HTTPException(
            status_code=401,
            detail="Invalid or missing API key"
        )

    # The comparison runs on bytes because compare_digest rejects str
    # arguments that are not ASCII: a key holding an accent or any other
    # non-ASCII character would raise instead of being refused with a 401.

    if not secrets.compare_digest(
        api_key.encode("utf-8"),
        ADMIN_API_KEY.encode("utf-8")
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid or missing API key"
        )

    return True


# A connection is opened and closed for each request instead of keeping one
# shared object, so concurrent requests do not share a cursor.

def get_connection():
    if not db.database_file().is_file():
        raise HTTPException(503, "Database unavailable")
    connection = db.connect()

    try:
        yield connection

    finally:
        connection.close()


Connection = Annotated[
    sqlite3.Connection,
    Depends(get_connection)
]


class InjuryCreate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        populate_by_name=True
    )

    Season: str = Field(min_length=1)
    Injury: str = Field(min_length=1)
    Days: int = Field(ge=0)
    Games_missed: int = Field(
        alias="Games missed",
        ge=0
    )
    injury_from_parsed: date
    injury_until_parsed: date
    player_name: str = Field(min_length=1)
    player_age: int = Field(ge=0)
    player_position: str = Field(min_length=1)
    club: str = Field(min_length=1)
    league: str = Field(min_length=1)

    @model_validator(mode="after")
    def check_date_range(self):
        if self.injury_until_parsed < self.injury_from_parsed:
            raise ValueError(
                "injury_until_parsed cannot be earlier than "
                "injury_from_parsed"
            )

        return self


class InjuryUpdate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        populate_by_name=True
    )

    Season: str | None = Field(
        default=None,
        min_length=1
    )
    Injury: str | None = Field(
        default=None,
        min_length=1
    )
    Days: int | None = Field(
        default=None,
        ge=0
    )
    Games_missed: int | None = Field(
        default=None,
        alias="Games missed",
        ge=0
    )
    injury_from_parsed: date | None = None
    injury_until_parsed: date | None = None
    player_name: str | None = Field(
        default=None,
        min_length=1
    )
    player_age: int | None = Field(
        default=None,
        ge=0
    )
    player_position: str | None = Field(
        default=None,
        min_length=1
    )
    club: str | None = Field(
        default=None,
        min_length=1
    )
    league: str | None = Field(
        default=None,
        min_length=1
    )


class InjuryRead(InjuryCreate):
    id: int


class InjuryPage(BaseModel):
    items: list[InjuryRead]
    total: int
    limit: int
    offset: int


app = FastAPI(
    title="Football Injuries API",
    version="0.3.0"
)
app.include_router(prediction_router)
app.mount("/static", StaticFiles(directory=db.ROOT / "frontend"), name="static")


@app.get("/", include_in_schema=False)
def read_index():
    return FileResponse(db.ROOT / "frontend" / "index.html")


logger = logging.getLogger("uvicorn.error")


def route_template(request: Request) -> str:
    """Return the matched route pattern, never the requested URL.

    Logging "/stats/player/{player_name}" instead of the URL keeps player
    names out of the log files.
    """

    route = request.scope.get("route")

    return getattr(route, "path", "unknown")


def elapsed_milliseconds(start: float) -> float:
    return (time.perf_counter() - start) * 1000


@app.middleware("http")
async def log_requests(request: Request, call_next):
    start_time = time.perf_counter()

    try:
        response = await call_next(request)

    except Exception:
        # logger.exception records the traceback. Without it the entry says
        # that something failed but not what, which leaves the only copy of
        # the cause nowhere.

        logger.exception(
            "%s %s | unhandled exception | duration=%.2f ms",
            request.method,
            route_template(request),
            elapsed_milliseconds(start_time)
        )
        raise

    logger.log(
        logging.WARNING if response.status_code >= 400 else logging.INFO,
        "%s %s | status=%s | duration=%.2f ms",
        request.method,
        route_template(request),
        response.status_code,
        elapsed_milliseconds(start_time)
    )

    return response


def check_database() -> None:
    target = db.database_file()

    if not target.exists():
        raise RuntimeError(
            f"Database not found at {target}. "
            "Run 'python ingest.py' once before starting the API."
        )

    connection = db.connect(target)

    try:
        table = connection.execute(
            "SELECT name FROM sqlite_master "
            "WHERE type = 'table' AND name = 'injuries'"
        ).fetchone()

        if table is None:
            raise RuntimeError(
                f"The 'injuries' table is missing from {target}. "
                "Run 'python ingest.py' to rebuild it."
            )

        # Add the provenance tables/index to older databases without replacing rows.
        db.initialize(connection)
    finally:
        connection.close()


check_database()


def fetch_injury_or_404(
    connection: sqlite3.Connection,
    id: int
) -> dict:
    row = connection.execute(
        "SELECT * FROM injuries WHERE id = ?",
        (id,)
    ).fetchone()

    if row is None:
        raise HTTPException(
            status_code=404,
            detail="Injury not found"
        )

    return db.row_to_record(row)


@app.exception_handler(sqlite3.Error)
async def database_error(request: Request, exc: sqlite3.Error):
    logger.error("Database error: %s (%s)", type(exc).__name__, request.method)
    return JSONResponse(status_code=503, content={"detail": "Database unavailable"})


@app.get("/health")
def health():
    try:
        target = db.database_file()
        with closing(sqlite3.connect(target.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
            conn.execute("SELECT id FROM injuries LIMIT 1").fetchone()
    except sqlite3.Error:
        raise HTTPException(503, "Database unavailable") from None
    return {"status": "ok"}


class DataMetadata(BaseModel):
    dataset: str
    total_records: int
    last_ingestion: str | None
    sha256: str | None
    last_batch_records: int | None
    last_inserted: int | None


class Catalog(BaseModel):
    injuries: list[str]
    positions: list[str]
    seasons: list[str]
    clubs: list[str]
    leagues: list[str]


class SeasonCount(BaseModel):
    season: str
    count: int


@app.get("/metadata", tags=["Data"], response_model=DataMetadata)
def metadata(connection: Connection):
    manifest = db.read_manifest(connection) or {}
    total = connection.execute("SELECT COUNT(*) FROM injuries").fetchone()[0]
    return {"dataset": manifest.get("dataset", "unknown"), "total_records": total,
            "last_ingestion": manifest.get("date"), "sha256": manifest.get("sha256"),
            "last_batch_records": manifest.get("records"), "last_inserted": manifest.get("inserted")}


@app.get("/catalog", tags=["Data"], response_model=Catalog)
def catalog(connection: Connection):
    # A bounded catalogue for suggestions. Filters still accept any valid text.
    fields = {"injuries": "injury", "positions": "player_position", "seasons": "season",
              "clubs": "club", "leagues": "league"}
    return {key: [row[0] for row in connection.execute(
        f"SELECT {column} FROM injuries GROUP BY {column} COLLATE NOCASE "
        f"ORDER BY COUNT(*) DESC, {column} COLLATE NOCASE LIMIT 500").fetchall()]
        for key, column in fields.items()}


@app.get("/stats/seasons", tags=["Statistics"], response_model=list[SeasonCount])
def stats_seasons(connection: Connection):
    rows = connection.execute("SELECT season, COUNT(*) AS count FROM injuries "
                              "GROUP BY season COLLATE NOCASE ORDER BY MIN(injury_from_parsed) DESC, season DESC LIMIT 20").fetchall()
    return [dict(row) for row in reversed(rows)]


@app.get(
    "/injuries",
    response_model=InjuryPage
)
def get_injuries(
    connection: Connection,
    player: Annotated[str | None, Query(max_length=160)] = None,
    club: Annotated[str | None, Query(max_length=160)] = None,
    injury: Annotated[str | None, Query(max_length=160)] = None,
    season: Annotated[str | None, Query(max_length=160)] = None,
    league: Annotated[str | None, Query(max_length=160)] = None,
    position: Annotated[str | None, Query(max_length=160)] = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 20
):
    conditions = []
    parameters = []

    # Substring filters, case-insensitive, with LIKE wildcards escaped.

    contains_filters = {
        "player_name": player,
        "club": club,
        "injury": injury,
        "league": league,
        "player_position": position
    }

    for column, value in contains_filters.items():
        if value:
            conditions.append(f"{column} LIKE ? ESCAPE '\\'")
            parameters.append(db.like_pattern(value))

    # Season is an exact match, ignoring case.

    if season:
        conditions.append("season = ? COLLATE NOCASE")
        parameters.append(season)

    where = f" WHERE {' AND '.join(conditions)}" if conditions else ""

    total = connection.execute(
        f"SELECT COUNT(*) FROM injuries{where}",
        parameters
    ).fetchone()[0]

    rows = connection.execute(
        f"SELECT * FROM injuries{where} ORDER BY id LIMIT ? OFFSET ?",
        [*parameters, limit, offset]
    ).fetchall()

    return {
        "items": [db.row_to_record(row) for row in rows],
        "total": total,
        "limit": limit,
        "offset": offset
    }


@app.get("/stats")
def get_stats(connection: Connection):

    totals = connection.execute(
        "SELECT COUNT(*) AS total_injuries, "
        "       COALESCE(SUM(days), 0) AS total_days_lost, "
        "       COALESCE(SUM(games_missed), 0) AS total_games_missed "
        "FROM injuries"
    ).fetchone()

    # MIN(id) makes ties deterministic.

    most_common = connection.execute(
        "SELECT injury FROM injuries "
        "GROUP BY injury COLLATE NOCASE ORDER BY COUNT(*) DESC, MIN(id) LIMIT 1"
    ).fetchone()

    return {
        "total_injuries": totals["total_injuries"],
        "total_days_lost": totals["total_days_lost"],
        "total_games_missed": totals["total_games_missed"],
        "most_common_injury": most_common["injury"] if most_common else None
    }


def grouped_stats(
    connection: sqlite3.Connection,
    column: str,
    value: str,
    label: str,
    missing: str
) -> dict:
    row = connection.execute(
        f"SELECT {column} AS label, "
        "        COUNT(*) AS total_injuries, "
        "        COALESCE(SUM(days), 0) AS total_days_lost, "
        "        COALESCE(SUM(games_missed), 0) AS total_games_missed "
        f"FROM injuries WHERE {column} = ? COLLATE NOCASE "
        f"GROUP BY {column} COLLATE NOCASE",
        (value,)
    ).fetchone()

    if row is None:
        raise HTTPException(
            status_code=404,
            detail=missing
        )

    return {
        label: row["label"],
        "total_injuries": row["total_injuries"],
        "total_days_lost": row["total_days_lost"],
        "total_games_missed": row["total_games_missed"]
    }


@app.get("/stats/player/{player_name}")
def get_player_stats(player_name: str, connection: Connection):
    return grouped_stats(
        connection,
        "player_name",
        player_name,
        "player",
        "Player not found"
    )


@app.get("/stats/club/{club}")
def get_club_stats(club: str, connection: Connection):
    return grouped_stats(
        connection,
        "club",
        club,
        "club",
        "Club not found"
    )


@app.get("/stats/season/{season:path}")
def get_season_stats(season: str, connection: Connection):
    return grouped_stats(
        connection,
        "season",
        season,
        "season",
        "Season not found"
    )


@app.get("/stats/injuries/top")
def get_top_injuries(connection: Connection):

    rows = connection.execute(
        "SELECT injury, COUNT(*) AS count FROM injuries "
        "GROUP BY injury COLLATE NOCASE ORDER BY count DESC, MIN(id) LIMIT 10"
    ).fetchall()

    return [
        {
            "injury": row["injury"],
            "count": row["count"]
        }
        for row in rows
    ]


@app.get(
    "/injuries/{id}",
    response_model=InjuryRead
)
def get_injury(id: int, connection: Connection):
    return fetch_injury_or_404(connection, id)


@app.post(
    "/injuries",
    status_code=201,
    response_model=InjuryRead
)
def create_injury(
    injury: InjuryCreate,
    connection: Connection,
    response: Response,
    authenticated: bool = Depends(
        verify_admin_api_key
    )
):
    # The identifier is assigned by the database, so two simultaneous
    # requests cannot be handed the same one.
    #
    # The dump runs in JSON mode so the two dates reach SQLite as ISO
    # strings, which is how the column is declared; sqlite3 has no adapter
    # for a date object.

    values = db.record_to_columns(
        injury.model_dump(by_alias=True, mode="json")
    )

    columns = ", ".join(db.WRITABLE_COLUMNS)
    placeholders = ", ".join("?" for _ in db.WRITABLE_COLUMNS)

    with connection:
        cursor = connection.execute(
            f"INSERT INTO injuries ({columns}) VALUES ({placeholders})",
            [values[column] for column in db.WRITABLE_COLUMNS]
        )

        response.headers["Location"] = f"/injuries/{cursor.lastrowid}"
        return fetch_injury_or_404(connection, cursor.lastrowid)


# PUT carries the complete representation: an omitted field is not "leave it
# as it was", so the body is validated with the same model used to create.

@app.put(
    "/injuries/{id}",
    response_model=InjuryRead
)
def replace_injury(
    id: int,
    injury: InjuryCreate,
    connection: Connection,
    authenticated: bool = Depends(
        verify_admin_api_key
    )
):
    values = db.record_to_columns(
        injury.model_dump(by_alias=True, mode="json")
    )

    assignments = ", ".join(
        f"{column} = ?" for column in db.WRITABLE_COLUMNS
    )

    with connection:
        cursor = connection.execute(
            f"UPDATE injuries SET {assignments} WHERE id = ?",
            [*(values[column] for column in db.WRITABLE_COLUMNS), id]
        )
        if cursor.rowcount == 0:
            raise HTTPException(404, "Injury not found")
        return fetch_injury_or_404(connection, id)


# PATCH carries only the changes. A field that is absent keeps its value; an
# explicit null is rejected, because the contract has no nullable fields.

@app.patch(
    "/injuries/{id}",
    response_model=InjuryRead
)
def update_injury(
    id: int,
    injury: InjuryUpdate,
    connection: Connection,
    authenticated: bool = Depends(
        verify_admin_api_key
    )
):
    # Serialize the read/validate/write sequence so concurrent PATCH requests cannot invert dates.
    with connection:
        connection.execute("BEGIN IMMEDIATE")
        current = fetch_injury_or_404(connection, id)

        updates = injury.model_dump(
            by_alias=True,
            exclude_unset=True,
            mode="json"
        )

        if not updates:
            raise HTTPException(
                status_code=422,
                detail="No fields to update"
            )

        nulled = [
            field
            for field, value in updates.items()
            if value is None
        ]

        if nulled:
            raise HTTPException(
                status_code=422,
                detail=f"These fields cannot be set to null: {sorted(nulled)}"
            )

        # A partial update is validated against the record it produces, not
        # against the body alone: moving only one of the two dates can still
        # leave the stored range inverted. ISO dates compare correctly as text.

        merged_from = updates.get(
            "injury_from_parsed",
            current["injury_from_parsed"]
        )
        merged_until = updates.get(
            "injury_until_parsed",
            current["injury_until_parsed"]
        )

        if merged_until < merged_from:
            raise HTTPException(
                status_code=422,
                detail=(
                    "injury_until_parsed cannot be earlier than "
                    "injury_from_parsed"
                )
            )

        values = db.record_to_columns(updates)

        assignments = ", ".join(
            f"{column} = ?" for column in values
        )

        connection.execute(
            f"UPDATE injuries SET {assignments} WHERE id = ?",
            [*values.values(), id]
        )
        return fetch_injury_or_404(connection, id)


@app.delete(
    "/injuries/{id}",
    status_code=204
)
def delete_injury(
    id: int,
    connection: Connection,
    authenticated: bool = Depends(
        verify_admin_api_key
    )
):
    with connection:
        cursor = connection.execute("DELETE FROM injuries WHERE id = ?", (id,))
        if cursor.rowcount == 0:
            raise HTTPException(404, "Injury not found")

    return Response(
        status_code=204
    )

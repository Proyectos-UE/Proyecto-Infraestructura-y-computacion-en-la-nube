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
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from prediction import router as prediction_router

# LOAD ENVIRONMENT VARIABLES
# The .env file is resolved from this file so the API behaves the same no
# matter which folder uvicorn is started from.

load_dotenv(
    Path(__file__).parent / ".env"
)

ADMIN_API_KEY = os.getenv("ADMIN_API_KEY")

if not ADMIN_API_KEY:
    raise RuntimeError(
        "ADMIN_API_KEY is not configured. "
        "Copy .env.example to .env and set a value before starting the API."
    )


# API KEY AUTHENTICATION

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


# DATABASE CONNECTION PER REQUEST
# A connection is opened and closed for each request instead of keeping one
# shared object, so concurrent requests do not share a cursor.

def get_connection():
    connection = db.connect()

    try:
        yield connection

    finally:
        connection.close()


Connection = Annotated[
    sqlite3.Connection,
    Depends(get_connection)
]


# PYDANTIC MODEL FOR INJURY CREATION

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


# PYDANTIC MODEL FOR PARTIAL INJURY UPDATE (PATCH)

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


# PYDANTIC MODELS FOR API OUTPUT

class InjuryRead(InjuryCreate):
    id: int


class InjuryPage(BaseModel):
    items: list[InjuryRead]
    total: int
    limit: int
    offset: int


# API INSTANCE

app = FastAPI(
    title="Football Injuries API",
    version="0.2.0"
)
app.include_router(prediction_router)
app.mount("/static", StaticFiles(directory="frontend"), name="static")


@app.get("/", include_in_schema=False)
def read_index():
    return FileResponse("frontend/index.html")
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



# VERIFY THE DATABASE IS USABLE BEFORE SERVING ANY REQUEST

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

    finally:
        connection.close()


check_database()


# HELPER TO FETCH ONE RECORD OR FAIL WITH 404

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


# ENDPOINT TO CHECK API STATUS

@app.get("/health")
def health():
    return {"status": "ok"}


# ENDPOINT TO GET INJURIES

@app.get(
    "/injuries",
    response_model=InjuryPage
)
def get_injuries(
    connection: Connection,
    player: str | None = None,
    club: str | None = None,
    injury: str | None = None,
    season: str | None = None,
    league: str | None = None,
    position: str | None = None,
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

    # COUNT RESULTS BEFORE PAGINATION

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


# ENDPOINT TO GET GENERAL INJURY STATISTICS

@app.get("/stats")
def get_stats(connection: Connection):

    totals = connection.execute(
        "SELECT COUNT(*) AS total_injuries, "
        "       COALESCE(SUM(days), 0) AS total_days_lost, "
        "       COALESCE(SUM(games_missed), 0) AS total_games_missed "
        "FROM injuries"
    ).fetchone()

    # On a tie the earliest record wins, which is the order the previous
    # pandas implementation produced. MIN(id) keeps it deterministic.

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


# AGGREGATION SHARED BY THE PLAYER, CLUB AND SEASON STATISTICS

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


# ENDPOINT TO GET PLAYER INJURY STATISTICS

@app.get("/stats/player/{player_name}")
def get_player_stats(player_name: str, connection: Connection):
    return grouped_stats(
        connection,
        "player_name",
        player_name,
        "player",
        "Player not found"
    )


# ENDPOINT TO GET CLUB INJURY STATISTICS

@app.get("/stats/club/{club}")
def get_club_stats(club: str, connection: Connection):
    return grouped_stats(
        connection,
        "club",
        club,
        "club",
        "Club not found"
    )


# ENDPOINT TO GET SEASON INJURY STATISTICS

@app.get("/stats/season/{season:path}")
def get_season_stats(season: str, connection: Connection):
    return grouped_stats(
        connection,
        "season",
        season,
        "season",
        "Season not found"
    )


# ENDPOINT TO GET TOP 10 MOST COMMON INJURIES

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


# ENDPOINT TO GET INJURY BY ID

@app.get(
    "/injuries/{id}",
    response_model=InjuryRead
)
def get_injury(id: int, connection: Connection):
    return fetch_injury_or_404(connection, id)


# ENDPOINT TO CREATE A NEW INJURY

@app.post(
    "/injuries",
    status_code=201,
    response_model=InjuryRead
)
def create_injury(
    injury: InjuryCreate,
    connection: Connection,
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

    return fetch_injury_or_404(connection, cursor.lastrowid)


# ENDPOINT TO REPLACE AN EXISTING INJURY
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
    fetch_injury_or_404(connection, id)

    values = db.record_to_columns(
        injury.model_dump(by_alias=True, mode="json")
    )

    assignments = ", ".join(
        f"{column} = ?" for column in db.WRITABLE_COLUMNS
    )

    with connection:
        connection.execute(
            f"UPDATE injuries SET {assignments} WHERE id = ?",
            [*(values[column] for column in db.WRITABLE_COLUMNS), id]
        )

    return fetch_injury_or_404(connection, id)


# ENDPOINT TO MODIFY AN EXISTING INJURY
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

    with connection:
        connection.execute(
            f"UPDATE injuries SET {assignments} WHERE id = ?",
            [*values.values(), id]
        )

    return fetch_injury_or_404(connection, id)


# ENDPOINT TO DELETE AN INJURY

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
    fetch_injury_or_404(connection, id)

    with connection:
        connection.execute(
            "DELETE FROM injuries WHERE id = ?",
            (id,)
        )

    return Response(
        status_code=204
    )

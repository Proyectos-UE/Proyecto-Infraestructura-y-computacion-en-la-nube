from typing import Annotated
from fastapi import FastAPI, HTTPException, Query, Depends, Response
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter
import pandas as pd
from dotenv import load_dotenv
import os
import secrets


# LOAD ENVIRONMENT VARIABLES

load_dotenv()

ADMIN_API_KEY = os.getenv("ADMIN_API_KEY")


# API KEY AUTHENTICATION

api_key_header = APIKeyHeader(
    name="api-key",
    auto_error=False
)


def verify_admin_api_key(
    api_key: str | None = Depends(api_key_header)
):
    if not api_key or not ADMIN_API_KEY:
        raise HTTPException(
            status_code=401,
            detail="Invalid or missing API key"
        )

    if not secrets.compare_digest(
        api_key,
        ADMIN_API_KEY
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid or missing API key"
        )

    return True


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
    injury_from_parsed: str
    injury_until_parsed: str
    player_name: str = Field(min_length=1)
    player_age: int = Field(ge=0)
    player_position: str = Field(min_length=1)
    club: str = Field(min_length=1)
    league: str = Field(min_length=1)


# PYDANTIC MODEL FOR INJURY UPDATE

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
    injury_from_parsed: str | None = None
    injury_until_parsed: str | None = None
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
    version="0.1.0"
)


# LOAD DATASET

df = pd.read_csv("data/dataset_injuries.csv")


# ADD ID COLUMN IF IT DOES NOT EXIST

if "id" not in df.columns:
    df.insert(
        0,
        "id",
        range(1, len(df) + 1)
    )


# NORMALIZE DATA TYPES

df["id"] = pd.to_numeric(
    df["id"],
    errors="coerce"
).fillna(0).astype(int)

df["Days"] = pd.to_numeric(
    df["Days"].astype(str).str.extract(r"(\d+)")[0],
    errors="coerce"
).fillna(0).astype(int)

df["Games missed"] = pd.to_numeric(
    df["Games missed"],
    errors="coerce"
).fillna(0).astype(int)

df["player_age"] = pd.to_numeric(
    df["player_age"],
    errors="coerce"
).fillna(0).astype(int)


# FILL MISSING STRING VALUES

string_columns = [
    "Season",
    "Injury",
    "injury_from_parsed",
    "injury_until_parsed",
    "player_name",
    "player_position",
    "club",
    "league"
]

for column in string_columns:
    df[column] = df[column].fillna("").astype(str)


# SAVE NORMALIZED DATASET

df.to_csv(
    "data/dataset_injuries.csv",
    index=False
)


# VALIDATE INITIAL DATASET WITH PYDANTIC (TypeAdapter)

records = df.to_dict(orient="records")
validated_catalog = TypeAdapter(list[InjuryRead]).validate_python(records)

if len({row.id for row in validated_catalog}) != len(validated_catalog):
    raise ValueError("Duplicate record identifiers")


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
    player: str | None = None,
    club: str | None = None,
    injury: str | None = None,
    season: str | None = None,
    league: str | None = None,
    position: str | None = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 20
):
    result = df

    if player:
        result = result[
            result["player_name"].str.contains(
                player,
                case=False,
                na=False
            )
        ]

    if club:
        result = result[
            result["club"].str.contains(
                club,
                case=False,
                na=False
            )
        ]

    if injury:
        result = result[
            result["Injury"].str.contains(
                injury,
                case=False,
                na=False
            )
        ]

    if season:
        result = result[
            result["Season"].str.lower() == season.lower()
        ]

    if league:
        result = result[
            result["league"].str.contains(
                league,
                case=False,
                na=False
            )
        ]

    if position:
        result = result[
            result["player_position"].str.contains(
                position,
                case=False,
                na=False
            )
        ]

    # CALCULATE TOTAL RESULTS BEFORE PAGINATION

    total_coincidencias = len(result)

    # SORT RESULTS BY ID

    result = result.sort_values(
        by="id"
    )

    # APPLY PAGINATION

    result_paginado = result.iloc[
        offset:offset + limit
    ]

    # CONVERT RESULTS TO API RESPONSE FORMAT

    items = result_paginado.to_dict(
        orient="records"
    )

    return {
        "items": items,
        "total": total_coincidencias,
        "limit": limit,
        "offset": offset
    }


# ENDPOINT TO GET GENERAL INJURY STATISTICS

@app.get("/stats")
def get_stats():

    total_days_lost = int(
        df["Days"].sum()
    )

    most_common_injury = (
        df["Injury"]
        .value_counts()
        .idxmax()
    )

    return {
        "total_injuries": len(df),
        "total_days_lost": total_days_lost,
        "total_games_missed": int(
            df["Games missed"].sum()
        ),
        "most_common_injury": most_common_injury
    }


# ENDPOINT TO GET PLAYER INJURY STATISTICS

@app.get("/stats/player/{player_name}")
def get_player_stats(player_name: str):

    player_injuries = df[
        df["player_name"].str.lower() == player_name.lower()
    ]

    if player_injuries.empty:
        raise HTTPException(
            status_code=404,
            detail="Player not found"
        )

    return {
        "player": player_injuries.iloc[0]["player_name"],
        "total_injuries": len(player_injuries),
        "total_days_lost": int(
            player_injuries["Days"].sum()
        ),
        "total_games_missed": int(
            player_injuries["Games missed"].sum()
        )
    }


# ENDPOINT TO GET CLUB INJURY STATISTICS

@app.get("/stats/club/{club}")
def get_club_stats(club: str):

    club_injuries = df[
        df["club"].str.lower() == club.lower()
    ]

    if club_injuries.empty:
        raise HTTPException(
            status_code=404,
            detail="Club not found"
        )

    return {
        "club": club_injuries.iloc[0]["club"],
        "total_injuries": len(club_injuries),
        "total_days_lost": int(
            club_injuries["Days"].sum()
        ),
        "total_games_missed": int(
            club_injuries["Games missed"].sum()
        )
    }


# ENDPOINT TO GET SEASON INJURY STATISTICS

@app.get("/stats/season/{season:path}")
def get_season_stats(season: str):

    season_injuries = df[
        df["Season"].str.lower() == season.lower()
    ]

    if season_injuries.empty:
        raise HTTPException(
            status_code=404,
            detail="Season not found"
        )

    return {
        "season": season_injuries.iloc[0]["Season"],
        "total_injuries": len(season_injuries),
        "total_days_lost": int(
            season_injuries["Days"].sum()
        ),
        "total_games_missed": int(
            season_injuries["Games missed"].sum()
        )
    }


# ENDPOINT TO GET TOP 10 MOST COMMON INJURIES

@app.get("/stats/injuries/top")
def get_top_injuries():

    top_injuries = (
        df["Injury"]
        .value_counts()
        .head(10)
    )

    return [
        {
            "injury": injury,
            "count": int(count)
        }
        for injury, count in top_injuries.items()
    ]


# ENDPOINT TO GET INJURY BY ID

@app.get(
    "/injuries/{id}",
    response_model=InjuryRead
)
def get_injury(id: int):

    result = df[
        df["id"] == id
    ]

    if result.empty:
        raise HTTPException(
            status_code=404,
            detail="Injury not found"
        )

    return result.iloc[0].to_dict()


# ENDPOINT TO CREATE A NEW INJURY

@app.post(
    "/injuries",
    status_code=201,
    response_model=InjuryRead
)
def create_injury(
    injury: InjuryCreate,
    authenticated: bool = Depends(
        verify_admin_api_key
    )
):
    global df

    new_id = int(
        df["id"].max()
    ) + 1

    new_injury = injury.model_dump(
        by_alias=True
    )

    new_injury["id"] = new_id

    df.loc[
        len(df)
    ] = new_injury

    df.to_csv(
        "data/dataset_injuries.csv",
        index=False
    )

    return new_injury


# ENDPOINT TO UPDATE AN EXISTING INJURY

@app.put(
    "/injuries/{id}",
    response_model=InjuryRead
)
def update_injury(
    id: int,
    injury: InjuryUpdate,
    authenticated: bool = Depends(
        verify_admin_api_key
    )
):
    global df

    result = df[
        df["id"] == id
    ]

    if result.empty:
        raise HTTPException(
            status_code=404,
            detail="Injury not found"
        )

    index = result.index[0]

    updates = injury.model_dump(
        by_alias=True,
        exclude_none=True
    )

    for column, value in updates.items():
        df.loc[index, column] = value

    df.to_csv(
        "data/dataset_injuries.csv",
        index=False
    )

    return df.loc[index].to_dict()


# ENDPOINT TO DELETE AN INJURY

@app.delete(
    "/injuries/{id}",
    status_code=204
)
def delete_injury(
    id: int,
    authenticated: bool = Depends(
        verify_admin_api_key
    )
):
    global df

    result = df[
        df["id"] == id
    ]

    if result.empty:
        raise HTTPException(
            status_code=404,
            detail="Injury not found"
        )

    index = result.index[0]

    # REMOVE RECORD FROM DATAFRAME

    df = df.drop(
        index=index
    ).reset_index(
        drop=True
    )

    df.to_csv(
        "data/dataset_injuries.csv",
        index=False
    )

    return Response(
        status_code=204
    )
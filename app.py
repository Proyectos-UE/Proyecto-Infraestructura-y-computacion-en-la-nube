from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field
import pandas as pd


# PYDANT MODEL FOR INJURY CREATION

class InjuryCreate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        populate_by_name=True
    )

    Season: str = Field(min_length=1)
    Injury: str = Field(min_length=1)
    Days: int = Field(ge=0)
    Games_missed: int = Field(alias="Games missed", ge=0)
    injury_from_parsed: str
    injury_until_parsed: str
    player_name: str = Field(min_length=1)
    player_age: int = Field(ge=0)
    player_position: str = Field(min_length=1)
    club: str = Field(min_length=1)
    league: str = Field(min_length=1)


# PYDANT MODEL FOR INJURY UPDATE

class InjuryUpdate(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        populate_by_name=True
    )

    Season: str | None = Field(default=None, min_length=1)
    Injury: str | None = Field(default=None, min_length=1)
    Days: int | None = Field(default=None, ge=0)
    Games_missed: int | None = Field(
        default=None,
        alias="Games missed",
        ge=0
    )
    injury_from_parsed: str | None = None
    injury_until_parsed: str | None = None
    player_name: str | None = Field(default=None, min_length=1)
    player_age: int | None = Field(default=None, ge=0)
    player_position: str | None = Field(default=None, min_length=1)
    club: str | None = Field(default=None, min_length=1)
    league: str | None = Field(default=None, min_length=1)



# API INSTANCE

app = FastAPI(
    title="Football Injuries API",
    version="0.1.0"
)


# DATAFRAME FROM CSV FILE

df = pd.read_csv("data/dataset_injuries.csv")


# ENDPOINT TO CHECK HEALTH OF THE API

@app.get("/health")
def health():
    return {"status": "ok"}


# ENDPOINT TO GET INJURIES (WITH OPTIONAL FILTERS)

@app.get("/injuries")
def get_injuries(
    player: str | None = None,
    club: str | None = None,
    injury: str | None = None
):
    result = df

    if player:
        result = result[result["player_name"].str.contains(player, case=False, na=False)]

    if club:
        result = result[result["club"].str.contains(club, case=False, na=False)]

    if injury:
        result = result[result["Injury"].str.contains(injury, case=False, na=False)]

    return result.to_dict(orient="records")


# ENDPOINT TO GET INJURY BY ID

@app.get("/injuries/{id}")
def get_injury(id: int):
    if id >= len(df):
        raise HTTPException(status_code=404, detail="Injury not found")

    return df.iloc[id].to_dict()


# ENDPOINT TO CREATE A NEW INJURY

@app.post("/injuries")
def create_injury(injury: InjuryCreate):
    global df

    df.loc[len(df)] = injury.model_dump(by_alias=True)
    df.to_csv("data/dataset_injuries.csv", index=False)

    return injury


# ENDPOINT TO UPDATE AN EXISTING INJURY

@app.put("/injuries/{id}")
def update_injury(id: int, injury: InjuryUpdate):
    global df

    if id >= len(df):
        raise HTTPException(status_code=404, detail="Injury not found")

    updates = injury.model_dump(
        by_alias=True,
        exclude_none=True
    )

    for column, value in updates.items():
        df.loc[id, column] = value

    df.to_csv("data/dataset_injuries.csv", index=False)

    return df.iloc[id].to_dict()


# ENDPOINT TO DELETE AN INJURY

@app.delete("/injuries/{id}")
def delete_injury(id: int):
    global df

    if id >= len(df):
        raise HTTPException(status_code=404, detail="Injury not found")

    deleted = df.iloc[id].to_dict()

    df = df.drop(index=id).reset_index(drop=True)
    df.to_csv("data/dataset_injuries.csv", index=False)

    return deleted
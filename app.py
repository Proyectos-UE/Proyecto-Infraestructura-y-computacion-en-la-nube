from fastapi import FastAPI, HTTPException
import pandas as pd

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
def create_injury(injury: dict):
    global df

    df.loc[len(df)] = injury
    df.to_csv("data/dataset_injuries.csv", index=False)

    return injury


# ENDPOINT TO UPDATE AN EXISTING INJURY

@app.put("/injuries/{id}")
def update_injury(id: int, injury: dict):
    global df

    if id >= len(df):
        raise HTTPException(status_code=404, detail="Injury not found")

    for column, value in injury.items():
        if column in df.columns:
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
from fastapi import FastAPI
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
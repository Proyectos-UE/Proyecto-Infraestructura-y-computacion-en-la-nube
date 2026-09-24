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


# ENDPOINT TO GET INJURIES

@app.get("/injuries")
def get_injuries():
    return df.to_dict(orient="records")
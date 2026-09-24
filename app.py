from fastapi import FastAPI

# API INSTANCE

app = FastAPI(
    title="Football Injuries API",
    version="0.1.0"
)


# ENDPOINT TO CHECK HEALTH OF THE API

@app.get("/health")
def health():
    return {"status": "ok"}


# ENDPOINT TO GET INJURIES

@app.get("/injuries")
def get_injuries():
    return []


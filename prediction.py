"""Small KNN regression for educational estimates of recorded injury episodes."""
from contextlib import closing
from datetime import date, timedelta
from heapq import nsmallest
from math import ceil
from statistics import mean

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

import db

router = APIRouter(tags=["Predictions"])
K = 5
MIN_CASES = 3
LONG_ABSENCE_DAYS = 30
MANY_GAMES = 5
WARNING = "Educational estimate, not medical advice. Historical neighbour proportions are not calibrated probabilities. Demo data may be synthetic."


class Prediction(BaseModel):
    estimated_days: float
    historical_min: int
    historical_max: int
    estimated_games: float
    games_min: int
    games_max: int
    estimated_end_date: date | None
    long_absence_cases: int
    five_games_cases: int
    neighbours: int
    eligible_cases: int
    position: str | None
    training_cutoff: date
    dataset: str
    method: str = "KNN regression (k <= 5)"
    warning: str = WARNING


def nearest_cases(cases: list, age: int) -> list:
    """Use age distance only after filtering injury type and optional position.

    Ties prefer a more recent completed episode and then a stable database ID.
    Outcomes (days/games) are never used as features.
    """
    return nsmallest(K, cases, key=lambda row: (
        abs(row["player_age"] - age),
        -date.fromisoformat(row["injury_until_parsed"]).toordinal(), row["id"]))


def estimates(cases: list) -> dict:
    days = [row["days"] for row in cases]
    games = [row["games_missed"] for row in cases]
    return {"estimated_days": round(mean(days), 1), "historical_min": min(days), "historical_max": max(days),
            "estimated_games": round(mean(games), 1), "games_min": min(games), "games_max": max(games),
            "long_absence_cases": sum(value >= LONG_ABSENCE_DAYS for value in days),
            "five_games_cases": sum(value >= MANY_GAMES for value in games), "neighbours": len(cases)}


@router.get("/predictions/estimate", response_model=Prediction, summary="Estimate days, matches and historical outcomes")
@router.get("/predictions/recovery", response_model=Prediction, summary="Compatible recovery prediction")
def recovery(injury: str = Query(min_length=1, max_length=160), age: int = Query(ge=16, le=60),
             position: str | None = Query(default=None, max_length=160), start_date: date | None = None):
    injury = injury.strip()
    position = position.strip() if position else None
    if not injury:
        raise HTTPException(422, "Choose an injury type")
    if start_date and not date(1900, 1, 1) <= start_date <= date(2100, 12, 31):
        raise HTTPException(422, "Start date must be between 1900 and 2100")
    # Never use outcomes from episodes that had not ended when the scenario began.
    cutoff = min(start_date or date.today(), date.today())
    sql = ("SELECT id, days, games_missed, player_age, injury_until_parsed FROM injuries "
           "WHERE injury = ? COLLATE NOCASE AND injury_until_parsed < ?")
    params = [injury, cutoff.isoformat()]
    if position:
        sql += " AND player_position = ? COLLATE NOCASE"
        params.append(position)
    if not db.database_file().is_file():
        raise HTTPException(503, "Database unavailable")
    with closing(db.connect()) as conn:
        rows = conn.execute(sql, params).fetchall()
        manifest = db.read_manifest(conn) or {}
    if len(rows) < MIN_CASES:
        raise HTTPException(422, "At least three completed historical cases are required. Try another injury, date or remove the position filter.")
    result = estimates(nearest_cases(rows, age))
    try:
        projected = start_date + timedelta(days=ceil(result["estimated_days"])) if start_date else None
    except OverflowError:
        raise HTTPException(422, "Estimated date is outside the supported calendar") from None
    return Prediction(**result, estimated_end_date=projected, eligible_cases=len(rows), position=position or None,
                      training_cutoff=cutoff, dataset=manifest.get("dataset", "unknown"))

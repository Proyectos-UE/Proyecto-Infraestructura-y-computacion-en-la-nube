"""Lightweight k-nearest-neighbours regression, no extra dependencies."""
from contextlib import closing
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
import db

router = APIRouter(tags=["Predictions"])


class Prediction(BaseModel):
    estimated_days: float
    historical_min: int
    historical_max: int
    neighbours: int
    method: str = "KNN regression (k <= 5)"
    warning: str = "Educational estimate, not medical advice. Demo data may be synthetic."


@router.get("/predictions/recovery", response_model=Prediction)
def recovery(injury: str = Query(min_length=1, max_length=100), age: int = Query(ge=16, le=60)):
    # Match injury type, then rank by age distance. The target is never a feature.
    with closing(db.connect()) as conn:
        rows = conn.execute(
            "SELECT days, player_age FROM injuries WHERE injury = ? COLLATE NOCASE ORDER BY ABS(player_age - ?), id LIMIT 5",
            (injury.strip(), age),
        ).fetchall()
    if len(rows) < 3:
        raise HTTPException(422, "At least three historical cases of this injury type are required")
    days = [r["days"] for r in rows]
    return Prediction(
        estimated_days=round(sum(days) / len(days), 1),
        historical_min=min(days),
        historical_max=max(days),
        neighbours=len(days),
    )
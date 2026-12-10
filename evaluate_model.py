"""Evaluate KNN on a chronological holdout without training on future outcomes."""
from collections import defaultdict
from contextlib import closing
from statistics import mean
import json

import db
from prediction import MIN_CASES, nearest_cases, estimates


def evaluate(rows: list) -> dict:
    if len(rows) < 10:
        return {"status": "insufficient_data", "records": len(rows)}
    ordered = sorted(rows, key=lambda row: (row["injury_from_parsed"], row["id"]))
    cutoff = ordered[int(len(ordered) * 0.8)]["injury_from_parsed"]
    training = defaultdict(list)
    for row in ordered:
        if row["injury_until_parsed"] < cutoff:
            training[row["injury"].casefold()].append(row)
    holdout = [row for row in ordered if row["injury_from_parsed"] >= cutoff]
    baselines = {kind: (mean(r["days"] for r in cases), mean(r["games_missed"] for r in cases))
                 for kind, cases in training.items() if len(cases) >= MIN_CASES}
    errors = []
    for row in holdout:
        kind = row["injury"].casefold()
        if kind not in baselines or not 16 <= row["player_age"] <= 60:
            continue
        prediction = estimates(nearest_cases(training[kind], row["player_age"]))
        baseline = baselines[kind]
        errors.append((abs(prediction["estimated_days"] - row["days"]),
                       abs(prediction["estimated_games"] - row["games_missed"]),
                       abs(baseline[0] - row["days"]), abs(baseline[1] - row["games_missed"])))
    result = {"status": "ok" if errors else "insufficient_cases", "cutoff": cutoff,
              "training_records": sum(map(len, training.values())), "holdout_records": len(holdout),
              "evaluated_records": len(errors), "coverage": round(len(errors) / len(holdout), 3),
              "method": "chronological holdout; no position filter; baseline = mean by injury type"}
    if errors:
        result.update(dict(zip(("knn_mae_days", "knn_mae_games", "baseline_mae_days", "baseline_mae_games"),
                               (round(mean(values), 2) for values in zip(*errors)))))
    return result


def main():
    if not db.database_file().is_file():
        raise SystemExit("Prepare a database first with setup_local.py")
    with closing(db.connect()) as connection:
        rows = connection.execute("SELECT * FROM injuries").fetchall()
        manifest = db.read_manifest(connection) or {}
    print(json.dumps({"dataset": manifest.get("dataset", "unknown"), **evaluate(rows)}, indent=2))


if __name__ == "__main__":
    main()

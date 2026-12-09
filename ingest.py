"""Fetch a complete validated injury snapshot and publish it into SQLite."""

import argparse
import csv
import time
from datetime import date
from pathlib import Path

import httpx
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

import db


MOCK_API_URL = (
    "https://gist.githubusercontent.com/PabloProst/"
    "620f529f23b7a85b2e642ddde5382e67/raw/"
    "955e16599e88685c96f50d6112c300728bdc5433/mock_injuries.json"
)


class SourceInjury(BaseModel):
    """Validated schema for one injury record from the external source."""

    model_config = ConfigDict(extra="forbid")

    Season: str = Field(min_length=1)
    Injury: str = Field(min_length=1)
    Days: int = Field(ge=0)
    Games_missed: int = Field(alias="Games missed", ge=0)
    injury_from_parsed: date
    injury_until_parsed: date
    player_name: str = Field(min_length=1)
    player_age: int = Field(ge=0)
    player_position: str = Field(min_length=1)
    club: str = Field(min_length=1)
    league: str = Field(min_length=1)


def validate(payload: list[dict]) -> list[dict]:
    """Validate the complete snapshot before anything is published."""

    adapter = TypeAdapter(list[SourceInjury])
    records = adapter.validate_python(payload)

    if not records:
        raise ValueError("The source returned an empty injury snapshot")

    normalized = [
        record.model_dump(by_alias=True, mode="json")
        for record in records
    ]

    # Reject duplicate records before they reach the database.

    signatures = [tuple(sorted(row.items())) for row in normalized]

    if len(signatures) != len(set(signatures)):
        raise ValueError("Duplicate injury record in source snapshot")

    return normalized


def fetch_all(client: httpx.Client, url: str = MOCK_API_URL) -> list[dict]:
    # Reintenta hasta tres veces si hay un fallo temporal.
    for attempt in range(3):
        try:
            response = client.get(url)
            response.raise_for_status()
            return validate(response.json())

        except httpx.HTTPStatusError as exc:
            if exc.response.status_code not in (429, 503) or attempt == 2:
                raise

        except httpx.TransportError:
            if attempt == 2:
                raise

        time.sleep(2 ** attempt)


def read_csv(path: Path) -> list[dict]:
    """Validate an existing CSV so local data survives the move to SQLite."""

    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))

    # The identifier is assigned by the database, not carried over.

    for row in rows:
        row.pop("id", None)

    return validate(rows)


def publish(records: list[dict]) -> Path:
    """Replace the table contents inside a single transaction."""

    target = db.database_file()
    connection = db.connect(target)

    try:
        db.initialize(connection)
        db.replace_all(connection, records)

    finally:
        connection.close()

    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--url",
        default=MOCK_API_URL,
        help="External JSON source URL",
    )
    parser.add_argument(
        "--from-csv",
        type=Path,
        help="Import an existing CSV instead of calling the external source",
    )
    args = parser.parse_args()

    try:
        if args.from_csv:
            records = read_csv(args.from_csv)
            origin = args.from_csv

        else:
            with httpx.Client(
                timeout=httpx.Timeout(10.0, connect=3.0)
            ) as client:
                records = fetch_all(client, args.url)

            origin = args.url

        target = publish(records)

        print(
            f"Published {len(records)} validated records "
            f"from {origin} to {target}"
        )

    except (httpx.HTTPError, ValueError, ValidationError) as exc:
        print(f"ERROR: ingestion aborted: {exc}")
        raise SystemExit(1) from exc

    except (OSError, TypeError) as exc:
        print(f"ERROR: could not publish injury snapshot: {exc}")
        raise SystemExit(1) from exc

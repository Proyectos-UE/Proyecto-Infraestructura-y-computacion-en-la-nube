"""Fetch a complete validated injury snapshot and publish it into SQLite."""

import argparse
import csv
import json
import hashlib
import time
from datetime import date, datetime, timezone
from pathlib import Path

import httpx
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError, model_validator

import db


MOCK_API_URL = (
    "https://gist.githubusercontent.com/PabloProst/"
    "620f529f23b7a85b2e642ddde5382e67/raw/"
    "955e16599e88685c96f50d6112c300728bdc5433/mock_injuries.json"
)


class SourceInjury(BaseModel):
    """Validated schema for one injury record from the external source."""

    model_config = ConfigDict(
    extra="forbid",
    str_strip_whitespace=True
)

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

    @model_validator(mode="after")
    def check_date_range(self):
        if self.injury_until_parsed < self.injury_from_parsed:
            raise ValueError(
                "injury_until_parsed cannot be earlier than "
                "injury_from_parsed"
            )

        return self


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

def save_raw(content, extension):
    # Guarda una copia de los datos originales.
    folder = db.database_file().parent / "raw"
    folder.mkdir(parents=True, exist_ok=True)

    checksum = hashlib.sha256(content).hexdigest()
    path = folder / f"{checksum}.{extension}"
    path.write_bytes(content)

    return path
def fetch_all(client: httpx.Client, url: str = MOCK_API_URL) -> tuple[list[dict], Path]:
    # Reintenta hasta tres veces si hay un fallo temporal.
    for attempt in range(3):
        try:
            response = client.get(url)
            response.raise_for_status()
            records = validate(response.json())
            raw_path = save_raw(response.content, "json")
            return records, raw_path
            

        except httpx.HTTPStatusError as exc:
            if exc.response.status_code not in (429, 503) or attempt == 2:
                raise

        except httpx.TransportError:
            if attempt == 2:
                raise

        time.sleep(2 ** attempt)


def read_csv(path: Path) -> tuple[list[dict], Path]:
    """Validate an existing CSV so local data survives the move to SQLite."""

    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))

    # The identifier is assigned by the database, not carried over.

    for row in rows:
        row.pop("id", None)

    records = validate(rows)
    raw_path = save_raw(path.read_bytes(), "csv")
    return records, raw_path

def save_manifest(origin, records, target, raw_path):
    # Registra la procedencia de los datos publicados.
    manifest = {
        "source": str(origin),
        "date": datetime.now(timezone.utc).isoformat(),
        "records": len(records),
        "raw_file": f"raw/{raw_path.name}",
        "sha256": raw_path.stem,
        "database": target.name,
        "status": "success"
    }

    path = target.parent / "manifest.json"

    path.write_text(
        json.dumps(manifest, indent=4),
        encoding="utf-8"
    )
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
            records, raw_path = read_csv(args.from_csv)
            origin = args.from_csv

        else:
            with httpx.Client(
                timeout=httpx.Timeout(10.0, connect=3.0)
            ) as client:
                records, raw_path = fetch_all(client, args.url)

            origin = args.url

        target = publish(records)
        save_manifest(origin, records, target, raw_path)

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

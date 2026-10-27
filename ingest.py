
"""Fetch a complete validated injury snapshot and atomically publish a CSV file."""

import argparse
import os
import tempfile
from datetime import date
from pathlib import Path

import httpx
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError


DEFAULT_OUTPUT = Path(__file__).parent / "data" / "dataset_injuries.csv"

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


def fetch_all(client: httpx.Client, url: str = MOCK_API_URL) -> list[dict]:
    """Fetch and validate the complete JSON snapshot before publication."""

    response = client.get(url)
    response.raise_for_status()
    payload = response.json()

    adapter = TypeAdapter(list[SourceInjury])
    records = adapter.validate_python(payload)

    if not records:
        raise ValueError("The source returned an empty injury snapshot")

    normalized = [
        record.model_dump(by_alias=True, mode="json")
        for record in records
    ]

    # Reject duplicate records before assigning local IDs.
    signatures = [tuple(sorted(row.items())) for row in normalized]

    if len(signatures) != len(set(signatures)):
        raise ValueError("Duplicate injury record in source snapshot")

    return normalized


def publish_csv(rows: list[dict], output: Path = DEFAULT_OUTPUT) -> None:
    """Atomically replace the local CSV after validating the full snapshot."""

    if not rows:
        raise ValueError("Refusing to publish an empty injury snapshot")

    output.parent.mkdir(parents=True, exist_ok=True)
    temp_path = None

    try:
        df = pd.DataFrame(rows)
        df.insert(0, "id", range(1, len(df) + 1))

        # Create the temporary file in the destination directory.
        handle, temp_filename = tempfile.mkstemp(
            dir=output.parent,
            suffix=".tmp.csv",
            text=True,
        )
        os.close(handle)
        temp_path = Path(temp_filename)

        # Write and flush the complete CSV before replacing the original.
        with temp_path.open("w", encoding="utf-8", newline="") as handle:
            df.to_csv(handle, index=False)
            handle.flush()
            os.fsync(handle.fileno())

        os.replace(temp_path, output)

    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--url",
        default=MOCK_API_URL,
        help="External JSON source URL",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help="Destination CSV path",
    )
    args = parser.parse_args()

    try:
        with httpx.Client(
            timeout=httpx.Timeout(10.0, connect=3.0)
        ) as client:
            records = fetch_all(client, args.url)

        publish_csv(records, args.output)

        print(
            f"Published {len(records)} validated records to {args.output}"
        )

    except (httpx.HTTPError, ValueError, ValidationError) as exc:
        print(f"ERROR: ingestion aborted: {exc}")
        raise SystemExit(1) from exc

    except (OSError, TypeError) as exc:
        print(f"ERROR: could not publish injury snapshot: {exc}")
        raise SystemExit(1) from exc

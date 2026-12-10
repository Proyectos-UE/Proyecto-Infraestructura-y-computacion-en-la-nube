"""Acquire, normalize and validate a complete batch before publishing it."""

import argparse
import csv
import hashlib
import io
import json
import re
import sqlite3
import time
from contextlib import closing
from datetime import date, datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile

import httpx
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError, model_validator

import db
from backup import create_backup

MOCK_API_URL = (
    "https://gist.githubusercontent.com/PabloProst/"
    "620f529f23b7a85b2e642ddde5382e67/raw/"
    "955e16599e88685c96f50d6112c300728bdc5433/mock_injuries.json"
)


class SourceInjury(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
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
            raise ValueError("injury_until_parsed cannot be earlier than injury_from_parsed")
        return self


def validate(payload: list[dict], *, deduplicate: bool = False) -> list[dict]:
    """Validate every record. CSV may discard exact repetitions, never invalid rows."""
    records = TypeAdapter(list[SourceInjury]).validate_python(payload)
    if not records:
        raise ValueError("The source returned an empty injury snapshot")
    unique = {}
    for record in records:
        row = record.model_dump(by_alias=True, mode="json")
        unique[db.fingerprint(row)] = row
    removed = len(records) - len(unique)
    if removed and not deduplicate:
        raise ValueError("Duplicate injury record in source snapshot")
    if removed:
        print(f"CSV: {removed} exact duplicate(s) omitted after validation.")
    return list(unique.values())


def atomic_write(path: Path, content: bytes) -> None:
    """Never expose a partially written manifest or raw file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with NamedTemporaryFile(dir=path.parent, delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(content)
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def save_raw(content: bytes, extension: str, target: Path | None = None) -> Path:
    folder = (target or db.database_file()).parent / "raw"
    checksum = hashlib.sha256(content).hexdigest()
    path = folder / f"{checksum}.{extension}"
    atomic_write(path, content)
    return path


def fetch_all(client: httpx.Client, url: str = MOCK_API_URL,
              target: Path | None = None) -> tuple[list[dict], Path]:
    # Retry only temporary network errors and HTTP 429/503, at most three attempts.
    for attempt in range(3):
        delay = 2 ** attempt
        try:
            response = client.get(url)
            response.raise_for_status()
            records = validate(response.json())
            return records, save_raw(response.content, "json", target)
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code not in (429, 503) or attempt == 2:
                raise
            retry_after = exc.response.headers.get("Retry-After", "")
            if retry_after.isdigit():
                delay = min(60, max(delay, int(retry_after)))
        except httpx.TransportError:
            if attempt == 2:
                raise
        time.sleep(delay)
    raise RuntimeError("Unreachable retry state")


def normalize_date(value: str) -> str:
    value = value.strip()
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        return datetime.strptime(value, "%m/%d/%Y").date().isoformat()


def normalize_csv_row(row: dict) -> dict:
    """The known real CSV uses BOM, US dates and values such as '35 days'."""
    if None in row or any(value is None for value in row.values()):
        raise ValueError("Missing or extra CSV columns")
    row = {key.strip(): value.strip() for key, value in row.items()}
    row.pop("id", None)
    for field, units in (("Days", r"days?"), ("Games missed", r"games?|matches?")):
        match = re.fullmatch(rf"(\d+)\s*(?:{units})?", row[field], flags=re.IGNORECASE)
        if not match:
            raise ValueError(f"{field} must be a non-negative integer, optionally with its unit")
        row[field] = match.group(1)
    for field in ("injury_from_parsed", "injury_until_parsed"):
        try:
            row[field] = normalize_date(row[field])
        except ValueError as exc:
            raise ValueError(f"Invalid date in {field}; expected YYYY-MM-DD or M/D/YYYY") from exc
    return row


def read_csv(path: Path, target: Path | None = None) -> tuple[list[dict], Path]:
    raw = path.read_bytes()
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    headers = [field.strip() for field in (reader.fieldnames or [])]
    if not headers or len(headers) != len(set(headers)):
        raise ValueError("CSV has missing or repeated column names")
    rows = []
    for row in reader:
        try:
            rows.append(normalize_csv_row(row))
        except (ValueError, KeyError) as exc:
            raise ValueError(f"CSV line {reader.line_num}: {exc}") from exc
    records = validate(rows, deduplicate=True)
    return records, save_raw(raw, "csv", target)


def manifest_payload(origin, records, target: Path, raw_path: Path, dataset: str = "external") -> dict:
    return {
        "source": str(origin),
        "date": datetime.now(timezone.utc).isoformat(),
        "records": len(records),
        "raw_file": f"raw/{raw_path.name}",
        "sha256": raw_path.stem,
        "database": target.name,
        "dataset": dataset,
        "status": "success",
    }


def write_manifest(target: Path, manifest: dict) -> None:
    atomic_write(target.parent / "manifest.json", json.dumps(manifest, indent=2, ensure_ascii=False).encode("utf-8"))


def save_manifest(origin, records, target: Path, raw_path: Path) -> None:
    """Export provenance independently (the import CLI stores it in SQLite too)."""
    write_manifest(target, manifest_payload(origin, records, target, raw_path))


def publish(records: list[dict], *, origin, raw_path: Path, dataset: str,
            target: Path | None = None, replace: bool = False) -> Path:
    target = target or db.database_file()
    if dataset not in ("real", "demo", "external"):
        raise ValueError("Unknown dataset type")
    if replace and target.is_file():
        print(f"Backup before replacement: {create_backup(target)}")
    with closing(db.connect(target)) as connection:
        db.initialize(connection)
        manifest = db.import_records(connection, records, manifest_payload(origin, records, target, raw_path, dataset),
                                     replace=replace)
    try:
        write_manifest(target, manifest)
    except OSError:
        # SQLite holds the authoritative provenance in the same committed transaction.
        print("WARNING: data committed; JSON manifest could not be exported. Provenance remains in SQLite.")
    print(f"Validated {len(records)} unique records; inserted {manifest['inserted']} ({manifest['mode']}).")
    return target


def concise_error(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        errors = exc.errors(include_input=False, include_context=False, include_url=False)
        examples = "; ".join(f"{'.'.join(map(str, item['loc']))}: {item['msg']}" for item in errors[:5])
        return f"{exc.error_count()} validation error(s), first five: {examples}"
    if isinstance(exc, httpx.HTTPError):
        return f"HTTP acquisition failed ({type(exc).__name__})"
    return str(exc)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--url", default=MOCK_API_URL, help="External JSON source URL")
    source.add_argument("--from-csv", type=Path, help="CSV source")
    parser.add_argument("--dataset", choices=["real", "demo", "external"], help="Declare dataset provenance")
    parser.add_argument("--replace", action="store_true", help="Replace ALL records after creating a backup; stop the server first")
    args = parser.parse_args()
    try:
        target = db.database_file()
        if args.from_csv:
            origin = db.resolve_path(args.from_csv)
            kind = args.dataset or ("demo" if origin.resolve() == db.DEMO_CSV.resolve() else
                                    "real" if origin.resolve() == db.REAL_CSV.resolve() else "external")
            records, raw_path = read_csv(origin, target)
        else:
            origin = args.url
            kind = args.dataset or ("demo" if origin == MOCK_API_URL else "external")
            with httpx.Client(timeout=httpx.Timeout(10.0, connect=3.0)) as client:
                records, raw_path = fetch_all(client, origin, target)
        publish(records, origin=origin, raw_path=raw_path, dataset=kind, target=target, replace=args.replace)
        print(f"Database: {target}")
    except (httpx.HTTPError, ValueError, OSError, TypeError, sqlite3.Error, csv.Error) as exc:
        print(f"ERROR: {concise_error(exc)}")
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()

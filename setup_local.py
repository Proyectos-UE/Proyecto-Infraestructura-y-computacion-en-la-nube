"""Prepare credentials and an isolated real or synthetic database."""
import argparse
import csv
import os
import secrets
import sqlite3
from contextlib import closing

from dotenv import dotenv_values, set_key

import db
from ingest import read_csv, publish, concise_error


ROOT = db.ROOT
PLACEHOLDER_KEYS = {"", "change-me", "change_me", "your-api-key"}


def prepare(mode: str | None = None, refresh: bool = False):
    env = ROOT / ".env"
    config = dotenv_values(env)
    external_db = os.getenv("INJURIES_DB")
    configured = external_db or config.get("INJURIES_DB")
    if mode:
        target = db.REAL_DATABASE_FILE if mode == "real" else db.DEMO_DATABASE_FILE
        if external_db and db.resolve_path(external_db).resolve() != target.resolve():
            raise ValueError("INJURIES_DB in your shell overrides .env; remove it before switching datasets")
    elif configured:
        target = db.resolve_path(configured)
    else:
        # Fresh installations prefer the real CSV if the team has provided it.
        target = db.REAL_DATABASE_FILE if db.REAL_CSV.is_file() or db.REAL_DATABASE_FILE.is_file() else db.DEMO_DATABASE_FILE
    target = target.resolve()
    source, kind = (db.REAL_CSV, "real") if target == db.REAL_DATABASE_FILE.resolve() else (
        (db.DEMO_CSV, "demo") if target == db.DEMO_DATABASE_FILE.resolve() else (None, None))

    external_key = os.getenv("ADMIN_API_KEY")
    if external_key is not None and external_key.strip().lower() in PLACEHOLDER_KEYS:
        raise ValueError("Remove the placeholder ADMIN_API_KEY from your shell")
    if external_key is None and (config.get("ADMIN_API_KEY") or "").strip().lower() in PLACEHOLDER_KEYS:
        set_key(str(env), "ADMIN_API_KEY", secrets.token_urlsafe(32))
        print("Secure local admin key generated.")

    needs_import = not target.is_file() or refresh
    if target.is_file() and not refresh:
        with closing(sqlite3.connect(target.as_uri() + "?mode=ro", uri=True)) as connection:
            table = connection.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='injuries'").fetchone()
            if table is None:
                raise ValueError("Existing database has no injuries table; restore a backup or select another path")
            count = connection.execute("SELECT COUNT(*) FROM injuries").fetchone()[0]
            state = db.read_manifest(connection)
            if state and kind and state["dataset"] != kind:
                raise ValueError("The existing database contains a different dataset; select another path")
            needs_import = count == 0 and not state and source is not None
        if not needs_import:
            print("Existing database preserved; use --refresh to append new source records.")
    if needs_import:
        if source is None:
            raise ValueError("Custom database: import an explicitly selected source with ingest.py")
        if not source.is_file():
            raise FileNotFoundError(f"Source not found: {source}. Copy the CSV there, or use --demo.")
        records, raw_path = read_csv(source, target)
        publish(records, origin=source.relative_to(ROOT).as_posix(), raw_path=raw_path, dataset=kind, target=target)

    if not external_db:
        try:
            stored_path = target.relative_to(ROOT).as_posix()
        except ValueError:
            stored_path = str(target)
        set_key(str(env), "INJURIES_DB", stored_path)
    print(f"Selected database: {target}")
    print("Start: python -m uvicorn app:app --no-access-log")
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--real", dest="mode", action="store_const", const="real")
    modes.add_argument("--demo", dest="mode", action="store_const", const="demo")
    parser.add_argument("--refresh", action="store_true", help="Append new exact source records to the selected database")
    args = parser.parse_args()
    try:
        prepare(args.mode, args.refresh)
    except (OSError, ValueError, sqlite3.Error, csv.Error) as exc:
        print(f"ERROR: {concise_error(exc)}")
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()

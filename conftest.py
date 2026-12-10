"""All test modules, including standalone runs, use a disposable database."""
import os
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

import db


def pytest_configure(config):
    directory = TemporaryDirectory(prefix="football-injuries-tests-")
    config._injuries_directory = directory
    config._injuries_previous_env = {key: os.getenv(key) for key in ("ADMIN_API_KEY", "INJURIES_DB")}
    target = Path(directory.name) / "injuries.db"
    os.environ["ADMIN_API_KEY"] = "test-secret"
    os.environ["INJURIES_DB"] = str(target)
    with closing(db.connect(target)) as connection:
        db.initialize(connection)


def pytest_unconfigure(config):
    for key, value in getattr(config, "_injuries_previous_env", {}).items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value
    directory = getattr(config, "_injuries_directory", None)
    if directory:
        directory.cleanup()

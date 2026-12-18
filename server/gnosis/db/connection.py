"""Database file, sqlite-vec loading, and running migrations.

Only db/ modules execute SQL (INV-05).
"""

from pathlib import Path

import sqlite_vec
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine

SERVER_DIR = Path(__file__).resolve().parents[2]


def database_path(data_dir: str) -> Path:
    return Path(data_dir) / "gnosis.sqlite3"


def create_db_engine(path: Path) -> Engine:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(f"sqlite:///{path}")

    @event.listens_for(engine, "connect")
    def _load_sqlite_vec(dbapi_connection: object, _: object) -> None:
        dbapi_connection.enable_load_extension(True)  # type: ignore[attr-defined]
        sqlite_vec.load(dbapi_connection)
        dbapi_connection.enable_load_extension(False)  # type: ignore[attr-defined]

    return engine


def migrate(data_dir: str) -> Engine:
    """Create the database file if missing and apply all pending migrations."""
    db_path = database_path(data_dir)
    engine = create_db_engine(db_path)
    config = Config(str(SERVER_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(SERVER_DIR / "gnosis" / "db" / "migrations"))
    with engine.connect() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
        connection.commit()
    return engine

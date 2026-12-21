from sqlalchemy import inspect
from sqlalchemy.orm import Session

from gnosis.db.connection import database_path, migrate
from gnosis.db.repositories import AccountRepository, SettingsRepository
from gnosis.models import Account

TABLES = {
    "account",
    "sessions",
    "settings",
    "regions",
    "nerves",
    "nerve_versions",
    "conversations",
    "turns",
    "messages",
    "trace_events",
    "price_table",
    "usage_records",
    "audit_log",
    "memories",
}


def test_fresh_start_migrates_and_loads_vector_extension(tmp_path) -> None:
    data_dir = str(tmp_path / "data")
    engine = migrate(data_dir)
    try:
        assert database_path(data_dir).exists()
        assert set(inspect(engine).get_table_names()) >= TABLES
        with engine.connect() as conn:
            assert conn.exec_driver_sql("select vec_version()").scalar().startswith("v")
            conn.exec_driver_sql("create virtual table v using vec0(embedding float[3])")
            conn.exec_driver_sql("insert into v(rowid, embedding) values (1, '[1,0,0]')")
            conn.exec_driver_sql("insert into v(rowid, embedding) values (2, '[0,1,0]')")
            nearest = conn.exec_driver_sql(
                "select rowid from v where embedding match '[1,0,0]' and k = 1"
            ).scalar()
            assert nearest == 1
    finally:
        engine.dispose()


def test_account_and_settings_round_trip(tmp_path) -> None:
    engine = migrate(str(tmp_path / "data"))
    try:
        with Session(engine) as session:
            AccountRepository(session).create(
                Account(id="u1", name="VakhoTse", password_hash="x", access_mode="private")
            )
            SettingsRepository(session).set("retention_days", "90")
            session.commit()

        with Session(engine) as session:
            assert AccountRepository(session).get().name == "VakhoTse"
            settings = SettingsRepository(session)
            assert settings.get("retention_days") == "90"
            settings.set("retention_days", "30")
            session.commit()

        with Session(engine) as session:
            assert SettingsRepository(session).get("retention_days") == "30"
    finally:
        engine.dispose()

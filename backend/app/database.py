from pathlib import Path

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from .config import BACKEND_DIR, settings
from .models import Base

_MIGRATIONS: dict[str, list[tuple[str, str]]] = {
    "score_rank": [
        ("count", "INTEGER NOT NULL DEFAULT 0"),
    ],
    "admission_groups": [
        ("school_id", "INTEGER"),
        ("campus", "VARCHAR(64) NOT NULL DEFAULT '主校区'"),
        ("batch", "VARCHAR(32) NOT NULL DEFAULT '本科批'"),
        ("batch_sub_type", "VARCHAR(32)"),
        ("allow_obey_adjustment", "BOOLEAN NOT NULL DEFAULT 1"),
        ("reselect_req_type", "VARCHAR(16) NOT NULL DEFAULT 'none'"),
        ("major_rule", "VARCHAR(16) NOT NULL DEFAULT '分数优先'"),
        ("single_subject_reqs_json", "JSON NOT NULL DEFAULT '[]'"),
        ("foreign_language_limit", "VARCHAR(32) NOT NULL DEFAULT '不限'"),
        ("physical_exam_reqs_json", "JSON NOT NULL DEFAULT '[]'"),
        ("need_political_review", "BOOLEAN NOT NULL DEFAULT 0"),
        ("tuition_min", "INTEGER NOT NULL DEFAULT 0"),
        ("tuition_max", "INTEGER NOT NULL DEFAULT 0"),
        ("data_source", "VARCHAR(128) NOT NULL DEFAULT '安徽省教育招生考试院（仿真）'"),
        ("data_updated_at", "DATETIME NOT NULL DEFAULT '2025-06-25 00:00:00'"),
        ("is_mock", "BOOLEAN NOT NULL DEFAULT 1"),
    ],
    "users": [
        ("password_hash", "VARCHAR(256) NOT NULL DEFAULT ''"),
        ("phone", "VARCHAR(32)"),
        ("nickname", "VARCHAR(64) NOT NULL DEFAULT ''"),
        ("year", "INTEGER NOT NULL DEFAULT 2025"),
        ("budget_max", "INTEGER"),
        ("health_limits_json", "JSON NOT NULL DEFAULT '[]'"),
        ("single_subject_scores_json", "JSON NOT NULL DEFAULT '{}'"),
        ("foreign_language", "VARCHAR(16) NOT NULL DEFAULT '英语'"),
        ("preferred_region", "VARCHAR(32) NOT NULL DEFAULT ''"),
    ],
    "volunteer_plans": [
        ("batch_type", "VARCHAR(32) NOT NULL DEFAULT '本科批'"),
        ("batch_sub_type", "VARCHAR(32)"),
    ],
    "volunteer_plan_items": [
        ("selected_majors_json", "JSON NOT NULL DEFAULT '[]'"),
        ("obey_adjustment", "BOOLEAN NOT NULL DEFAULT 1"),
    ],
}


def create_database_engine(database_url: str):
    url = make_url(database_url)
    backend = url.get_backend_name()
    if backend == "sqlite" and url.database not in (None, "", ":memory:"):
        path = Path(url.database)
        if not path.is_absolute() and url.query.get("uri") != "true":
            url = url.set(database=str(BACKEND_DIR / path))
    if url.drivername == "mysql":
        url = url.set(drivername="mysql+pymysql")

    engine = create_engine(url, pool_pre_ping=True)
    if backend == "sqlite":
        @event.listens_for(engine, "connect")
        def enable_foreign_keys(connection, _record):
            cursor = connection.cursor()
            cursor.execute("PRAGMA foreign_keys = ON")
            cursor.close()

    return engine


engine = create_database_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine)


def migrate_existing_tables(target_engine=None) -> None:
    eng = target_engine or engine
    inspector = inspect(eng)
    existing_tables = set(inspector.get_table_names())
    with eng.begin() as conn:
        for table, columns in _MIGRATIONS.items():
            if table not in existing_tables:
                continue
            current = {col["name"] for col in inspector.get_columns(table)}
            for col_name, col_ddl in columns:
                if col_name not in current:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {col_name} {col_ddl}"))


def init_db(target_engine=None) -> None:
    eng = target_engine or engine
    Base.metadata.create_all(eng)
    migrate_existing_tables(eng)

from collections.abc import Generator
from pathlib import Path
from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings


class Base(DeclarativeBase):
    pass


engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    pool_size=20,
    max_overflow=30,
    future=True,
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _find_sql_dir() -> Path:
    candidates = [
        Path(__file__).resolve().parents[2] / "db",
        Path("/app/db"),
        Path.cwd() / "db",
    ]
    for path in candidates:
        if path.exists():
            return path
    raise FileNotFoundError("Directory 'db/' with SQL schema files not found")


def apply_sql_schemas(target_engine=None) -> None:
    """Apply exact PostgreSQL OLTP (01) and OLAP DWH (02) DDL scripts idempotently."""
    eng = target_engine or engine
    sql_dir = _find_sql_dir()
    raw_conn = eng.raw_connection()
    try:
        with raw_conn.cursor() as cur:
            for filename in ("01_oltp_schema.sql", "02_olap_dwh.sql"):
                sql_content = (sql_dir / filename).read_text(encoding="utf-8")
                cur.execute(sql_content)
        raw_conn.commit()
    except Exception:
        raw_conn.rollback()
        raise
    finally:
        raw_conn.close()

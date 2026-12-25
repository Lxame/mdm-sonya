"""Initial OLTP + OLAP DWH schema for ИС Заказ-ДМ

Revision ID: 001_initial_schema
Revises:
Create Date: 2026-12-25
"""
from pathlib import Path
from typing import Sequence, Union
from alembic import op

revision: str = "001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _sql_dir() -> Path:
    candidates = [
        Path(__file__).resolve().parents[3] / "db",
        Path("/app/db"),
    ]
    for path in candidates:
        if path.exists():
            return path
    raise FileNotFoundError("SQL migrations directory 'db/' not found")


def upgrade() -> None:
    sql_dir = _sql_dir()
    for filename in ("01_oltp_schema.sql", "02_olap_dwh.sql"):
        sql = (sql_dir / filename).read_text(encoding="utf-8")
        op.execute(sql)


def downgrade() -> None:
    op.execute("DROP SCHEMA IF EXISTS dwh CASCADE;")
    for table in (
        "notifications",
        "order_status_history",
        "order_issues",
        "reservations",
        "order_items",
        "orders",
        "products",
        "customers",
        "employees",
        "stores",
    ):
        op.execute(f"DROP TABLE IF EXISTS public.{table} CASCADE;")
    for enum_name in (
        "notification_status_type",
        "issue_type_enum",
        "reserve_status_type",
        "order_status_type",
        "payment_status_type",
        "payment_method_type",
        "employee_role",
    ):
        op.execute(f"DROP TYPE IF EXISTS public.{enum_name} CASCADE;")

from decimal import Decimal
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.schemas import EtlRunOut


def run_etl(db: Session) -> EtlRunOut:
    """Запуск ETL-процедуры переноса закрытых заказов из OLTP в витрину dwh."""
    row = db.execute(text("SELECT facts_loaded, closed_orders_count, total_revenue FROM dwh.run_etl_oltp_to_dwh()")).one()
    db.commit()
    return EtlRunOut(
        facts_loaded=int(row.facts_loaded or 0),
        closed_orders_count=int(row.closed_orders_count or 0),
        total_revenue=Decimal(str(row.total_revenue or "0.00")),
    )

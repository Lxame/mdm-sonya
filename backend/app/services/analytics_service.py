from datetime import datetime, timedelta
from decimal import Decimal
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from sqlalchemy import text
from sqlalchemy.orm import Session, joinedload

from app.models import Order, OrderStatus
from app.schemas import (
    AnalyticsSummaryOut,
    CubeCellOut,
    PickupOrderItem,
    QuarterlyPointOut,
    TopCategoryOut,
)


def get_analytics_summary(db: Session, year: int = 2026) -> AnalyticsSummaryOut:
    year_row = db.execute(
        text(
            """
            SELECT
                COALESCE(SUM(line_total), 0)::NUMERIC(14,2) AS revenue,
                COALESCE(SUM(picked_qty), 0)::BIGINT AS picked_qty,
                COUNT(*)::BIGINT AS items_count,
                COALESCE(ROUND(AVG(picking_minutes)::NUMERIC, 1), 0.0) AS avg_pick
            FROM dwh.full_fulfillment_view
            WHERE calendar_year = :year
            """
        ),
        {"year": year},
    ).one()

    prev_row = db.execute(
        text(
            """
            SELECT COALESCE(SUM(line_total), 0)::NUMERIC(14,2) AS revenue
            FROM dwh.full_fulfillment_view
            WHERE calendar_year = :prev_year
            """
        ),
        {"prev_year": year - 1},
    ).one()

    all_row = db.execute(
        text(
            """
            SELECT
                COALESCE(SUM(line_total), 0)::NUMERIC(14,2) AS total_rev,
                COUNT(*)::BIGINT AS total_items,
                COUNT(DISTINCT CASE WHEN order_status = 'issued' THEN order_id END)::BIGINT AS issued_cnt,
                COUNT(DISTINCT CASE WHEN order_status = 'cancelled' THEN order_id END)::BIGINT AS cancelled_cnt
            FROM dwh.full_fulfillment_view
            """
        )
    ).one()

    year_rev = Decimal(str(year_row.revenue or "0.00"))
    prev_rev = Decimal(str(prev_row.revenue or "0.00"))
    yoy: float | None = None
    if prev_rev > 0:
        yoy = round(float((year_rev - prev_rev) / prev_rev * 100), 1)

    return AnalyticsSummaryOut(
        year=year,
        year_revenue=year_rev,
        prev_year_revenue=prev_rev,
        yoy_growth_pct=yoy,
        picked_qty_year=int(year_row.picked_qty or 0),
        items_count_year=int(year_row.items_count or 0),
        avg_picking_minutes=float(year_row.avg_pick or 0.0),
        total_revenue_all=Decimal(str(all_row.total_rev or "0.00")),
        total_items_all=int(all_row.total_items or 0),
        issued_orders_all=int(all_row.issued_cnt or 0),
        cancelled_orders_all=int(all_row.cancelled_cnt or 0),
    )


def get_quarterly_dynamics(db: Session, year: int = 2026) -> list[QuarterlyPointOut]:
    rows = db.execute(
        text(
            """
            SELECT
                calendar_quarter AS q,
                COALESCE(SUM(line_total), 0)::NUMERIC(14,2) AS revenue,
                COALESCE(SUM(picked_qty), 0)::BIGINT AS picked_qty,
                COUNT(*)::BIGINT AS items_count
            FROM dwh.full_fulfillment_view
            WHERE calendar_year = :year
            GROUP BY calendar_quarter
            ORDER BY calendar_quarter
            """
        ),
        {"year": year},
    ).all()
    by_q = {int(r.q): r for r in rows}
    result: list[QuarterlyPointOut] = []
    for q in (1, 2, 3, 4):
        r = by_q.get(q)
        result.append(
            QuarterlyPointOut(
                quarter=q,
                label=f"Q{q}",
                revenue=Decimal(str(r.revenue)) if r else Decimal("0.00"),
                picked_qty=int(r.picked_qty) if r else 0,
                items_count=int(r.items_count) if r else 0,
            )
        )
    return result


def get_top_categories(db: Session, year: int | None = 2026, limit: int = 5) -> list[TopCategoryOut]:
    where_sql = "WHERE calendar_year = :year" if year is not None else ""
    params: dict = {"limit": limit}
    if year is not None:
        params["year"] = year
    rows = db.execute(
        text(
            f"""
            SELECT
                category_name,
                COALESCE(SUM(line_total), 0)::NUMERIC(14,2) AS revenue,
                COALESCE(SUM(picked_qty), 0)::BIGINT AS picked_qty,
                ROUND(100.0 * SUM(CASE WHEN is_issue_found THEN 1 ELSE 0 END) / GREATEST(COUNT(*), 1), 1) AS issue_rate
            FROM dwh.full_fulfillment_view
            {where_sql}
            GROUP BY category_name
            ORDER BY revenue DESC
            LIMIT :limit
            """
        ),
        params,
    ).all()
    return [
        TopCategoryOut(
            category_name=r.category_name,
            revenue=Decimal(str(r.revenue or "0.00")),
            picked_qty=int(r.picked_qty or 0),
            issue_rate_pct=float(r.issue_rate or 0.0),
        )
        for r in rows
    ]


def get_cube_cell(
    db: Session, category_name: str, region_name: str, year: int, month: int
) -> CubeCellOut:
    row = db.execute(
        text("SELECT * FROM dwh.get_fulfillment_cube_cell(:cat, :reg, :yr, :mo)"),
        {"cat": category_name, "reg": region_name, "yr": year, "mo": month},
    ).one()
    return CubeCellOut(
        category_name=row.category_name,
        region_name=row.region_name,
        calendar_year=int(row.calendar_year),
        month_number=int(row.month_number),
        items_count=int(row.items_count or 0),
        picked_qty=int(row.picked_qty or 0),
        avg_picking_min=float(row.avg_picking_min or 0.0),
        revenue_rub=Decimal(str(row.revenue_rub or "0.00")),
    )


def get_expiring_orders_registry(db: Session, hours: int = 24) -> list[PickupOrderItem]:
    """Выходная форма В3: Реестр заказов с истекающим сроком хранения (<24 ч)."""
    now = datetime.now().replace(microsecond=0)
    threshold = now + timedelta(hours=hours)
    orders = (
        db.query(Order)
        .options(joinedload(Order.store), joinedload(Order.customer))
        .filter(
            Order.status.in_([OrderStatus.ready_for_pickup, OrderStatus.expired]),
            Order.storage_expires_at.isnot(None),
            Order.storage_expires_at <= threshold,
        )
        .order_by(Order.storage_expires_at.asc())
        .all()
    )
    result: list[PickupOrderItem] = []
    for o in orders:
        delta_h = round((o.storage_expires_at - now).total_seconds() / 3600.0, 1) if o.storage_expires_at else None
        badge = "Просрочен" if (o.status == OrderStatus.expired or (delta_h is not None and delta_h <= 0)) else "Истекает"
        result.append(
            PickupOrderItem(
                id=o.id,
                order_number=o.order_number,
                store_code=o.store.store_code,
                store_name=o.store.name,
                customer_name=o.customer.full_name,
                customer_phone=o.customer.phone,
                pickup_code=o.pickup_code,
                payment_method=o.payment_method,
                payment_status=o.payment_status,
                status=o.status,
                ready_at=o.ready_at,
                storage_expires_at=o.storage_expires_at,
                is_extended=o.is_extended,
                total_amount=o.total_amount,
                storage_badge=badge,
                hours_left=delta_h,
            )
        )
    return result


def build_analytics_xlsx(db: Session, year: int = 2026) -> bytes:
    """Ф7: Экспорт аналитической сводки OLAP и реестра истекающего хранения в .xlsx."""
    summary = get_analytics_summary(db, year=year)
    quarterly = get_quarterly_dynamics(db, year=year)
    top_cats = get_top_categories(db, year=year, limit=10)
    expiring = get_expiring_orders_registry(db, hours=24)

    wb = Workbook()

    header_fill = PatternFill("solid", fgColor="0073E6")
    sub_fill = PatternFill("solid", fgColor="EFF6FF")
    header_font = Font(bold=True, color="FFFFFF", size=11)
    title_font = Font(bold=True, color="0F172A", size=13)
    bold_font = Font(bold=True, color="0F172A")
    thin_border = Border(
        left=Side(style="thin", color="CBD5E1"),
        right=Side(style="thin", color="CBD5E1"),
        top=Side(style="thin", color="CBD5E1"),
        bottom=Side(style="thin", color="CBD5E1"),
    )

    # --- Лист 1: Сводка OLAP ---
    ws1 = wb.active
    ws1.title = "Сводка OLAP"
    ws1["A1"] = f"ИС «Заказ-ДМ» — Аналитический отчёт OLAP за {year} г."
    ws1["A1"].font = title_font

    kpi_rows = [
        ("Показатель", "Значение"),
        (f"Выручка за {year} г., ₽", float(summary.year_revenue)),
        (f"Собрано товаров за {year} г., шт.", summary.picked_qty_year),
        (f"Среднее время сборки за {year} г., мин.", summary.avg_picking_minutes),
        ("Итоговая выручка (все годы), ₽", float(summary.total_revenue_all)),
        ("Всего позиций в витрине, шт.", summary.total_items_all),
        ("Выдано заказов (всего)", summary.issued_orders_all),
        ("Отменено заказов (всего)", summary.cancelled_orders_all),
    ]
    for r_idx, (k, v) in enumerate(kpi_rows, start=3):
        c1, c2 = ws1.cell(r_idx, 1, k), ws1.cell(r_idx, 2, v)
        c1.border = c2.border = thin_border
        if r_idx == 3:
            c1.fill = c2.fill = header_fill
            c1.font = c2.font = header_font
        else:
            c1.font = bold_font

    # Квартальная динамика
    q_start = 13
    ws1.cell(q_start - 1, 1, f"Квартальная динамика выручки ({year} г.)").font = title_font
    q_headers = ["Квартал", "Позиций", "Собрано, шт.", "Выручка, ₽"]
    for col, h in enumerate(q_headers, start=1):
        cell = ws1.cell(q_start, col, h)
        cell.fill = header_fill
        cell.font = header_font
        cell.border = thin_border
    for idx, qp in enumerate(quarterly, start=q_start + 1):
        vals = [qp.label, qp.items_count, qp.picked_qty, float(qp.revenue)]
        for col, val in enumerate(vals, start=1):
            c = ws1.cell(idx, col, val)
            c.border = thin_border
            if col == 4:
                c.number_format = "#,##0.00"

    # Топ разделов каталога
    t_start = 20
    ws1.cell(t_start - 1, 1, f"Рейтинг разделов каталога ({year} г.)").font = title_font
    t_headers = ["Раздел каталога", "Собрано, шт.", "Проблемы, %", "Выручка, ₽"]
    for col, h in enumerate(t_headers, start=1):
        cell = ws1.cell(t_start, col, h)
        cell.fill = header_fill
        cell.font = header_font
        cell.border = thin_border
    for idx, tc in enumerate(top_cats, start=t_start + 1):
        vals = [tc.category_name, tc.picked_qty, tc.issue_rate_pct, float(tc.revenue)]
        for col, val in enumerate(vals, start=1):
            c = ws1.cell(idx, col, val)
            c.border = thin_border
            if col == 4:
                c.number_format = "#,##0.00"

    # --- Лист 2: Детализация витрины ---
    ws2 = wb.create_sheet("Детализация витрины")
    detail_headers = [
        "ID позиции", "Дата", "Год", "Квартал", "Регион", "Город", "Магазин",
        "Категория", "Подкатегория", "SKU", "Товар", "Сборщик", "Покупатель",
        "Способ оплаты", "Статус оплаты", "Статус заказа",
        "Заказано", "Собрано", "Цена, ₽", "Сумма, ₽", "Сборка, мин.", "Проблема", "Продлён"
    ]
    for col, h in enumerate(detail_headers, start=1):
        c = ws2.cell(1, col, h)
        c.fill = header_fill
        c.font = header_font
        c.border = thin_border

    detail_rows = db.execute(
        text(
            """
            SELECT
                order_item_id, full_date, calendar_year, calendar_quarter,
                region_name, city_name, store_name, category_name, sub_category_name,
                sku, product_name, employee_name, customer_name,
                payment_method, payment_status, order_status,
                ordered_qty, picked_qty, unit_price, line_total,
                picking_minutes, is_issue_found, is_extended
            FROM dwh.full_fulfillment_view
            ORDER BY full_date DESC, order_item_id DESC
            LIMIT 2000
            """
        )
    ).all()
    for r_idx, row in enumerate(detail_rows, start=2):
        values = [
            row.order_item_id,
            row.full_date.strftime("%Y-%m-%d") if row.full_date else "",
            row.calendar_year,
            row.calendar_quarter,
            row.region_name,
            row.city_name,
            row.store_name,
            row.category_name,
            row.sub_category_name,
            row.sku,
            row.product_name,
            row.employee_name,
            row.customer_name,
            row.payment_method,
            row.payment_status,
            row.order_status,
            row.ordered_qty,
            row.picked_qty,
            float(row.unit_price),
            float(row.line_total),
            row.picking_minutes,
            "Да" if row.is_issue_found else "Нет",
            "Да" if row.is_extended else "Нет",
        ]
        for col, val in enumerate(values, start=1):
            c = ws2.cell(r_idx, col, val)
            c.border = thin_border
            if col in (19, 20):
                c.number_format = "#,##0.00"

    # --- Лист 3: Реестр истекающего хранения (Форма В3) ---
    ws3 = wb.create_sheet("Истекающее хранение")
    ws3["A1"] = "Реестр заказов с истекающим сроком хранения (<24 ч) — Форма В3"
    ws3["A1"].font = title_font
    exp_headers = ["№ заказа", "Магазин", "Покупатель", "Телефон", "Сумма, ₽", "Хранение до", "Продлён (+24 ч)", "Статус"]
    for col, h in enumerate(exp_headers, start=1):
        c = ws3.cell(3, col, h)
        c.fill = header_fill
        c.font = header_font
        c.border = thin_border
    for r_idx, item in enumerate(expiring, start=4):
        vals = [
            item.order_number,
            item.store_code,
            item.customer_name,
            item.customer_phone,
            float(item.total_amount),
            item.storage_expires_at.strftime("%d.%m.%Y %H:%M") if item.storage_expires_at else "",
            "Да" if item.is_extended else "Нет",
            item.storage_badge,
        ]
        for col, val in enumerate(vals, start=1):
            c = ws3.cell(r_idx, col, val)
            c.border = thin_border
            if col == 5:
                c.number_format = "#,##0.00"
            if r_idx % 2 == 1:
                c.fill = sub_fill

    for ws in (ws1, ws2, ws3):
        for col_idx in range(1, ws.max_column + 1):
            col_letter = get_column_letter(col_idx)
            max_len = 12
            for row_idx in range(1, min(ws.max_row + 1, 100)):
                val = ws.cell(row_idx, col_idx).value
                if val is not None:
                    max_len = max(max_len, min(len(str(val)) + 3, 42))
            ws.column_dimensions[col_letter].width = max_len
            ws.cell(1, col_idx).alignment = Alignment(vertical="center")

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()

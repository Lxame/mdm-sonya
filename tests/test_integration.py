"""
Интеграционные автотесты АРМ ИС «Заказ-ДМ» (ЛР9):
5 сквозных межмодульных сценариев (ИТ-01..ИТ-05).
"""
from decimal import Decimal
from sqlalchemy import text

from app.models import Customer, Order, OrderItem, OrderStatus, Product


def test_it01_site_to_arm_order_transaction(manager_client, db_session):
    """ИТ-01: Сайт → АРМ — создание покупателя, заказа и 3 позиций в одной транзакции."""
    resp = manager_client.post(
        "/api/orders",
        json={
            "order_number": "DM-2026-IT01",
            "store_id": 1,
            "customer": {
                "full_name": "Интеграционный Покупатель И.И.",
                "phone": "+79990001122",
                "email": "it01@example.com",
            },
            "payment_method": "prepaid",
            "payment_status": "paid",
            "items": [
                {"product_id": 1, "quantity": 1},  # 5499
                {"product_id": 2, "quantity": 2},  # 3798
                {"product_id": 4, "quantity": 3},  # 1497
            ],
            "auto_reserve": False,
        },
    )
    assert resp.status_code == 201, resp.text
    order = resp.json()
    expected_total = Decimal("5499.00") + Decimal("3798.00") + Decimal("1497.00")
    assert Decimal(order["total_amount"]) == expected_total
    assert len(order["items"]) == 3

    db_session.expire_all()
    cust = db_session.query(Customer).filter(Customer.phone == "+79990001122").one()
    db_order = db_session.query(Order).filter(Order.order_number == "DM-2026-IT01").one()
    assert db_order.customer_id == cust.id
    assert len(db_order.items) == 3
    assert db_order.total_amount == expected_total


def test_it02_arm_to_wms_full_reserve(manager_client, db_session):
    """ИТ-02: АРМ → WMS — полный резерв по всем позициям с уменьшением доступного остатка."""
    stock_before_p1 = db_session.query(Product).filter(Product.id == 1).one().stock_qty
    stock_before_p2 = db_session.query(Product).filter(Product.id == 2).one().stock_qty

    resp = manager_client.post(
        "/api/orders",
        json={
            "order_number": "DM-2026-IT02",
            "store_id": 1,
            "customer_id": 1,
            "payment_method": "prepaid",
            "payment_status": "paid",
            "items": [
                {"product_id": 1, "quantity": 2},
                {"product_id": 2, "quantity": 3},
            ],
            "auto_reserve": True,
        },
    )
    assert resp.status_code == 201, resp.text
    order = resp.json()
    assert order["status"] == "awaiting_picking"
    assert order["reservations"][0]["status"] == "reserved"
    assert order["reservations"][0]["external_reserve_id"].startswith("WMS-RES-")

    db_session.expire_all()
    assert db_session.query(Product).filter(Product.id == 1).one().stock_qty == stock_before_p1 - 2
    assert db_session.query(Product).filter(Product.id == 2).one().stock_qty == stock_before_p2 - 3


def test_it03_picking_to_audit_and_notifications(manager_client):
    """ИТ-03: Комплектация → Аудит статусов и отправка SMS-уведомлений с 6-значным кодом."""
    created = manager_client.post(
        "/api/orders",
        json={
            "order_number": "DM-2026-IT03",
            "store_id": 1,
            "customer_id": 2,
            "pickup_code": "654321",
            "payment_method": "prepaid",
            "payment_status": "paid",
            "items": [
                {"product_id": 4, "quantity": 2},
                {"product_id": 5, "quantity": 1},
            ],
            "auto_reserve": True,
        },
    ).json()
    oid = created["id"]

    # Назначение сборщика
    r_assign = manager_client.post(f"/api/orders/{oid}/assign-picker", json={"picker_id": 3})
    assert r_assign.status_code == 200

    # Комплектация всех позиций
    r_p1 = manager_client.post(f"/api/orders/{oid}/pick", json={"sku": "SKU-10004", "picked_quantity": 2})
    r_p2 = manager_client.post(f"/api/orders/{oid}/pick", json={"sku": "SKU-10005", "picked_quantity": 1})
    assert r_p1.status_code == 200 and r_p2.status_code == 200

    # Подтверждение сборки
    r_done = manager_client.post(f"/api/orders/{oid}/complete-picking")
    assert r_done.status_code == 200, r_done.text
    order = r_done.json()

    statuses_chain = [h["new_status"] for h in order["status_history"]]
    assert statuses_chain == ["registered", "awaiting_picking", "picking", "ready_for_pickup"]
    assert any("654321" in (h["comment"] or "") for h in order["status_history"])

    notifs = {n["notification_type"]: n for n in order["notifications"]}
    assert notifs["order_ready"]["status"] == "sent"
    assert notifs["order_ready"]["sent_at"] is not None
    assert notifs["expiring_24h"]["status"] == "planned"


def test_it04_issue_and_cancel_wms_reserve_lifecycle(manager_client, db_session):
    """ИТ-04: Выдача → закрытие резерва ('completed'); Отмена → снятие резерва ('released') и возврат остатка."""
    # Ветка А: Оплата при получении -> подтверждение кассы -> выдача -> резерв completed
    r_pay = manager_client.post("/api/orders/2/confirm-payment")
    assert r_pay.status_code == 200
    assert r_pay.json()["payment_status"] == "paid"

    r_issue = manager_client.post(
        "/api/orders/2/issue",
        json={"order_number": "DM-2026-000102", "pickup_code": "739154"},
    )
    assert r_issue.status_code == 200, r_issue.text
    assert r_issue.json()["status"] == "issued"
    assert r_issue.json()["reservations"][0]["status"] == "completed"

    # Ветка Б: Отмена готового заказа #7 -> резерв released + восстановление остатков в WMS
    stock_p6_before = db_session.query(Product).filter(Product.id == 6).one().stock_qty
    r_cancel = manager_client.post("/api/orders/7/cancel", json={"reason": "Отказ покупателя"})
    assert r_cancel.status_code == 200, r_cancel.text
    assert r_cancel.json()["status"] == "cancelled"
    assert r_cancel.json()["reservations"][0]["status"] == "released"

    db_session.expire_all()
    stock_p6_after = db_session.query(Product).filter(Product.id == 6).one().stock_qty
    assert stock_p6_after == stock_p6_before + 1


def test_it05_oltp_to_olap_etl_reconciliation(manager_client, db_session):
    """ИТ-05: Сквозной перенос закрытых заказов из OLTP в витрину OLAP и точная сверка сумм."""
    # Создаём, собираем и выдаём новый заказ
    created = manager_client.post(
        "/api/orders",
        json={
            "order_number": "DM-2026-IT05",
            "store_id": 1,
            "customer_id": 1,
            "pickup_code": "777888",
            "payment_method": "prepaid",
            "payment_status": "paid",
            "items": [
                {"product_id": 7, "quantity": 2},  # 2 * 4590 = 9180
                {"product_id": 8, "quantity": 1},  # 1 * 3990 = 3990
            ],
            "auto_reserve": True,
        },
    ).json()
    oid = created["id"]
    manager_client.post(f"/api/orders/{oid}/assign-picker", json={"picker_id": 3})
    manager_client.post(f"/api/orders/{oid}/pick", json={"sku": "SKU-10007", "picked_quantity": 2})
    manager_client.post(f"/api/orders/{oid}/pick", json={"sku": "SKU-10008", "picked_quantity": 1})
    manager_client.post(f"/api/orders/{oid}/complete-picking")
    res_issue = manager_client.post(
        f"/api/orders/{oid}/issue",
        json={"order_number": "DM-2026-IT05", "pickup_code": "777888"},
    )
    assert res_issue.status_code == 200

    # Запуск ETL OLTP -> OLAP
    etl_resp = manager_client.post("/api/analytics/etl/run")
    assert etl_resp.status_code == 200, etl_resp.text
    etl_data = etl_resp.json()

    # Сверка OLTP vs OLAP (fact_order_fulfillment и full_fulfillment_view)
    oltp_row = db_session.execute(
        text(
            """
            SELECT
                COUNT(oi.id) AS items_cnt,
                COALESCE(SUM(oi.picked_quantity), 0) AS picked_sum,
                COALESCE(SUM(oi.picked_quantity * oi.unit_price), 0)::NUMERIC(14,2) AS revenue_sum
            FROM public.order_items oi
            JOIN public.orders o ON o.id = oi.order_id
            WHERE o.status IN ('issued', 'cancelled')
            """
        )
    ).one()

    dwh_fact_row = db_session.execute(
        text(
            """
            SELECT
                COUNT(*) AS items_cnt,
                COALESCE(SUM(picked_qty), 0) AS picked_sum,
                COALESCE(SUM(line_total), 0)::NUMERIC(14,2) AS revenue_sum
            FROM dwh.fact_order_fulfillment
            """
        )
    ).one()

    dwh_view_row = db_session.execute(
        text(
            """
            SELECT
                COUNT(*) AS items_cnt,
                COALESCE(SUM(picked_qty), 0) AS picked_sum,
                COALESCE(SUM(line_total), 0)::NUMERIC(14,2) AS revenue_sum
            FROM dwh.full_fulfillment_view
            """
        )
    ).one()

    assert dwh_fact_row.items_cnt == oltp_row.items_cnt == dwh_view_row.items_cnt
    assert dwh_fact_row.picked_sum == oltp_row.picked_sum == dwh_view_row.picked_sum
    assert Decimal(str(dwh_fact_row.revenue_sum)) == Decimal(str(oltp_row.revenue_sum))
    assert Decimal(str(dwh_view_row.revenue_sum)) == Decimal(str(oltp_row.revenue_sum))
    assert Decimal(etl_data["total_revenue"]) == Decimal(str(oltp_row.revenue_sum))

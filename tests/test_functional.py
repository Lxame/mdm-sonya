"""
Функциональные автотесты АРМ ИС «Заказ-ДМ» (ЛР9):
- 13 позитивных тест-кейсов (ФТ-01..ФТ-13)
- 6 негативных тест-кейсов (ОС-01..ОС-06)
"""
from datetime import datetime, timedelta
from decimal import Decimal
from io import BytesIO

import openpyxl

from app.models import Product


# =============================================================================
# 13 ФУНКЦИОНАЛЬНЫХ КЕЙСОВ (ФТ-01..ФТ-13)
# =============================================================================


def test_ft01_create_store(admin_client):
    """ФТ-01: Добавление магазина в справочник stores."""
    resp = admin_client.post(
        "/api/stores",
        json={
            "store_code": "DM-MSK-003",
            "name": "Детский мир — ТЦ «Метрополис»",
            "address": "г. Москва, Ленинградское ш., д. 16А",
            "city": "Москва",
        },
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["id"] > 0
    assert body["store_code"] == "DM-MSK-003"
    assert body["city"] == "Москва"


def test_ft02_create_product_and_price_check(admin_client):
    """ФТ-02: Добавление товара в products и проверка CHECK (price > 0)."""
    resp = admin_client.post(
        "/api/products",
        json={
            "sku": "SKU-10099",
            "name": "Конструктор LEGO Technic Гоночный болид",
            "category": "Игрушки и игры",
            "sub_category": "Конструкторы LEGO",
            "price": 3490.00,
            "stock_qty": 12,
        },
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["sku"] == "SKU-10099"
    assert Decimal(body["price"]) == Decimal("3490.00")

    bad_price = admin_client.post(
        "/api/products",
        json={
            "sku": "SKU-BAD-01",
            "name": "Некорректная цена",
            "category": "Игрушки и игры",
            "sub_category": "Конструкторы LEGO",
            "price": 0,
            "stock_qty": 5,
        },
    )
    assert bad_price.status_code == 422


def test_ft03_create_order_registered(manager_client):
    """ФТ-03: Регистрация заказа (orders) с расчётом total_amount."""
    resp = manager_client.post(
        "/api/orders",
        json={
            "order_number": "DM-2026-000905",
            "store_id": 1,
            "customer_id": 1,
            "payment_method": "prepaid",
            "payment_status": "paid",
            "items": [
                {"product_id": 1, "quantity": 1},  # 5499.00
                {"product_id": 4, "quantity": 2},  # 2 * 499.00 = 998.00
            ],
            "auto_reserve": False,
        },
    )
    assert resp.status_code == 201, resp.text
    order = resp.json()
    assert order["status"] == "registered"
    assert Decimal(order["total_amount"]) == Decimal("6497.00")
    assert len(order["pickup_code"]) == 6 and order["pickup_code"].isdigit()
    assert len(order["status_history"]) == 1
    assert order["status_history"][0]["new_status"] == "registered"


def test_ft04_full_wms_reserve(manager_client):
    """ФТ-04: Подтверждение полного складского резерва в WMS."""
    created = manager_client.post(
        "/api/orders",
        json={
            "order_number": "DM-2026-000906",
            "store_id": 1,
            "customer_id": 1,
            "payment_method": "prepaid",
            "payment_status": "paid",
            "items": [{"product_id": 1, "quantity": 1}],
            "auto_reserve": False,
        },
    ).json()

    resp = manager_client.post(f"/api/orders/{created['id']}/reserve?external_reserve_id=WMS-RES-9905")
    assert resp.status_code == 200, resp.text
    order = resp.json()
    assert order["status"] == "awaiting_picking"
    assert order["reservations"][0]["status"] == "reserved"
    assert order["reservations"][0]["external_reserve_id"] == "WMS-RES-9905"


def test_ft05_assign_picker(manager_client):
    """ФТ-05: Назначение сборщика (awaiting_picking -> picking) с записью в аудит."""
    # Заказ #5 в seed находится в статусе awaiting_picking (store_id=1)
    resp = manager_client.post("/api/orders/5/assign-picker", json={"picker_id": 3})
    assert resp.status_code == 200, resp.text
    order = resp.json()
    assert order["picker_id"] == 3
    assert order["status"] == "picking"
    assert order["status_history"][-1]["old_status"] == "awaiting_picking"
    assert order["status_history"][-1]["new_status"] == "picking"


def test_ft06_pick_order_items(picker_client):
    """ФТ-06: Комплектация позиций по SKU и проверка is_picked."""
    # Заказ #6 (DM-2026-4812) находится в статусе picking, позиция SKU-10005 не собрана (0 из 1)
    resp = picker_client.post(
        "/api/orders/6/pick",
        json={"sku": "SKU-10005", "picked_quantity": 1},
    )
    assert resp.status_code == 200, resp.text
    order = resp.json()
    assert all(item["is_picked"] and item["picked_quantity"] == item["quantity"] for item in order["items"])


def test_ft07_complete_picking_72h_and_notifications(picker_client):
    """ФТ-07: Подтверждение сборки при 100% позиций -> ready_for_pickup + 72 ч + уведомления."""
    picker_client.post("/api/orders/6/pick", json={"sku": "SKU-10005", "picked_quantity": 1})
    resp = picker_client.post("/api/orders/6/complete-picking")
    assert resp.status_code == 200, resp.text
    order = resp.json()
    assert order["status"] == "ready_for_pickup"
    assert order["ready_at"] is not None
    assert order["storage_expires_at"] is not None

    ready_dt = datetime.fromisoformat(order["ready_at"])
    expires_dt = datetime.fromisoformat(order["storage_expires_at"])
    assert expires_dt - ready_dt == timedelta(hours=72)

    notif_types = {n["notification_type"]: n["status"] for n in order["notifications"]}
    assert notif_types.get("order_ready") == "sent"
    assert notif_types.get("expiring_24h") == "planned"


def test_ft08_report_issue(picker_client):
    """ФТ-08: Регистрация проблемы сборки (Ф4) -> order_issues + requires_decision."""
    resp = picker_client.post(
        "/api/orders/6/issues",
        json={"issue_type": "damaged", "description": "Порвана коробка LEGO City на стеллаже"},
    )
    assert resp.status_code == 201, resp.text
    order = resp.json()
    assert order["status"] == "requires_decision"
    assert len(order["issues"]) == 1
    assert order["issues"][0]["issue_type"] == "damaged"
    assert order["issues"][0]["is_resolved"] is False
    assert order["status_history"][-1]["new_status"] == "requires_decision"


def test_ft09_extend_storage_24h(manager_client):
    """ФТ-09: Однократное продление срока хранения на +24 ч (Ф5)."""
    before = manager_client.get("/api/orders/7").json()
    assert before["is_extended"] is False
    before_exp = datetime.fromisoformat(before["storage_expires_at"])

    resp = manager_client.post("/api/orders/7/extend", json={"reason": "Запрос покупателя"})
    assert resp.status_code == 200, resp.text
    after = resp.json()
    after_exp = datetime.fromisoformat(after["storage_expires_at"])
    assert after["is_extended"] is True
    assert after_exp - before_exp == timedelta(hours=24)


def test_ft10_issue_order_by_code_and_receipt(manager_client):
    """ФТ-10: Выдача оплаченного заказа по 6-значному коду + печатный талон (Ф6)."""
    resp = manager_client.post(
        "/api/orders/7/issue",
        json={"order_number": "DM-2026-4801", "pickup_code": "195422"},
    )
    assert resp.status_code == 200, resp.text
    order = resp.json()
    assert order["status"] == "issued"
    assert order["issued_at"] is not None
    assert order["reservations"][0]["status"] == "completed"

    receipt = manager_client.get("/api/orders/7/receipt")
    assert receipt.status_code == 200
    assert "DM-2026-4801" in receipt.text
    assert "Талон выдачи" in receipt.text


def test_ft11_cancel_expired_order(manager_client, db_session):
    """ФТ-11: Регламентная отмена просроченного заказа + снятие резерва (Ф5)."""
    # Заказ #8 (DM-2026-4740) в seed просрочен (expired, storage_expires_at в прошлом)
    resp = manager_client.post("/api/pickup/check-expired")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert "DM-2026-4740" in body["cancelled_orders"]

    order = manager_client.get("/api/orders/8").json()
    assert order["status"] == "cancelled"
    assert order["cancelled_at"] is not None
    assert order["reservations"][0]["status"] == "released"
    assert any(n["notification_type"] == "cancelled" and n["status"] == "sent" for n in order["notifications"])


def test_ft12_rbac_picker_forbidden_analytics(picker_client):
    """ФТ-12: Ролевой доступ (RBAC) — picker имеет доступ к Ф1–Ф4, но получает 403 на аналитику и Ф5–Ф6."""
    assert picker_client.get("/api/orders").status_code == 200
    assert picker_client.get("/api/products").status_code == 200
    assert picker_client.get("/api/analytics/summary").status_code == 403
    assert picker_client.get("/api/analytics/quarterly").status_code == 403
    assert picker_client.get("/api/pickup").status_code == 403


def test_ft13_olap_analytics_and_xlsx_export(admin_client):
    """ФТ-13: Отчёт OLAP за 2026 год и экспорт в Excel (.xlsx) (Ф7)."""
    summary = admin_client.get("/api/analytics/summary?year=2026")
    assert summary.status_code == 200, summary.text
    s_data = summary.json()
    assert Decimal(s_data["year_revenue"]) > 0
    assert s_data["picked_qty_year"] > 0
    assert s_data["avg_picking_minutes"] > 0

    quarterly = admin_client.get("/api/analytics/quarterly?year=2026")
    assert quarterly.status_code == 200
    assert len(quarterly.json()) == 4

    top_cats = admin_client.get("/api/analytics/top-categories?year=2026&limit=5")
    assert top_cats.status_code == 200
    assert len(top_cats.json()) >= 1

    cube = admin_client.get(
        "/api/analytics/cube-cell",
        params={"category": "Игрушки и игры", "region": "Центральный ФО", "year": 2026, "month": 12},
    )
    assert cube.status_code == 200, cube.text
    assert cube.json()["items_count"] >= 1

    xlsx_resp = admin_client.get("/api/analytics/export.xlsx?year=2026")
    assert xlsx_resp.status_code == 200
    assert "spreadsheetml" in xlsx_resp.headers["content-type"]

    wb = openpyxl.load_workbook(BytesIO(xlsx_resp.content))
    assert "Сводка OLAP" in wb.sheetnames
    assert "Детализация витрины" in wb.sheetnames
    assert "Истекающее хранение" in wb.sheetnames


# =============================================================================
# 6 НЕГАТИВНЫХ КЕЙСОВ (ОС-01..ОС-06)
# =============================================================================


def test_os01_duplicate_order_number_and_sku(admin_client):
    """ОС-01: Дублирующий order_number и дублирующий sku отклоняются с HTTP 409."""
    dup_order = admin_client.post(
        "/api/orders",
        json={
            "order_number": "DM-2026-000101",  # уже существует в seed
            "store_id": 1,
            "customer_id": 1,
            "payment_method": "prepaid",
            "payment_status": "paid",
            "items": [{"product_id": 1, "quantity": 1}],
        },
    )
    assert dup_order.status_code == 409

    dup_sku = admin_client.post(
        "/api/products",
        json={
            "sku": "SKU-10001",  # уже существует в seed
            "name": "Дубликат LEGO",
            "category": "Игрушки и игры",
            "sub_category": "Конструкторы LEGO",
            "price": 1990.00,
            "stock_qty": 5,
        },
    )
    assert dup_sku.status_code == 409


def test_os02_partial_reserve_forbidden(manager_client, db_session):
    """ОС-02: Запрет частичного резервирования при нулевом остатке одной из позиций."""
    prod_ok_before = db_session.query(Product).filter(Product.id == 1).one().stock_qty
    prod_zero = db_session.query(Product).filter(Product.id == 10).one()
    assert prod_zero.stock_qty == 0

    resp = manager_client.post(
        "/api/orders",
        json={
            "order_number": "DM-2026-PARTIAL-FAIL",
            "store_id": 1,
            "customer_id": 1,
            "payment_method": "prepaid",
            "payment_status": "paid",
            "items": [
                {"product_id": 1, "quantity": 1},   # в наличии
                {"product_id": 10, "quantity": 1},  # остаток 0!
            ],
            "auto_reserve": True,
        },
    )
    assert resp.status_code == 201, resp.text
    order = resp.json()
    assert order["status"] == "requires_decision"
    assert order["reservations"][0]["status"] == "failed"
    assert order["reservations"][0]["external_reserve_id"] is None
    assert any(iss["issue_type"] == "reserve_failed" for iss in order["issues"])

    # Остаток доступного товара НЕ должен был списаться (частичный резерв запрещён!)
    db_session.expire_all()
    prod_ok_after = db_session.query(Product).filter(Product.id == 1).one().stock_qty
    assert prod_ok_after == prod_ok_before


def test_os03_invalid_picked_quantity(picker_client):
    """ОС-03: Недопустимое picked_quantity (< 0 или > quantity) отклоняется с HTTP 422."""
    order = picker_client.get("/api/orders/6").json()
    item = order["items"][0]

    neg = picker_client.patch(f"/api/orders/6/items/{item['id']}", json={"picked_quantity": -1})
    assert neg.status_code == 422

    over = picker_client.patch(
        f"/api/orders/6/items/{item['id']}",
        json={"picked_quantity": item["quantity"] + 5},
    )
    assert over.status_code == 422


def test_os04_wrong_pickup_code_and_unpaid_order(manager_client):
    """ОС-04: Отказ выдачи при неверном 6-значном коде либо при payment_status='pending'."""
    # 1. Неверный код для оплаченного готового заказа #7 (правильный: 195422)
    wrong_code = manager_client.post(
        "/api/orders/7/issue",
        json={"order_number": "DM-2026-4801", "pickup_code": "000000"},
    )
    assert wrong_code.status_code == 400
    assert "код" in wrong_code.json()["detail"].lower()

    # 2. Верный код, но неоплаченный заказ #2 (on_pickup, payment_status='pending', code='739154')
    unpaid = manager_client.post(
        "/api/orders/2/issue",
        json={"order_number": "DM-2026-000102", "pickup_code": "739154"},
    )
    assert unpaid.status_code == 400
    assert "оплат" in unpaid.json()["detail"].lower()


def test_os05_double_storage_extension_409(manager_client):
    """ОС-05: Повторная попытка продления срока хранения возвращает HTTP 409 Conflict."""
    first = manager_client.post("/api/orders/7/extend", json={"reason": "Первое продление"})
    assert first.status_code == 200
    assert first.json()["is_extended"] is True

    second = manager_client.post("/api/orders/7/extend", json={"reason": "Повторная попытка"})
    assert second.status_code == 409
    assert "повторн" in second.json()["detail"].lower()


def test_os06_rbac_picker_cannot_delete_or_export(picker_client):
    """ОС-06: Сотрудник с ролью 'picker' получает HTTP 403 при удалении заказа и экспорте OLAP."""
    del_resp = picker_client.delete("/api/orders/6")
    assert del_resp.status_code == 403

    export_resp = picker_client.get("/api/analytics/export.xlsx?year=2026")
    assert export_resp.status_code == 403

    extend_resp = picker_client.post("/api/orders/7/extend", json={})
    assert extend_resp.status_code == 403

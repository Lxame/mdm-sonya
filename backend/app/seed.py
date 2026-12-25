"""
Скрипт наполнения БД ИС «Заказ-ДМ» демонстрационными данными:
- 2 магазина (DM-MSK-001, DM-MSK-002)
- 6 сотрудников всех 4 ролей (admin, store_manager, picker, stock_specialist)
- 6 покупателей
- 10 товаров в иерархии категорий (5 разделов)
- Оперативные заказы во всех основных статусах + закрытые исторические заказы 2025–2026 гг.
- Автоматический запуск ETL OLTP -> OLAP (схема dwh)
"""
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.auth import hash_password
from app.database import SessionLocal, apply_sql_schemas
from app.models import (
    Customer,
    Employee,
    EmployeeRole,
    IssueType,
    Notification,
    NotificationStatus,
    Order,
    OrderIssue,
    OrderItem,
    OrderStatus,
    OrderStatusHistory,
    PaymentMethod,
    PaymentStatus,
    Product,
    Reservation,
    ReserveStatus,
    Store,
)
from app.services import etl_service

DEMO_PASSWORD = "dm_password_2026"


def _sync_sequences(db: Session) -> None:
    tables = [
        "stores",
        "employees",
        "customers",
        "products",
        "orders",
        "order_items",
        "reservations",
        "order_issues",
        "order_status_history",
        "notifications",
    ]
    for tbl in tables:
        db.execute(
            text(
                f"SELECT setval(pg_get_serial_sequence('{tbl}', 'id'), "
                f"COALESCE((SELECT MAX(id) FROM {tbl}), 1), true)"
            )
        )


def seed_database(db: Session, force: bool = False) -> bool:
    """Наполняет базу демонстрационными данными. Возвращает True если данные были загружены."""
    if not force and db.query(Store).first() is not None:
        return False

    if force:
        db.execute(
            text(
                """
                TRUNCATE TABLE
                    dwh.fact_order_fulfillment,
                    public.notifications,
                    public.order_status_history,
                    public.order_issues,
                    public.reservations,
                    public.order_items,
                    public.orders,
                    public.products,
                    public.customers,
                    public.employees,
                    public.stores
                RESTART IDENTITY CASCADE
                """
            )
        )
        db.commit()

    pwd_hash = hash_password(DEMO_PASSWORD)
    now = datetime.now().replace(microsecond=0)

    # 1. Магазины (2)
    stores = [
        Store(
            id=1,
            store_code="DM-MSK-001",
            name="Детский мир — ТЦ «Авиапарк»",
            address="г. Москва, Ходынский б-р, д. 4",
            city="Москва",
            is_active=True,
        ),
        Store(
            id=2,
            store_code="DM-MSK-002",
            name="Детский мир — ТРЦ «Европейский»",
            address="г. Москва, пл. Киевского Вокзала, д. 2",
            city="Москва",
            is_active=True,
        ),
    ]
    db.add_all(stores)
    db.flush()

    # 2. Сотрудники (6, все 4 роли)
    employees = [
        Employee(
            id=1,
            store_id=None,
            full_name="Соколов Андрей Викторович",
            login="admin_sys",
            password_hash=pwd_hash,
            role=EmployeeRole.admin,
            is_active=True,
        ),
        Employee(
            id=2,
            store_id=1,
            full_name="Иванова Елена Сергеевна",
            login="mgr_msk001",
            password_hash=pwd_hash,
            role=EmployeeRole.store_manager,
            is_active=True,
        ),
        Employee(
            id=3,
            store_id=1,
            full_name="Петров Дмитрий Алексеевич",
            login="pick_msk001",
            password_hash=pwd_hash,
            role=EmployeeRole.picker,
            is_active=True,
        ),
        Employee(
            id=4,
            store_id=1,
            full_name="Кузнецова Мария Игоревна",
            login="pick_msk002",
            password_hash=pwd_hash,
            role=EmployeeRole.picker,
            is_active=True,
        ),
        Employee(
            id=5,
            store_id=2,
            full_name="Смирнова Ольга Павловна",
            login="mgr_msk002",
            password_hash=pwd_hash,
            role=EmployeeRole.store_manager,
            is_active=True,
        ),
        Employee(
            id=6,
            store_id=2,
            full_name="Волков Сергей Николаевич",
            login="stock_msk002",
            password_hash=pwd_hash,
            role=EmployeeRole.stock_specialist,
            is_active=True,
        ),
    ]
    db.add_all(employees)
    db.flush()

    # 3. Покупатели (6)
    customers = [
        Customer(id=1, full_name="Смирнов Алексей Викторович", phone="+79035124410", email="smirnov@example.com"),
        Customer(id=2, full_name="Кузнецова Марина Павловна", phone="+79152801164", email="kuznetsova@example.com"),
        Customer(id=3, full_name="Волков Игорь Сергеевич", phone="+79267410933", email="volkov@example.com"),
        Customer(id=4, full_name="Козлов Дмитрий Михайлович", phone="+79166048821", email="kozlov@example.com"),
        Customer(id=5, full_name="Петрова Ольга Ивановна", phone="+79051234567", email="petrova@example.com"),
        Customer(id=6, full_name="Морозова Анна Андреевна", phone="+79164521890", email="morozova@example.com"),
    ]
    db.add_all(customers)
    db.flush()

    # 4. Каталог товаров (10 товаров в 5 категориях с подкатегориями по ЛР5)
    products = [
        Product(
            id=1,
            sku="SKU-10001",
            name="Конструктор LEGO City Полицейский участок (60316)",
            category="Игрушки и игры",
            sub_category="Конструкторы LEGO",
            price=Decimal("5499.00"),
            stock_qty=14,
        ),
        Product(
            id=2,
            sku="SKU-10002",
            name="Подгузники Pampers Active Baby-Dry р.4 (82 шт.)",
            category="Товары для малышей",
            sub_category="Гигиена и уход",
            price=Decimal("1899.00"),
            stock_qty=32,
        ),
        Product(
            id=3,
            sku="SKU-10003",
            name="Коляска прогулочная Babyton Compact серая",
            category="Коляски и автокресла",
            sub_category="Прогулочные коляски",
            price=Decimal("12990.00"),
            stock_qty=4,
        ),
        Product(
            id=4,
            sku="SKU-10004",
            name="Машинка Hot Wheels Монстр-трак 1:64",
            category="Игрушки и игры",
            sub_category="Машинки и треки",
            price=Decimal("499.00"),
            stock_qty=28,
        ),
        Product(
            id=5,
            sku="SKU-10005",
            name="Настольная игра Монополия Классическая",
            category="Игрушки и игры",
            sub_category="Настольные игры",
            price=Decimal("2990.00"),
            stock_qty=11,
        ),
        Product(
            id=6,
            sku="SKU-10006",
            name="Автокресло детское Babyton 9–36 кг",
            category="Коляски и автокресла",
            sub_category="Автокресла детские",
            price=Decimal("9850.00"),
            stock_qty=6,
        ),
        Product(
            id=7,
            sku="SKU-10007",
            name="Самокат трюковой Kreiss Sport",
            category="Спорт и отдых",
            sub_category="Самокаты и велосипеды",
            price=Decimal("4590.00"),
            stock_qty=9,
        ),
        Product(
            id=8,
            sku="SKU-10008",
            name="Комбинезон утеплённый Futurino 110 см",
            category="Детская одежда",
            sub_category="Верхняя одежда",
            price=Decimal("3990.00"),
            stock_qty=15,
        ),
        Product(
            id=9,
            sku="SKU-10009",
            name="Ботинки демисезонные Tombi р.28",
            category="Детская обувь",
            sub_category="Демисезонная обувь",
            price=Decimal("2790.00"),
            stock_qty=18,
        ),
        Product(
            id=10,
            sku="SKU-10010",
            name="Настольная игра Имаджинариум Детство",
            category="Игрушки и игры",
            sub_category="Настольные игры",
            price=Decimal("2190.00"),
            stock_qty=0,
        ),
    ]
    db.add_all(products)
    db.flush()
    prod_map = {p.id: p for p in products}

    # 5. Оперативные заказы во всех основных статусах
    # 5.1 Заказ #1 (выдан сегодня)
    o1_created = now - timedelta(hours=5)
    o1_ready = now - timedelta(hours=4, minutes=32)
    o1_issued = now - timedelta(hours=1)
    o1 = Order(
        id=1,
        order_number="DM-2026-000101",
        store_id=1,
        customer_id=1,
        picker_id=3,
        pickup_code="482910",
        payment_method=PaymentMethod.prepaid,
        payment_status=PaymentStatus.paid,
        status=OrderStatus.issued,
        created_at=o1_created,
        ready_at=o1_ready,
        storage_expires_at=o1_ready + timedelta(hours=72),
        is_extended=False,
        issued_at=o1_issued,
        total_amount=Decimal("6497.00"),
    )
    db.add(o1)
    db.flush()
    db.add_all([
        OrderItem(order_id=1, product_id=1, quantity=1, unit_price=Decimal("5499.00"), picked_quantity=1, is_picked=True),
        OrderItem(order_id=1, product_id=4, quantity=2, unit_price=Decimal("499.00"), picked_quantity=2, is_picked=True),
        Reservation(order_id=1, external_reserve_id="WMS-RES-9001", status=ReserveStatus.completed, attempt_count=1, created_at=o1_created, updated_at=o1_issued),
        OrderStatusHistory(order_id=1, old_status=None, new_status=OrderStatus.registered, changed_at=o1_created, comment="Заказ получен из интернет-магазина"),
        OrderStatusHistory(order_id=1, old_status=OrderStatus.registered, new_status=OrderStatus.awaiting_picking, changed_at=o1_created + timedelta(minutes=1), comment="Полный резерв WMS-RES-9001 подтверждён"),
        OrderStatusHistory(order_id=1, old_status=OrderStatus.awaiting_picking, new_status=OrderStatus.picking, changed_at=o1_created + timedelta(minutes=4), comment="Назначен сборщик Петров Д.А."),
        OrderStatusHistory(order_id=1, old_status=OrderStatus.picking, new_status=OrderStatus.ready_for_pickup, changed_at=o1_ready, comment="Сборка завершена"),
        OrderStatusHistory(order_id=1, old_status=OrderStatus.ready_for_pickup, new_status=OrderStatus.issued, changed_at=o1_issued, comment="Выдан покупателю по коду 482910"),
        Notification(order_id=1, notification_type="order_ready", status=NotificationStatus.sent, planned_at=o1_ready, sent_at=o1_ready + timedelta(seconds=8)),
    ])

    # 5.2 Заказ #2 (готов к выдаче, истекает через 12 ч, оплата при получении pending)
    o2_created = now - timedelta(hours=61)
    o2_ready = now - timedelta(hours=60)
    o2_exp = now + timedelta(hours=12)
    o2 = Order(
        id=2,
        order_number="DM-2026-000102",
        store_id=1,
        customer_id=2,
        picker_id=4,
        pickup_code="739154",
        payment_method=PaymentMethod.on_pickup,
        payment_status=PaymentStatus.pending,
        status=OrderStatus.ready_for_pickup,
        created_at=o2_created,
        ready_at=o2_ready,
        storage_expires_at=o2_exp,
        is_extended=False,
        total_amount=Decimal("3798.00"),
    )
    db.add(o2)
    db.flush()
    db.add_all([
        OrderItem(order_id=2, product_id=2, quantity=2, unit_price=Decimal("1899.00"), picked_quantity=2, is_picked=True),
        Reservation(order_id=2, external_reserve_id="WMS-RES-9002", status=ReserveStatus.reserved, attempt_count=1, created_at=o2_created, updated_at=o2_created),
        OrderStatusHistory(order_id=2, old_status=None, new_status=OrderStatus.registered, changed_at=o2_created, comment="Заказ получен из интернет-магазина"),
        OrderStatusHistory(order_id=2, old_status=OrderStatus.registered, new_status=OrderStatus.awaiting_picking, changed_at=o2_created + timedelta(minutes=2), comment="Резерв WMS-RES-9002 подтверждён"),
        OrderStatusHistory(order_id=2, old_status=OrderStatus.awaiting_picking, new_status=OrderStatus.picking, changed_at=o2_created + timedelta(minutes=10), comment="Назначен сборщик Кузнецова М.И."),
        OrderStatusHistory(order_id=2, old_status=OrderStatus.picking, new_status=OrderStatus.ready_for_pickup, changed_at=o2_ready, comment="Сборка завершена, срок хранения 72 ч"),
        Notification(order_id=2, notification_type="order_ready", status=NotificationStatus.sent, planned_at=o2_ready, sent_at=o2_ready + timedelta(seconds=5)),
        Notification(order_id=2, notification_type="expiring_24h", status=NotificationStatus.sent, planned_at=o2_exp - timedelta(hours=24), sent_at=o2_exp - timedelta(hours=24)),
    ])

    # 5.3 Заказ #3 (требует решения — отказ резервирования)
    o3_created = now - timedelta(hours=3)
    o3 = Order(
        id=3,
        order_number="DM-2026-000103",
        store_id=2,
        customer_id=3,
        picker_id=None,
        pickup_code="605312",
        payment_method=PaymentMethod.prepaid,
        payment_status=PaymentStatus.paid,
        status=OrderStatus.requires_decision,
        created_at=o3_created,
        total_amount=Decimal("15180.00"),
    )
    db.add(o3)
    db.flush()
    db.add_all([
        OrderItem(order_id=3, product_id=3, quantity=1, unit_price=Decimal("12990.00"), picked_quantity=0, is_picked=False),
        OrderItem(order_id=3, product_id=10, quantity=1, unit_price=Decimal("2190.00"), picked_quantity=0, is_picked=False),
        Reservation(order_id=3, external_reserve_id=None, status=ReserveStatus.failed, attempt_count=3, created_at=o3_created, updated_at=o3_created + timedelta(minutes=1)),
        OrderIssue(
            order_id=3,
            reported_by=5,
            issue_type=IssueType.reserve_failed,
            description="Отказ полного резервирования после 3 попыток: нулевой остаток SKU-10010 (Имаджинариум Детство) в WMS.",
            is_resolved=False,
            created_at=o3_created + timedelta(minutes=1),
        ),
        OrderStatusHistory(order_id=3, old_status=None, new_status=OrderStatus.registered, changed_at=o3_created, comment="Заказ получен из интернет-магазина"),
        OrderStatusHistory(order_id=3, old_status=OrderStatus.registered, new_status=OrderStatus.requires_decision, changed_at=o3_created + timedelta(minutes=1), comment="Отказ резервирования в WMS (частичный резерв запрещён)"),
    ])

    # 5.4 Заказ #4 (отменён управляющим, резерв снят)
    o4_created = now - timedelta(days=2)
    o4_cancelled = o4_created + timedelta(minutes=35)
    o4 = Order(
        id=4,
        order_number="DM-2026-000104",
        store_id=1,
        customer_id=4,
        picker_id=3,
        pickup_code="319405",
        payment_method=PaymentMethod.prepaid,
        payment_status=PaymentStatus.refunded,
        status=OrderStatus.cancelled,
        created_at=o4_created,
        cancelled_at=o4_cancelled,
        total_amount=Decimal("2990.00"),
    )
    db.add(o4)
    db.flush()
    db.add_all([
        OrderItem(order_id=4, product_id=5, quantity=1, unit_price=Decimal("2990.00"), picked_quantity=0, is_picked=False),
        Reservation(order_id=4, external_reserve_id="WMS-RES-9004", status=ReserveStatus.released, attempt_count=1, created_at=o4_created, updated_at=o4_cancelled),
        OrderIssue(
            order_id=4,
            reported_by=3,
            issue_type=IssueType.out_of_stock,
            description="Товар отсутствует на полке магазина, подтверждено расхождение остатков.",
            is_resolved=True,
            created_at=o4_created + timedelta(minutes=18),
            resolved_at=o4_created + timedelta(minutes=30),
        ),
        OrderStatusHistory(order_id=4, old_status=None, new_status=OrderStatus.registered, changed_at=o4_created, comment="Заказ получен из интернет-магазина"),
        OrderStatusHistory(order_id=4, old_status=OrderStatus.registered, new_status=OrderStatus.requires_decision, changed_at=o4_created + timedelta(minutes=18), comment="Зарегистрирована проблема: товар отсутствует"),
        OrderStatusHistory(order_id=4, old_status=OrderStatus.requires_decision, new_status=OrderStatus.cancelled, changed_at=o4_cancelled, comment="Отменён управляющим, резерв снят"),
        Notification(order_id=4, notification_type="cancelled", status=NotificationStatus.sent, planned_at=o4_cancelled, sent_at=o4_cancelled + timedelta(seconds=4)),
    ])

    # 5.5 Заказ #5 (ожидает назначения сборщика — awaiting_picking)
    o5_created = now - timedelta(minutes=45)
    o5 = Order(
        id=5,
        order_number="DM-2026-000105",
        store_id=1,
        customer_id=5,
        picker_id=None,
        pickup_code="512840",
        payment_method=PaymentMethod.prepaid,
        payment_status=PaymentStatus.paid,
        status=OrderStatus.awaiting_picking,
        created_at=o5_created,
        total_amount=Decimal("10089.00"),
    )
    db.add(o5)
    db.flush()
    db.add_all([
        OrderItem(order_id=5, product_id=1, quantity=1, unit_price=Decimal("5499.00"), picked_quantity=0, is_picked=False),
        OrderItem(order_id=5, product_id=7, quantity=1, unit_price=Decimal("4590.00"), picked_quantity=0, is_picked=False),
        Reservation(order_id=5, external_reserve_id="WMS-RES-9005", status=ReserveStatus.reserved, attempt_count=1, created_at=o5_created, updated_at=o5_created),
        OrderStatusHistory(order_id=5, old_status=None, new_status=OrderStatus.registered, changed_at=o5_created, comment="Заказ получен из интернет-магазина"),
        OrderStatusHistory(order_id=5, old_status=OrderStatus.registered, new_status=OrderStatus.awaiting_picking, changed_at=o5_created + timedelta(seconds=10), comment="Полный складской резерв WMS-RES-9005 подтверждён"),
    ])

    # 5.6 Заказ #6 (в сборке — picking, открыт по умолчанию в АРМ как в макете ЛР8!)
    o6_created = now - timedelta(minutes=25)
    o6 = Order(
        id=6,
        order_number="DM-2026-4812",
        store_id=1,
        customer_id=6,
        picker_id=3,
        pickup_code="884219",
        payment_method=PaymentMethod.prepaid,
        payment_status=PaymentStatus.paid,
        status=OrderStatus.picking,
        created_at=o6_created,
        total_amount=Decimal("15887.00"),
    )
    db.add(o6)
    db.flush()
    db.add_all([
        OrderItem(order_id=6, product_id=1, quantity=2, unit_price=Decimal("5499.00"), picked_quantity=2, is_picked=True),
        OrderItem(order_id=6, product_id=2, quantity=1, unit_price=Decimal("1899.00"), picked_quantity=1, is_picked=True),
        OrderItem(order_id=6, product_id=5, quantity=1, unit_price=Decimal("2990.00"), picked_quantity=0, is_picked=False),
        Reservation(order_id=6, external_reserve_id="WMS-RES-99412", status=ReserveStatus.reserved, attempt_count=1, created_at=o6_created, updated_at=o6_created),
        OrderStatusHistory(order_id=6, old_status=None, new_status=OrderStatus.registered, changed_at=o6_created, comment="Заказ получен из интернет-магазина"),
        OrderStatusHistory(order_id=6, old_status=OrderStatus.registered, new_status=OrderStatus.awaiting_picking, changed_at=o6_created + timedelta(seconds=12), comment="Полный резерв WMS-RES-99412 подтверждён"),
        OrderStatusHistory(order_id=6, old_status=OrderStatus.awaiting_picking, new_status=OrderStatus.picking, changed_at=o6_created + timedelta(minutes=7), comment="Назначен сборщик: Петров Дмитрий Алексеевич"),
    ])

    # 5.7 Заказ #7 (готов к выдаче — бейдж «Готов», оплачен онлайн)
    o7_created = now - timedelta(hours=16)
    o7_ready = now - timedelta(hours=15, minutes=20)
    o7_exp = o7_ready + timedelta(hours=72)
    o7 = Order(
        id=7,
        order_number="DM-2026-4801",
        store_id=1,
        customer_id=5,
        picker_id=4,
        pickup_code="195422",
        payment_method=PaymentMethod.prepaid,
        payment_status=PaymentStatus.paid,
        status=OrderStatus.ready_for_pickup,
        created_at=o7_created,
        ready_at=o7_ready,
        storage_expires_at=o7_exp,
        is_extended=False,
        total_amount=Decimal("12640.00"),
    )
    db.add(o7)
    db.flush()
    db.add_all([
        OrderItem(order_id=7, product_id=6, quantity=1, unit_price=Decimal("9850.00"), picked_quantity=1, is_picked=True),
        OrderItem(order_id=7, product_id=9, quantity=1, unit_price=Decimal("2790.00"), picked_quantity=1, is_picked=True),
        Reservation(order_id=7, external_reserve_id="WMS-RES-9007", status=ReserveStatus.reserved, attempt_count=1, created_at=o7_created, updated_at=o7_created),
        OrderStatusHistory(order_id=7, old_status=None, new_status=OrderStatus.registered, changed_at=o7_created, comment="Заказ получен"),
        OrderStatusHistory(order_id=7, old_status=OrderStatus.registered, new_status=OrderStatus.awaiting_picking, changed_at=o7_created + timedelta(minutes=1), comment="Резерв WMS-RES-9007 подтверждён"),
        OrderStatusHistory(order_id=7, old_status=OrderStatus.awaiting_picking, new_status=OrderStatus.picking, changed_at=o7_created + timedelta(minutes=8), comment="Назначен сборщик Кузнецова М.И."),
        OrderStatusHistory(order_id=7, old_status=OrderStatus.picking, new_status=OrderStatus.ready_for_pickup, changed_at=o7_ready, comment="Сборка подтверждена, хранение 72 ч"),
        Notification(order_id=7, notification_type="order_ready", status=NotificationStatus.sent, planned_at=o7_ready, sent_at=o7_ready + timedelta(seconds=6)),
        Notification(order_id=7, notification_type="expiring_24h", status=NotificationStatus.planned, planned_at=o7_exp - timedelta(hours=24), sent_at=None),
    ])

    # 5.8 Заказ #8 (просрочен — бейдж «Просрочен», уже продлевался +24 ч)
    o8_created = now - timedelta(hours=105)
    o8_ready = now - timedelta(hours=104)
    o8_exp = now - timedelta(hours=8)
    o8 = Order(
        id=8,
        order_number="DM-2026-4740",
        store_id=1,
        customer_id=4,
        picker_id=3,
        pickup_code="604811",
        payment_method=PaymentMethod.prepaid,
        payment_status=PaymentStatus.paid,
        status=OrderStatus.expired,
        created_at=o8_created,
        ready_at=o8_ready,
        storage_expires_at=o8_exp,
        is_extended=True,
        total_amount=Decimal("6780.00"),
    )
    db.add(o8)
    db.flush()
    db.add_all([
        OrderItem(order_id=8, product_id=8, quantity=1, unit_price=Decimal("3990.00"), picked_quantity=1, is_picked=True),
        OrderItem(order_id=8, product_id=9, quantity=1, unit_price=Decimal("2790.00"), picked_quantity=1, is_picked=True),
        Reservation(order_id=8, external_reserve_id="WMS-RES-9008", status=ReserveStatus.reserved, attempt_count=1, created_at=o8_created, updated_at=o8_created),
        OrderStatusHistory(order_id=8, old_status=OrderStatus.picking, new_status=OrderStatus.ready_for_pickup, changed_at=o8_ready, comment="Сборка завершена"),
        OrderStatusHistory(order_id=8, old_status=OrderStatus.ready_for_pickup, new_status=OrderStatus.ready_for_pickup, changed_at=o8_ready + timedelta(hours=65), comment="Срок хранения продлён на +24 ч"),
        OrderStatusHistory(order_id=8, old_status=OrderStatus.ready_for_pickup, new_status=OrderStatus.expired, changed_at=o8_exp, comment="Срок хранения истёк"),
        Notification(order_id=8, notification_type="expired", status=NotificationStatus.sent, planned_at=o8_exp, sent_at=o8_exp + timedelta(seconds=10)),
    ])

    # 6. Исторические закрытые заказы 2025–2026 гг. для наполнения витрины OLAP (100% соответствие OLTP -> OLAP!)
    historical_specs = [
        # 2025 год (для расчёта динамики YoY)
        ("DM-2025-1001", 1, 1, 3, datetime(2025, 2, 14, 10, 0), 28, PaymentMethod.prepaid, [(3, 2), (1, 2)]),
        ("DM-2025-1002", 2, 2, 5, datetime(2025, 5, 20, 11, 30), 34, PaymentMethod.on_pickup, [(6, 2), (7, 2)]),
        ("DM-2025-1003", 1, 3, 4, datetime(2025, 8, 12, 14, 0), 31, PaymentMethod.prepaid, [(8, 3), (9, 3)]),
        ("DM-2025-1004", 1, 4, 3, datetime(2025, 11, 28, 15, 0), 33, PaymentMethod.prepaid, [(3, 3), (1, 4), (5, 3)]),
        # 2026 Q1
        ("DM-2026-2001", 1, 1, 3, datetime(2026, 1, 18, 10, 20), 26, PaymentMethod.prepaid, [(3, 2), (6, 2)]),
        ("DM-2026-2002", 2, 2, 5, datetime(2026, 2, 11, 12, 15), 32, PaymentMethod.on_pickup, [(1, 3), (5, 2), (2, 4)]),
        ("DM-2026-2003", 1, 5, 4, datetime(2026, 3, 22, 16, 10), 29, PaymentMethod.prepaid, [(7, 3), (8, 2), (9, 2)]),
        # 2026 Q2
        ("DM-2026-2004", 1, 3, 3, datetime(2026, 4, 15, 9, 45), 30, PaymentMethod.prepaid, [(3, 2), (7, 4)]),
        ("DM-2026-2005", 2, 4, 5, datetime(2026, 5, 19, 13, 0), 35, PaymentMethod.on_pickup, [(6, 3), (2, 5)]),
        ("DM-2026-2006", 1, 6, 4, datetime(2026, 6, 10, 17, 20), 27, PaymentMethod.prepaid, [(1, 3), (8, 3), (9, 3)]),
        # 2026 Q3
        ("DM-2026-2007", 1, 1, 3, datetime(2026, 7, 14, 11, 0), 29, PaymentMethod.prepaid, [(3, 3), (6, 2)]),
        ("DM-2026-2008", 2, 2, 5, datetime(2026, 8, 25, 14, 30), 33, PaymentMethod.prepaid, [(8, 4), (9, 4), (7, 2)]),
        ("DM-2026-2009", 1, 5, 4, datetime(2026, 9, 18, 10, 40), 28, PaymentMethod.on_pickup, [(1, 4), (5, 3), (4, 6)]),
        # 2026 Q4 (сезонный пик)
        ("DM-2026-2010", 1, 6, 3, datetime(2026, 10, 19, 10, 0), 31, PaymentMethod.prepaid, [(3, 4), (6, 3)]),
        ("DM-2026-2011", 2, 3, 5, datetime(2026, 11, 12, 12, 30), 36, PaymentMethod.prepaid, [(1, 5), (5, 4), (7, 3)]),
        ("DM-2026-2012", 1, 4, 4, datetime(2026, 12, 5, 15, 0), 32, PaymentMethod.prepaid, [(3, 3), (8, 5), (9, 4)]),
        ("DM-2026-2013", 1, 1, 3, datetime(2026, 12, 18, 11, 15), 29, PaymentMethod.on_pickup, [(6, 4), (2, 8), (1, 4)]),
    ]

    next_id = 9
    for idx, (num, st_id, cust_id, pick_id, dt_created, pick_mins, pay_m, items_spec) in enumerate(historical_specs):
        dt_picking = dt_created + timedelta(minutes=5)
        dt_ready = dt_picking + timedelta(minutes=pick_mins)
        dt_issued = dt_ready + timedelta(hours=18)
        total = sum(prod_map[pid].price * qty for pid, qty in items_spec)
        ord_obj = Order(
            id=next_id,
            order_number=num,
            store_id=st_id,
            customer_id=cust_id,
            picker_id=pick_id,
            pickup_code=f"{310000 + idx * 137:06d}"[-6:],
            payment_method=pay_m,
            payment_status=PaymentStatus.paid,
            status=OrderStatus.issued,
            created_at=dt_created,
            ready_at=dt_ready,
            storage_expires_at=dt_ready + timedelta(hours=72),
            is_extended=(idx % 5 == 0),
            issued_at=dt_issued,
            total_amount=total,
        )
        db.add(ord_obj)
        db.flush()
        for pid, qty in items_spec:
            db.add(
                OrderItem(
                    order_id=next_id,
                    product_id=pid,
                    quantity=qty,
                    unit_price=prod_map[pid].price,
                    picked_quantity=qty,
                    is_picked=True,
                )
            )
        db.add(
            Reservation(
                order_id=next_id,
                external_reserve_id=f"WMS-RES-{9100 + idx}",
                status=ReserveStatus.completed,
                attempt_count=1,
                created_at=dt_created,
                updated_at=dt_issued,
            )
        )
        db.add_all([
            OrderStatusHistory(order_id=next_id, old_status=None, new_status=OrderStatus.registered, changed_at=dt_created, comment="Заказ зарегистрирован"),
            OrderStatusHistory(order_id=next_id, old_status=OrderStatus.registered, new_status=OrderStatus.awaiting_picking, changed_at=dt_created + timedelta(minutes=1), comment="Полный резерв подтверждён"),
            OrderStatusHistory(order_id=next_id, old_status=OrderStatus.awaiting_picking, new_status=OrderStatus.picking, changed_at=dt_picking, comment="Назначен сборщик"),
            OrderStatusHistory(order_id=next_id, old_status=OrderStatus.picking, new_status=OrderStatus.ready_for_pickup, changed_at=dt_ready, comment="Сборка подтверждена"),
            OrderStatusHistory(order_id=next_id, old_status=OrderStatus.ready_for_pickup, new_status=OrderStatus.issued, changed_at=dt_issued, comment="Выдан покупателю"),
        ])
        next_id += 1

    _sync_sequences(db)
    db.commit()

    # 7. Синхронизация OLAP витрины (dwh)
    etl_service.run_etl(db)
    return True


if __name__ == "__main__":
    apply_sql_schemas()
    with SessionLocal() as session:
        seeded = seed_database(session, force=True)
        print(f"Seed completed (seeded={seeded}). Demo password: {DEMO_PASSWORD}")

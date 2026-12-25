from datetime import datetime, timedelta
from decimal import Decimal
import html
import random

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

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
    ReserveStatus,
    Store,
)
from app.schemas import (
    CancelOrderRequest,
    CreateIssueRequest,
    ExtendStorageRequest,
    OrderCreate,
    OrderDetailOut,
    OrderIssueOut,
    OrderListOut,
    NotificationOut,
    ResolveIssueRequest,
)
from app.services import notifications as notif_service
from app.services import wms_mock


def _now() -> datetime:
    return datetime.now().replace(microsecond=0)


def _generate_pickup_code() -> str:
    return f"{random.randint(100000, 999999)}"


def load_order_detail(db: Session, order_id: int) -> Order:
    order = (
        db.query(Order)
        .populate_existing()
        .options(
            joinedload(Order.store),
            joinedload(Order.customer),
            joinedload(Order.picker).joinedload(Employee.store),
            joinedload(Order.items).joinedload(OrderItem.product),
            joinedload(Order.reservations),
            joinedload(Order.issues).joinedload(OrderIssue.reporter),
            joinedload(Order.status_history),
            joinedload(Order.notifications),
        )
        .filter(Order.id == order_id)
        .first()
    )
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Заказ не найден")
    return order


def serialize_order_list_item(order: Order) -> OrderListOut:
    latest_res = order.reservations[0] if order.reservations else None
    unresolved = sum(1 for iss in order.issues if not iss.is_resolved)
    picked_items = sum(1 for it in order.items if it.is_picked)
    return OrderListOut(
        id=order.id,
        order_number=order.order_number,
        store_id=order.store_id,
        store_code=order.store.store_code if order.store else None,
        store_name=order.store.name if order.store else None,
        customer_id=order.customer_id,
        customer_name=order.customer.full_name if order.customer else None,
        customer_phone=order.customer.phone if order.customer else None,
        picker_id=order.picker_id,
        picker_name=order.picker.full_name if order.picker else None,
        pickup_code=order.pickup_code,
        payment_method=order.payment_method,
        payment_status=order.payment_status,
        status=order.status,
        created_at=order.created_at,
        ready_at=order.ready_at,
        storage_expires_at=order.storage_expires_at,
        is_extended=order.is_extended,
        issued_at=order.issued_at,
        cancelled_at=order.cancelled_at,
        total_amount=order.total_amount,
        items_count=len(order.items),
        picked_items_count=picked_items,
        unresolved_issues_count=unresolved,
        latest_reserve_id=latest_res.external_reserve_id if latest_res else None,
        latest_reserve_status=latest_res.status if latest_res else None,
    )


def serialize_order_detail(order: Order) -> OrderDetailOut:
    base = serialize_order_list_item(order)
    issues_out = [
        OrderIssueOut(
            id=iss.id,
            order_id=iss.order_id,
            order_number=order.order_number,
            reported_by=iss.reported_by,
            reporter_name=iss.reporter.full_name if iss.reporter else None,
            issue_type=iss.issue_type,
            description=iss.description,
            is_resolved=iss.is_resolved,
            created_at=iss.created_at,
            resolved_at=iss.resolved_at,
        )
        for iss in order.issues
    ]
    notifs_out = [
        NotificationOut(
            id=n.id,
            order_id=n.order_id,
            order_number=order.order_number,
            customer_name=order.customer.full_name if order.customer else None,
            customer_phone=order.customer.phone if order.customer else None,
            notification_type=n.notification_type,
            status=n.status,
            planned_at=n.planned_at,
            sent_at=n.sent_at,
        )
        for n in order.notifications
    ]
    return OrderDetailOut(
        **base.model_dump(),
        store=order.store,
        customer=order.customer,
        picker=order.picker,
        items=order.items,
        reservations=order.reservations,
        issues=issues_out,
        status_history=order.status_history,
        notifications=notifs_out,
    )


def create_order(db: Session, data: OrderCreate, actor: Employee | None = None) -> Order:
    """Ф1: Приём и регистрация интернет-заказа + полный резерв в WMS в одной транзакции."""
    if db.query(Order).filter(Order.order_number == data.order_number).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Заказ с номером '{data.order_number}' уже существует",
        )

    store = db.query(Store).filter(Store.id == data.store_id, Store.is_active.is_(True)).first()
    if not store:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Магазин самовывоза не найден")

    # Resolve or create customer in the same transaction (ИТ-01)
    if data.customer_id is not None:
        customer = db.query(Customer).filter(Customer.id == data.customer_id).first()
        if not customer:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Покупатель не найден")
    elif data.customer is not None:
        customer = Customer(
            full_name=data.customer.full_name,
            phone=data.customer.phone,
            email=data.customer.email,
        )
        db.add(customer)
        db.flush()
    else:
        raise HTTPException(
            status_code=422,
            detail="Необходимо указать customer_id или данные покупателя (customer)",
        )

    # Validate unique product_ids in request
    seen_products: set[int] = set()
    product_ids: list[int] = []
    for item in data.items:
        if item.product_id in seen_products:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Дублирующая товарная позиция product_id={item.product_id} в одном заказе запрещена",
            )
        seen_products.add(item.product_id)
        product_ids.append(item.product_id)

    products = {p.id: p for p in db.query(Product).filter(Product.id.in_(product_ids)).all()}
    if len(products) != len(product_ids):
        missing = set(product_ids) - set(products.keys())
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Товары не найдены: {sorted(missing)}")

    now = _now()
    total_amount = Decimal("0.00")
    order = Order(
        order_number=data.order_number,
        store_id=store.id,
        customer_id=customer.id,
        pickup_code=data.pickup_code or _generate_pickup_code(),
        payment_method=data.payment_method,
        payment_status=data.payment_status,
        status=OrderStatus.registered,
        created_at=now,
        total_amount=Decimal("0.00"),
    )
    db.add(order)
    db.flush()

    for item_in in data.items:
        prod = products[item_in.product_id]
        line_total = prod.price * item_in.quantity
        total_amount += line_total
        db.add(
            OrderItem(
                order_id=order.id,
                product_id=prod.id,
                quantity=item_in.quantity,
                unit_price=prod.price,
                picked_quantity=0,
                is_picked=False,
            )
        )

    order.total_amount = total_amount
    db.add(
        OrderStatusHistory(
            order_id=order.id,
            old_status=None,
            new_status=OrderStatus.registered,
            changed_at=now,
            comment="Заказ получен из интернет-магазина и зарегистрирован в ИС «Заказ-ДМ»",
        )
    )
    db.flush()
    db.refresh(order)

    if data.auto_reserve:
        wms_mock.reserve_full_order(db, order, actor=actor)

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Нарушение уникальности данных: {exc.orig}")

    return load_order_detail(db, order.id)


def reserve_order(db: Session, order_id: int, actor: Employee, external_reserve_id: str | None = None) -> Order:
    """Явный или повторный запрос полного резерва WMS (Ф1 / ФТ-04)."""
    order = load_order_detail(db, order_id)
    if order.status not in (OrderStatus.registered, OrderStatus.requires_decision):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Резервирование невозможно для заказа в статусе '{order.status.value}'",
        )
    wms_mock.reserve_full_order(db, order, actor=actor, external_reserve_id=external_reserve_id)
    db.commit()
    return load_order_detail(db, order.id)


def assign_picker(db: Session, order_id: int, picker_id: int, actor: Employee) -> Order:
    """Ф2: Назначение / переназначение сборщика (awaiting_picking -> picking)."""
    order = load_order_detail(db, order_id)
    if order.status not in (OrderStatus.awaiting_picking, OrderStatus.picking):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Нельзя назначить сборщика для заказа в статусе '{order.status.value}'",
        )

    picker = (
        db.query(Employee)
        .filter(Employee.id == picker_id, Employee.is_active.is_(True))
        .first()
    )
    if not picker:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Активный сотрудник не найден")
    if picker.store_id != order.store_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Сборщик должен принадлежать тому же магазину, что и заказ",
        )

    old_status = order.status
    old_picker_name = order.picker.full_name if order.picker else None
    order.picker_id = picker.id
    order.status = OrderStatus.picking

    if old_picker_name and old_picker_name != picker.full_name:
        comment = f"Переназначен сборщик: {old_picker_name} → {picker.full_name} (инициатор: {actor.full_name})"
    else:
        comment = f"Назначен сборщик: {picker.full_name} (инициатор: {actor.full_name})"

    db.add(
        OrderStatusHistory(
            order_id=order.id,
            old_status=old_status,
            new_status=OrderStatus.picking,
            changed_at=_now(),
            comment=comment,
        )
    )
    db.commit()
    return load_order_detail(db, order.id)


def update_picked_quantity(
    db: Session,
    order_id: int,
    picked_quantity: int,
    item_id: int | None = None,
    sku: str | None = None,
    product_id: int | None = None,
) -> Order:
    """Ф3: Отметка комплектации позиции (0 <= picked_quantity <= quantity)."""
    order = load_order_detail(db, order_id)
    if order.status != OrderStatus.picking:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Комплектация позиций доступна только для заказов в статусе 'picking'",
        )

    target_item: OrderItem | None = None
    for it in order.items:
        if item_id is not None and it.id == item_id:
            target_item = it
            break
        if product_id is not None and it.product_id == product_id:
            target_item = it
            break
        if sku is not None and it.product and it.product.sku.lower() == sku.strip().lower():
            target_item = it
            break

    if not target_item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Позиция заказа не найдена")

    if picked_quantity < 0 or picked_quantity > target_item.quantity:
        raise HTTPException(
            status_code=422,
            detail=f"Собранное количество ({picked_quantity}) должно быть в диапазоне от 0 до {target_item.quantity}",
        )

    target_item.picked_quantity = picked_quantity
    target_item.is_picked = picked_quantity == target_item.quantity
    db.commit()
    return load_order_detail(db, order.id)


def complete_picking(db: Session, order_id: int, actor: Employee) -> Order:
    """Ф3: Подтверждение сборки (100% позиций, без нерешённых проблем -> ready_for_pickup + 72ч + уведомления)."""
    order = load_order_detail(db, order_id)
    if order.status != OrderStatus.picking:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Подтвердить сборку можно только для заказа в статусе 'picking'",
        )

    unresolved_issues = [iss for iss in order.issues if not iss.is_resolved]
    if unresolved_issues:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Невозможно завершить сборку: по заказу есть нерешённые проблемы",
        )

    incomplete = [it for it in order.items if it.picked_quantity != it.quantity or not it.is_picked]
    if incomplete:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Подтверждение сборки разрешено только при 100% собранных позиций",
        )

    now = _now()
    if now < order.created_at:
        now = order.created_at + timedelta(seconds=1)
    expires_at = now + timedelta(hours=72)

    old_status = order.status
    order.status = OrderStatus.ready_for_pickup
    order.ready_at = now
    order.storage_expires_at = expires_at

    db.add(
        OrderStatusHistory(
            order_id=order.id,
            old_status=old_status,
            new_status=OrderStatus.ready_for_pickup,
            changed_at=now,
            comment=(
                f"Сборка подтверждена ({actor.full_name}). "
                f"Код выдачи: {order.pickup_code}. Хранение до {expires_at.strftime('%d.%m.%Y %H:%M')}"
            ),
        )
    )

    # Уведомление о готовности (отправляется сразу) + напоминание за 24ч до истечения
    notif_service.create_notification(
        db,
        order_id=order.id,
        notification_type="order_ready",
        planned_at=now,
        send_immediately=True,
        detail=f"pickup_code={order.pickup_code}",
    )
    notif_service.create_notification(
        db,
        order_id=order.id,
        notification_type="expiring_24h",
        planned_at=expires_at - timedelta(hours=24),
        send_immediately=False,
    )

    db.commit()
    return load_order_detail(db, order.id)


def report_issue(db: Session, order_id: int, data: CreateIssueRequest, actor: Employee) -> Order:
    """Ф4: Фиксация проблемы сборки -> перевод заказа в requires_decision."""
    order = load_order_detail(db, order_id)
    if order.status in (OrderStatus.issued, OrderStatus.cancelled):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Нельзя зарегистрировать проблему для уже выданного или отменённого заказа",
        )

    now = _now()
    issue = OrderIssue(
        order_id=order.id,
        reported_by=actor.id,
        issue_type=data.issue_type,
        description=data.description,
        is_resolved=False,
        created_at=now,
    )
    db.add(issue)

    old_status = order.status
    order.status = OrderStatus.requires_decision
    db.add(
        OrderStatusHistory(
            order_id=order.id,
            old_status=old_status,
            new_status=OrderStatus.requires_decision,
            changed_at=now,
            comment=f"Зарегистрирована проблема ({data.issue_type.value}): {data.description}",
        )
    )
    db.commit()
    return load_order_detail(db, order.id)


def resolve_issue(db: Session, issue_id: int, data: ResolveIssueRequest, actor: Employee) -> OrderIssue:
    """Решение проблемы сборки/остатков (Ф4)."""
    issue = (
        db.query(OrderIssue)
        .options(joinedload(OrderIssue.order), joinedload(OrderIssue.reporter))
        .filter(OrderIssue.id == issue_id)
        .first()
    )
    if not issue:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Проблема не найдена")

    now = _now()
    if now < issue.created_at:
        now = issue.created_at + timedelta(seconds=1)
    issue.is_resolved = True
    issue.resolved_at = now

    order = load_order_detail(db, issue.order_id)
    remaining_unresolved = [i for i in order.issues if i.id != issue.id and not i.is_resolved]

    if order.status == OrderStatus.requires_decision and not remaining_unresolved:
        has_active_reserve = any(r.status == ReserveStatus.reserved for r in order.reservations)
        if data.retry_reserve or not has_active_reserve:
            wms_mock.reserve_full_order(db, order, actor=actor)
        else:
            target_status = OrderStatus.picking if order.picker_id else OrderStatus.awaiting_picking
            order.status = target_status
            db.add(
                OrderStatusHistory(
                    order_id=order.id,
                    old_status=OrderStatus.requires_decision,
                    new_status=target_status,
                    changed_at=now,
                    comment=data.comment or f"Проблема устранена ({actor.full_name}), заказ возвращён в работу",
                )
            )

    db.commit()
    db.refresh(issue)
    return issue


def extend_storage(db: Session, order_id: int, data: ExtendStorageRequest, actor: Employee) -> Order:
    """Ф5: Однократное продление срока хранения на +24 ч. Повторная попытка -> HTTP 409."""
    order = load_order_detail(db, order_id)
    if order.is_extended:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Повторное продление хранения запрещено",
        )
    if order.status not in (OrderStatus.ready_for_pickup, OrderStatus.expired):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Продление срока хранения возможно только для заказов в статусе 'ready_for_pickup' или 'expired'",
        )
    if not order.storage_expires_at:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Не задан срок хранения заказа")

    now = _now()
    old_status = order.status
    order.storage_expires_at = order.storage_expires_at + timedelta(hours=24)
    order.is_extended = True
    if order.status == OrderStatus.expired and order.storage_expires_at > now:
        order.status = OrderStatus.ready_for_pickup

    # Скорректировать запланированное напоминание expiring_24h
    for n in order.notifications:
        if n.notification_type == "expiring_24h" and n.status == NotificationStatus.planned:
            n.planned_at = order.storage_expires_at - timedelta(hours=24)

    db.add(
        OrderStatusHistory(
            order_id=order.id,
            old_status=old_status,
            new_status=order.status,
            changed_at=now,
            comment=(
                f"Срок хранения продлён на +24 ч до {order.storage_expires_at.strftime('%d.%m.%Y %H:%M')} "
                f"({actor.full_name}). Причина: {data.reason or 'запрос покупателя'}"
            ),
        )
    )
    db.commit()
    return load_order_detail(db, order.id)


def confirm_payment(db: Session, order_id: int, actor: Employee) -> Order:
    """Подтверждение оплаты на кассе ПВЗ для заказов on_pickup (Ф6)."""
    order = load_order_detail(db, order_id)
    if order.status in (OrderStatus.issued, OrderStatus.cancelled):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Заказ уже закрыт")
    if order.payment_status == PaymentStatus.paid:
        return order

    order.payment_status = PaymentStatus.paid
    db.add(
        OrderStatusHistory(
            order_id=order.id,
            old_status=order.status,
            new_status=order.status,
            changed_at=_now(),
            comment=f"Оплата подтверждена на кассе ПВЗ ({actor.full_name})",
        )
    )
    db.commit()
    return load_order_detail(db, order.id)


def issue_order(db: Session, order_id: int, pickup_code: str, actor: Employee, order_number: str | None = None) -> Order:
    """Ф6: Сверка номера заказа, 6-значного pickup_code и payment_status == 'paid', выдача + завершение резерва."""
    order = load_order_detail(db, order_id)
    if order_number and order.order_number != order_number.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Номер заказа не совпадает")
    if order.status == OrderStatus.issued:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Заказ уже был выдан ранее")
    if order.status == OrderStatus.cancelled:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Отменённый заказ не может быть выдан")
    if order.status != OrderStatus.ready_for_pickup:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Выдача невозможна: заказ находится в статусе '{order.status.value}'",
        )
    if order.pickup_code != pickup_code.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Неверный код выдачи")
    if order.payment_status != PaymentStatus.paid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Требуется подтверждение оплаты на кассе перед выдачей заказа",
        )

    now = _now()
    old_status = order.status
    order.status = OrderStatus.issued
    order.issued_at = now

    wms_mock.complete_reserve(db, order)

    db.add(
        OrderStatusHistory(
            order_id=order.id,
            old_status=old_status,
            new_status=OrderStatus.issued,
            changed_at=now,
            comment=f"Выдан покупателю по коду {order.pickup_code} (сотрудник: {actor.full_name})",
        )
    )
    db.commit()
    return load_order_detail(db, order.id)


def cancel_order(db: Session, order_id: int, data: CancelOrderRequest, actor: Employee | None = None) -> Order:
    """Ф5: Отмена заказа, снятие резерва (released), уведомление cancelled."""
    order = load_order_detail(db, order_id)
    if order.status == OrderStatus.issued:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Нельзя отменить уже выданный заказ")
    if order.status == OrderStatus.cancelled:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Заказ уже отменён")

    now = _now()
    old_status = order.status
    order.status = OrderStatus.cancelled
    order.cancelled_at = now
    if order.payment_method == PaymentMethod.prepaid and order.payment_status == PaymentStatus.paid:
        order.payment_status = PaymentStatus.refunded

    wms_mock.release_reserve(db, order)

    actor_label = actor.full_name if actor else "Регламентная задача ИС «Заказ-ДМ»"
    db.add(
        OrderStatusHistory(
            order_id=order.id,
            old_status=old_status,
            new_status=OrderStatus.cancelled,
            changed_at=now,
            comment=f"Заказ отменён ({actor_label}), резерв снят. Причина: {data.reason or 'отмена'}",
        )
    )
    notif_service.create_notification(
        db,
        order_id=order.id,
        notification_type="cancelled",
        planned_at=now,
        send_immediately=True,
        detail=f"order={order.order_number}",
    )
    db.commit()
    return load_order_detail(db, order.id)


def cancel_expired_orders(db: Session, actor: Employee | None = None) -> list[str]:
    """Ф5 / ФТ-11: Регламентная отмена просроченных заказов с освобождением резерва и уведомлением."""
    now = _now()
    expired_orders = (
        db.query(Order)
        .filter(
            Order.status.in_([OrderStatus.ready_for_pickup, OrderStatus.expired]),
            Order.storage_expires_at.isnot(None),
            Order.storage_expires_at <= now,
        )
        .all()
    )
    cancelled_numbers: list[str] = []
    for ord_obj in expired_orders:
        cancel_order(
            db,
            ord_obj.id,
            CancelOrderRequest(reason="Истёк срок хранения заказа в пункте выдачи"),
            actor=actor,
        )
        cancelled_numbers.append(ord_obj.order_number)
    return cancelled_numbers


def mark_expired_storage_orders(db: Session) -> int:
    """Фоновая отметка просроченных заказов (ready_for_pickup -> expired) и уведомление expired."""
    now = _now()
    overdue = (
        db.query(Order)
        .filter(
            Order.status == OrderStatus.ready_for_pickup,
            Order.storage_expires_at.isnot(None),
            Order.storage_expires_at <= now,
        )
        .all()
    )
    for ord_obj in overdue:
        ord_obj.status = OrderStatus.expired
        db.add(
            OrderStatusHistory(
                order_id=ord_obj.id,
                old_status=OrderStatus.ready_for_pickup,
                new_status=OrderStatus.expired,
                changed_at=now,
                comment="Истёк срок хранения заказа (72 ч)",
            )
        )
        notif_service.create_notification(
            db,
            order_id=ord_obj.id,
            notification_type="expired",
            planned_at=now,
            send_immediately=True,
        )
    if overdue:
        db.commit()
    return len(overdue)


def render_pickup_receipt_html(order: Order) -> str:
    """Выходная форма В1: Печатный талон выдачи интернет-заказа (HTML)."""
    rows_html = []
    for idx, item in enumerate(order.items, start=1):
        prod_name = html.escape(item.product.name if item.product else f"Товар #{item.product_id}")
        prod_sku = html.escape(item.product.sku if item.product else "")
        line_sum = item.unit_price * item.quantity
        rows_html.append(
            f"<tr>"
            f"<td>{idx}</td>"
            f"<td><code>{prod_sku}</code></td>"
            f"<td>{prod_name}</td>"
            f"<td style='text-align:center'>{item.quantity} шт.</td>"
            f"<td style='text-align:right'>{item.unit_price:,.2f} ₽</td>"
            f"<td style='text-align:right'><strong>{line_sum:,.2f} ₽</strong></td>"
            f"</tr>"
        )
    issued_str = (order.issued_at or _now()).strftime("%d.%m.%Y %H:%M")
    pay_label = "Онлайн-оплата" if order.payment_method == PaymentMethod.prepaid else "Оплата при получении"
    return f"""<!DOCTYPE html>
<html lang="ru">
<head>
  <meta charset="UTF-8" />
  <title>Талон выдачи заказа {html.escape(order.order_number)}</title>
  <style>
    body {{ font-family: 'Segoe UI', Arial, sans-serif; color: #0f172a; margin: 24px; max-width: 760px; }}
    .header {{ display: flex; justify-content: space-between; align-items: center; border-bottom: 3px solid #0073e6; padding-bottom: 12px; margin-bottom: 20px; }}
    .brand {{ font-size: 20px; font-weight: 800; color: #0073e6; }}
    .subtitle {{ font-size: 12px; color: #64748b; }}
    .meta {{ display: grid; grid-template-columns: 1fr 1fr; gap: 10px; background: #f8fafc; padding: 14px; border-radius: 8px; margin-bottom: 18px; font-size: 14px; }}
    table {{ width: 100%; border-collapse: collapse; margin-bottom: 18px; font-size: 13px; }}
    th, td {{ border: 1px solid #cbd5e1; padding: 8px 10px; text-align: left; }}
    th {{ background: #eff6ff; color: #1e3a8a; }}
    .total {{ text-align: right; font-size: 18px; font-weight: 700; margin-bottom: 28px; }}
    .sign {{ display: flex; justify-content: space-between; margin-top: 32px; font-size: 13px; color: #334155; }}
    .print-btn {{ background: #0073e6; color: #fff; border: none; padding: 8px 16px; border-radius: 6px; cursor: pointer; font-weight: 600; }}
    @media print {{ .no-print {{ display: none; }} body {{ margin: 0; }} }}
  </style>
</head>
<body>
  <div class="header">
    <div>
      <div class="brand">ДЕТСКИЙ МИР · ИС «Заказ-ДМ»</div>
      <div class="subtitle">Талон выдачи интернет-заказа (Форма В1)</div>
    </div>
    <button class="print-btn no-print" onclick="window.print()">Печать талона</button>
  </div>
  <div class="meta">
    <div><strong>Номер заказа:</strong> {html.escape(order.order_number)}</div>
    <div><strong>Дата и время выдачи:</strong> {issued_str}</div>
    <div><strong>Магазин ПВЗ:</strong> {html.escape(order.store.name)} ({html.escape(order.store.store_code)})</div>
    <div><strong>Адрес:</strong> {html.escape(order.store.address)}</div>
    <div><strong>Покупатель:</strong> {html.escape(order.customer.full_name)}</div>
    <div><strong>Телефон:</strong> {html.escape(order.customer.phone)}</div>
    <div><strong>Способ оплаты:</strong> {pay_label}</div>
    <div><strong>Статус оплаты:</strong> Оплачено (код выдачи: {html.escape(order.pickup_code)})</div>
  </div>
  <table>
    <thead>
      <tr>
        <th>№</th><th>Артикул</th><th>Наименование товара</th><th>Кол-во</th><th>Цена</th><th>Сумма</th>
      </tr>
    </thead>
    <tbody>
      {''.join(rows_html)}
    </tbody>
  </table>
  <div class="total">Итого к выдаче: {order.total_amount:,.2f} ₽</div>
  <div class="sign">
    <div>Сотрудник ПВЗ: _______________________</div>
    <div>Заказ получил(а), претензий не имею: _______________________</div>
  </div>
</body>
</html>"""

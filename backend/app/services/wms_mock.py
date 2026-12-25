from datetime import datetime
import random
from sqlalchemy.orm import Session

from app.models import (
    Employee,
    EmployeeRole,
    IssueType,
    Order,
    OrderIssue,
    OrderStatus,
    OrderStatusHistory,
    Product,
    Reservation,
    ReserveStatus,
)


def _utc_now_naive() -> datetime:
    return datetime.now().replace(microsecond=0)


def _find_reporter_id(db: Session, order: Order, actor: Employee | None) -> int:
    if actor is not None:
        return actor.id
    mgr = (
        db.query(Employee)
        .filter(
            Employee.store_id == order.store_id,
            Employee.role == EmployeeRole.store_manager,
            Employee.is_active.is_(True),
        )
        .first()
    )
    if mgr:
        return mgr.id
    any_emp = db.query(Employee).filter(Employee.is_active.is_(True)).first()
    if any_emp:
        return any_emp.id
    raise ValueError("В системе нет активных сотрудников для фиксации проблемы резервирования")


def reserve_full_order(
    db: Session,
    order: Order,
    actor: Employee | None = None,
    max_attempts: int = 3,
    external_reserve_id: str | None = None,
) -> Reservation:
    """
    Mock WMS full-order reservation (Ф1).
    Partial reservation is strictly forbidden: either ALL items have sufficient stock
    and are reserved atomically, or NONE are reserved and status becomes requires_decision.
    """
    now = _utc_now_naive()
    product_ids = [item.product_id for item in order.items]
    products = {
        p.id: p
        for p in db.query(Product).filter(Product.id.in_(product_ids)).with_for_update().all()
    }

    shortages: list[str] = []
    for item in order.items:
        prod = products.get(item.product_id)
        if prod is None:
            shortages.append(f"Товар ID={item.product_id} не найден в каталоге")
        elif prod.stock_qty < item.quantity:
            shortages.append(
                f"{prod.sku} ({prod.name}): требуется {item.quantity} шт., доступно {prod.stock_qty} шт."
            )

    old_status = order.status

    if shortages:
        # Partial reservation forbidden: zero stock changes, reserve = failed, create order_issues
        reservation = Reservation(
            order_id=order.id,
            external_reserve_id=None,
            status=ReserveStatus.failed,
            attempt_count=max_attempts,
            created_at=now,
            updated_at=now,
        )
        db.add(reservation)

        reporter_id = _find_reporter_id(db, order, actor)
        desc = (
            f"Отказ полного резервирования в WMS после {max_attempts} попыток. "
            f"Недостаточно остатков: {'; '.join(shortages)}"
        )
        issue = OrderIssue(
            order_id=order.id,
            reported_by=reporter_id,
            issue_type=IssueType.reserve_failed,
            description=desc[:500],
            is_resolved=False,
            created_at=now,
        )
        db.add(issue)

        order.status = OrderStatus.requires_decision
        db.add(
            OrderStatusHistory(
                order_id=order.id,
                old_status=old_status,
                new_status=OrderStatus.requires_decision,
                changed_at=now,
                comment=f"Отказ полного резервирования WMS (частичный резерв запрещён): {shortages[0]}",
            )
        )
        db.flush()
        return reservation

    # All items available -> reserve atomically
    for item in order.items:
        products[item.product_id].stock_qty -= item.quantity

    res_code = external_reserve_id or f"WMS-RES-{order.id:04d}{random.randint(10, 99)}"
    reservation = Reservation(
        order_id=order.id,
        external_reserve_id=res_code,
        status=ReserveStatus.reserved,
        attempt_count=1,
        created_at=now,
        updated_at=now,
    )
    db.add(reservation)

    order.status = OrderStatus.awaiting_picking
    db.add(
        OrderStatusHistory(
            order_id=order.id,
            old_status=old_status,
            new_status=OrderStatus.awaiting_picking,
            changed_at=now,
            comment=f"Полный складской резерв {res_code} подтверждён в WMS",
        )
    )
    db.flush()
    return reservation


def complete_reserve(db: Session, order: Order) -> Reservation | None:
    """Close WMS reservation on successful pickup (Ф6)."""
    now = _utc_now_naive()
    res = (
        db.query(Reservation)
        .filter(Reservation.order_id == order.id, Reservation.status == ReserveStatus.reserved)
        .order_by(Reservation.id.desc())
        .first()
    )
    if res:
        res.status = ReserveStatus.completed
        res.updated_at = now
        db.flush()
    return res


def release_reserve(db: Session, order: Order) -> Reservation | None:
    """Release WMS reservation and return stock on order cancellation (Ф5)."""
    now = _utc_now_naive()
    res = (
        db.query(Reservation)
        .filter(Reservation.order_id == order.id, Reservation.status == ReserveStatus.reserved)
        .order_by(Reservation.id.desc())
        .first()
    )
    if res:
        product_ids = [item.product_id for item in order.items]
        if product_ids:
            products = {
                p.id: p
                for p in db.query(Product).filter(Product.id.in_(product_ids)).with_for_update().all()
            }
            for item in order.items:
                if item.product_id in products:
                    products[item.product_id].stock_qty += item.quantity
        res.status = ReserveStatus.released
        res.updated_at = now
        db.flush()
    return res

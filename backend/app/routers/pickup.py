from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from app.auth import require_roles
from app.database import get_db
from app.models import Customer, Employee, EmployeeRole, Order, OrderStatus
from app.schemas import IssueOrderRequest, OrderDetailOut, PickupDashboardOut, PickupOrderItem
from app.services import order_service

router = APIRouter(prefix="/api/pickup", tags=["Выдача и хранение"])


@router.get("", response_model=PickupDashboardOut)
def get_pickup_dashboard(
    search: str | None = Query(default=None),
    store_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
    _: Employee = Depends(require_roles(EmployeeRole.admin, EmployeeRole.store_manager)),
):
    now = datetime.now().replace(microsecond=0)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    threshold_24h = now + timedelta(hours=24)

    base_q = (
        db.query(Order)
        .options(joinedload(Order.store), joinedload(Order.customer))
        .filter(Order.status.in_([OrderStatus.ready_for_pickup, OrderStatus.expired]))
    )
    if store_id is not None:
        base_q = base_q.filter(Order.store_id == store_id)

    all_active = base_q.order_by(Order.storage_expires_at.asc().nullslast()).all()

    ready_count = sum(1 for o in all_active if o.status == OrderStatus.ready_for_pickup)
    expiring_24h_count = sum(
        1
        for o in all_active
        if o.storage_expires_at is not None and o.storage_expires_at <= threshold_24h
    )

    issued_q = db.query(func.count(Order.id)).filter(
        Order.status == OrderStatus.issued,
        Order.issued_at >= today_start,
    )
    if store_id is not None:
        issued_q = issued_q.filter(Order.store_id == store_id)
    issued_today_count = int(issued_q.scalar() or 0)

    filtered = all_active
    if search:
        s = search.strip().lower()
        filtered = [
            o
            for o in all_active
            if s in o.order_number.lower()
            or s in o.pickup_code.lower()
            or (o.customer and s in o.customer.full_name.lower())
            or (o.customer and s in o.customer.phone.lower())
        ]

    items: list[PickupOrderItem] = []
    for o in filtered:
        hours_left = (
            round((o.storage_expires_at - now).total_seconds() / 3600.0, 1)
            if o.storage_expires_at
            else None
        )
        if o.status == OrderStatus.expired or (hours_left is not None and hours_left <= 0):
            badge = "Просрочен"
        elif hours_left is not None and hours_left <= 24:
            badge = "Истекает"
        else:
            badge = "Готов"

        items.append(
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
                hours_left=hours_left,
            )
        )

    return PickupDashboardOut(
        ready_count=ready_count,
        expiring_24h_count=expiring_24h_count,
        issued_today_count=issued_today_count,
        orders=items,
    )


@router.post("/issue", response_model=OrderDetailOut)
def issue_by_number_and_code(
    payload: IssueOrderRequest,
    db: Session = Depends(get_db),
    current_user: Employee = Depends(require_roles(EmployeeRole.admin, EmployeeRole.store_manager)),
):
    if not payload.order_number:
        raise HTTPException(
            status_code=422,
            detail="Необходимо указать номер заказа (order_number)",
        )
    order = db.query(Order).filter(Order.order_number == payload.order_number.strip()).first()
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Заказ с таким номером не найден")
    issued = order_service.issue_order(
        db,
        order.id,
        pickup_code=payload.pickup_code,
        actor=current_user,
        order_number=payload.order_number,
    )
    return order_service.serialize_order_detail(issued)


@router.post("/check-expired")
def check_and_cancel_expired(
    db: Session = Depends(get_db),
    current_user: Employee = Depends(require_roles(EmployeeRole.admin, EmployeeRole.store_manager)),
):
    cancelled = order_service.cancel_expired_orders(db, actor=current_user)
    return {
        "cancelled_count": len(cancelled),
        "cancelled_orders": cancelled,
    }

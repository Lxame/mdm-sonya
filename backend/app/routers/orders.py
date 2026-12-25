from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import HTMLResponse
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.auth import get_current_employee, require_roles
from app.database import get_db
from app.models import Customer, Employee, EmployeeRole, Order, OrderStatus
from app.schemas import (
    AssignPickerRequest,
    CancelOrderRequest,
    CreateIssueRequest,
    ExtendStorageRequest,
    IssueOrderRequest,
    OrderCreate,
    OrderDetailOut,
    OrderListOut,
    PickItemRequest,
    ScanPickRequest,
)
from app.services import order_service

router = APIRouter(prefix="/api/orders", tags=["Заказы и сборка"])


@router.get("", response_model=list[OrderListOut])
def list_orders(
    order_status: OrderStatus | None = Query(default=None, alias="status"),
    store_id: int | None = Query(default=None),
    search: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    _: Employee = Depends(get_current_employee),
):
    q = (
        db.query(Order)
        .options(
            joinedload(Order.store),
            joinedload(Order.customer),
            joinedload(Order.picker),
            joinedload(Order.items),
            joinedload(Order.reservations),
            joinedload(Order.issues),
        )
    )
    if order_status is not None:
        q = q.filter(Order.status == order_status)
    if store_id is not None:
        q = q.filter(Order.store_id == store_id)
    if search:
        pattern = f"%{search.strip()}%"
        q = q.join(Order.customer).filter(
            or_(
                Order.order_number.ilike(pattern),
                Order.pickup_code.ilike(pattern),
                Customer.full_name.ilike(pattern),
                Customer.phone.ilike(pattern),
            )
        )
    orders = q.order_by(Order.created_at.desc(), Order.id.desc()).limit(limit).all()
    return [order_service.serialize_order_list_item(o) for o in orders]


@router.post("", response_model=OrderDetailOut, status_code=status.HTTP_201_CREATED)
def create_order(
    payload: OrderCreate,
    db: Session = Depends(get_db),
    current_user: Employee = Depends(get_current_employee),
):
    order = order_service.create_order(db, payload, actor=current_user)
    return order_service.serialize_order_detail(order)


@router.get("/{order_id}", response_model=OrderDetailOut)
def get_order(
    order_id: int,
    db: Session = Depends(get_db),
    _: Employee = Depends(get_current_employee),
):
    order = order_service.load_order_detail(db, order_id)
    return order_service.serialize_order_detail(order)


@router.delete("/{order_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_order(
    order_id: int,
    db: Session = Depends(get_db),
    _: Employee = Depends(require_roles(EmployeeRole.admin, EmployeeRole.store_manager)),
):
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Заказ не найден")
    db.delete(order)
    db.commit()
    return None


@router.post("/{order_id}/reserve", response_model=OrderDetailOut)
def reserve_order(
    order_id: int,
    external_reserve_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: Employee = Depends(get_current_employee),
):
    order = order_service.reserve_order(db, order_id, actor=current_user, external_reserve_id=external_reserve_id)
    return order_service.serialize_order_detail(order)


@router.post("/{order_id}/assign-picker", response_model=OrderDetailOut)
def assign_picker(
    order_id: int,
    payload: AssignPickerRequest,
    db: Session = Depends(get_db),
    current_user: Employee = Depends(
        require_roles(EmployeeRole.admin, EmployeeRole.store_manager, EmployeeRole.picker)
    ),
):
    order = order_service.assign_picker(db, order_id, payload.picker_id, actor=current_user)
    return order_service.serialize_order_detail(order)


@router.patch("/{order_id}/items/{item_id}", response_model=OrderDetailOut)
def update_item_picked(
    order_id: int,
    item_id: int,
    payload: PickItemRequest,
    db: Session = Depends(get_db),
    _: Employee = Depends(
        require_roles(EmployeeRole.admin, EmployeeRole.store_manager, EmployeeRole.picker)
    ),
):
    order = order_service.update_picked_quantity(db, order_id, payload.picked_quantity, item_id=item_id)
    return order_service.serialize_order_detail(order)


@router.post("/{order_id}/pick", response_model=OrderDetailOut)
def scan_pick_item(
    order_id: int,
    payload: ScanPickRequest,
    db: Session = Depends(get_db),
    _: Employee = Depends(
        require_roles(EmployeeRole.admin, EmployeeRole.store_manager, EmployeeRole.picker)
    ),
):
    order = order_service.update_picked_quantity(
        db,
        order_id,
        payload.picked_quantity,
        sku=payload.sku,
        product_id=payload.product_id,
    )
    return order_service.serialize_order_detail(order)


@router.post("/{order_id}/complete-picking", response_model=OrderDetailOut)
def complete_picking(
    order_id: int,
    db: Session = Depends(get_db),
    current_user: Employee = Depends(
        require_roles(EmployeeRole.admin, EmployeeRole.store_manager, EmployeeRole.picker)
    ),
):
    order = order_service.complete_picking(db, order_id, actor=current_user)
    return order_service.serialize_order_detail(order)


@router.post("/{order_id}/issues", response_model=OrderDetailOut, status_code=status.HTTP_201_CREATED)
def report_issue(
    order_id: int,
    payload: CreateIssueRequest,
    db: Session = Depends(get_db),
    current_user: Employee = Depends(get_current_employee),
):
    order = order_service.report_issue(db, order_id, payload, actor=current_user)
    return order_service.serialize_order_detail(order)


@router.post("/{order_id}/extend", response_model=OrderDetailOut)
def extend_storage(
    order_id: int,
    payload: ExtendStorageRequest | None = None,
    db: Session = Depends(get_db),
    current_user: Employee = Depends(require_roles(EmployeeRole.admin, EmployeeRole.store_manager)),
):
    order = order_service.extend_storage(
        db, order_id, payload or ExtendStorageRequest(), actor=current_user
    )
    return order_service.serialize_order_detail(order)


@router.post("/{order_id}/confirm-payment", response_model=OrderDetailOut)
def confirm_payment(
    order_id: int,
    db: Session = Depends(get_db),
    current_user: Employee = Depends(require_roles(EmployeeRole.admin, EmployeeRole.store_manager)),
):
    order = order_service.confirm_payment(db, order_id, actor=current_user)
    return order_service.serialize_order_detail(order)


@router.post("/{order_id}/issue", response_model=OrderDetailOut)
def issue_order(
    order_id: int,
    payload: IssueOrderRequest,
    db: Session = Depends(get_db),
    current_user: Employee = Depends(require_roles(EmployeeRole.admin, EmployeeRole.store_manager)),
):
    order = order_service.issue_order(
        db,
        order_id,
        pickup_code=payload.pickup_code,
        actor=current_user,
        order_number=payload.order_number,
    )
    return order_service.serialize_order_detail(order)


@router.get("/{order_id}/receipt", response_class=HTMLResponse)
def get_order_receipt(
    order_id: int,
    db: Session = Depends(get_db),
    _: Employee = Depends(require_roles(EmployeeRole.admin, EmployeeRole.store_manager)),
):
    order = order_service.load_order_detail(db, order_id)
    if order.status != OrderStatus.issued:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Талон выдачи формируется только для выданных заказов",
        )
    return HTMLResponse(content=order_service.render_pickup_receipt_html(order))


@router.post("/{order_id}/cancel", response_model=OrderDetailOut)
def cancel_order(
    order_id: int,
    payload: CancelOrderRequest | None = None,
    db: Session = Depends(get_db),
    current_user: Employee = Depends(require_roles(EmployeeRole.admin, EmployeeRole.store_manager)),
):
    order = order_service.cancel_order(
        db, order_id, payload or CancelOrderRequest(), actor=current_user
    )
    return order_service.serialize_order_detail(order)

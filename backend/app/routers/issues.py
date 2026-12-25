from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session, joinedload

from app.auth import get_current_employee, require_roles
from app.database import get_db
from app.models import (
    Employee,
    EmployeeRole,
    IssueType,
    Notification,
    NotificationStatus,
    Order,
    OrderIssue,
)
from app.schemas import NotificationOut, OrderIssueOut, ResolveIssueRequest
from app.services import notifications as notif_service
from app.services import order_service

router = APIRouter(prefix="/api", tags=["Проблемы и уведомления"])


@router.get("/issues", response_model=list[OrderIssueOut])
def list_issues(
    is_resolved: bool | None = Query(default=None),
    issue_type: IssueType | None = Query(default=None),
    db: Session = Depends(get_db),
    _: Employee = Depends(get_current_employee),
):
    q = db.query(OrderIssue).options(
        joinedload(OrderIssue.order),
        joinedload(OrderIssue.reporter),
    )
    if is_resolved is not None:
        q = q.filter(OrderIssue.is_resolved == is_resolved)
    if issue_type is not None:
        q = q.filter(OrderIssue.issue_type == issue_type)
    issues = q.order_by(OrderIssue.created_at.desc(), OrderIssue.id.desc()).all()
    return [
        OrderIssueOut(
            id=iss.id,
            order_id=iss.order_id,
            order_number=iss.order.order_number if iss.order else None,
            reported_by=iss.reported_by,
            reporter_name=iss.reporter.full_name if iss.reporter else None,
            issue_type=iss.issue_type,
            description=iss.description,
            is_resolved=iss.is_resolved,
            created_at=iss.created_at,
            resolved_at=iss.resolved_at,
        )
        for iss in issues
    ]


@router.post("/issues/{issue_id}/resolve", response_model=OrderIssueOut)
def resolve_issue(
    issue_id: int,
    payload: ResolveIssueRequest | None = None,
    db: Session = Depends(get_db),
    current_user: Employee = Depends(
        require_roles(EmployeeRole.admin, EmployeeRole.store_manager, EmployeeRole.stock_specialist)
    ),
):
    iss = order_service.resolve_issue(db, issue_id, payload or ResolveIssueRequest(), actor=current_user)
    return OrderIssueOut(
        id=iss.id,
        order_id=iss.order_id,
        order_number=iss.order.order_number if iss.order else None,
        reported_by=iss.reported_by,
        reporter_name=iss.reporter.full_name if iss.reporter else None,
        issue_type=iss.issue_type,
        description=iss.description,
        is_resolved=iss.is_resolved,
        created_at=iss.created_at,
        resolved_at=iss.resolved_at,
    )


@router.get("/notifications", response_model=list[NotificationOut])
def list_notifications(
    notif_status: NotificationStatus | None = Query(default=None, alias="status"),
    notification_type: str | None = Query(default=None),
    db: Session = Depends(get_db),
    _: Employee = Depends(get_current_employee),
):
    q = db.query(Notification).options(joinedload(Notification.order).joinedload(Order.customer))
    if notif_status is not None:
        q = q.filter(Notification.status == notif_status)
    if notification_type:
        q = q.filter(Notification.notification_type == notification_type)
    items = q.order_by(Notification.planned_at.desc(), Notification.id.desc()).limit(200).all()
    return [
        NotificationOut(
            id=n.id,
            order_id=n.order_id,
            order_number=n.order.order_number if n.order else None,
            customer_name=n.order.customer.full_name if n.order and n.order.customer else None,
            customer_phone=n.order.customer.phone if n.order and n.order.customer else None,
            notification_type=n.notification_type,
            status=n.status,
            planned_at=n.planned_at,
            sent_at=n.sent_at,
        )
        for n in items
    ]


@router.post("/notifications/dispatch")
def dispatch_notifications(
    db: Session = Depends(get_db),
    _: Employee = Depends(require_roles(EmployeeRole.admin, EmployeeRole.store_manager)),
):
    count = notif_service.dispatch_due_notifications(db)
    db.commit()
    return {"dispatched_count": count}

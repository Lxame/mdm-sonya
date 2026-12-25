from datetime import datetime
import logging
from sqlalchemy.orm import Session

from app.models import Notification, NotificationStatus

logger = logging.getLogger("zakaz_dm.notifications")


def _now() -> datetime:
    return datetime.now().replace(microsecond=0)


def create_notification(
    db: Session,
    order_id: int,
    notification_type: str,
    planned_at: datetime | None = None,
    send_immediately: bool = False,
    detail: str = "",
) -> Notification:
    now = _now()
    planned = planned_at or now
    notif = Notification(
        order_id=order_id,
        notification_type=notification_type,
        status=NotificationStatus.sent if send_immediately else NotificationStatus.planned,
        planned_at=planned,
        sent_at=now if send_immediately else None,
    )
    db.add(notif)
    db.flush()
    if send_immediately:
        logger.info("Sent notification [%s] for order_id=%s %s", notification_type, order_id, detail)
    return notif


def dispatch_due_notifications(db: Session) -> int:
    """Mark all planned notifications whose planned_at <= NOW() as sent."""
    now = _now()
    due = (
        db.query(Notification)
        .filter(Notification.status == NotificationStatus.planned, Notification.planned_at <= now)
        .all()
    )
    for n in due:
        n.status = NotificationStatus.sent
        n.sent_at = now
        logger.info("Dispatched scheduled notification id=%s type=%s order_id=%s", n.id, n.notification_type, n.order_id)
    if due:
        db.flush()
    return len(due)

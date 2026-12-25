import logging
from apscheduler.schedulers.background import BackgroundScheduler

from app.database import SessionLocal
from app.services import notifications as notif_service
from app.services import order_service

logger = logging.getLogger("zakaz_dm.scheduler")

scheduler = BackgroundScheduler()


def _periodic_storage_and_notifications_job() -> None:
    db = SessionLocal()
    try:
        sent_cnt = notif_service.dispatch_due_notifications(db)
        if sent_cnt:
            db.commit()
        expired_cnt = order_service.mark_expired_storage_orders(db)
        if sent_cnt or expired_cnt:
            logger.info("Scheduler tick: sent_notifications=%s, marked_expired=%s", sent_cnt, expired_cnt)
    except Exception as exc:
        logger.exception("Scheduler tick error: %s", exc)
        db.rollback()
    finally:
        db.close()


def start_scheduler() -> None:
    if not scheduler.running:
        scheduler.add_job(
            _periodic_storage_and_notifications_job,
            trigger="interval",
            minutes=5,
            id="zakaz_dm_storage_notifications",
            replace_existing=True,
        )
        scheduler.start()
        logger.info("APScheduler started (interval: 5 min)")


def stop_scheduler() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=False)
        logger.info("APScheduler stopped")

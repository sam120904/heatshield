"""Single-instance scheduler process for forecast alert evaluation."""
from datetime import datetime, timezone
import logging

from apscheduler.schedulers.blocking import BlockingScheduler

from .database import SessionLocal, init_db
from .models import WorkerHeartbeat
from .scheduler import process_notification_jobs, run_alert_check

logger = logging.getLogger("heatshield.worker")


def record_heartbeat() -> None:
    with SessionLocal() as session:
        heartbeat = session.get(WorkerHeartbeat, "alert-worker")
        if heartbeat is None:
            heartbeat = WorkerHeartbeat(name="alert-worker", last_seen_at=datetime.now(timezone.utc))
            session.add(heartbeat)
        else:
            heartbeat.last_seen_at = datetime.now(timezone.utc)
        session.commit()


def main() -> None:
    init_db()
    record_heartbeat()
    scheduler = BlockingScheduler(timezone="UTC")
    scheduler.add_job(run_alert_check, "interval", minutes=30,
                      id="heatshield-alert-check", replace_existing=True,
                      next_run_time=datetime.now(timezone.utc), coalesce=True,
                      max_instances=1, misfire_grace_time=600)
    scheduler.add_job(record_heartbeat, "interval", seconds=30,
                      id="heatshield-worker-heartbeat", replace_existing=True,
                      next_run_time=datetime.now(timezone.utc), coalesce=True,
                      max_instances=1, misfire_grace_time=600)
    scheduler.add_job(process_notification_jobs, "interval", seconds=30,
                      id="heatshield-delivery-queue", replace_existing=True,
                      next_run_time=datetime.now(timezone.utc), coalesce=True,
                      max_instances=1, misfire_grace_time=600)
    logger.info("Alert worker started; keep exactly one worker instance running.")
    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        logger.info("Alert worker stopped.")
        scheduler.shutdown(wait=True)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    main()

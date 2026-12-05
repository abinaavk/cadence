"""Run with python -m cadence.worker; systemd owns restarts."""
import time

from . import create_app
from .services.reminders import tick


def run():
    app = create_app()
    with app.app_context():
        if not app.config.get("VAPID_PRIVATE_KEY"):
            raise SystemExit("Configure VAPID keys before starting the reminder worker.")
    while True:
        try:
            with app.app_context():
                active = tick()
        except Exception:
            app.logger.exception("Reminder worker pass failed")
            active = False
        time.sleep(1 if active else 15)


if __name__ == "__main__":
    run()

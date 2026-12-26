"""The background worker (decision 040).

Run it with `uv run celery -A app.workers worker --pool=solo -l info` (Windows dev) and
Beat, the clock that sweeps the outbox every 30 s, with `uv run celery -A app.workers beat`.
Celery finds the app below by its name, `celery`.
"""

from app.core.jobs import get_celery
from app.core.observability import init_sentry, install_log_scrubbing
from app.workers import tasks

install_log_scrubbing()  # no personal data in any log line (decision 073)
init_sentry("worker")  # off without SENTRY_DSN (decision 063)
celery = get_celery()
tasks.register(celery)

__all__ = ["celery"]

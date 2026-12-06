"""The background worker (decision 040).

Run it with `uv run celery -A app.workers worker --pool=solo -l info` (Windows dev) and
Beat, the clock that sweeps the outbox every 30 s, with `uv run celery -A app.workers beat`.
Celery finds the app below by its name, `celery`.
"""

from app.core.jobs import get_celery
from app.workers import tasks

celery = get_celery()
tasks.register(celery)

__all__ = ["celery"]

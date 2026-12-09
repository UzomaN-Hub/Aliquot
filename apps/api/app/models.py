"""Imports every module's models so Base.metadata knows all tables.

Only Alembic and tests import this file. Application code imports a module's
service, never another module's models (CLAUDE.md "Architecture").
"""

from app.modules.alerts import models as alerts_models
from app.modules.audit import models as audit_models
from app.modules.auth import models as auth_models
from app.modules.catalogue import models as catalogue_models
from app.modules.delivery import models as delivery_models
from app.modules.idempotency import models as idempotency_models
from app.modules.outbox import models as outbox_models
from app.modules.patients import models as patients_models
from app.modules.platform import models as platform_models
from app.modules.requests import models as requests_models
from app.modules.results import models as results_models
from app.modules.samples import models as samples_models
from app.modules.staff import models as staff_models
from app.modules.tenants import models as tenants_models

__all__ = [
    "alerts_models",
    "audit_models",
    "auth_models",
    "catalogue_models",
    "delivery_models",
    "idempotency_models",
    "outbox_models",
    "patients_models",
    "platform_models",
    "requests_models",
    "results_models",
    "samples_models",
    "staff_models",
    "tenants_models",
]

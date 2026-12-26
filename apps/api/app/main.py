from fastapi import FastAPI

from app.core.config import get_settings
from app.core.errors import install_error_handlers
from app.core.observability import init_sentry, install_log_scrubbing
from app.core.security_headers import SecurityHeaders
from app.modules.alerts.router import router as alerts_router
from app.modules.audit.router import router as audit_router
from app.modules.auth.router import router as auth_router
from app.modules.catalogue.router import router as catalogue_router
from app.modules.delivery.router import public as result_links_router
from app.modules.delivery.router import router as delivery_router
from app.modules.health.router import router as health_router
from app.modules.home.router import router as home_router
from app.modules.micro.router import router as micro_router
from app.modules.patients.router import doctors_router
from app.modules.patients.router import router as patients_router
from app.modules.platform.router import router as platform_router
from app.modules.realtime.router import router as realtime_router
from app.modules.requests.router import router as requests_router
from app.modules.results.router import router as results_router
from app.modules.samples.router import router as samples_router
from app.modules.staff.router import router as staff_router
from app.modules.statements.router import router as statements_router
from app.modules.tenants.router import lab_router as lab_settings_router
from app.modules.tenants.router import router as tenants_router


def create_app() -> FastAPI:
    """Build the FastAPI app. Fails fast if a required setting is missing."""
    settings = get_settings()
    install_log_scrubbing()  # no personal data in any log line (decision 073)
    init_sentry("api")  # off without SENTRY_DSN (decision 063)
    app = FastAPI(title=f"{settings.platform_name} API", version="0.1.0")
    install_error_handlers(app)
    # Every response (decision 062); HSTS only where the API is served over HTTPS.
    app.add_middleware(SecurityHeaders, https=settings.environment in ("staging", "production"))
    app.include_router(health_router)
    app.include_router(tenants_router)
    app.include_router(lab_settings_router)
    app.include_router(auth_router)
    app.include_router(platform_router)
    app.include_router(staff_router)
    app.include_router(catalogue_router)
    app.include_router(patients_router)
    app.include_router(doctors_router)
    app.include_router(requests_router)
    app.include_router(samples_router)
    app.include_router(realtime_router)
    app.include_router(results_router)
    app.include_router(home_router)
    app.include_router(micro_router)
    app.include_router(statements_router)
    app.include_router(delivery_router)
    app.include_router(result_links_router)
    app.include_router(audit_router)
    app.include_router(alerts_router)
    return app


app = create_app()

import logging

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.config import settings
from app.features.shared.response import ApiSuccessResponse, STANDARD_ERROR_RESPONSES
from app.response import (
    http_exception_handler,
    request_validation_exception_handler,
    success_response,
    unhandled_exception_handler,
)
from app.features.admin_settings.router import router as admin_settings_router
from app.features.analytics.router import public_router as public_analytics_router, router as analytics_router
from app.features.accounts.router import router as accounts_router
from app.features.auth.router import router as auth_router
from app.features.content_management.router import public_router as public_content_management_router, router as content_management_router
from app.features.content_enrichment.router import router as content_enrichment_router
from app.features.comment_enrichment.router import router as comment_enrichment_router
from app.features.extraction_configs.router import router as extraction_configs_router
from app.features.geo_intelligence.router import router as geo_intelligence_router
from app.features.issue_detection.router import router as issue_detection_router
from app.features.jobs.router import router as jobs_router
from app.features.lab.router import router as lab_router
from app.features.pipeline.router import router as pipelines_router
from app.features.portal.audit.middleware import portal_audit_middleware
from app.features.portal.router import router as portal_router
from app.features.targets.router import public_router as public_targets_router, router as targets_router
from app.features.users.router import router as users_router
from app.routers.health import router as health_router
from app.routers.platforms import router as platforms_router
from app.features.auth.dependencies import require_admin_user

logger = logging.getLogger(__name__)

app = FastAPI(title="Analytics API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.middleware("http")(portal_audit_middleware)

app.include_router(auth_router)
app.include_router(admin_settings_router)
app.include_router(accounts_router, dependencies=[Depends(require_admin_user)])
app.include_router(public_analytics_router)
app.include_router(analytics_router, dependencies=[Depends(require_admin_user)])
app.include_router(public_content_management_router)
app.include_router(content_management_router, dependencies=[Depends(require_admin_user)])
app.include_router(content_enrichment_router, dependencies=[Depends(require_admin_user)])
app.include_router(comment_enrichment_router, dependencies=[Depends(require_admin_user)])
app.include_router(extraction_configs_router, dependencies=[Depends(require_admin_user)])
app.include_router(geo_intelligence_router, dependencies=[Depends(require_admin_user)])
app.include_router(issue_detection_router, dependencies=[Depends(require_admin_user)])
app.include_router(health_router)
app.include_router(jobs_router, dependencies=[Depends(require_admin_user)])
app.include_router(lab_router, dependencies=[Depends(require_admin_user)])
app.include_router(pipelines_router, dependencies=[Depends(require_admin_user)])
app.include_router(platforms_router, dependencies=[Depends(require_admin_user)])
app.include_router(portal_router)
app.include_router(public_targets_router)
app.include_router(targets_router, dependencies=[Depends(require_admin_user)])
app.include_router(users_router)


@app.exception_handler(StarletteHTTPException)
async def handle_http_exception(request: Request, exc: StarletteHTTPException):
    return await http_exception_handler(request, exc)


@app.exception_handler(RequestValidationError)
async def handle_request_validation_exception(request: Request, exc: RequestValidationError):
    return await request_validation_exception_handler(request, exc)


@app.exception_handler(Exception)
async def handle_unhandled_exception(request: Request, exc: Exception):
    return await unhandled_exception_handler(request, exc, logger=logger)


@app.get("/", response_model=ApiSuccessResponse[dict[str, str]], responses=STANDARD_ERROR_RESPONSES)
def root():
    return success_response(
        {
            "name": settings.app_name,
            "environment": settings.app_env,
        },
        message="API root berhasil diambil.",
    )

from __future__ import annotations

import time

from fastapi import Request
from starlette.background import BackgroundTasks
from starlette.responses import Response

from app.features.portal.audit.context import PortalAuditContext, reset_current_context, set_current_context
from app.features.portal.audit.request import build_portal_audit_event
from app.features.portal.audit.service import record_portal_audit_event


async def portal_audit_middleware(request: Request, call_next) -> Response:
    if request.url.path != "/portal" and not request.url.path.startswith("/portal/"):
        return await call_next(request)

    audit_context = PortalAuditContext()
    token = set_current_context(audit_context)
    started_at = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        duration_ms = int((time.perf_counter() - started_at) * 1000)
        event = build_portal_audit_event(
            request,
            context=audit_context,
            response_status=500,
            duration_ms=duration_ms,
        )
        record_portal_audit_event(event)
        reset_current_context(token)
        raise

    duration_ms = int((time.perf_counter() - started_at) * 1000)
    event = build_portal_audit_event(
        request,
        context=audit_context,
        response_status=response.status_code,
        duration_ms=duration_ms,
    )
    _append_background_task(response, record_portal_audit_event, event)
    reset_current_context(token)
    return response


def _append_background_task(response: Response, func, *args) -> None:
    tasks = BackgroundTasks()
    if response.background is not None:
        tasks.add_task(response.background)
    tasks.add_task(func, *args)
    response.background = tasks

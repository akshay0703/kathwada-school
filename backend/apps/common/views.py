import logging

from django.db import connection
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

logger = logging.getLogger("kathwada")


@api_view(["GET"])
@permission_classes([AllowAny])
def health_check(request):
    """
    GET /api/v1/health/
    Unauthenticated by design (used by load balancers / uptime monitors).
    Confirms the app process is up AND the database connection is alive.
    """
    db_ok = True
    try:
        connection.ensure_connection()
    except Exception as exc:
        db_ok = False
        # Log the real reason server-side only. The response body stays
        # generic on purpose (this endpoint is unauthenticated), but
        # swallowing the exception silently meant Render's logs showed a bare
        # "503" with no hint whether the cause was a refused connection, a DNS
        # failure, bad credentials, a timeout or an unset DATABASE_URL (which
        # silently falls back to localhost, see settings/base.py). Host/port/
        # db name are logged so that last case is recognisable at a glance;
        # the password is never logged.
        settings_dict = connection.settings_dict
        logger.error(
            "Health check: database connection failed (host=%s port=%s db=%s): %s: %s",
            settings_dict.get("HOST") or "<none>",
            settings_dict.get("PORT") or "<default>",
            settings_dict.get("NAME"),
            type(exc).__name__,
            exc,
        )

    status_payload = {"status": "ok" if db_ok else "degraded", "database": db_ok}
    return Response(status_payload, status=200 if db_ok else 503)

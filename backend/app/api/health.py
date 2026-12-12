import logging

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.config import get_settings
from app.database.session import get_engine

router = APIRouter(tags=["ops"])
log = logging.getLogger(__name__)


@router.get("/health")
def health():
    return {"status": "ok", "app": get_settings().app_name}


@router.get("/ready")
def ready():
    checks: dict[str, str] = {}
    try:
        with get_engine().connect() as c:
            c.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception as exc:
        log.warning("readiness: database failed: %s", type(exc).__name__)
        checks["database"] = "fail"
    s = get_settings()
    if s.redis_url:
        try:
            import redis
            redis.Redis.from_url(s.redis_url, socket_connect_timeout=1).ping()
            checks["redis"] = "ok"
        except Exception as exc:
            log.warning("readiness: redis failed: %s", type(exc).__name__)
            checks["redis"] = "fail"
    ok = all(v == "ok" for v in checks.values())
    return JSONResponse({"status": "ready" if ok else "degraded", "checks": checks}, status_code=200 if ok else 503)

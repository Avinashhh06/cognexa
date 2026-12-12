"""COGNEXA FastAPI application factory."""
import logging
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.health import router as health_router
from app.api.v1.router import api_router
from app.config import get_settings
from app.core.errors import AppError
from app.core.logging import configure_logging, request_id_ctx
from app.database.session import get_session_factory
from app.services.bootstrap import ensure_roles

log = logging.getLogger("cognexa")


def _err(status: int, code: str, message: str, details=None) -> JSONResponse:
    rid = request_id_ctx.get()
    return JSONResponse({"error": {"code": code, "message": message, "details": details, "request_id": rid}},
                        status_code=status, headers={"X-Request-ID": rid})


def create_app() -> FastAPI:
    s = get_settings()
    configure_logging(s.log_level, s.log_json)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        s.validate_for_runtime()
        with get_session_factory()() as db:
            ensure_roles(db)
            db.commit()
        log.info("%s %s started (%s)", s.app_name, s.app_version, s.environment)
        yield

    app = FastAPI(title=f"{s.app_name} API", version=s.app_version, lifespan=lifespan,
                  description=f"{s.app_name} — AI-Powered Adaptive Curriculum & Assignment Generator. {s.app_tagline}")
    app.add_middleware(CORSMiddleware, allow_origins=s.cors_origins, allow_credentials=True,
                       allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
                       allow_headers=["Authorization", "Content-Type", "X-Request-ID"], expose_headers=["X-Request-ID"])

    @app.middleware("http")
    async def request_id(request: Request, call_next):
        rid = request.headers.get("X-Request-ID") or uuid.uuid4().hex
        token = request_id_ctx.set(rid[:64])
        try:
            response = await call_next(request)
        finally:
            request_id_ctx.reset(token)
        response.headers["X-Request-ID"] = rid[:64]
        return response

    @app.exception_handler(AppError)
    async def app_error(_: Request, exc: AppError):
        return _err(exc.status_code, exc.code, exc.message, exc.details)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError):
        details = [{"loc": list(e["loc"]), "msg": e["msg"], "type": e["type"]} for e in exc.errors()]
        return _err(422, "validation_error", "Request validation failed", details)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_: Request, exc: StarletteHTTPException):
        return _err(exc.status_code, "http_error", str(exc.detail))

    @app.exception_handler(Exception)
    async def unhandled(_: Request, exc: Exception):
        log.exception("unhandled error: %s", type(exc).__name__)
        return _err(500, "internal_error", "Internal server error")

    app.include_router(health_router)
    app.include_router(api_router)
    return app


app = create_app()

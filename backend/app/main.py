from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException

from app.api.v1 import router
from app.core.config import API_PREFIX, Settings
from app.core.errors import database_error, http_error, invalid_request
from app.core.limits import TokenBuckets
from app.core.middleware import ApiBoundary
from app.db.session import database_engine, sessions
from app.workers.extraction import start


@asynccontextmanager
async def lifespan(application: FastAPI):
    settings = application.state.settings
    worker = (
        [
            start(application, stage)
            for stage in ("extraction", "understanding", "embeddings")
        ]
        if settings.extraction_worker and settings.jwt_secret
        else None
    )
    try:
        yield
    finally:
        for stop, _ in worker or []:
            stop.set()
        for _, thread in worker or []:
            thread.join(timeout=10)
        application.state.engine.dispose()


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    docs_enabled = settings.environment != "production"
    application = FastAPI(
        title="DocuMind AI",
        version="0.15.0",
        lifespan=lifespan,
        docs_url="/api/docs" if docs_enabled else None,
        swagger_ui_oauth2_redirect_url=None,
        redoc_url=None,
        openapi_url="/api/openapi.json" if docs_enabled else None,
        redirect_slashes=False,
    )
    application.state.settings = settings
    application.state.chat_limits = TokenBuckets(
        settings.chat_per_minute, settings.max_clients
    )
    application.state.login_attempts = TokenBuckets(6, settings.max_clients)
    application.state.engine = database_engine(settings)
    application.state.sessions = sessions(application.state.engine)
    application.add_middleware(ApiBoundary, settings=settings)
    application.add_exception_handler(RequestValidationError, invalid_request)
    application.add_exception_handler(HTTPException, http_error)
    application.add_exception_handler(SQLAlchemyError, database_error)
    application.include_router(router, prefix=API_PREFIX)
    return application


app = create_app()

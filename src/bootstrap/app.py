from fastapi import FastAPI

from src.api.router import create_api_router
from src.bootstrap.app_logging import configure_logging
from src.bootstrap.config import Settings, get_settings
from src.bootstrap.lifespan import lifespan


class FastAPIApplicationBuilder:
    """
    Builder for constructing and configuring the AsyncPayments FastAPI application.

    This class encapsulates application setup, including logging configuration,
    lifespan registration, router inclusion, and environment-specific OpenAPI
    settings.
    """

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def build(self) -> FastAPI:
        """Create and configure the FastAPI application."""

        configure_logging()
        application = FastAPI(
            title=self.settings.app.app_name,
            lifespan=lifespan,
            openapi_url=self._get_openapi_url(),
        )
        self._register_routers(application)
        self._add_exception_handlers(application)
        self._add_middlewares(application)
        return application

    def _get_openapi_url(self) -> str | None:
        if self.settings.app.environment == "production":
            return None
        return "/openapi.json"

    def _register_routers(self, application: FastAPI) -> None:
        application.include_router(create_api_router(self.settings))

    def _add_middlewares(self, application: FastAPI) -> None:
        pass

    def _add_exception_handlers(self, application: FastAPI) -> None:
        pass

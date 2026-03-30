from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from src.application.lifecycle import ApplicationLifecycle


def get_application_lifecycle() -> ApplicationLifecycle:
    return ApplicationLifecycle()


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    lifecycle = get_application_lifecycle()
    await lifecycle.startup()
    try:
        yield
    finally:
        await lifecycle.shutdown()

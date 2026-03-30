import asyncio

from src.bootstrap.app_logging import configure_logging
from src.infrastructure.db.engine import get_database_manager
from src.infrastructure.messaging.broker import broker, payments_dlq, payments_dlx
from src.infrastructure.messaging.consumer import app


@app.after_startup
async def on_startup() -> None:
    await broker.declare_exchange(payments_dlx)
    await broker.declare_queue(payments_dlq)


def main() -> None:
    configure_logging()
    asyncio.run(run())


async def run() -> None:
    database_manager = get_database_manager()
    await database_manager.init()
    try:
        await app.run()
    finally:
        await database_manager.dispose()


if __name__ == "__main__":
    main()

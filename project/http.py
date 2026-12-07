import asyncio
import uvicorn
from contextlib import asynccontextmanager, suppress
from typing import Any
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import Response
from project.cache import cache
from project.config import config
from project.db import db
from project.log import log
from project.migrate import migrate
from project.route import Route
from app.service.test_service import test_service


class HTTP:
    def __init__(self) -> None:
        self.app = Starlette(
            routes=Route.compile(),
            exception_handlers={
                500: self.error,
                Exception: self.error,
            },
            lifespan=self.lifespan,
        )

    @staticmethod
    async def error(request: Request, e: Exception) -> Response:
        log.error(f"HTTP Starlette error (path: {request.url.path})", exc_info=e)
        return Response(status_code=503)

    @asynccontextmanager
    async def lifespan(self, _app: Starlette) -> Any:
        expiry_task = None
        try:
            await cache.connect()
            await db.connect()
            await migrate.run()
            expiry_task = asyncio.create_task(self._finalize_expired_tests())
            yield
        finally:
            if expiry_task:
                expiry_task.cancel()
                with suppress(asyncio.CancelledError):
                    await expiry_task
            await db.close()
            await cache.close()

    @staticmethod
    async def _finalize_expired_tests() -> None:
        while True:
            await test_service.finalize_expired_active_tests()
            await asyncio.sleep(5)

    def run(self) -> None:
        try:
            uvicorn.run(app=self.app, host=config.host, port=int(config.port))
        except KeyboardInterrupt:
            pass
        except Exception:
            log.exception(f"HTTP run error")


http = HTTP()

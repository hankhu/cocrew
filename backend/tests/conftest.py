import asyncio
import socket
from collections.abc import AsyncGenerator
from pathlib import Path

import httpx
import pytest
import uvicorn
from sse_starlette.sse import AppStatus

from cocrew.core import database as db_module
from cocrew.core.events import event_bus
from cocrew.main import create_app


@pytest.fixture
async def client(tmp_path: Path) -> AsyncGenerator[httpx.AsyncClient, None]:
    db_path = tmp_path / "test_cocrew.db"
    db_module.configure_database(f"sqlite+aiosqlite:///{db_path}")
    event_bus.reset()
    AppStatus.should_exit_event = None

    await db_module.init_db()
    app = create_app()

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    sock.listen(128)
    port = sock.getsockname()[1]

    config = uvicorn.Config(
        app,
        host="127.0.0.1",
        port=port,
        log_level="warning",
        timeout_graceful_shutdown=1,
    )
    server = uvicorn.Server(config)
    server.install_signal_handlers = lambda: None
    server_task = asyncio.create_task(server.serve(sockets=[sock]))

    for _ in range(100):
        if server.started:
            break
        await asyncio.sleep(0.02)

    async with httpx.AsyncClient(
        base_url=f"http://127.0.0.1:{port}", timeout=10.0
    ) as ac:
        yield ac

    server.should_exit = True
    try:
        await asyncio.wait_for(server_task, timeout=5.0)
    except (asyncio.TimeoutError, asyncio.CancelledError):
        server_task.cancel()
        try:
            await server_task
        except (asyncio.CancelledError, Exception):
            pass
    finally:
        sock.close()

    event_bus.reset()
    AppStatus.should_exit_event = None
    await db_module.engine.dispose()

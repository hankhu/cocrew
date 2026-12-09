from contextlib import asynccontextmanager
from importlib.metadata import PackageNotFoundError, version

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from cocrew.api import auth, blackboard, channels, events, members, messages
from cocrew.core.config import settings
from cocrew.core.database import init_db
from cocrew.mcp_server.server import create_mcp_asgi_app


def _pkg_version() -> str:
    try:
        return version("cocrew")
    except PackageNotFoundError:
        return "0.1.3"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await init_db()
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title="CoCrew",
        description="Real-time communication and orchestration hub for Human-Agent hybrid teams",
        version=_pkg_version(),
        lifespan=lifespan,
    )

    wildcard_cors = settings.cors_origins.strip() == "*"
    origins = (
        ["*"]
        if wildcard_cors
        else [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=not wildcard_cors,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/v1/health", tags=["system"])
    async def health():
        return {"status": "ok", "service": "cocrew"}

    app.include_router(auth.router, prefix="/api/v1")
    app.include_router(members.router, prefix="/api/v1")
    app.include_router(channels.router, prefix="/api/v1")
    app.include_router(messages.router, prefix="/api/v1")
    app.include_router(blackboard.router, prefix="/api/v1")
    app.include_router(events.router, prefix="/api/v1")

    app.mount("/mcp", create_mcp_asgi_app())

    static_dir = settings.resolved_static_dir()
    if static_dir is not None and (static_dir / "index.html").exists():
        assets_dir = static_dir / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        async def spa_fallback(full_path: str):
            if full_path in ("api", "mcp") or full_path.startswith(("api/", "mcp/")):
                raise HTTPException(status_code=404, detail="Not Found")
            candidate = (static_dir / full_path).resolve()
            if (
                full_path
                and candidate.is_file()
                and static_dir.resolve() in candidate.parents
            ):
                return FileResponse(str(candidate))
            return FileResponse(str(static_dir / "index.html"))

    return app


app = create_app()

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "sqlite+aiosqlite:///./cocrew.db"
    secret_key: str = "dev-secret-key-change-me-in-production-32bytes"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 24 * 7
    max_agent_hops: int = 8
    cors_origins: str = "*"
    static_dir: str = ""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    def resolved_static_dir(self) -> Path | None:
        if self.static_dir:
            p = Path(self.static_dir)
            return p if p.exists() else None
        # Packaged static assets inside the installed cocrew module
        pkg_static = Path(__file__).resolve().parents[1] / "static"
        if (pkg_static / "index.html").exists():
            return pkg_static
        # Monorepo dev build dir: <repo>/frontend/dist
        repo_dist = Path(__file__).resolve().parents[3] / "frontend" / "dist"
        if (repo_dist / "index.html").exists():
            return repo_dist
        return None


settings = Settings()

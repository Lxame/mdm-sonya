from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "ИС «Заказ-ДМ» — АРМ сотрудника ПВЗ"
    database_url: str = "postgresql+psycopg://zakaz_dm:zakaz_dm_secret@localhost:5432/zakaz_dm"
    jwt_secret: str = "zakaz-dm-super-secret-jwt-key-2026"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 720
    cookie_name: str = "zakaz_dm_session"
    cookie_secure: bool = False
    cors_origins: str = "http://localhost:8765,http://127.0.0.1:8765,http://localhost:5173,http://127.0.0.1:5173"
    auto_seed: bool = True
    enable_scheduler: bool = True
    static_dir: str = ""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def resolved_static_dir(self) -> Path | None:
        if self.static_dir:
            p = Path(self.static_dir)
            return p if p.exists() else None
        repo_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
        if repo_dist.exists():
            return repo_dist
        return None


settings = Settings()

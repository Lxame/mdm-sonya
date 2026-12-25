from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.database import SessionLocal, apply_sql_schemas
from app.routers import analytics, auth, issues, orders, pickup, products, stores
from app.seed import seed_database
from app.services.scheduler import start_scheduler, stop_scheduler

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("zakaz_dm")


@asynccontextmanager
async def lifespan(_: FastAPI):
    apply_sql_schemas()
    if settings.auto_seed:
        with SessionLocal() as db:
            if seed_database(db, force=False):
                logger.info("Демонстрационные данные и витрина OLAP успешно инициализированы")
    if settings.enable_scheduler:
        start_scheduler()
    yield
    if settings.enable_scheduler:
        stop_scheduler()


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="АРМ сотрудника пункта выдачи заказов и сборки интернет-заказов сети «Детский мир»",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(stores.router)
app.include_router(products.router)
app.include_router(orders.router)
app.include_router(pickup.router)
app.include_router(issues.router)
app.include_router(analytics.router)


@app.get("/api/health", tags=["Система"])
def health():
    return {"status": "ok", "service": "zakaz-dm"}


# Optional built frontend static serving (enables single-process testing & load test on /)
_static_dir = settings.resolved_static_dir
if _static_dir is not None and (_static_dir / "assets").exists():
    app.mount("/assets", StaticFiles(directory=str(_static_dir / "assets")), name="assets")


@app.get("/", include_in_schema=False)
def serve_root():
    static_dir = settings.resolved_static_dir
    if static_dir and (static_dir / "index.html").exists():
        return FileResponse(str(static_dir / "index.html"))
    return HTMLResponse(
        content="<!DOCTYPE html><html lang='ru'><head><meta charset='utf-8'><title>ИС «Заказ-ДМ»</title></head>"
        "<body><h1>ИС «Заказ-ДМ» — API работает</h1><p>Документация: <a href='/docs'>/docs</a></p></body></html>"
    )


@app.get("/{full_path:path}", include_in_schema=False)
def serve_spa(full_path: str):
    if full_path.startswith("api/") or full_path in ("docs", "redoc", "openapi.json"):
        raise HTTPException(status_code=404, detail="Ресурс не найден")
    static_dir = settings.resolved_static_dir
    if static_dir:
        candidate = static_dir / full_path
        if candidate.is_file():
            return FileResponse(str(candidate))
        index_html = static_dir / "index.html"
        if index_html.exists():
            return FileResponse(str(index_html))
    raise HTTPException(status_code=404, detail="Страница не найдена")

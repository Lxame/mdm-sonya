from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.auth import require_roles
from app.database import get_db
from app.models import Employee, EmployeeRole
from app.schemas import (
    AnalyticsSummaryOut,
    CubeCellOut,
    EtlRunOut,
    PickupOrderItem,
    QuarterlyPointOut,
    TopCategoryOut,
)
from app.services import analytics_service, etl_service

router = APIRouter(
    prefix="/api/analytics",
    tags=["Аналитика OLAP"],
    dependencies=[Depends(require_roles(EmployeeRole.admin, EmployeeRole.store_manager))],
)


@router.get("/summary", response_model=AnalyticsSummaryOut)
def analytics_summary(
    year: int = Query(default=2026, ge=2020, le=2035),
    db: Session = Depends(get_db),
):
    return analytics_service.get_analytics_summary(db, year=year)


@router.get("/quarterly", response_model=list[QuarterlyPointOut])
def analytics_quarterly(
    year: int = Query(default=2026, ge=2020, le=2035),
    db: Session = Depends(get_db),
):
    return analytics_service.get_quarterly_dynamics(db, year=year)


@router.get("/top-categories", response_model=list[TopCategoryOut])
def analytics_top_categories(
    year: int | None = Query(default=2026, ge=2020, le=2035),
    limit: int = Query(default=5, ge=1, le=20),
    db: Session = Depends(get_db),
):
    return analytics_service.get_top_categories(db, year=year, limit=limit)


@router.get("/cube-cell", response_model=CubeCellOut)
def analytics_cube_cell(
    category: str = Query(...),
    region: str = Query(default="Центральный ФО"),
    year: int = Query(default=2026, ge=2020, le=2035),
    month: int = Query(default=12, ge=1, le=12),
    db: Session = Depends(get_db),
):
    return analytics_service.get_cube_cell(db, category_name=category, region_name=region, year=year, month=month)


@router.get("/expiring", response_model=list[PickupOrderItem])
def analytics_expiring(
    hours: int = Query(default=24, ge=1, le=168),
    db: Session = Depends(get_db),
):
    return analytics_service.get_expiring_orders_registry(db, hours=hours)


@router.post("/etl/run", response_model=EtlRunOut)
def run_olap_etl(db: Session = Depends(get_db)):
    return etl_service.run_etl(db)


@router.get("/export.xlsx")
def export_olap_xlsx(
    year: int = Query(default=2026, ge=2020, le=2035),
    db: Session = Depends(get_db),
):
    content = analytics_service.build_analytics_xlsx(db, year=year)
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="Zakaz_DM_OLAP_{year}.xlsx"'},
    )

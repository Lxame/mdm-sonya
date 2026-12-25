from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.auth import get_current_employee, require_roles
from app.database import get_db
from app.models import Customer, Employee, EmployeeRole, Store
from app.schemas import CustomerCreate, CustomerOut, EmployeeOut, StoreCreate, StoreOut

router = APIRouter(prefix="/api", tags=["Справочники"])


@router.get("/stores", response_model=list[StoreOut])
def list_stores(
    db: Session = Depends(get_db),
    _: Employee = Depends(get_current_employee),
):
    return db.query(Store).order_by(Store.id.asc()).all()


@router.post("/stores", response_model=StoreOut, status_code=status.HTTP_201_CREATED)
def create_store(
    payload: StoreCreate,
    db: Session = Depends(get_db),
    _: Employee = Depends(require_roles(EmployeeRole.admin, EmployeeRole.store_manager)),
):
    if db.query(Store).filter(Store.store_code == payload.store_code).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Магазин с кодом '{payload.store_code}' уже существует",
        )
    store = Store(**payload.model_dump())
    db.add(store)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Магазин с таким кодом уже существует")
    db.refresh(store)
    return store


@router.get("/employees", response_model=list[EmployeeOut])
def list_employees(
    store_id: int | None = Query(default=None),
    role: EmployeeRole | None = Query(default=None),
    active_only: bool = Query(default=True),
    db: Session = Depends(get_db),
    _: Employee = Depends(get_current_employee),
):
    q = db.query(Employee).options(joinedload(Employee.store))
    if store_id is not None:
        q = q.filter(Employee.store_id == store_id)
    if role is not None:
        q = q.filter(Employee.role == role)
    if active_only:
        q = q.filter(Employee.is_active.is_(True))
    return q.order_by(Employee.id.asc()).all()


@router.get("/customers", response_model=list[CustomerOut])
def list_customers(
    db: Session = Depends(get_db),
    _: Employee = Depends(get_current_employee),
):
    return db.query(Customer).order_by(Customer.id.asc()).all()


@router.post("/customers", response_model=CustomerOut, status_code=status.HTTP_201_CREATED)
def create_customer(
    payload: CustomerCreate,
    db: Session = Depends(get_db),
    _: Employee = Depends(get_current_employee),
):
    customer = Customer(**payload.model_dump())
    db.add(customer)
    db.commit()
    db.refresh(customer)
    return customer

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session, joinedload

from app.auth import create_access_token, get_current_employee, verify_password
from app.config import settings
from app.database import get_db
from app.models import Employee
from app.schemas import EmployeeOut, LoginRequest, LoginResponse

router = APIRouter(prefix="/api/auth", tags=["Авторизация"])


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest, response: Response, db: Session = Depends(get_db)):
    employee = (
        db.query(Employee)
        .options(joinedload(Employee.store))
        .filter(Employee.login == payload.login.strip(), Employee.is_active.is_(True))
        .first()
    )
    if not employee or not verify_password(payload.password, employee.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Неверный логин или пароль",
        )

    token = create_access_token(employee)
    response.set_cookie(
        key=settings.cookie_name,
        value=token,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        max_age=settings.jwt_expire_minutes * 60,
        path="/",
    )
    return LoginResponse(
        access_token=token,
        employee=EmployeeOut.model_validate(employee),
    )


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(key=settings.cookie_name, path="/")
    return {"status": "ok", "message": "Сеанс завершён"}


@router.get("/me", response_model=EmployeeOut)
def me(current_user: Employee = Depends(get_current_employee)):
    return EmployeeOut.model_validate(current_user)

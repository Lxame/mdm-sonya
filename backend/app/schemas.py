from datetime import datetime
from decimal import Decimal
import re
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models import (
    EmployeeRole,
    IssueType,
    NotificationStatus,
    OrderStatus,
    PaymentMethod,
    PaymentStatus,
    ReserveStatus,
)


# --- Auth ---
class LoginRequest(BaseModel):
    login: str = Field(..., min_length=1, max_length=50)
    password: str = Field(..., min_length=1, max_length=128)
    action: Optional[str] = None


class StoreBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    store_code: str
    name: str
    city: str


class EmployeeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    store_id: Optional[int]
    full_name: str
    login: str
    role: EmployeeRole
    is_active: bool
    store: Optional[StoreBrief] = None


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    employee: EmployeeOut


# --- Stores ---
class StoreCreate(BaseModel):
    store_code: str = Field(..., min_length=2, max_length=20)
    name: str = Field(..., min_length=2, max_length=150)
    address: str = Field(..., min_length=3, max_length=255)
    city: str = Field(..., min_length=2, max_length=100)
    is_active: bool = True


class StoreOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    store_code: str
    name: str
    address: str
    city: str
    is_active: bool


# --- Customers ---
class CustomerCreate(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=150)
    phone: str = Field(..., min_length=5, max_length=20)
    email: Optional[str] = Field(default=None, max_length=255)


class CustomerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    full_name: str
    phone: str
    email: Optional[str]


# --- Products ---
class ProductCreate(BaseModel):
    sku: str = Field(..., min_length=2, max_length=50)
    name: str = Field(..., min_length=2, max_length=255)
    category: str = Field(..., min_length=2, max_length=100)
    sub_category: str = Field(default="", max_length=100)
    price: Decimal = Field(..., gt=0)
    stock_qty: int = Field(default=0, ge=0)


class ProductStockUpdate(BaseModel):
    stock_qty: int = Field(..., ge=0)


class ProductOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    sku: str
    name: str
    category: str
    sub_category: str
    price: Decimal
    stock_qty: int


class CategoryTreeNode(BaseModel):
    name: str
    level: int
    product_count: int
    children: list["CategoryTreeNode"] = Field(default_factory=list)


# --- Orders ---
class OrderItemCreate(BaseModel):
    product_id: int
    quantity: int = Field(..., gt=0)


class OrderCreate(BaseModel):
    order_number: str = Field(..., min_length=3, max_length=50)
    store_id: int
    customer_id: Optional[int] = None
    customer: Optional[CustomerCreate] = None
    pickup_code: Optional[str] = None
    payment_method: PaymentMethod = PaymentMethod.prepaid
    payment_status: PaymentStatus = PaymentStatus.pending
    items: list[OrderItemCreate] = Field(..., min_length=1)
    auto_reserve: bool = True

    @field_validator("pickup_code")
    @classmethod
    def validate_pickup_code(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and not re.fullmatch(r"[0-9]{6}", v):
            raise ValueError("Код выдачи должен состоять строго из 6 цифр")
        return v


class OrderItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    order_id: int
    product_id: int
    quantity: int
    unit_price: Decimal
    picked_quantity: int
    is_picked: bool
    product: Optional[ProductOut] = None


class ReservationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    order_id: int
    external_reserve_id: Optional[str]
    status: ReserveStatus
    attempt_count: int
    created_at: datetime
    updated_at: datetime


class OrderIssueOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    order_id: int
    order_number: Optional[str] = None
    reported_by: int
    reporter_name: Optional[str] = None
    issue_type: IssueType
    description: str
    is_resolved: bool
    created_at: datetime
    resolved_at: Optional[datetime]


class OrderStatusHistoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    order_id: int
    old_status: Optional[OrderStatus]
    new_status: OrderStatus
    changed_at: datetime
    comment: Optional[str]


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    order_id: int
    order_number: Optional[str] = None
    customer_name: Optional[str] = None
    customer_phone: Optional[str] = None
    notification_type: str
    status: NotificationStatus
    planned_at: datetime
    sent_at: Optional[datetime]


class OrderListOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    order_number: str
    store_id: int
    store_code: Optional[str] = None
    store_name: Optional[str] = None
    customer_id: int
    customer_name: Optional[str] = None
    customer_phone: Optional[str] = None
    picker_id: Optional[int]
    picker_name: Optional[str] = None
    pickup_code: str
    payment_method: PaymentMethod
    payment_status: PaymentStatus
    status: OrderStatus
    created_at: datetime
    ready_at: Optional[datetime]
    storage_expires_at: Optional[datetime]
    is_extended: bool
    issued_at: Optional[datetime]
    cancelled_at: Optional[datetime]
    total_amount: Decimal
    items_count: int = 0
    picked_items_count: int = 0
    unresolved_issues_count: int = 0
    latest_reserve_id: Optional[str] = None
    latest_reserve_status: Optional[ReserveStatus] = None


class OrderDetailOut(OrderListOut):
    store: StoreOut
    customer: CustomerOut
    picker: Optional[EmployeeOut] = None
    items: list[OrderItemOut] = Field(default_factory=list)
    reservations: list[ReservationOut] = Field(default_factory=list)
    issues: list[OrderIssueOut] = Field(default_factory=list)
    status_history: list[OrderStatusHistoryOut] = Field(default_factory=list)
    notifications: list[NotificationOut] = Field(default_factory=list)


# --- Actions ---
class AssignPickerRequest(BaseModel):
    picker_id: int


class PickItemRequest(BaseModel):
    picked_quantity: int = Field(..., ge=0)


class ScanPickRequest(BaseModel):
    sku: Optional[str] = None
    product_id: Optional[int] = None
    picked_quantity: int = Field(..., ge=0)


class CreateIssueRequest(BaseModel):
    issue_type: IssueType
    description: str = Field(..., min_length=5, max_length=500)

    @field_validator("description")
    @classmethod
    def validate_trimmed_len(cls, v: str) -> str:
        trimmed = v.strip()
        if len(trimmed) < 5 or len(trimmed) > 500:
            raise ValueError("Описание проблемы должно содержать от 5 до 500 символов")
        return trimmed


class ResolveIssueRequest(BaseModel):
    comment: Optional[str] = Field(default=None, max_length=500)
    retry_reserve: bool = False


class ExtendStorageRequest(BaseModel):
    reason: Optional[str] = Field(default="Продление срока хранения на 24 часа по обращению покупателя", max_length=300)


class CancelOrderRequest(BaseModel):
    reason: Optional[str] = Field(default="Отмена заказа", max_length=300)


class IssueOrderRequest(BaseModel):
    order_number: Optional[str] = None
    pickup_code: str = Field(..., min_length=6, max_length=6)

    @field_validator("pickup_code")
    @classmethod
    def validate_code(cls, v: str) -> str:
        if not re.fullmatch(r"[0-9]{6}", v):
            raise ValueError("Код выдачи должен состоять строго из 6 цифр")
        return v


# --- Pickup Screen ---
class PickupOrderItem(BaseModel):
    id: int
    order_number: str
    store_code: str
    store_name: str
    customer_name: str
    customer_phone: str
    pickup_code: str
    payment_method: PaymentMethod
    payment_status: PaymentStatus
    status: OrderStatus
    ready_at: Optional[datetime]
    storage_expires_at: Optional[datetime]
    is_extended: bool
    total_amount: Decimal
    storage_badge: str  # "Готов" | "Истекает" | "Просрочен"
    hours_left: Optional[float]


class PickupDashboardOut(BaseModel):
    ready_count: int
    expiring_24h_count: int
    issued_today_count: int
    orders: list[PickupOrderItem]


# --- Analytics OLAP ---
class AnalyticsSummaryOut(BaseModel):
    year: int
    year_revenue: Decimal
    prev_year_revenue: Decimal
    yoy_growth_pct: Optional[float]
    picked_qty_year: int
    items_count_year: int
    avg_picking_minutes: float
    total_revenue_all: Decimal
    total_items_all: int
    issued_orders_all: int
    cancelled_orders_all: int


class QuarterlyPointOut(BaseModel):
    quarter: int
    label: str
    revenue: Decimal
    picked_qty: int
    items_count: int


class TopCategoryOut(BaseModel):
    category_name: str
    revenue: Decimal
    picked_qty: int
    issue_rate_pct: float


class CubeCellOut(BaseModel):
    category_name: str
    region_name: str
    calendar_year: int
    month_number: int
    items_count: int
    picked_qty: int
    avg_picking_min: float
    revenue_rub: Decimal


class EtlRunOut(BaseModel):
    facts_loaded: int
    closed_orders_count: int
    total_revenue: Decimal

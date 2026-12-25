import enum
from datetime import datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class EmployeeRole(str, enum.Enum):
    admin = "admin"
    store_manager = "store_manager"
    picker = "picker"
    stock_specialist = "stock_specialist"


class PaymentMethod(str, enum.Enum):
    prepaid = "prepaid"
    on_pickup = "on_pickup"


class PaymentStatus(str, enum.Enum):
    pending = "pending"
    paid = "paid"
    failed = "failed"
    refunded = "refunded"


class OrderStatus(str, enum.Enum):
    registered = "registered"
    awaiting_picking = "awaiting_picking"
    requires_decision = "requires_decision"
    picking = "picking"
    ready_for_pickup = "ready_for_pickup"
    expired = "expired"
    issued = "issued"
    cancelled = "cancelled"


class ReserveStatus(str, enum.Enum):
    reserved = "reserved"
    failed = "failed"
    released = "released"
    completed = "completed"


class IssueType(str, enum.Enum):
    out_of_stock = "out_of_stock"
    stock_discrepancy = "stock_discrepancy"
    damaged = "damaged"
    mismatch = "mismatch"
    reserve_failed = "reserve_failed"


class NotificationStatus(str, enum.Enum):
    planned = "planned"
    sent = "sent"
    failed = "failed"


def _pg_enum(enum_cls: type[enum.Enum], pg_name: str) -> Enum:
    return Enum(
        enum_cls,
        name=pg_name,
        create_type=False,
        values_callable=lambda obj: [e.value for e in obj],
    )


class Store(Base):
    __tablename__ = "stores"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    store_code: Mapped[str] = mapped_column(String(20), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    address: Mapped[str] = mapped_column(String(255), nullable=False)
    city: Mapped[str] = mapped_column(String(100), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    employees: Mapped[list["Employee"]] = relationship(back_populates="store")
    orders: Mapped[list["Order"]] = relationship(back_populates="store")


class Employee(Base):
    __tablename__ = "employees"
    __table_args__ = (Index("idx_employees_store_id", "store_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    store_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("stores.id"), nullable=True)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    login: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[EmployeeRole] = mapped_column(_pg_enum(EmployeeRole, "employee_role"), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    store: Mapped[Optional["Store"]] = relationship(back_populates="employees")
    picked_orders: Mapped[list["Order"]] = relationship(back_populates="picker")
    reported_issues: Mapped[list["OrderIssue"]] = relationship(back_populates="reporter")


class Customer(Base):
    __tablename__ = "customers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    phone: Mapped[str] = mapped_column(String(20), nullable=False)
    email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    orders: Mapped[list["Order"]] = relationship(back_populates="customer")


class Product(Base):
    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint("price > 0", name="chk_product_price"),
        CheckConstraint("stock_qty >= 0", name="chk_product_stock"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sku: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    sub_category: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    stock_qty: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    order_items: Mapped[list["OrderItem"]] = relationship(back_populates="product")


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint("pickup_code ~ '^[0-9]{6}$'", name="chk_order_pickup_code"),
        CheckConstraint("total_amount >= 0", name="chk_order_total"),
        CheckConstraint("ready_at IS NULL OR ready_at >= created_at", name="chk_order_ready"),
        CheckConstraint(
            "storage_expires_at IS NULL OR ready_at IS NULL OR storage_expires_at > ready_at",
            name="chk_order_storage",
        ),
        CheckConstraint("NOT (issued_at IS NOT NULL AND cancelled_at IS NOT NULL)", name="chk_order_finish"),
        Index("idx_orders_store_id", "store_id"),
        Index("idx_orders_customer_id", "customer_id"),
        Index("idx_orders_picker_id", "picker_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    order_number: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    store_id: Mapped[int] = mapped_column(Integer, ForeignKey("stores.id"), nullable=False)
    customer_id: Mapped[int] = mapped_column(Integer, ForeignKey("customers.id"), nullable=False)
    picker_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("employees.id"), nullable=True)
    pickup_code: Mapped[str] = mapped_column(String(6), nullable=False)
    payment_method: Mapped[PaymentMethod] = mapped_column(
        _pg_enum(PaymentMethod, "payment_method_type"), nullable=False
    )
    payment_status: Mapped[PaymentStatus] = mapped_column(
        _pg_enum(PaymentStatus, "payment_status_type"), nullable=False, default=PaymentStatus.pending
    )
    status: Mapped[OrderStatus] = mapped_column(
        _pg_enum(OrderStatus, "order_status_type"), nullable=False, default=OrderStatus.registered
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())
    ready_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    storage_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    is_extended: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    issued_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    cancelled_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))

    store: Mapped["Store"] = relationship(back_populates="orders")
    customer: Mapped["Customer"] = relationship(back_populates="orders")
    picker: Mapped[Optional["Employee"]] = relationship(back_populates="picked_orders")
    items: Mapped[list["OrderItem"]] = relationship(
        back_populates="order", cascade="all, delete-orphan", order_by="OrderItem.id"
    )
    reservations: Mapped[list["Reservation"]] = relationship(
        back_populates="order", cascade="all, delete-orphan", order_by="Reservation.id.desc()"
    )
    issues: Mapped[list["OrderIssue"]] = relationship(
        back_populates="order",
        cascade="all, delete-orphan",
        order_by=lambda: (OrderIssue.created_at.desc(), OrderIssue.id.desc()),
    )
    status_history: Mapped[list["OrderStatusHistory"]] = relationship(
        back_populates="order",
        cascade="all, delete-orphan",
        order_by=lambda: (OrderStatusHistory.changed_at.asc(), OrderStatusHistory.id.asc()),
    )
    notifications: Mapped[list["Notification"]] = relationship(
        back_populates="order",
        cascade="all, delete-orphan",
        order_by=lambda: (Notification.planned_at.desc(), Notification.id.desc()),
    )


class OrderItem(Base):
    __tablename__ = "order_items"
    __table_args__ = (
        UniqueConstraint("order_id", "product_id", name="uq_order_item"),
        CheckConstraint("quantity > 0", name="chk_item_qty"),
        CheckConstraint("unit_price >= 0", name="chk_item_price"),
        CheckConstraint("picked_quantity >= 0 AND picked_quantity <= quantity", name="chk_picked_qty"),
        Index("idx_order_items_order_id", "order_id"),
        Index("idx_order_items_product_id", "product_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    order_id: Mapped[int] = mapped_column(Integer, ForeignKey("orders.id", ondelete="CASCADE"), nullable=False)
    product_id: Mapped[int] = mapped_column(Integer, ForeignKey("products.id"), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    picked_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_picked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    order: Mapped["Order"] = relationship(back_populates="items")
    product: Mapped["Product"] = relationship(back_populates="order_items")


class Reservation(Base):
    __tablename__ = "reservations"
    __table_args__ = (
        CheckConstraint("attempt_count >= 1", name="chk_reserve_attempts"),
        Index("idx_reservations_order_id", "order_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    order_id: Mapped[int] = mapped_column(Integer, ForeignKey("orders.id", ondelete="CASCADE"), nullable=False)
    external_reserve_id: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    status: Mapped[ReserveStatus] = mapped_column(_pg_enum(ReserveStatus, "reserve_status_type"), nullable=False)
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())

    order: Mapped["Order"] = relationship(back_populates="reservations")


class OrderIssue(Base):
    __tablename__ = "order_issues"
    __table_args__ = (
        CheckConstraint("resolved_at IS NULL OR resolved_at >= created_at", name="chk_issue_dates"),
        Index("idx_order_issues_order_id", "order_id"),
        Index("idx_order_issues_reported_by", "reported_by"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    order_id: Mapped[int] = mapped_column(Integer, ForeignKey("orders.id", ondelete="CASCADE"), nullable=False)
    reported_by: Mapped[int] = mapped_column(Integer, ForeignKey("employees.id"), nullable=False)
    issue_type: Mapped[IssueType] = mapped_column(_pg_enum(IssueType, "issue_type_enum"), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    is_resolved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    order: Mapped["Order"] = relationship(back_populates="issues")
    reporter: Mapped["Employee"] = relationship(back_populates="reported_issues")


class OrderStatusHistory(Base):
    __tablename__ = "order_status_history"
    __table_args__ = (Index("idx_status_history_order_id", "order_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    order_id: Mapped[int] = mapped_column(Integer, ForeignKey("orders.id", ondelete="CASCADE"), nullable=False)
    old_status: Mapped[Optional[OrderStatus]] = mapped_column(
        _pg_enum(OrderStatus, "order_status_type"), nullable=True
    )
    new_status: Mapped[OrderStatus] = mapped_column(_pg_enum(OrderStatus, "order_status_type"), nullable=False)
    changed_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())
    comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    order: Mapped["Order"] = relationship(back_populates="status_history")


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (Index("idx_notifications_order_id", "order_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    order_id: Mapped[int] = mapped_column(Integer, ForeignKey("orders.id", ondelete="CASCADE"), nullable=False)
    notification_type: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[NotificationStatus] = mapped_column(
        _pg_enum(NotificationStatus, "notification_status_type"),
        nullable=False,
        default=NotificationStatus.planned,
    )
    planned_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    order: Mapped["Order"] = relationship(back_populates="notifications")

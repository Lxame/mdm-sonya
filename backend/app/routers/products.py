from collections import defaultdict
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import get_current_employee, require_roles
from app.database import get_db
from app.models import Employee, EmployeeRole, Product
from app.schemas import CategoryTreeNode, ProductCreate, ProductOut, ProductStockUpdate

router = APIRouter(prefix="/api/products", tags=["Каталог товаров"])


@router.get("", response_model=list[ProductOut])
def list_products(
    category: str | None = Query(default=None),
    sub_category: str | None = Query(default=None),
    search: str | None = Query(default=None),
    db: Session = Depends(get_db),
    _: Employee = Depends(get_current_employee),
):
    q = db.query(Product)
    if category:
        q = q.filter(Product.category == category)
    if sub_category:
        q = q.filter(Product.sub_category == sub_category)
    if search:
        pattern = f"%{search.strip()}%"
        q = q.filter(or_(Product.sku.ilike(pattern), Product.name.ilike(pattern)))
    return q.order_by(Product.id.asc()).all()


@router.get("/categories", response_model=CategoryTreeNode)
def get_category_tree(
    db: Session = Depends(get_db),
    _: Employee = Depends(get_current_employee),
):
    """Иерархическое дерево категорий каталога «Детский мир» (ЛР5)."""
    products = db.query(Product).order_by(Product.category, Product.sub_category).all()
    tree: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for p in products:
        sub = p.sub_category.strip() if p.sub_category else p.category
        tree[p.category][sub] += 1

    cat_nodes: list[CategoryTreeNode] = []
    for cat_name in sorted(tree.keys()):
        subs = tree[cat_name]
        sub_nodes = [
            CategoryTreeNode(name=sub_name, level=3, product_count=cnt, children=[])
            for sub_name, cnt in sorted(subs.items())
        ]
        cat_nodes.append(
            CategoryTreeNode(
                name=cat_name,
                level=2,
                product_count=sum(subs.values()),
                children=sub_nodes,
            )
        )

    return CategoryTreeNode(
        name="Все товары «Детский мир»",
        level=1,
        product_count=len(products),
        children=cat_nodes,
    )


@router.post("", response_model=ProductOut, status_code=status.HTTP_201_CREATED)
def create_product(
    payload: ProductCreate,
    db: Session = Depends(get_db),
    _: Employee = Depends(
        require_roles(EmployeeRole.admin, EmployeeRole.store_manager, EmployeeRole.stock_specialist)
    ),
):
    if db.query(Product).filter(Product.sku == payload.sku).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Товар с артикулом '{payload.sku}' уже существует",
        )
    prod = Product(
        sku=payload.sku,
        name=payload.name,
        category=payload.category,
        sub_category=payload.sub_category or payload.category,
        price=payload.price,
        stock_qty=payload.stock_qty,
    )
    db.add(prod)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Артикул (SKU) уже существует")
    db.refresh(prod)
    return prod


@router.patch("/{product_id}/stock", response_model=ProductOut)
def update_product_stock(
    product_id: int,
    payload: ProductStockUpdate,
    db: Session = Depends(get_db),
    _: Employee = Depends(
        require_roles(EmployeeRole.admin, EmployeeRole.store_manager, EmployeeRole.stock_specialist)
    ),
):
    prod = db.query(Product).filter(Product.id == product_id).first()
    if not prod:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Товар не найден")
    prod.stock_qty = payload.stock_qty
    db.commit()
    db.refresh(prod)
    return prod

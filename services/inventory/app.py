"""Serviço de produtos/estoque. Operações de reserva são idempotentes por sale_id."""
import os
from contextlib import asynccontextmanager
from decimal import Decimal
from uuid import UUID, uuid4

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, ConfigDict
from sqlalchemy import create_engine, String, Integer, Numeric, ForeignKey, select, update
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

DB = os.getenv("DATABASE_URL_INVENTORY", "sqlite:///./inventory.db")
engine = create_engine(DB, connect_args={"check_same_thread": False} if DB.startswith("sqlite") else {}, pool_pre_ping=True)
SessionLocal = sessionmaker(engine, expire_on_commit=False)

class Base(DeclarativeBase):
    pass

class Product(Base):
    __tablename__ = "products"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    stock: Mapped[int] = mapped_column(Integer, nullable=False)
    min_stock: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    active: Mapped[bool] = mapped_column(default=True)

class Reservation(Base):
    __tablename__ = "reservations"
    sale_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    state: Mapped[str] = mapped_column(String(20), nullable=False)

class ReservationItem(Base):
    __tablename__ = "reservation_items"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    sale_id: Mapped[str] = mapped_column(String(36), ForeignKey("reservations.sale_id"))
    product_id: Mapped[str] = mapped_column(String(36), ForeignKey("products.id"))
    quantity: Mapped[int] = mapped_column(Integer)

class ProductIn(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    price: Decimal = Field(ge=0, max_digits=10, decimal_places=2)
    stock: int = Field(ge=0)
    min_stock: int = Field(default=5, ge=0)

class ProductOut(ProductIn):
    model_config = ConfigDict(from_attributes=True)
    id: str
    active: bool

class ReserveItem(BaseModel):
    product_id: UUID
    quantity: int = Field(gt=0)

class ReserveRequest(BaseModel):
    sale_id: UUID
    items: list[ReserveItem] = Field(min_length=1)

@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)
    yield

app = FastAPI(title="Produtos e Estoque", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        origin.strip()
        for origin in os.getenv("FRONTEND_ORIGIN", "").split(",")
        if origin.strip()
    ],
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type"],
)

@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/products", response_model=ProductOut, status_code=201)
def create_product(payload: ProductIn):
    with SessionLocal.begin() as db:
        product = Product(id=str(uuid4()), name=payload.name.strip(), price=payload.price,
                          stock=payload.stock, min_stock=payload.min_stock, active=True)
        db.add(product)
        db.flush()
        return product

@app.get("/products", response_model=list[ProductOut])
def list_products(limit: int = 20, offset: int = 0):
    if limit < 1 or limit > 100 or offset < 0:
        raise HTTPException(422, "Paginação inválida")
    with SessionLocal() as db:
        return db.scalars(select(Product).where(Product.active.is_(True)).order_by(Product.name).limit(limit).offset(offset)).all()

@app.get("/products/{product_id}", response_model=ProductOut)
def get_product(product_id: UUID):
    with SessionLocal() as db:
        product = db.get(Product, str(product_id))
        if product is None or not product.active:
            raise HTTPException(404, "Produto não encontrado")
        return product

@app.post("/reservations")
def reserve(payload: ReserveRequest):
    sale_id = str(payload.sale_id)
    # Sem transação distribuída: reservar reduz estoque atomicamente no banco do estoque.
    with SessionLocal.begin() as db:
        existing = db.get(Reservation, sale_id)
        if existing:
            if existing.state in {"reserved", "confirmed"}:
                return {"status": existing.state, "sale_id": sale_id}
            raise HTTPException(409, "Reserva cancelada")
        # Um produto por linha evita reservas com quantidades duplicadas no mesmo pedido.
        ids = [str(i.product_id) for i in payload.items]
        if len(ids) != len(set(ids)):
            raise HTTPException(422, "Produto duplicado na venda")
        for item in sorted(payload.items, key=lambda x: str(x.product_id)):
            updated = db.execute(update(Product).where(Product.id == str(item.product_id), Product.active.is_(True), Product.stock >= item.quantity).values(stock=Product.stock - item.quantity))
            if updated.rowcount != 1:
                raise HTTPException(409, "Estoque insuficiente ou produto indisponível")
        db.add(Reservation(sale_id=sale_id, state="reserved"))
        for item in payload.items:
            db.add(ReservationItem(id=str(uuid4()), sale_id=sale_id, product_id=str(item.product_id), quantity=item.quantity))
    return {"status": "reserved", "sale_id": sale_id}

@app.post("/reservations/{sale_id}/confirm")
def confirm(sale_id: UUID):
    with SessionLocal.begin() as db:
        r = db.get(Reservation, str(sale_id))
        if r is None or r.state == "cancelled":
            raise HTTPException(404, "Reserva não disponível")
        r.state = "confirmed"
    return {"status": "confirmed"}

@app.post("/reservations/{sale_id}/cancel")
def cancel(sale_id: UUID):
    with SessionLocal.begin() as db:
        r = db.get(Reservation, str(sale_id))
        if r is None:
            raise HTTPException(404, "Reserva não encontrada")
        if r.state == "confirmed":
            raise HTTPException(409, "Reserva já confirmada")
        if r.state == "reserved":
            rows = db.scalars(select(ReservationItem).where(ReservationItem.sale_id == str(sale_id))).all()
            for row in rows:
                db.execute(update(Product).where(Product.id == row.product_id).values(stock=Product.stock + row.quantity))
            r.state = "cancelled"
    return {"status": "cancelled"}

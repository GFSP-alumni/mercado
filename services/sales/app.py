"""Serviço de vendas: registro de itens e integração síncrona com estoque."""
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID, uuid4

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, String, ForeignKey, Numeric, DateTime, Integer, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

DB = os.getenv("DATABASE_URL_SALES", "sqlite:///./sales.db")
INVENTORY_URL = os.getenv("INVENTORY_URL", "http://localhost:8002")
engine = create_engine(DB, connect_args={"check_same_thread": False} if DB.startswith("sqlite") else {}, pool_pre_ping=True)
SessionLocal = sessionmaker(engine, expire_on_commit=False)

class Base(DeclarativeBase):
    pass

class Sale(Base):
    __tablename__ = "sales"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    total: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=0)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")

class SaleItem(Base):
    __tablename__ = "sale_items"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    sale_id: Mapped[str] = mapped_column(String(36), ForeignKey("sales.id"), nullable=False)
    product_id: Mapped[str] = mapped_column(String(36), nullable=False)
    name: Mapped[str] = mapped_column(String(150))
    quantity: Mapped[int] = mapped_column(Integer)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    subtotal: Mapped[Decimal] = mapped_column(Numeric(10, 2))

class SaleItemIn(BaseModel):
    product_id: UUID
    quantity: int = Field(gt=0)

class SaleIn(BaseModel):
    items: list[SaleItemIn] = Field(min_length=1)

@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)
    yield

app = FastAPI(title="Vendas", lifespan=lifespan)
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

@app.post("/sales", status_code=201)
async def create_sale(payload: SaleIn):
    ids = [str(item.product_id) for item in payload.items]
    if len(ids) != len(set(ids)):
        raise HTTPException(422, "Produto repetido: agrupe as quantidades")
    lines = []
    try:
        async with httpx.AsyncClient(timeout=8) as client:
            for item in payload.items:
                response = await client.get(f"{INVENTORY_URL}/products/{item.product_id}")
                if response.status_code != 200:
                    raise HTTPException(400, "Produto não disponível")
                product = response.json()
                if product["stock"] < item.quantity:
                    raise HTTPException(409, f"Estoque insuficiente para {product['name']}")
                price = Decimal(product["price"])
                lines.append({"product_id": str(item.product_id), "name": product["name"],
                              "quantity": item.quantity, "unit_price": price,
                              "subtotal": price * item.quantity})
    except httpx.RequestError:
        raise HTTPException(503, "Serviço de estoque indisponível")

    sale_id = str(uuid4())
    total = sum((x["subtotal"] for x in lines), Decimal("0.00"))
    with SessionLocal.begin() as db:
        db.add(Sale(id=sale_id, created_at=datetime.now(timezone.utc), status="pending", total=total))
        for x in lines:
            db.add(SaleItem(id=str(uuid4()), sale_id=sale_id, **x))

    try:
        async with httpx.AsyncClient(timeout=8) as client:
            reserved = await client.post(f"{INVENTORY_URL}/reservations", json={
                "sale_id": sale_id,
                "items": [{"product_id": x["product_id"], "quantity": x["quantity"]} for x in lines]
            })
            if reserved.status_code != 200:
                with SessionLocal.begin() as db:
                    db.get(Sale, sale_id).status = "cancelled"
                raise HTTPException(409 if reserved.status_code == 409 else 503, "Não foi possível reservar o estoque")
            confirmed = await client.post(f"{INVENTORY_URL}/reservations/{sale_id}/confirm")
            if confirmed.status_code != 200:
                # Não anunciar sucesso: a reserva ainda pode estar pendente.
                raise HTTPException(503, f"Venda {sale_id} pendente de confirmação")
    except httpx.RequestError:
        # Possível reserva no estoque após timeout: requer reconciliação manual.
        raise HTTPException(503, f"Venda {sale_id} pendente: verifique antes de tentar novamente")

    with SessionLocal.begin() as db:
        db.get(Sale, sale_id).status = "completed"
    return {"id": sale_id, "status": "completed", "total": str(total), "items": [
        {**x, "unit_price": str(x["unit_price"]), "subtotal": str(x["subtotal"])} for x in lines
    ]}

@app.get("/sales/{sale_id}")
def get_sale(sale_id: UUID):
    with SessionLocal() as db:
        sale = db.get(Sale, str(sale_id))
        if not sale:
            raise HTTPException(404, "Venda não encontrada")
        items = db.scalars(select(SaleItem).where(SaleItem.sale_id == str(sale_id))).all()
        return {"id": sale.id, "status": sale.status, "total": str(sale.total),
                "items": [{"product_id": i.product_id, "name": i.name, "quantity": i.quantity,
                           "unit_price": str(i.unit_price), "subtotal": str(i.subtotal)} for i in items]}

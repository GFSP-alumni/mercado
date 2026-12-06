"""Testes de integração entre Vendas e Estoque sem Docker.

Cada teste utiliza bancos SQLite temporários e encaminha as requisições HTTP
internas ao app FastAPI de estoque por um transporte ASGI do HTTPX.
"""
import importlib
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def clients(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL_INVENTORY", f"sqlite:///{tmp_path}/inventory.db")
    monkeypatch.setenv("DATABASE_URL_SALES", f"sqlite:///{tmp_path}/sales.db")
    monkeypatch.setenv("INVENTORY_URL", "http://inventory-test")

    from inventory import app as inventory_module
    from sales import app as sales_module

    importlib.reload(inventory_module)
    importlib.reload(sales_module)

    # Em vez de chamar a rede, encaminha as chamadas feitas pelo serviço de
    # Vendas diretamente para o app ASGI de Estoque, exercitando as duas APIs.
    original_async_client = httpx.AsyncClient

    def in_process_async_client(*args, **kwargs):
        kwargs["transport"] = httpx.ASGITransport(app=inventory_module.app)
        return original_async_client(*args, **kwargs)

    monkeypatch.setattr(sales_module.httpx, "AsyncClient", in_process_async_client)

    with TestClient(inventory_module.app) as inventory_client:
        with TestClient(sales_module.app) as sales_client:
            yield inventory_client, sales_client


def create_product(client, *, name="Arroz 5 kg", price="25.00", stock=10):
    response = client.post("/products", json={
        "name": name, "price": price, "stock": stock, "min_stock": 5,
    })
    assert response.status_code == 201, response.text
    return response.json()


def test_venda_confirma_baixa_e_preserva_itens(clients):
    inventory, sales = clients
    rice = create_product(inventory, stock=10)
    oil = create_product(inventory, name="Óleo 900 ml", price="7.50", stock=6)

    response = sales.post("/sales", json={"items": [
        {"product_id": rice["id"], "quantity": 2},
        {"product_id": oil["id"], "quantity": 1},
    ]})
    assert response.status_code == 201, response.text
    result = response.json()
    assert result["status"] == "completed"
    assert result["total"] == "57.50"
    assert len(result["items"]) == 2
    assert inventory.get(f"/products/{rice['id']}").json()["stock"] == 8
    assert inventory.get(f"/products/{oil['id']}").json()["stock"] == 5

    detail = sales.get(f"/sales/{result['id']}")
    assert detail.status_code == 200
    assert detail.json()["status"] == "completed"
    assert len(detail.json()["items"]) == 2


def test_estoque_insuficiente_nao_cria_venda(clients):
    inventory, sales = clients
    product = create_product(inventory, stock=2)

    response = sales.post("/sales", json={"items": [
        {"product_id": product["id"], "quantity": 3},
    ]})
    assert response.status_code == 409
    assert inventory.get(f"/products/{product['id']}").json()["stock"] == 2


def test_produto_repetido_e_rejeitado_sem_baixa(clients):
    inventory, sales = clients
    product = create_product(inventory, stock=10)

    response = sales.post("/sales", json={"items": [
        {"product_id": product["id"], "quantity": 2},
        {"product_id": product["id"], "quantity": 3},
    ]})
    assert response.status_code == 422
    assert inventory.get(f"/products/{product['id']}").json()["stock"] == 10


def test_entrada_invalida_rejeitada_pelo_servidor(clients):
    _, sales = clients
    response = sales.post("/sales", json={"items": [
        {"product_id": str(uuid4()), "quantity": 0},
    ]})
    assert response.status_code == 422
    assert sales.post("/sales", json={"items": []}).status_code == 422


def test_produto_inexistente_nao_e_vendido(clients):
    _, sales = clients
    response = sales.post("/sales", json={"items": [
        {"product_id": str(uuid4()), "quantity": 1},
    ]})
    assert response.status_code == 400


def test_consulta_venda_inexistente_retorna_404(clients):
    _, sales = clients
    assert sales.get(f"/sales/{uuid4()}").status_code == 404

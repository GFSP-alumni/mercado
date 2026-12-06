"""Testes isolados de estoque com banco temporário SQLite (sem Docker)."""
import importlib
import os
import sys
from uuid import uuid4

from fastapi.testclient import TestClient


def test_reserva_reduz_estoque_e_impede_saldo_negativo(tmp_path, monkeypatch):
    monkeypatch.setenv('DATABASE_URL_INVENTORY', f'sqlite:///{tmp_path}/inventory_test.db')
    from inventory import app as inventory_module
    importlib.reload(inventory_module)
    with TestClient(inventory_module.app) as client:
        response = client.post('/products', json={'name': 'Arroz 5 kg', 'price': '25.00', 'stock': 10, 'min_stock': 5})
        assert response.status_code == 201, response.text
        product = response.json()
        sale_id = str(uuid4())
        reservation = {'sale_id': sale_id, 'items': [{'product_id': product['id'], 'quantity': 3}]}
        assert client.post('/reservations', json=reservation).status_code == 200
        assert client.post('/reservations', json=reservation).status_code == 200  # idempotência
        assert client.get(f"/products/{product['id']}").json()['stock'] == 7
        rejected = client.post('/reservations', json={'sale_id': str(uuid4()), 'items': [{'product_id': product['id'], 'quantity': 8}]})
        assert rejected.status_code == 409
        assert client.get(f"/products/{product['id']}").json()['stock'] == 7
        assert client.post(f'/reservations/{sale_id}/confirm').json()['status'] == 'confirmed'
        assert client.post(f'/reservations/{sale_id}/cancel').status_code == 409


def test_cancelar_reserva_devolve_estoque(tmp_path, monkeypatch):
    monkeypatch.setenv('DATABASE_URL_INVENTORY', f'sqlite:///{tmp_path}/inventory_cancel.db')
    from inventory import app as inventory_module
    importlib.reload(inventory_module)
    with TestClient(inventory_module.app) as client:
        product = client.post('/products', json={'name':'Feijão','price':'8.00','stock':5}).json()
        sid = str(uuid4())
        payload = {'sale_id':sid,'items':[{'product_id':product['id'],'quantity':2}]}
        assert client.post('/reservations', json=payload).status_code == 200
        assert client.post(f'/reservations/{sid}/cancel').status_code == 200
        assert client.post(f'/reservations/{sid}/cancel').status_code == 200
        assert client.get(f"/products/{product['id']}").json()['stock'] == 5


def test_dados_invalidos_sao_rejeitados(tmp_path, monkeypatch):
    monkeypatch.setenv('DATABASE_URL_INVENTORY', f'sqlite:///{tmp_path}/inventory_invalid.db')
    from inventory import app as inventory_module
    importlib.reload(inventory_module)
    with TestClient(inventory_module.app) as client:
        response = client.post('/products', json={'name':'Invalido','price':-1,'stock':-3})
        assert response.status_code == 422

def test_reserva_com_produto_duplicado_e_rejeitada(
    tmp_path, monkeypatch
):
    monkeypatch.setenv(
        'DATABASE_URL_INVENTORY',
        f'sqlite:///{tmp_path}/inventory_duplicate.db'
    )

    from inventory import app as inventory_module
    importlib.reload(inventory_module)

    with TestClient(inventory_module.app) as client:

        response = client.post('/products', json={
            'name': 'Arroz 5 kg',
            'price': '25.00',
            'stock': 10,
            'min_stock': 5
        })

        assert response.status_code == 201
        product = response.json()

        reservation = {
            'sale_id': str(uuid4()),
            'items': [
                {
                    'product_id': product['id'],
                    'quantity': 2
                },
                {
                    'product_id': product['id'],
                    'quantity': 3
                }
            ]
        }

        response = client.post(
            '/reservations',
            json=reservation
        )

        # O mesmo produto não pode aparecer duas vezes.
        assert response.status_code == 422
        assert response.json()['detail'] == (
            'Produto duplicado na venda'
        )

        # A tentativa rejeitada não pode alterar o estoque.
        stock_response = client.get(
            f"/products/{product['id']}"
        )

        assert stock_response.status_code == 200
        assert stock_response.json()['stock'] == 10
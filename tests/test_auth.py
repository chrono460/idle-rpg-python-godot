import os
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app import auth

# Use dummy credentials for testing
os.environ["ADMIN_USERNAME"] = "testadmin"
os.environ["ADMIN_PASSWORD"] = "testpassword"

@pytest.fixture
def mock_admin_creds(monkeypatch):
    monkeypatch.setattr(auth, "ADMIN_USERNAME", "testadmin")
    monkeypatch.setattr(auth, "ADMIN_PASSWORD", "testpassword")

def test_admin_items_no_auth():
    with TestClient(app) as client:
        response = client.get("/admin/items")
        assert response.status_code == 401
        assert response.headers["WWW-Authenticate"] == "Basic"

def test_admin_items_wrong_auth(mock_admin_creds):
    with TestClient(app) as client:
        response = client.get("/admin/items", auth=("wrong", "wrong"))
        assert response.status_code == 401

def test_admin_items_correct_auth(mock_admin_creds):
    with TestClient(app) as client:
        response = client.get("/admin/items", auth=("testadmin", "testpassword"))
        assert response.status_code == 200
        assert "items" in response.json()

def test_admin_auctions_no_auth():
    with TestClient(app) as client:
        response = client.get("/admin/auctions")
        assert response.status_code == 401

def test_admin_auctions_correct_auth(mock_admin_creds):
    with TestClient(app) as client:
        # We need to make sure the table exists, which the lifespan handles.
        # But `get_all_active_listings` queries it.
        response = client.get("/admin/auctions", auth=("testadmin", "testpassword"))
        assert response.status_code == 200
        assert "listings" in response.json()

def test_create_admin_auction_no_auth():
    with TestClient(app) as client:
        payload = {
            "item_id": "sword_01",
            "price": 100
        }
        response = client.post("/admin/auction/create", json=payload)
        assert response.status_code == 401

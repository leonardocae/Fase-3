import pytest
from fastapi.testclient import TestClient
from datetime import datetime, timedelta
import os
import sys

# Adicionar diretório pai ao path para importar a aplicação
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.main import app, create_access_token

# Cliente de teste
client = TestClient(app)

# Token de teste
def get_test_token():
    access_token_expires = timedelta(minutes=30)
    access_token = create_access_token(
        data={"sub": "admin"}, expires_delta=access_token_expires
    )
    return access_token

# Testes
def test_healthcheck():
    response = client.get("/healthz")
    assert response.status_code == 200
    assert "status" in response.json()
    assert response.json()["status"] == "ok"

def test_login():
    response = client.post(
        "/token",
        data={"username": "admin", "password": "password"}
    )
    assert response.status_code == 200
    assert "access_token" in response.json()
    assert "token_type" in response.json()
    assert response.json()["token_type"] == "bearer"

def test_login_wrong_credentials():
    response = client.post(
        "/token",
        data={"username": "admin", "password": "wrong_password"}
    )
    assert response.status_code == 401

def test_ingest_run():
    token = get_test_token()
    headers = {"Authorization": f"Bearer {token}"}
    
    response = client.post(
        "/ingest/run",
        json={"date": datetime.now().strftime("%Y-%m-%d")},
        headers=headers
    )
    
    assert response.status_code == 200
    assert "job_id" in response.json()
    assert "status" in response.json()
    assert response.json()["status"] == "running"

def test_ingest_status():
    # Primeiro criar um job
    token = get_test_token()
    headers = {"Authorization": f"Bearer {token}"}
    
    ingest_response = client.post(
        "/ingest/run",
        json={"date": datetime.now().strftime("%Y-%m-%d")},
        headers=headers
    )
    
    job_id = ingest_response.json()["job_id"]
    
    # Agora verificar o status
    status_response = client.get(
        f"/ingest/status/{job_id}",
        headers=headers
    )
    
    assert status_response.status_code == 200
    assert "job_id" in status_response.json()
    assert status_response.json()["job_id"] == job_id

def test_predict():
    token = get_test_token()
    headers = {"Authorization": f"Bearer {token}"}
    
    response = client.post(
        "/predict",
        json={
            "ticker": "PETR4",
            "as_of_date": datetime.now().strftime("%Y-%m-%d"),
            "features": {
                "open": 10.5,
                "high": 11.2,
                "low": 10.1,
                "close": 10.8,
                "volume": 2000000
            }
        },
        headers=headers
    )
    
    assert response.status_code == 200
    assert "ticker" in response.json()
    assert "prediction" in response.json()
    assert "model_version" in response.json()

def test_unauthorized_access():
    # Tentar acessar endpoint protegido sem token
    response = client.post(
        "/ingest/run",
        json={"date": datetime.now().strftime("%Y-%m-%d")}
    )
    
    assert response.status_code == 401
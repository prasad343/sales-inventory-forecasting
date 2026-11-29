from fastapi.testclient import TestClient
import uuid
def signed(app):
    c=TestClient(app);assert c.get("/api/auth/me").status_code==401;assert c.post("/api/auth/register",json={"email":uuid.uuid4().hex+"@example.test","password":"demo-password"}).status_code==200;return c
from app import app
from model import train,forecast
def test_forecast_and_holdout():
    b=train(save=False);sku=next(iter(b['models']));r=forecast(b,sku,15,0,7);assert len(r['forecast'])==15;assert all(x['units']>=0 for x in r['forecast']);assert r['reorder_now'];assert len(r['report']['holdout_actual'])==30
def test_api():
    c=signed(app);assert c.get('/').status_code==200;sku=c.get('/api/products').json()['products'][0];assert c.post('/api/forecast',json={'sku':sku}).status_code==200;assert c.post('/api/forecast',json={'sku':'bad'}).status_code==404;assert c.post('/api/forecast',json={'sku':sku,'days':0}).status_code==422

from fastapi.testclient import TestClient
from app import app
import uuid

def register(c):
    email=uuid.uuid4().hex+'@example.test';password='test-password-123';assert c.post('/api/auth/register',json={'email':email,'password':password}).status_code==200;return email,password

def test_sessions_and_reports():
    a=TestClient(app);b=TestClient(app);assert a.get('/api/workspace/history').status_code==401
    email,password=register(a);register(b);assert a.get('/api/auth/me').json()['email']==email
    assert a.get('/api/workspace/report.csv').status_code==200
    assert a.post('/api/auth/logout').status_code==200;assert a.get('/api/auth/me').status_code==401
    assert a.post('/api/auth/login',json={'email':email,'password':'wrong-pass'}).status_code==401
    assert a.post('/api/auth/login',json={'email':email,'password':password}).status_code==200
    assert a.get('/api/workspace/history').json()['rows']==[]
    assert b.get('/api/workspace/history').json()['rows']==[]

def test_data_and_assistant():
    c=TestClient(app);register(c);r=c.get('/api/workspace/records').json();assert r['total']>25;assert len(r['rows'])==25
    assert c.get('/api/workspace/records',params={'q':'not-a-real-record-zzz'}).json()['total']==0
    r=c.post('/api/workspace/assistant',json={'question':'Explain model performance'});assert r.status_code==200;assert r.json()['answer'];assert 'rule-based' in r.json()['mode']

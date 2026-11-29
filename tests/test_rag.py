import os, uuid
from fastapi.testclient import TestClient
from app import app
import rag
from evaluate_rag import evaluate, CASES, DOMAIN
from pathlib import Path

def signed():
    c=TestClient(app);assert c.post('/api/auth/register',json={'email':uuid.uuid4().hex+'@example.test','password':'test-password-123'}).status_code==200;return c

def test_rag_local_and_abstention():
    c=signed();url='/api/ask' if DOMAIN=='document' else '/api/workspace/assistant'
    response=c.post(url,json={'question':CASES[0][0]}).json();assert CASES[0][1].lower() in response['answer'].lower();assert rag.valid_citations(response['answer'],response['sources'])
    assert c.post(url,json={'question':'quasar neutrino astrophysics'}).json()['mode']=='abstention'
    assert c.get('/api/workspace/rag-evaluation').json()['hit_at_4']>=.75

def test_mock_generation_and_citation_fallback(monkeypatch):
    c=signed();url='/api/ask' if DOMAIN=='document' else '/api/workspace/assistant'
    monkeypatch.setenv('GEMINI_API_KEY','fake-test-key')
    class MockResponse:
        def raise_for_status(self):pass
        def json(self):return {'candidates':[{'content':{'parts':[{'text':self.text}]}}]}
    mock=MockResponse();mock.text='Mock generated answer [1]'
    def post(url,**kwargs):
        assert kwargs['headers']['x-goog-api-key']=='fake-test-key';assert 'Evidence JSON:' in kwargs['json']['contents'][0]['parts'][0]['text'];return mock
    monkeypatch.setattr(rag.httpx,'post',post)
    r=c.post(url,json={'question':CASES[0][0],'use_llm':True}).json();assert r['mode'].startswith('Gemini RAG');assert r['answer']==mock.text
    mock.text='Unverifiable [999]';r=c.post(url,json={'question':CASES[0][0],'use_llm':True}).json();assert 'fallback' in r['mode'];assert '[999]' not in r['answer']

def test_benchmark():
    r=evaluate();assert r['hit_at_4']>=.75;assert r['citation_ids_valid']>=.75;assert r['generated_answers']==0

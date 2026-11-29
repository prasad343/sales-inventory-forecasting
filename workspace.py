import csv, io, json, os, secrets, hashlib, hmac, sqlite3, time, re
from pathlib import Path
from contextlib import contextmanager
from fastapi import Request, HTTPException
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field
import httpx
from rag import domain_retriever, answer as rag_answer
BASE=Path(__file__).parent
DB=Path(os.getenv('WORKSPACE_DB',str(BASE/'workspace.sqlite3')))
@contextmanager
def db():
    DB.parent.mkdir(parents=True,exist_ok=True)
    c=sqlite3.connect(DB,timeout=15);c.row_factory=sqlite3.Row
    try:
        c.executescript("""CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,email TEXT UNIQUE NOT NULL,salt TEXT NOT NULL,password TEXT NOT NULL);CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,user_id INTEGER NOT NULL,expires INTEGER NOT NULL);CREATE TABLE IF NOT EXISTS activity(id INTEGER PRIMARY KEY,user_id INTEGER NOT NULL,kind TEXT NOT NULL,details TEXT NOT NULL,created TEXT DEFAULT CURRENT_TIMESTAMP);CREATE TABLE IF NOT EXISTS uploads(user_id INTEGER NOT NULL,name TEXT NOT NULL,content BLOB NOT NULL,PRIMARY KEY(user_id,name));""")
        yield c;c.commit()
    finally:c.close()
def hashed(password,salt):return hashlib.pbkdf2_hmac('sha256',password.encode(),bytes.fromhex(salt),310000).hex()
def token_hash(t):return hashlib.sha256(t.encode()).hexdigest()
def current(request):return request.state.user['id']
def log(request,kind,details):
    with db() as c:c.execute('INSERT INTO activity(user_id,kind,details) VALUES(?,?,?)',(current(request),kind,json.dumps(details,default=str)))
def upload_rows(uid):
    with db() as c:return [(r['name'],r['content']) for r in c.execute('SELECT name,content FROM uploads WHERE user_id=?',(uid,))]
def save_upload(uid,name,content):
    with db() as c:c.execute('INSERT OR REPLACE INTO uploads VALUES(?,?,?)',(uid,name,content))
def reset_uploads(uid):
    with db() as c:c.execute('DELETE FROM uploads WHERE user_id=?',(uid,))
class Credentials(BaseModel):
    email:str=Field(min_length=5,max_length=254);password:str=Field(min_length=8,max_length=128)
class Ask(BaseModel):
    question:str=Field(min_length=3,max_length=2000);use_llm:bool=False

def install(app,domain):
    @app.middleware('http')
    async def protect(request,call_next):
        path=request.url.path
        if request.method not in ('GET','HEAD','OPTIONS'):
            origin=request.headers.get('origin')
            if origin and origin.rstrip('/')!=str(request.base_url).rstrip('/'):
                return JSONResponse({'detail':'Cross-origin requests blocked'},403)
        if path.startswith('/api/') and path not in ('/api/auth/login','/api/auth/register'):
            token=request.cookies.get('workspace_session','')
            with db() as c:
                row=c.execute('SELECT u.id,u.email FROM users u JOIN sessions s ON s.user_id=u.id WHERE s.token=? AND s.expires>?',(token_hash(token),int(time.time()))).fetchone()
            if not row:return JSONResponse({'detail':'Sign in to continue'},401)
            request.state.user=dict(row)
        return await call_next(request)
    def session(uid,email):
        token=secrets.token_urlsafe(32)
        with db() as c:
            c.execute('DELETE FROM sessions WHERE expires<=?',(int(time.time()),));c.execute('INSERT INTO sessions VALUES(?,?,?)',(token_hash(token),uid,int(time.time())+86400))
        r=JSONResponse({'email':email});r.set_cookie('workspace_session',token,httponly=True,samesite='strict',secure=os.getenv('SECURE_COOKIE')=='1',max_age=86400);return r
    @app.post('/api/auth/register')
    def register(v:Credentials):
        email=v.email.strip().lower()
        if not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+',email):raise HTTPException(422,'Enter a valid email')
        salt=secrets.token_hex(16)
        try:
            with db() as c:uid=c.execute('INSERT INTO users(email,salt,password) VALUES(?,?,?)',(email,salt,hashed(v.password,salt))).lastrowid
        except sqlite3.IntegrityError:raise HTTPException(409,'Account already exists')
        return session(uid,email)
    @app.post('/api/auth/login')
    def login(v:Credentials):
        email=v.email.strip().lower()
        with db() as c:r=c.execute('SELECT * FROM users WHERE email=?',(email,)).fetchone()
        if not r or not hmac.compare_digest(r['password'],hashed(v.password,r['salt'])):raise HTTPException(401,'Invalid email or password')
        return session(r['id'],email)
    @app.get('/api/auth/me')
    def me(request:Request):return {'email':request.state.user['email']}
    @app.post('/api/auth/logout')
    def logout(request:Request):
        with db() as c:c.execute('DELETE FROM sessions WHERE token=?',(token_hash(request.cookies.get('workspace_session','')),))
        r=JSONResponse({'status':'ok'});r.delete_cookie('workspace_session');return r
    def events(uid):
        with db() as c:return [dict(r) for r in c.execute('SELECT kind,details,created FROM activity WHERE user_id=? ORDER BY id DESC LIMIT 200',(uid,))]
    @app.get('/api/workspace/history')
    def history(request:Request):return {'rows':events(current(request))}
    @app.get('/api/workspace/report.csv')
    def report(request:Request):
        f=io.StringIO();w=csv.writer(f);w.writerow(['Action','Details','UTC timestamp']);w.writerows([[r['kind'],r['details'],r['created']] for r in events(current(request))]);return Response(f.getvalue(),media_type='text/csv',headers={'Content-Disposition':'attachment; filename=activity-report.csv'})
    @app.get('/api/workspace/config')
    def config():return {'llm_configured':bool(os.getenv('GEMINI_API_KEY')),'domain':domain,'retrieval':'LangChain FAISS / MiniLM' if os.getenv('SEMANTIC_SEARCH')=='1' else 'TF-IDF cosine retrieval'}
    def dataset():
        if domain=='document':return []
        filename='demo_transactions.csv' if domain=='fraud' else 'demo_sales.csv'
        with (BASE/'data'/filename).open(newline='',encoding='utf-8') as f:
            records=list(csv.DictReader(f))
        if domain=='fraud':return [{'id':i+1,'time':round(float(r['Time']),2),'amount':round(float(r['Amount']),2),'label':'Fraud' if r['Class']=='1' else 'Normal'} for i,r in enumerate(records)]
        return [{'date':r['date'],'sku':r['sku'],'units':int(float(r['units']))} for r in records]
    @app.get('/api/workspace/records')
    def records(q:str='',page:int=1):
        if page<1:raise HTTPException(422,'Invalid page')
        rows=dataset();rows=[r for r in rows if q.lower() in ' '.join(map(str,r.values())).lower()];return {'total':len(rows),'rows':rows[(page-1)*25:page*25]}
    @app.post('/api/workspace/assistant')
    def assistant(v:Ask,request:Request):
        if domain=='document':raise HTTPException(400,'Use the document assistant endpoint')
        try:
            retriever=domain_retriever(BASE,domain,events(current(request)))
            return rag_answer(v.question,retriever,v.use_llm)
        except ValueError as e:raise HTTPException(400,str(e))
        except Exception:raise HTTPException(502,'Retrieval or generation failed. Check configuration or use the standard local launch.')
    @app.get('/api/workspace/rag-evaluation')
    def rag_evaluation():
        return json.loads((BASE/'artifacts/rag_evaluation.json').read_text())

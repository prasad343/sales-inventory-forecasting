from workspace import install, log, current, upload_rows, save_upload, reset_uploads
from fastapi import Request as HTTPRequest
from pathlib import Path
from fastapi import FastAPI,HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel,Field
from model import get_bundle,forecast
BASE=Path(__file__).parent;app=FastAPI(title='Sales & Inventory Intelligence',version='1.0.0');app.mount('/static',StaticFiles(directory=BASE/'static'),name='static');bundle=None
def data():
    global bundle
    if bundle is None:bundle=get_bundle()
    return bundle
class Request(BaseModel):
    sku:str;days:int=Field(30,ge=1,le=90);on_hand:int=Field(150,ge=0,le=10000000);lead_time:int=Field(7,ge=1,le=30);service_factor:float=Field(1.65,ge=0,le=4)
@app.get('/')
def home():return FileResponse(BASE/'static/index.html')
@app.get('/health')
def health():return {'status':'ok'}
@app.get('/api/products')
def products():return {'products':list(data()['models']),'source':data()['source']}
@app.post('/api/forecast')
def predict(r:Request,request:HTTPRequest):
    if r.sku not in data()['models']:raise HTTPException(404,'Unknown SKU')
    result=forecast(data(),**r.model_dump());log(request,"Forecast",{"sku":r.sku,"days":r.days,"total_demand":result["total_demand"],"recommended_order":result["recommended_order"],"reorder_point":result["reorder_point"]});return result

install(app,'sales')

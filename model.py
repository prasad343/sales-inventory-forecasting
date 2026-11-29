from pathlib import Path
import numpy as np,pandas as pd,joblib,json
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import mean_absolute_error,mean_squared_error
BASE=Path(__file__).parent
def demo(seed=42):
    rng=np.random.default_rng(seed);dates=pd.date_range('2024-01-01',periods=365);rows=[]
    for i,sku in enumerate(['SKU-101','SKU-102','SKU-103','SKU-104','SKU-105']):
        for j,d in enumerate(dates):
            v=max(0,round(20+i*9+0.055*j+6*np.sin(2*np.pi*j/7)+8*np.sin(2*np.pi*j/90+i)+rng.normal(0,4)))
            rows.append((d,sku,v))
    return pd.DataFrame(rows,columns=['date','sku','units'])
def load(path=None):
    if not path:return demo()
    p=Path(path)
    if p.suffix.lower() in ['.xlsx','.xlsm']:
        sheets=pd.read_excel(p,sheet_name=None);df=pd.concat(sheets.values(),ignore_index=True)
    else:df=pd.read_csv(p)
    if {'InvoiceDate','StockCode','Quantity'}.issubset(df.columns):df=df.rename(columns={'InvoiceDate':'date','StockCode':'sku','Quantity':'units'})
    df=df[['date','sku','units']].dropna();df['date']=pd.to_datetime(df.date).dt.normalize();df['sku']=df.sku.astype(str);df['units']=pd.to_numeric(df.units);df=df[df.units>0]
    df=df.groupby(['date','sku'],as_index=False).units.sum();top=df.groupby('sku').units.sum().nlargest(12).index;return df[df.sku.isin(top)]
def feature(day,hist):
    return [day.dayofweek,day.month,np.sin(2*np.pi*day.dayofyear/365.25),np.cos(2*np.pi*day.dayofyear/365.25),hist[-1],hist[-7],hist[-14],hist[-28],np.mean(hist[-7:]),np.mean(hist[-28:])]
def train_one(dates,y):
    def fit(end):
        m=HistGradientBoostingRegressor(max_iter=100,max_leaf_nodes=15,l2_regularization=2,random_state=42)
        m.fit([feature(dates[i],y[:i]) for i in range(28,end)],y[28:end]);return m
    def evaluate(m,start,end):
        hist=list(y[:start]);base=list(hist);pred=[];naive=[]
        for d in dates[start:end]:
            v=max(0,float(m.predict([feature(d,hist)])[0]));pred.append(v);hist.append(v);v0=base[-7];naive.append(float(v0));base.append(v0)
        return pred,naive
    val_start=len(y)-60;test_start=len(y)-30
    val_pred,val_base=evaluate(fit(val_start),val_start,test_start)
    chosen='gradient boosting' if mean_absolute_error(y[val_start:test_start],val_pred)<=mean_absolute_error(y[val_start:test_start],val_base) else 'seasonal naive'
    pred,naive=evaluate(fit(test_start),test_start,len(y));actual=y[test_start:];chosen_pred=pred if chosen=='gradient boosting' else naive
    report={'mae':float(mean_absolute_error(actual,chosen_pred)),'rmse':float(np.sqrt(mean_squared_error(actual,chosen_pred))),'wape':float(np.abs(np.asarray(actual)-chosen_pred).sum()/max(1,sum(actual))),'gradient_boosting_mae':float(mean_absolute_error(actual,pred)),'seasonal_naive_mae':float(mean_absolute_error(actual,naive)),'selected':chosen,'holdout_actual':list(map(float,actual)),'holdout_predicted':chosen_pred,'holdout_baseline':naive}
    return fit(len(y)),report
def train(path=None,save=True):
    df=load(path);models={};reports={};histories={}
    for sku,g in df.groupby('sku'):
        s=g.groupby('date').units.sum().sort_index().asfreq('D',fill_value=0);dates=s.index;y=s.to_numpy(dtype=float)
        if len(y)<120:continue
        m,r=train_one(dates,y);models[sku]=m;reports[sku]=r;histories[sku]={'date':str(dates[-1].date()),'values':y.tolist()}
    if not models:raise ValueError('Need at least 120 calendar days for one SKU.')
    b={'models':models,'reports':reports,'histories':histories,'source':'user-provided retail transactions' if path else 'synthetic demonstration data'}
    if save:
        joblib.dump(b,BASE/'artifacts/model.joblib');(BASE/'artifacts/metrics.json').write_text(json.dumps({'source':b['source'],'products':reports},indent=2));
        if not path:df.to_csv(BASE/'data/demo_sales.csv',index=False)
    return b
def get_bundle():
    p=BASE/'artifacts/model.joblib';return joblib.load(p) if p.exists() else train()
def forecast(b,sku,days,on_hand,lead_time,service_factor=1.65):
    h=b['histories'][sku];hist=list(h['values']);last=pd.Timestamp(h['date']);m=b['models'][sku];r=b['reports'][sku];pred=[]
    for i in range(1,max(days,lead_time)+1):
        d=last+pd.Timedelta(days=i);v=max(0,float(m.predict([feature(d,hist)])[0])) if r['selected']=='gradient boosting' else float(hist[-7]);hist.append(v);pred.append({'date':str(d.date()),'units':round(v,2)})
    # Error standard deviation proxy: RMSE on historical holdout. Independent errors assumed.
    safety=service_factor*r['rmse']*np.sqrt(lead_time);rop=sum(x['units'] for x in pred[:lead_time])+safety
    target=rop+sum(x['units'] for x in pred[:min(7,len(pred))]);return {'sku':sku,'forecast':pred[:days],'total_demand':round(sum(x['units'] for x in pred[:days]),2),'safety_stock':int(np.ceil(safety)),'reorder_point':int(np.ceil(rop)),'recommended_order':max(0,int(np.ceil(target-on_hand))) if on_hand<=rop else 0,'reorder_now':bool(on_hand<=rop),'recent_history':h['values'][-30:],'report':r,'source':b['source'],'note':'Planning heuristic, not optimized policy; stock, lead time and service factor are user assumptions.'}
if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--csv');a=p.parse_args();b=train(a.csv);print(json.dumps({k:{x:y for x,y in v.items() if not x.startswith('holdout')} for k,v in b['reports'].items()},indent=2))

"""Research-only replay on LOCAL saved Naver fchart XML inputs. No network, no trading.

Usage: python research_observation_replay.py /path/to/xml
Optional --allow-different-data explicitly allows a different research dataset; exact
recorded hashes are in the metadata file. Raw data are not committed.
"""
from technical_report_v63 import analyze_history
from qp_adaptive_observation_r27 import research_plan
from pathlib import Path
import argparse,hashlib,re
import pandas as pd, numpy as np, math, json,base64,zlib
def loadrows(encoded):
 rows=[x.split('|') for x in zlib.decompress(base64.b64decode(encoded)).decode().splitlines()]
 d=pd.DataFrame(rows,columns=['Date','Open','High','Low','Close','Volume'])
 d.Date=pd.to_datetime(d.Date,format='%Y%m%d')
 d=d.set_index('Date').apply(pd.to_numeric).sort_index()
 return d[d.index<'2026-12-18']
def v1(d,h):
 period={5:'단기',10:'스윙',20:'중기'}[h]
 r=research_plan(d,period,product_type=PRODUCT,roundtrip_bps=50,expected_session=d.index[-1])
 if r['status']!='research_only':return r['regime'],None
 return r['regime'],(r['zone1'][1],r['stop'],r['target1'],r['zone1'][0])
def legacy(d):
 r=analyze_history(d); return (r['1차 매수 관찰가'],r['손실 제한 참고가'],r['1차 목표 관찰가'])
def evaluate(d,plan,i,H):
 if plan is None:return dict(plan=False,filled=False,ret=0,rr=None,mae=0,chase=False,reached=False,distance=None)
 price,stop,target=plan[:3]; low=plan[3] if len(plan)==4 else price; dist=float((d.Close.iloc[i]-price)/d.Close.iloc[i])
 if not 0<stop<price<target:return dict(plan=False,filled=False,ret=0,rr=None,mae=0,chase=False)
 rr=(target*(1-.0035)-price*(1+.0035))/(price*(1+.0035)-stop*(1-.0035))
 # after signal: require actual trade-through exact fixed point / candidate zone upper
 future=d.iloc[i+1:i+2*H+1]
 reached=bool(((future.iloc[:H].Low<=price)&(future.iloc[:H].High>=low)).any())
 entry=None
 for k,row in enumerate(future.iloc[:H].itertuples()):
  if row.Low<=price<=row.High:entry=k;break
 if entry is None:return dict(plan=True,filled=False,ret=0,rr=float(rr),mae=0,chase=price>d.Close.iloc[i],reached=reached,distance=dist)
 exit_price=None; mae=0
 for k,row in enumerate(future.iloc[entry:entry+H].itertuples()):
  # same entry candle: avoid target due to unknown path; assume stop first if touched
  mae=min(mae,row.Low/price-1)
  if row.Low<=stop:
   exit_price=stop if k==0 else min(stop,row.Open); break
  if k>0 and row.High>=target:exit_price=target;break
  exit_price=row.Close
 ret=exit_price*(1-.0035)/(price*(1+.0035))-1
 return dict(plan=True,filled=True,ret=float(ret),rr=float(rr),mae=float(mae),chase=price>d.Close.iloc[i],reached=reached,distance=dist)
def run(d):
 # OOS window fixed at 2024-01-01; no parameter fitting, use 2*h disjoint opportunities.
 # all symbols same sessions; prefilter bad price rows, no fill on current incomplete date.
 valid=(d.Open>0)&(d.Low>0)&(d.High>=d[['Open','Close','Low']].max(axis=1))&(d.Low<=d[['Open','Close']].min(axis=1))&(d.Volume>0)
 suspect=(d.Close.pct_change().abs()>.35)|~valid
 out={}
 for H,w in [(3,5),(10,10),(60,20)]:
  start=max(65,d.index.searchsorted('2024-01-01')); rows=[]; excluded=0
  for i in range(start,len(d)-2*H,2*H):
   hist=d.iloc[i-64:i+1]
   if suspect.iloc[i-64:i+2*H+1].any():excluded+=1;continue
   reg,cand=v1(hist,w); old=legacy(hist)
   rows.append(dict(date=str(d.index[i].date()),reg=reg,old=evaluate(d,old,i,H),new=evaluate(d,cand,i,H),benchmark=float(d.Close.iloc[i+H]/d.Open.iloc[i+1]*(1-.0035)/(1+.0035)-1)))
  out[str(H)]=dict(rows=rows,excluded=excluded)
 return out

def summarize(results, codes, H):
 allrows=[{**r,'code':c} for c in codes for r in results[c][str(H)]['rows']]
 avg=lambda a:sum(a)/len(a) if len(a) else None
 def stats(key):
  a=[x[key] for x in allrows]; plan=[x for x in a if x['plan']]; f=[x for x in a if x['filled']]
  equity=peak=1.;mdd=0.
  for day in sorted(set(x['date'] for x in allrows)):
   equity*=1+avg([x[key]['ret'] for x in allrows if x['date']==day])
   peak=max(peak,equity);mdd=min(mdd,equity/peak-1)
  return dict(plan=len(plan),reach=sum(x['reached'] for x in a),fill=len(f),
              reachGivenPlan=avg([x['reached'] for x in plan]),meanAll=avg([x['ret'] for x in a]),
              meanFill=avg([x['ret'] for x in f]),winFill=avg([x['ret']>0 for x in f]),
              meanRR=avg([x['rr'] for x in plan]),meanDistance=avg([x['distance'] for x in plan]),
              meanMAE=avg([x['mae'] for x in f]),mdd=mdd,compound=equity-1,
              chase=sum(x['chase'] for x in plan))
 return dict(n=len(allrows),excluded=sum(results[c][str(H)]['excluded'] for c in codes),old=stats('old'),new=stats('new'),
             reg={g:sum(x['reg']==g for x in allrows) for g in sorted(set(x['reg'] for x in allrows))})

def main():
 global PRODUCT
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('directory',type=Path)
 p.add_argument('--allow-different-data',action='store_true')
 p.add_argument('--rows',action='store_true')
 args=p.parse_args()
 meta=json.loads(Path(__file__).with_name('research_observation_replay_metadata.json').read_text(encoding='utf-8'))
 results={};identities={};benchmark={}
 for item in meta['sample']:
  symbol=item['symbol'];raw=(args.directory/(symbol+'.xml')).read_bytes()
  digest=hashlib.sha256(raw).hexdigest()
  if digest!=item['sha256'] and not args.allow_different_data:
   raise ValueError('Input hash differs for '+symbol)
  ident=re.search(rb'<chartdata symbol="([^"]+)"',raw)
  if ident is None or ident.group(1).decode()!=symbol:raise ValueError('Symbol mismatch '+symbol)
  rows=re.findall(rb'<item data="([^"]+)"',raw)
  d=loadrows(base64.b64encode(zlib.compress(b'\n'.join(rows))).decode())
  if d.index.has_duplicates or len(d)<185:raise ValueError('Duplicate or insufficient history '+symbol)
  identities[symbol]={'sha256':digest,'matches':digest==item['sha256'],'rows':len(d)}
  if symbol=='KOSPI':
   for H in (3,10,60):
    values=[float(d.Close.iloc[i+H]/d.Open.iloc[i+1]*(1-.0035)/(1+.0035)-1) for i in range(max(65,d.index.searchsorted('2024-01-01')),len(d)-2*H,2*H)]
    benchmark[str(H)]=sum(values)/len(values) if values else None
   continue
  PRODUCT=meta['products'][symbol];results[symbol]=run(d)
 codes=[c for c in results if meta['products'][c] in ('stock','etf')]
 print(json.dumps(dict(identities=identities,metrics={str(h):summarize(results,codes,h) for h in (3,10,60)},index_proxy_mean=benchmark,rows=results if args.rows else None),default=lambda x:x.item(),ensure_ascii=False,indent=2))

if __name__=='__main__':
 main()

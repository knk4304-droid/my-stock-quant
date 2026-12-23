"""Independent scheduled market scanner. Scores are technical heuristics, not probabilities."""
from __future__ import annotations
import io, json, os, re, time
from datetime import datetime, timedelta, timezone
from pathlib import Path
import numpy as np
import pandas as pd
import requests
import yfinance as yf

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'market_scan_data'
COLS = ['ticker','name','market','asset_type']
QUOTE_WAVE_SIZE = 3
QUOTE_WAVE_PAUSE_SECONDS = 1.0
QUOTE_RATE_COOLDOWN = timedelta(minutes=15)
# Recovery trigger only: not a declaration of complete market coverage. Master
# observed 852 ETF listing rows; a tiny partial directory must not stop fallback.
MIN_KR_ETF_DISCOVERY = 100

# Minimal verified Korean-listed ETF seed universe. The scheduled scanner
# expands this list when pykrx becomes available; seeds are not scan results.
KR_ETF_SEEDS = [
    ('069500.KS', 'KODEX 200', 'KR ETF', 'ETF'),
    ('102110.KS', 'TIGER 200', 'KR ETF', 'ETF'),
    ('360750.KS', 'TIGER 미국S&P500', 'KR ETF', 'ETF'),
    ('133690.KS', 'TIGER 미국나스닥100', 'KR ETF', 'ETF'),
]

def clean_catalog(frame):
    if frame is None or frame.empty: return pd.DataFrame(columns=COLS)
    f=frame.copy()
    for c in COLS:
        if c not in f: f[c]=''
    f=f[COLS].fillna('').astype(str)
    f['ticker']=f.ticker.str.strip().str.upper()
    f=f[f.ticker.str.fullmatch(r'[A-Z0-9][A-Z0-9.\-]{0,19}')]
    f=f[~f.ticker.str.startswith('^')]
    return f.drop_duplicates('ticker',keep='last').reset_index(drop=True)

def us_listings():
    from collections import Counter
    from qp_us_listing_identity import directory_identity
    out=[]
    sources=[('https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqlisted.txt','NASDAQ','Security Name','ETF'),('https://www.nasdaqtrader.com/dynamic/SymDir/otherlisted.txt','NYSE/OTHER','Security Name','ETF')]
    for url, market, name_col, etf_col in sources:
        try:
            resp=requests.get(url,timeout=20,headers={'User-Agent':'Mozilla/5.0'}); resp.raise_for_status()
            f=pd.read_csv(io.StringIO(resp.text),sep='|',dtype=str)
            symbol='Symbol' if 'Symbol' in f else 'ACT Symbol'
            if symbol not in f: continue
            f=f[~f[symbol].fillna('').str.contains('File Creation Time',case=False)]
            # No implicit ETF/test-issue defaults, and no blind punctuation conversion.
            rejected=Counter()
            identities={}
            conflicts=set()
            for _,r in f.iterrows():
                name=r.get(name_col)
                if not isinstance(name,str) or not name.strip():
                    rejected['missing_security_name']+=1
                    continue
                identity,reason=directory_identity(r.get(symbol,''),name,r.get(etf_col),r.get('Test Issue'))
                if identity is None:
                    rejected[reason]+=1
                    continue
                ticker,asset_type=identity
                value=(ticker,name,market,asset_type)
                if ticker in identities and identities[ticker]!=value:
                    conflicts.add(ticker)
                identities[ticker]=value
            out.extend(row for ticker,row in identities.items() if ticker not in conflicts)
            rejected['ambiguous_directory_identity']+=len(conflicts)
            print('US LIST IDENTITY',market,dict(rejected))
        except Exception as exc: print('US LIST WARNING',market,type(exc).__name__,str(exc)[:100])
    # Avoid treating one normalized key assigned to two different issues as either.
    frame=pd.DataFrame(out,columns=COLS).drop_duplicates()
    return frame.loc[~frame.ticker.duplicated(keep=False)].reset_index(drop=True)

def kr_etf_identity(code, name, *, numeric_padding=False):
    """Only provider-listed short identities; KRX also issues codes e.g. 0132D0."""
    code = str(code).strip().upper()
    if numeric_padding and re.fullmatch(r'[0-9]{1,6}', code):
        code = code.zfill(6)
    if not re.fullmatch(r'[0-9][0-9A-Z]{5}', code):
        return None
    if not isinstance(name, str) or not name.strip():
        return None
    return (code+'.KS', name.strip(), 'KR ETF', 'ETF')


def merge_etf_listings(*sources):
    """Keep a single identity per ticker; a risk exclusion wins over a renamed row."""
    from qp_universe_r18 import LEVERAGE_NAME
    merged = {}
    for source in sources:
        for row in source:
            if row[2:] != ('KR ETF', 'ETF'):
                continue
            ticker, name = row[:2]
            if not isinstance(ticker, str) or not isinstance(name, str) or not name.strip():
                continue
            old = merged.get(ticker)
            if old is None or (LEVERAGE_NAME.search(name) and not LEVERAGE_NAME.search(old[1])):
                merged[ticker] = row
    return list(merged.values())


def kr_etf_listings():
    """Independent listing-only fallback using FinanceDataReader's documented Naver schema.
    No quote, return, pension suitability, or buy eligibility is inferred here.
    """
    try:
        resp=requests.get('https://finance.naver.com/api/sise/etfItemList.nhn',
                          timeout=15, headers={'User-Agent':'Mozilla/5.0'})
        resp.raise_for_status()
        # Live endpoint declares EUC-KR; decode strictly (no replacement characters).
        try:
            payload=json.loads(resp.content.decode('utf-8-sig'))
        except UnicodeDecodeError:
            payload=json.loads(resp.content.decode('cp949'))
        if payload.get('resultCode')!='success':
            raise ValueError('ETF listing did not report success')
        items=payload['result']['etfItemList']
        if not isinstance(items,list):
            raise ValueError('invalid ETF listing payload')
        out=[]
        for item in items:
            if not isinstance(item,dict):
                continue
            row = kr_etf_identity(item.get('itemcode',''), item.get('itemname'))
            if row is not None:
                out.append(row)
        print('KR ETF NAVER LISTINGS',len(out),'unsupported_or_invalid',len(items)-len(out))
        return out
    except Exception as exc:
        print('KR ETF NAVER WARNING',type(exc).__name__)
        return []


def kr_etf_fdr_listings():
    """Listing-only schema adapter used by Master (also Naver upstream)."""
    try:
        import FinanceDataReader as fdr
        frame = fdr.StockListing('ETF/KR')
        code_col = next((c for c in ('Symbol', 'Code', 'Ticker') if c in frame), None)
        name_col = next((c for c in ('Name', 'ETFName', 'ETF Name') if c in frame), None)
        if not code_col or not name_col:
            raise ValueError('ETF/KR missing identity columns')
        out = []
        for code, name in zip(frame[code_col], frame[name_col]):
            row = kr_etf_identity(code, name, numeric_padding=True)
            if row is not None:
                out.append(row)
        print('KR ETF FDR LISTINGS', len(out))
        return out
    except Exception as exc:
        print('KR ETF FDR WARNING', type(exc).__name__)
        return []


def kr_listings():
    """Recover each market independently; one completed-session KRX lookup."""
    out = []
    try:
        from pykrx import stock
        from qp_current_gate_r60 import latest_completed_session
        day = latest_completed_session('005930.KS').strftime('%Y%m%d')
    except Exception as exc:
        print('KR PYKRX WARNING', type(exc).__name__)
        stock = None
    if stock is not None:
        for market, suffix in [('KOSPI', '.KS'), ('KOSDAQ', '.KQ')]:
            try:
                rows = [(t+suffix, stock.get_market_ticker_name(t), market, 'STOCK')
                        for t in stock.get_market_ticker_list(day, market=market)]
                out.extend(row for row in rows if row[1])
            except Exception as exc:
                print('KR PYKRX WARNING', market, type(exc).__name__)
        try:
            rows = [kr_etf_identity(t, stock.get_etf_ticker_name(t))
                    for t in stock.get_etf_ticker_list(day)]
            out.extend(row for row in rows if row is not None)
        except Exception as exc:
            print('KR ETF PYKRX WARNING', type(exc).__name__)
    missing = {'KOSPI', 'KOSDAQ'} - {row[2] for row in out}
    if missing:
        try:
            import FinanceDataReader as fdr
            f = fdr.StockListing('KRX')
            for _, r in f.iterrows():
                code = str(r.get('Code', r.get('Symbol', ''))).strip()
                market = str(r.get('Market', '')).strip().upper()
                name = r.get('Name')
                if not re.fullmatch(r'[0-9]{1,6}', code) or market not in missing:
                    continue
                if not isinstance(name, str) or not name.strip():
                    continue
                out.append((code.zfill(6)+('.KQ' if market=='KOSDAQ' else '.KS'),
                            name.strip(), market, 'STOCK'))
        except Exception as exc:
            print('KR FDR WARNING', type(exc).__name__)
    primary = merge_etf_listings([row for row in out if row[2]=='KR ETF'])
    sources = {'pykrx': len(primary), 'naver': None, 'fdr_naver_adapter': None}
    etfs = primary
    if len(etfs) < MIN_KR_ETF_DISCOVERY:
        direct = merge_etf_listings(kr_etf_listings())
        sources['naver'] = len(direct)
        etfs = merge_etf_listings(etfs, direct)
    if len(etfs) < MIN_KR_ETF_DISCOVERY:
        adapter = merge_etf_listings(kr_etf_fdr_listings())
        sources['fdr_naver_adapter'] = len(adapter)
        etfs = merge_etf_listings(etfs, adapter)
    # Candidate directory is distinct from successful quote history and pension eligibility.
    from qp_universe_r18 import eligible, LEVERAGE_NAME
    all_etfs = merge_etf_listings(etfs, KR_ETF_SEEDS)
    named_inverse = sum('인버스' in row[1] or '곱버스' in row[1] or
                        bool(re.search(r'\binverse\b', row[1], re.I)) for row in all_etfs)
    named_leveraged = sum(bool(LEVERAGE_NAME.search(row[1])) and
                          not ('인버스' in row[1] or '곱버스' in row[1] or
                               re.search(r'\binverse\b', row[1], re.I)) for row in all_etfs)
    etf_frame = pd.DataFrame(all_etfs, columns=COLS)
    scan_etfs = eligible(etf_frame)
    info = {'source_unique_counts': sources, 'listed_unique': len(etfs),
            'partial_or_unavailable': len(etfs) < MIN_KR_ETF_DISCOVERY,
            'fallback_trigger_count': MIN_KR_ETF_DISCOVERY,
            'seed_added': len(all_etfs)-len(etfs),
            'alphanumeric_listed': sum(not row[0].split('.')[0].isdigit() for row in etfs),
            'named_inverse_including_double': named_inverse,
            'named_leveraged_other': named_leveraged,
            'no_explicit_leverage_or_inverse_name': len(all_etfs)-named_inverse-named_leveraged,
            'excluded_by_current_risk_policy': len(etf_frame)-len(scan_etfs),
            'eligible_for_quote_scan_only': len(scan_etfs),
            'whole_market_verified': False, 'pension_eligibility_verified': False}
    print('KR ETF LISTING DIAGNOSTICS', json.dumps(info, ensure_ascii=False))
    # Verified ETF identity takes precedence over a generic stock-listing label.
    out = [row for row in out if row[2]!='KR ETF'] + all_etfs
    frame = clean_catalog(pd.DataFrame(out, columns=COLS))
    frame.attrs['kr_etf_listing'] = info
    return frame


def choose_balanced_batch(catalog, state, batch_size):
    """Allocate each run across available markets rather than exhausting NASDAQ first."""
    markets=sorted(catalog.market.dropna().unique().tolist())
    if not markets: return catalog.head(0), {}
    cursors=state.get('market_cursors',{})
    n=min(max(1,int(batch_size)),len(catalog))
    quotas={m:n//len(markets) for m in markets}
    for m in markets[:n%len(markets)]: quotas[m]+=1
    chosen=[]; next_cursors={}
    for m in markets:
        subset=catalog[catalog.market.eq(m)].reset_index(drop=True)
        cursor=int(cursors.get(m,0))%len(subset)
        count=min(quotas[m],len(subset))
        indices=[(cursor+i)%len(subset) for i in range(count)]
        chosen.append(subset.iloc[indices])
        next_cursors[m]=(cursor+count)%len(subset)
    result=pd.concat(chosen,ignore_index=True)
    # Fill spare quota when one market contains fewer symbols than its allocation.
    if len(result)<n:
        missing=catalog[~catalog.ticker.isin(result.ticker)].head(n-len(result))
        result=pd.concat([result,missing],ignore_index=True)
    return result, next_cursors

def load_catalog(*, refresh=True):
    DATA.mkdir(exist_ok=True)
    p=DATA/'catalog.csv'
    prior=pd.read_csv(p,dtype=str) if p.exists() else pd.DataFrame(columns=COLS)
    # A scheduled run invokes multiple batches. Refresh listings once per run,
    # not before each batch, while still recovering if the local catalog is absent.
    parts=[us_listings(),kr_listings()] if refresh or prior.empty else []
    etf_info = parts[-1].attrs.get('kr_etf_listing') if parts else None
    # Preserve prior ETF identities even when a reduced new list supplies a generic
    # stock label for the same ticker. Fresh explicit ETF identities take priority.
    prior_etfs = prior.loc[prior.market.eq('KR ETF') & prior.asset_type.eq('ETF')]
    prior_etf_count = prior_etfs.ticker.nunique()
    for part in parts:
        if not part.empty:
            fresh_etfs = part.loc[part.market.eq('KR ETF') & part.asset_type.eq('ETF')]
            prior_etfs = pd.concat([prior_etfs, fresh_etfs], ignore_index=True)
            prior=pd.concat([prior,part],ignore_index=True)
    combined = pd.DataFrame(merge_etf_listings(list(prior_etfs[COLS].itertuples(index=False, name=None))[::-1]), columns=COLS)
    if not combined.empty:
        prior=pd.concat([prior, combined], ignore_index=True)
    # Seeds also recover older catalogs created before Korean ETF support.
    verified_etfs=set(prior.loc[prior.market.eq('KR ETF') & prior.asset_type.eq('ETF'),'ticker'])
    missing_seeds=[row for row in KR_ETF_SEEDS if row[0] not in verified_etfs]
    prior=pd.concat([prior,pd.DataFrame(missing_seeds,columns=COLS)],ignore_index=True)
    from qp_universe_r18 import eligible
    catalog=eligible(clean_catalog(prior))
    if catalog.empty: raise RuntimeError('No catalog available: check market providers or seed catalog.csv')
    blocked_etfs = set(combined.ticker) - set(eligible(combined).ticker)
    catalog.attrs['kr_etf_risk_excluded_tickers'] = blocked_etfs
    if etf_info is not None:
        catalog.attrs['kr_etf_listing'] = {**etf_info,
            'retained_catalog_candidates': int(catalog.market.eq('KR ETF').sum()),
            'prior_catalog_candidates': prior_etf_count,
            'smaller_than_prior_candidates': etf_info['eligible_for_quote_scan_only'] < prior_etf_count}
    catalog.to_csv(p,index=False,encoding='utf-8-sig')
    return catalog

def technical_score(history):
    if history is None or history.empty or 'Close' not in history: return None
    close=pd.to_numeric(history['Close'],errors='coerce').dropna()
    if len(close)<65 or (close<=0).any(): return None
    last=float(close.iloc[-1]); ma20=float(close.tail(20).mean()); ma60=float(close.tail(60).mean())
    ret5=float(last/close.iloc[-6]-1); ret20=float(last/close.iloc[-21]-1)
    daily=close.pct_change().dropna(); vol=float(daily.tail(60).std()*np.sqrt(252))
    if not np.isfinite(vol): return None
    score=float(np.clip(50 + (12 if last>ma20 else -12) + (10 if ma20>ma60 else -10) + np.clip(ret20*100, -15,15) - max(0,vol-.5)*15,0,100))
    # Keep the established production score; record a continuous challenger for offline comparison.
    gap20=last/ma20-1; gap60=ma20/ma60-1
    continuous=float(np.clip(50+12*np.tanh(gap20/.04)+10*np.tanh(gap60/.06)+15*np.tanh(ret20/.15)-max(0,vol-.5)*15,0,100))
    from qp_patterns import features
    return {**features(history),'continuous_score_challenger':round(continuous,4),'close':round(last,4),'score':round(score,2),'return_5d_pct':round(ret5*100,2),'return_20d_pct':round(ret20*100,2),'volatility_annual':round(vol,4),'asof_price':str(close.index[-1].date())}

def scan_one(ticker, *, completed_at=None):
    # Explicit exclusive end avoids provider-specific period handling. Preserve
    # Classic's adjusted-price convention; do not mix Master's raw-price bars.
    instant = pd.to_datetime(completed_at, utc=True) if completed_at is not None else pd.Timestamp.now(tz='UTC')
    end = instant.date() + timedelta(days=1)
    start = end - timedelta(days=190)
    h=yf.Ticker(ticker).history(start=start.isoformat(),end=end.isoformat(),interval='1d',
                              timeout=10,auto_adjust=True,raise_errors=True)
    if completed_at is not None and not h.empty:
        from qp_current_gate_r60 import completed_bars
        h = completed_bars(h, ticker, completed_at)
    return technical_score(h)

def failure_category(reason):
    reason=reason.lower()
    if 'ratelimit' in reason or 'too many requests' in reason or re.search(r'\b429\b', reason):
        return 'rate_limit'
    if reason == 'latest completed session missing':
        return 'stale_session'
    if reason == 'insufficient price history' or reason.startswith('yfpricesmissingerror:'):
        return 'history_unavailable'
    if any(x in reason for x in ('timeout','connection','dns','resolve host','name resolution','proxy','ssl','curl','http','403','401')):
        return 'provider_error'
    return 'unknown_error'

def market_receipt_rates(chosen, attempted_tickers, records):
    """Counts for this batch only; deferred symbols are not failed requests."""
    from collections import Counter
    targets=Counter(chosen.market)
    attempted=Counter(chosen.loc[chosen.ticker.isin(attempted_tickers),'market'])
    succeeded=Counter(row['market'] for row in records)
    return {str(m):{'planned':int(targets[m]),'attempted':int(attempted[m]),
                    'succeeded':int(succeeded[m]),'failed':int(attempted[m]-succeeded[m]),
                    'deferred':int(targets[m]-attempted[m]),
                    'receipt_pct':round(100*succeeded[m]/attempted[m],2) if attempted[m] else None}
            for m in sorted(targets)}


def run(batch_size=250):
    DATA.mkdir(exist_ok=True)
    results_path=DATA/'scores.csv'; state_path=DATA/'state.json'
    state=json.loads(state_path.read_text()) if state_path.exists() else {}
    previous_etf_info = state.get('kr_etf_listing')
    scan_at=pd.Timestamp.now(tz='UTC')
    cooldown_until=pd.to_datetime(state.get('quote_cooldown_until_utc'),utc=True,errors='coerce')
    if pd.notna(cooldown_until) and scan_at<cooldown_until:
        # Keep the last actual receipt file and scan time intact, not a new failure batch.
        skipped={'cooldown_active':True,'rate_limited':True,'attempted':0,
                 'quote_cooldown_until_utc':cooldown_until.isoformat()}
        print(json.dumps(skipped,ensure_ascii=False))
        return skipped
    github_run=os.getenv('GITHUB_RUN_ID')
    run_id=f"{github_run}:{os.getenv('GITHUB_RUN_ATTEMPT','1')}" if github_run else None
    same_run=bool(run_id and state.get('scan_run_id')==run_id)
    catalog=load_catalog(refresh=not same_run)
    existing=pd.read_csv(results_path,dtype={'ticker':str}) if results_path.exists() else pd.DataFrame()
    from qp_universe_r18 import eligible
    if not existing.empty:
        allowed = set(eligible(existing).ticker) - catalog.attrs.get('kr_etf_risk_excluded_tickers', set())
        excluded=existing.loc[~existing.ticker.isin(allowed)]
        if not excluded.empty:
            archive=DATA/'excluded_etp_history.csv'
            prev=pd.read_csv(archive,dtype={'ticker':str}) if archive.exists() else pd.DataFrame()
            pd.concat([prev,excluded],ignore_index=True).drop_duplicates('ticker',keep='last').to_csv(archive,index=False,encoding='utf-8-sig')
        existing=existing.loc[existing.ticker.isin(allowed)].copy()
    from qp_scan_rotation_r63 import choose
    from qp_universe_r18 import eligible
    # Retain past scores for audit, but never revisit or recommend excluded ETPs.
    chosen, next_cursors, selection_counts=choose(catalog,existing,state,batch_size,choose_balanced_batch,
                                                  revisit_limit=int(os.getenv('REVISIT_TOP_N','25')), run_id=run_id)
    print('R18 selection groups',selection_counts)
    print('KR ETF CATALOG',int(catalog.market.eq('KR ETF').sum()),
          'KR ETF BATCH',int(chosen.market.eq('KR ETF').sum()))
    next_cursors={**state.get('market_cursors',{}),**next_cursors}
    n=int(selection_counts.get('신규 순환 발굴',0))
    attempted_total=len(chosen)
    from concurrent.futures import ThreadPoolExecutor,as_completed
    from qp_current_gate_r60 import has_current_price

    records=[]; failures=[]
    rate_limited=False
    attempted=0
    attempted_tickers=[]
    # Small waves avoid queuing hundreds of requests after a provider rejection.
    with ThreadPoolExecutor(max_workers=3) as pool:
        for start in range(0,len(chosen),QUOTE_WAVE_SIZE):
            chunk=chosen.iloc[start:start+QUOTE_WAVE_SIZE]
            attempted+=len(chunk)
            attempted_tickers.extend(chunk.ticker.astype(str))
            futures={pool.submit(scan_one, r.ticker, completed_at=scan_at):r for r in chunk.itertuples(index=False)}
            for future in as_completed(futures):
                r=futures[future]
                try:
                    result=future.result()
                    if result and has_current_price(r.ticker, result['asof_price'], scan_at):
                        records.append({'ticker':r.ticker,'name':r.name,'market':r.market,'asset_type':r.asset_type,**result,'scanned_at_utc':datetime.now(timezone.utc).isoformat()})
                    else:
                        reason = 'latest completed session missing' if result else 'insufficient price history'
                        failures.append({'ticker': r.ticker, 'market':r.market, 'reason': reason})
                except Exception as exc: failures.append({'ticker':r.ticker,'market':r.market,'reason':f'{type(exc).__name__}: {str(exc)[:90]}'})
            if any(failure_category(f['reason'])=='rate_limit' for f in failures):
                rate_limited=True
                break
            if start + QUOTE_WAVE_SIZE < len(chosen):
                time.sleep(QUOTE_WAVE_PAUSE_SECONDS)
    if rate_limited:
        # Preserve rotation position so unattempted candidates are not skipped.
        next_cursors=state.get('market_cursors',{})
    if records:
        new=pd.DataFrame(records)
        merged=pd.concat([existing,new],ignore_index=True) if not existing.empty else new
        merged=merged.drop_duplicates('ticker',keep='last')
        # Observe actual later prices for previously scanned symbols. This is NOT a trade backtest.
        if not existing.empty and {'ticker','close','asof_price','scanned_at_utc'}.issubset(existing.columns):
            old=existing.drop_duplicates('ticker',keep='last')[['ticker','close','asof_price','scanned_at_utc']]
            follow=new[['ticker','close','asof_price','scanned_at_utc']].merge(old,on='ticker',suffixes=('_new','_old'))
            follow=follow[pd.to_datetime(follow.asof_price_new,errors='coerce') > pd.to_datetime(follow.asof_price_old,errors='coerce')].copy()
            if not follow.empty:
                follow['observed_return_pct']=((pd.to_numeric(follow.close_new,errors='coerce')/pd.to_numeric(follow.close_old,errors='coerce')-1)*100).round(2)
                follow=follow.replace([np.inf,-np.inf],np.nan).dropna(subset=['observed_return_pct'])
                obs_path=DATA/'observations.csv'
                old_obs=pd.read_csv(obs_path) if obs_path.exists() else pd.DataFrame()
                all_obs=pd.concat([old_obs,follow],ignore_index=True)
                all_obs=all_obs.drop_duplicates(['ticker','asof_price_old','asof_price_new'],keep='last')
                all_obs.to_csv(obs_path,index=False,encoding='utf-8-sig')
        merged.to_csv(results_path,index=False,encoding='utf-8-sig')
    elif not results_path.exists():
        pd.DataFrame(columns=['ticker','name','market','asset_type','close','score','return_5d_pct','return_20d_pct','volatility_annual','asof_price','scanned_at_utc']).to_csv(results_path,index=False,encoding='utf-8-sig')
    # Attempt times govern rotation only, never recommendation freshness or score eligibility.
    from qp_scan_rotation_r63 import record_attempts
    attempt_info=record_attempts(state,catalog,attempted_tickers,scan_at,run_id=run_id)
    state={'market_cursors':next_cursors,'catalog_by_market':{str(k):int(v) for k,v in catalog.market.value_counts().items()},'scanned_by_market':{str(k):int(v) for k,v in new.market.value_counts().items()} if records else {},'catalog_size':len(catalog),'attempted':attempted,'planned':attempted_total,'deferred':attempted_total-attempted,'rate_limited':rate_limited,'rotation_count':n,'revisit_count':int(selection_counts.get('기존 우수 후보',0)),'selection_groups':selection_counts,'succeeded':len(records),'failed':len(failures),'updated_utc':datetime.now(timezone.utc).isoformat(), 'freshness_policy':'oldest-attempt-balanced-r64',**attempt_info}
    listing_info = catalog.attrs.get('kr_etf_listing') or previous_etf_info
    if listing_info:
        state['kr_etf_listing'] = listing_info
    from collections import Counter
    for failure in failures:
        failure['category']=failure_category(failure['reason'])
    state['failure_categories']=dict(Counter(f['category'] for f in failures))
    if rate_limited:
        state['quote_cooldown_until_utc']=(datetime.now(timezone.utc)+QUOTE_RATE_COOLDOWN).isoformat()
    state['market_receipt_rates']=market_receipt_rates(chosen,attempted_tickers,records)
    state['failures_by_market']={m:dict(Counter(f['category'] for f in failures if f['market']==m)) for m in sorted({f['market'] for f in failures})}
    state_path.write_text(json.dumps(state,ensure_ascii=False,indent=2))
    pd.DataFrame(failures,columns=['ticker','reason','market','category']).to_csv(DATA/'last_failures.csv',index=False,encoding='utf-8-sig')
    print(json.dumps(state,ensure_ascii=False))
    return state

if __name__=='__main__': run(int(os.getenv('SCAN_BATCH_SIZE','250')))


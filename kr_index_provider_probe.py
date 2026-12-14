import requests
from qp_index_live import naver_index_quote

def fetch(code):
    response=requests.get(f'https://m.stock.naver.com/api/index/{code}/basic',timeout=8,headers={'User-Agent':'Mozilla/5.0'})
    response.raise_for_status()
    data=response.json()
    print(code,'required fields present:',all(k in data for k in ('localTradedAt','closePrice','fluctuationsRatio','marketStatus')))
    return data

if __name__=='__main__':
    failed=False
    for ticker in ('^KS11','^KQ11'):
        try:
            naver_index_quote(ticker,fetch)
            print(ticker,'freshness validation passed')
        except Exception as exc:
            print(ticker,'validation failed:',type(exc).__name__)
            failed=True
    raise SystemExit(int(failed))

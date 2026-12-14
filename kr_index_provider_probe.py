import requests
from qp_index_live import naver_index_quote

def fetch(code):
    response=requests.get(f'https://m.stock.naver.com/api/index/{code}/basic',timeout=8,headers={'User-Agent':'Mozilla/5.0'})
    response.raise_for_status()
    data=response.json()
    print(code,'required fields present:',all(k in data for k in ('localTradedAt','closePrice','fluctuationsRatio','marketStatus')))
    market=data.get('stockExchangeType')
    print(code,'market identifier:',repr(market)[:300], 'index code:',repr(data.get('itemCode'))[:80], 'market status:',repr(data.get('marketStatus'))[:80])
    return data

if __name__=='__main__':
    failed=False
    for ticker in ('^KS11','^KQ11'):
        try:
            naver_index_quote(ticker,fetch)
            print(ticker,'freshness validation passed')
        except Exception as exc:
            print(ticker,'validation failed:',type(exc).__name__, str(exc) if str(exc) in ('공급원 시장 불일치','미래 시세','네이버 장중 시세 지연','네이버 확정 종가 미확보','네이버 종가 기준시각 미확보','네이버 시세 오류') else 'unexpected schema or calendar error')
            failed=True
    raise SystemExit(int(failed))

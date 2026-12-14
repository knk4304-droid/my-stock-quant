"""Read-only KIS transport. Credentials are environment variables, never logged."""
import os, json, time
from urllib.request import Request, urlopen
from urllib.parse import urlencode
class KISReadOnly:
    def __init__(self):
        self.key=os.environ.get("KIS_APP_KEY")
        self.secret=os.environ.get("KIS_APP_SECRET")
        if not self.key or not self.secret:
            raise RuntimeError("KIS credentials missing")
        self.base="https://openapi.koreainvestment.com:9443"
        self.token=None
        self.expiry=0
        self.last=0
    def _request(self,path,headers,body=None):
        req=Request(self.base+path,headers=headers,data=body)
        with urlopen(req,timeout=15) as response:
            return json.load(response)
    def _authenticate(self):
        if self.token and time.monotonic()<self.expiry:return
        result=self._request("/oauth2/tokenP",{"Content-Type":"application/json"},json.dumps({"grant_type":"client_credentials","appkey":self.key,"appsecret":self.secret}).encode())
        self.token=result["access_token"]
        self.expiry=time.monotonic()+max(0,int(result.get("expires_in",0))-120)
    def get(self,path,tr_id,params):
        if path!="/uapi/domestic-stock/v1/quotations/investor-trade-by-stock-daily" or tr_id!="FHPTJ04160001":
            raise ValueError("endpoint not allowed")
        self._authenticate()
        time.sleep(max(0,.25-(time.monotonic()-self.last)))
        self.last=time.monotonic()
        return self._request(path+"?"+urlencode(params),{"authorization":"Bearer "+self.token,"appkey":self.key,"appsecret":self.secret,"tr_id":tr_id,"custtype":"P"})

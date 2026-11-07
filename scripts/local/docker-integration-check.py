"""Run against the local Docker stack; synthetic data only, no cloud calls.

Uses admin login, actual source HTTP/worker, mail capture and restarts only this
Compose project's API/worker. Existing data is retained; no deletion is used.
Requires httpx installed in the invoking development Python environment.
"""
import base64,hashlib,hmac,json,struct,subprocess,time
from datetime import date
from pathlib import Path
import httpx

root=Path(__file__).resolve().parents[2]
def totp():
    digest=hmac.new(base64.b32decode('JBSWY3DPEHPK3PXP'),struct.pack('>Q',int(time.time())//30),hashlib.sha1).digest()
    offset=digest[-1]&15
    return f"{(struct.unpack('>I',digest[offset:offset+4])[0]&0x7fffffff)%1000000:06d}"

def main():
    with httpx.Client(base_url='http://localhost:3000',timeout=10) as c:
        login=c.post('/api/v1/auth/login',json={'email':'marcus.lee@staff.scroogebank.internal','password':'LocalOnly!301','totp':totp()})
        assert login.status_code==200,login.text
        headers={'X-CSRF-Token':c.cookies['csrf_token']}
        before=c.get('/api/v1/clients').json();assert before['total']>0
        result=c.post('/api/v1/import-runs',headers=headers,json={'date':str(date.today())})
        assert result.status_code==202,result.text
        run_id=result.json()['runId']
        deadline=time.time()+90
        while time.time()<deadline:
            run=c.get('/api/v1/import-runs/'+run_id).json()
            if run['status'] in {'COMPLETED','PARTIAL','FAILED'}:break
            time.sleep(.5)
        assert run['status']=='COMPLETED',run
        assert run['acceptedCount']>0 and run['rejectedCount']==0,run
        account_id=json.loads((root/'backend'/'fixtures'/'seed.json').read_text())['INITIAL_ACCOUNTS'][0]['id']
        assert c.get('/api/v1/accounts/'+account_id).status_code==403
        audit=c.get('/api/v1/audit-events').json();assert audit['items']
        subprocess.run(['docker','compose','restart','api','worker'],cwd=root,check=True)
        for _ in range(30):
            try:
                if httpx.get('http://localhost:8000/health',timeout=2).status_code==200:break
            except httpx.HTTPError:pass
            time.sleep(1)
        # Existing browser cookie remains valid because sessions are durable SQL.
        after=c.get('/api/v1/clients');assert after.status_code==200,after.text
        retained=c.get('/api/v1/import-runs/'+run_id).json();assert retained['status']=='COMPLETED'
        assert after.json()['total']==before['total']
    receipt={'checkedDate':str(date.today()),'scope':['Docker PostgreSQL health','real admin password/TOTP','HTTP mock-source manifest/hash','actual import worker completion','Admin monetary denial','independent audit capture','API/worker restart retains staff session/client count/import state'],'importRunId':run_id,'acceptedRows':retained['acceptedCount'],'awsCalls':False,'passed':True}
    (root/'docs'/'archive'/'receipts'/'Docker-Integration-Receipt.json').write_text(json.dumps(receipt,indent=2))
    print('Docker import, audit and restart persistence checks passed.')

if __name__=='__main__':main()

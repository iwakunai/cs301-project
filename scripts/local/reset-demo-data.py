"""Reset this exact local Compose project, retaining model caches. Destructive local demo reset."""
import argparse,json,subprocess,time,urllib.request
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
PROJECT='scrooge-bank-crm-local'

def require(condition,message):
 if not condition:raise RuntimeError(message)
def run(*args):
 result=subprocess.run(['docker','compose',*args],cwd=ROOT,text=True,capture_output=True)
 if result.returncode:raise RuntimeError(result.stderr or result.stdout)
 return result.stdout.strip()
def main():
 parser=argparse.ArgumentParser();parser.add_argument('--execute-local-reset',action='store_true');args=parser.parse_args()
 config=json.loads(run('config','--format','json'))
 require(config['name']==PROJECT,'Unexpected Compose project')
 env=config['services']['api']['environment']
 require(env['APP_ENV']=='local' and env['OBJECT_ROOT']=='/data/objects','Unexpected environment/object root')
 require(env.get('SEED_PROFILE')=='demo' and config['services']['source']['environment'].get('SEED_PROFILE')=='demo','Unexpected seed profile')
 require(env['DATABASE_URL']=='postgresql://crm:local-docker-only@postgres:5432/crm','Unexpected database target')
 print('Target verified: local Compose project, crm PostgreSQL database, /data/objects only. Model volumes preserved.')
 if not args.execute_local_reset:return
 run('stop','api','worker','worker-media','source')
 run('up','-d','postgres','mailpit','ollama')
 for _ in range(40):
  try:run('exec','-T','postgres','pg_isready','-U','crm','-d','crm');break
  except RuntimeError:time.sleep(1)
 # Build updated seed into all backend roles before startup.
 run('build','api','worker','worker-media','source')
 code='''import os,json,shutil
from pathlib import Path
from app import db,seed
def require(condition,message):
 if not condition:raise RuntimeError(message)
require(os.environ['APP_ENV']=='local' and os.environ.get('SEED_PROFILE')=='demo','Unexpected environment/profile')
require(os.environ['DATABASE_URL']=='postgresql://crm:local-docker-only@postgres:5432/crm','Unexpected database')
root=Path(os.environ['OBJECT_ROOT']).resolve();require(str(root)=='/data/objects','Unexpected object root')
with db.tx() as c:
 names=[r['tablename'] for r in c.execute("SELECT tablename FROM pg_tables WHERE schemaname='public'").fetchall()]
 allowed={'password_resets','schema_version','records','client_identities','revisions','revision_context','execution_results','credentials','sessions','login_attempts','auth_state','auth_challenges','auth_mfa_setup','auth_recovery_codes','jobs','outbox','audit_events','idempotency','uploads'}
 require(set(names)<=allowed,'Unexpected database tables')
 if names:c.execute('TRUNCATE '+','.join('"'+n+'"' for n in names))
for child in root.iterdir():
 if child.is_symlink() or child.is_file():child.unlink()
 elif child.is_dir():shutil.rmtree(child)
seed.initialize()
with db.tx() as c:
 print(json.dumps({'records':[dict(r) for r in c.execute('SELECT kind,count(*) AS count FROM records GROUP BY kind').fetchall()], 'sessions':c.execute('SELECT count(*) AS n FROM sessions').fetchone()['n'],'jobs':c.execute('SELECT count(*) AS n FROM jobs').fetchone()['n'],'uploads':c.execute('SELECT count(*) AS n FROM uploads').fetchone()['n'],'auditEvents':c.execute('SELECT count(*) AS n FROM audit_events').fetchone()['n'],'objects':len(list(root.rglob('*')))}))
'''
 before_workers=json.loads(run('run','--rm','--no-deps','api','python','-c',code).splitlines()[-1])
 req=urllib.request.Request('http://127.0.0.1:8025/api/v1/messages',method='DELETE')
 with urllib.request.urlopen(req,timeout=10) as response:assert response.status in (200,204)
 run('up','-d','api','worker','worker-media','source','frontend')
 for _ in range(60):
  try:
   with urllib.request.urlopen('http://127.0.0.1:8000/health',timeout=2) as response:health=json.load(response)
   break
  except Exception:time.sleep(1)
 else:raise RuntimeError('API did not become healthy')
 receipt={'target':PROJECT,'resetScope':'local runtime SQL, private uploaded objects, Mailpit messages','preserved':'Whisper/Ollama model volumes and source demo assets','beforeWorkerStart':before_workers,'health':health,'timestamp':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())}
 (ROOT/'docs'/'archive'/'receipts'/'Demo-Reset-Receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
 print(json.dumps(receipt,indent=2))
if __name__=='__main__':main()

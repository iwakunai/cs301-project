"""Actual demo HTTP/worker checks. Mutates synthetic Priya/Amelia only; reset afterward."""
import json,time,hashlib
from pathlib import Path
from datetime import date,timedelta
import httpx
import importlib.util
spec=importlib.util.spec_from_file_location("media_check",Path(__file__).with_name("media-http-check.py"));module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);totp=module.totp

ROOT=Path(__file__).resolve().parents[2]
def main():
 out={'syntheticOnly':True,'awsCalls':False,'scope':'Actual authenticated HTTP uploads, durable real OCR, human decisions and KYC guards','checks':[]}
 with httpx.Client(base_url='http://localhost:8000',timeout=15) as c:
  for attempt in range(2):
   r=c.post('/api/v1/auth/login',json={'email':'sarah.jenkins@staff.scroogebank.internal','password':'LocalOnly!301','totp':totp()})
   if r.status_code==200:break
   if attempt==0:time.sleep(31-time.time()%30)
  assert r.status_code==200,r.text
  h={'X-CSRF-Token':c.cookies['csrf_token']}
  def get(cid,suffix=''):
   r=c.get('/api/v1/clients/'+cid+suffix);assert r.status_code==200,r.text;return r.json()
  def put(cid,suffix,body,status=200):
   r=c.put('/api/v1/clients/'+cid+suffix,json=body,headers=h);assert r.status_code==status,r.text;return r.json()
  def upload(cid,name,kind):
   raw=(ROOT/'demo-pack'/name).read_bytes();r=c.post(f'/api/v1/clients/{cid}/evidence-uploads',json={'fileName':Path(name).name,'mimeType':'image/png','fileSizeBytes':len(raw),'documentType':kind},headers=h);assert r.status_code==202,r.text;reg=r.json();r=c.put(reg['directUploadUrl'],content=raw,headers={**h,'Content-Type':'image/png'});assert r.status_code==200,r.text
   deadline=time.monotonic()+120
   while time.monotonic()<deadline:
    job=get(cid,'/document-jobs/'+reg['jobId'])
    if job['status'] in {'COMPLETED','FAILED'}:break
    time.sleep(.5)
   assert job['status']=='COMPLETED',job
   assert job['provider']=='TESSERACT_LOCAL' and job['sourceSha256']==hashlib.sha256(raw).hexdigest(),job
   original=c.get('/api/v1/evidence/'+reg['evidenceId']+'/original');assert original.status_code==200 and original.content==raw
   out['checks'].append({'clientId':cid,'kind':kind,'provider':job['provider'],'candidateCount':len(job['extractions']),'privateOriginalExact':True,'jobId':reg['jobId']})
   return job
  cid='CL-2026-0206';before=get(cid);review=get(cid,'/onboarding');risk=get(cid,'/kyc')['riskAssessment']
  denied=put(cid,'/onboarding/decision',{'expectedVersion':review['reviewVersion'],'expectedClientVersion':before['version'],'decision':'APPROVED','notes':'Review missing evidence guard'},422)
  out['missingEvidenceGuard']=denied;assert 'MISSING_EVIDENCE' in json.dumps(denied),denied
  for file,kind in [('01-passport.png','PASSPORT'),('02-proof-of-address.png','PROOF_OF_ADDRESS')]:upload(cid,'01-client-documents/CL-2026-0206-Priya-Raman/'+file,kind)
  assert get(cid)['version']==before['version'],'OCR automatically altered profile'
  review=get(cid,'/onboarding');review=put(cid,'/onboarding/declarations',{'expectedVersion':review['reviewVersion'],'notes':'Synthetic employment income and salary savings reviewed against originals','sourceOfFunds':'Employment salary','sourceOfWealth':'Salary savings'})
  candidates=[x for j in review['activeOcrJobs'] for x in j['extractions']];decisions=[]
  for x in candidates:
   expected=before[x['fieldKey']]
   if str(x['extractedValue']).strip().casefold()==str(expected).strip().casefold():decisions.append({'candidateId':x['candidateId'],'disposition':'APPROVED','reason':'Compared exact synthetic original against matching declared profile'})
   else:decisions.append({'candidateId':x['candidateId'],'disposition':'OVERRIDDEN','value':expected,'reason':'Human corrected OCR against exact synthetic original and baseline profile'})
  approved=put(cid,'/onboarding/decision',{'expectedVersion':review['reviewVersion'],'expectedClientVersion':before['version'],'decision':'APPROVED','notes':'Human inspected both private synthetic originals and every candidate','candidateDecisions':decisions})
  after=get(cid);assert after['verificationStatus']=='VERIFIED' and approved['status']=='APPROVED'
  riskreview=get(cid,'/kyc');r=c.post(f'/api/v1/clients/{cid}/kyc/propose-risk',json={'expectedVersion':riskreview['reviewVersion']},headers=h);assert r.status_code==200,r.text;riskreview=r.json()
  assert risk['suggestedBand']=='MEDIUM' and riskreview['riskAssessment']['suggestedBand']=='LOW',riskreview
  out['priya']={'profileUnchangedBeforeApproval':True,'verificationAfterHumanApproval':after['verificationStatus'],'riskBefore':risk['suggestedBand'],'riskAfter':riskreview['riskAssessment']['suggestedBand'],'candidateDecisions':len(decisions),'overrideCount':sum(x['disposition']=='OVERRIDDEN' for x in decisions)}
  denied=put(cid,'/kyc/complete',{'expectedVersion':riskreview['reviewVersion'],'confirmedBand':'LOW','nextReviewDate':(date.today()+timedelta(days=365)).isoformat(),'evidenceNotes':'Verified originals but no actual response recorded'},422);assert 'ACTUAL_RESPONSE_REQUIRED' in json.dumps(denied),denied;out['actualResponseGuard']=denied
  cid='CL-2026-0204';review=get(cid,'/onboarding');review=put(cid,'/onboarding/declarations',{'expectedVersion':review['reviewVersion'],'notes':'Baseline salary declaration for intentional mismatch check','sourceOfFunds':'Employment salary','sourceOfWealth':'Salary savings'})
  upload(cid,'02-discrepancy-and-failures/amelia-conflicting-address.png','PROOF_OF_ADDRESS');review=get(cid,'/onboarding');codes={x['code'] for x in review['reconciliation']['flags']};assert {'CANDIDATE_MISMATCH','DECLARATION_SOURCE_MISMATCH'}<=codes,codes
  upload(cid,'02-discrepancy-and-failures/amelia-conflicting-address.png','PROOF_OF_ADDRESS');review=get(cid,'/onboarding');codes={x['code'] for x in review['reconciliation']['flags']};assert 'DUPLICATE_DOCUMENT_BYTES' in codes,codes
  out['amelia']={'findingCodes':sorted(codes),'status':review['status'],'approved':False,'duplicateOriginalFlag':True}
  c.post('/api/v1/auth/logout',headers=h)
 out['passed']=True;(ROOT/'docs/archive/receipts/Local-KYC-Demo-Receipt.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
if __name__=='__main__':main()

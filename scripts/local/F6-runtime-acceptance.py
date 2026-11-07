"""Actual synthetic Daniel KYC workflow; reuse approved originals, never reset."""
import importlib.util
import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
import httpx

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('media_check',Path(__file__).with_name('media-http-check.py'))
helper=importlib.util.module_from_spec(spec);spec.loader.exec_module(helper)
CID='CL-2026-0205'


def main():
    receipt={'syntheticOnly':True,'awsCalls':False,'clientId':CID,'checks':[],
        'scope':'Actual authenticated HTTP KYC with scripted synthetic Agent decisions; no OCR upload or real client contact'}
    with httpx.Client(base_url='http://localhost:8000',timeout=15) as client:
        for attempt in range(2):
            login=client.post('/api/v1/auth/login',json={'email':'weiming.tan@staff.scroogebank.internal','password':'LocalOnly!301','totp':helper.totp()})
            if login.status_code==200:break
            if attempt==0:time.sleep(31-time.time()%30)
        assert login.status_code==200,login.text
        headers={'X-CSRF-Token':client.cookies['csrf_token']}
        base=f'/api/v1/clients/{CID}'
        def get(path):
            response=client.get(base+path);assert response.status_code==200,response.text;return response.json()
        def change(method,path,body,status=200):
            response=client.request(method,base+path,json=body,headers=headers)
            assert response.status_code==status,response.text
            return response.json()
        try:
            evidence=get('/onboarding');assert evidence['status']=='APPROVED'
            originals=sorted(job['evidenceId'] for job in evidence['activeOcrJobs'])
            review=get('/kyc');assert review['reviewStatus']!='COMPLETED'
            assert not review['riskAssessment']['isConfirmedByStaff']
            receipt['checks'].append({'case':'Unknown factors do not become confirmed LOW','passed':True})
            factors={key:False for key in ('pepIndicator','highRiskGeography','complexOwnership','multipleWealthSources','materialUnresolvedDiscrepancy','missingImportantEvidence')}
            factors['multipleWealthSources']=True
            review=change('PUT','/kyc/risk-inputs',{'expectedVersion':review['reviewVersion'],
                'reason':'Synthetic scenario determinations: inspected approved portfolio/employment originals and fictional declarations; no real sanctions screening claimed.',**factors})
            assert not review['riskAssessment']['isProvisional']
            day=datetime.now(timezone(timedelta(hours=8))).date()
            next_date=(day+timedelta(days=review['riskAssessment']['intervalDays']['LOW'])).isoformat()
            review=change('PUT','/kyc/confirm-risk',{'expectedVersion':review['reviewVersion'],
                'confirmedBand':'LOW','reason':'Reviewed current synthetic factors and approved evidence; one known multiple-source point under prototype policy.', 'nextReviewDate':next_date})
            completion={'expectedVersion':review['reviewVersion'],'confirmedBand':'LOW',
                'nextReviewDate':next_date,'evidenceNotes':'Synthetic Agent reviewed original approved evidence and the actual recorded response.'}
            refused=change('PUT','/kyc/complete',completion,422)
            assert refused['detail']['code']=='ACTUAL_RESPONSE_REQUIRED'
            receipt['checks'].append({'case':'Confirmation alone cannot complete review','code':refused['detail']['code'],'passed':True})
            target=get('')['phone']
            review=change('POST','/kyc/contacts',{'expectedVersion':review['reviewVersion'],
                'channel':'PHONE','target':target,'contactEvidence':'Simulated successful local phone contact; no real call placed.'})
            anchor=review['responseDeadlineDate'];attempt_id=review['contactAttempts'][0]['id']
            review=change('POST','/kyc/contacts',{'expectedVersion':review['reviewVersion'],
                'channel':'PHONE','target':target,'contactEvidence':'Second simulated contact; must preserve first response deadline.'})
            assert review['responseDeadlineDate']==anchor
            review=change('POST','/kyc/response',{'expectedVersion':review['reviewVersion'],
                'contactAttemptId':attempt_id,'evidenceNotes':'Synthetic client response recorded: confirmed unchanged details and approved evidence.'})
            review=change('POST','/kyc/hold',{'expectedVersion':review['reviewVersion'],
                'reason':'Synthetic temporary HOLD to demonstrate unresolved-review completion guard.'})
            refused=change('PUT','/kyc/complete',{**completion,'expectedVersion':review['reviewVersion']},422)
            assert refused['detail']['code']=='CANNOT_COMPLETE_ON_HOLD'
            review=change('POST','/kyc/resolve-hold',{'expectedVersion':review['reviewVersion'],
                'reason':'Synthetic response and existing original evidence inspected; HOLD resolved explicitly.'})
            review=change('PUT','/kyc/complete',{**completion,'expectedVersion':review['reviewVersion']})
            assert review['reviewStatus']=='COMPLETED' and len(review['completionHistory'])==1
            assert review['riskAssessment']['nextReviewDate']==next_date
            after=get('/onboarding')
            assert sorted(job['evidenceId'] for job in after['activeOcrJobs'])==originals
            assert after['reviewVersion']==evidence['reviewVersion']
            closed=change('PUT','/kyc/complete',{**completion,'expectedVersion':review['reviewVersion']},409)
            assert closed['detail']['code']=='REVIEW_CLOSED'
            receipt.update(passed=True,reusedEvidenceIds=originals,onboardingVersion=after['reviewVersion'],
                final={'reviewStatus':review['reviewStatus'],'reviewVersion':review['reviewVersion'],
                    'confirmedBand':'LOW','nextReviewDate':next_date,'responseDeadlineDate':anchor,
                    'completionHistory':review['completionHistory']})
            receipt['checks'].append({'case':'Contact anchor, actual response, HOLD refusal/resolution, completion and duplicate refusal','passed':True})
        finally:
            client.post('/api/v1/auth/logout',headers=headers)
            (ROOT/'docs/archive/local-acceptance/F6-Runtime-Receipt.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
    print(json.dumps({'passed':receipt.get('passed',False),'reusedOriginals':len(receipt.get('reusedEvidenceIds',[]))}))


if __name__=='__main__':main()

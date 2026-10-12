"""Channel documents obey the same formal evidence-cycle boundary."""
from app import db, records, storage
from test_features import api
from email.message import EmailMessage


def message():
    email=EmailMessage()
    email['Message-ID']='<synthetic-cycle-check@example.test>'
    email['Subject']='Synthetic evidence attachment'
    email.set_content('Please review the attached fictional statement.')
    email.add_attachment(b'%PDF-1.4\nsynthetic test bytes',maintype='application',subtype='pdf',filename='synthetic.pdf')
    email.get_payload()[-1]['X-Document-Type']='BANK_STATEMENT'
    return email.as_string()


def test_duplicate_email_reuses_registered_original_and_closed_cycle_cannot_append(api):
    url='/api/v1/clients/client-1/email-intake'
    payload=message()
    first=api.post(url,json={'mime':payload})
    assert first.status_code==201,first.text
    second=api.post(url,json={'mime':payload})
    assert second.status_code==201,second.text
    assert first.json()['attachmentIds']==second.json()['attachmentIds']
    with db.tx() as conn:
        assert len(records.list_records(conn,'evidence','client-1'))==1
        records.save(conn,'onboarding',{'id':'client-1','clientId':'client-1','status':'APPROVED','version':1,'reviewVersion':1},'client-1')
    # Previously accepted duplicate is still idempotent after approval.
    assert api.post(url,json={'mime':payload}).status_code==201
    fresh=payload.replace('synthetic-cycle-check','new-cycle-check')
    refused=api.post(url,json={'mime':fresh})
    assert refused.status_code==409,refused.text
    assert refused.json()['detail']['code']=='REVIEW_CLOSED'
    with db.tx() as conn:
        assert len(records.list_records(conn,'evidence','client-1'))==1


def test_upload_registered_before_review_decision_cannot_accept_late_bytes(api):
    raw=b'%PDF-1.4\nsynthetic test bytes'
    registered=api.post('/api/v1/clients/client-1/evidence-uploads',json={
        'fileName':'synthetic.pdf','mimeType':'application/pdf','fileSizeBytes':len(raw),'documentType':'BANK_STATEMENT'})
    assert registered.status_code==202,registered.text
    with db.tx() as conn:
        records.save(conn,'onboarding',{'id':'client-1','clientId':'client-1','status':'APPROVED','version':1,'reviewVersion':1},'client-1')
    refused=api.put(registered.json()['directUploadUrl'],content=raw,headers={'Content-Type':'application/pdf'})
    assert refused.status_code==409,refused.text
    with db.tx() as conn:
        row=conn.execute('SELECT accepted_path FROM uploads WHERE id=?',(registered.json()['evidenceId'],)).fetchone()
        assert row['accepted_path'] is None

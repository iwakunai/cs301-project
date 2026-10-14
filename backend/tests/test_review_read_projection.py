"""A read must not present an outdated confirmation as a current decision."""
from app import db, records, risk
from test_features import api, determine_risk


def test_changed_client_clears_visible_confirmation_without_writing_history(api):
    review = determine_risk(api)
    response = api.put('/api/v1/clients/client-1/kyc/confirm-risk', json={
        'expectedVersion': review['reviewVersion'], 'confirmedBand': 'LOW',
        'reason': 'Synthetic Agent inspected current inputs.',
        'nextReviewDate': risk.next_review_date('LOW')})
    assert response.status_code == 200, response.text
    confirmed = response.json()
    with db.tx() as conn:
        client = records.load(conn, 'client', 'client-1')
        client['address'] = '20 Changed Synthetic Street'
        records.save(conn, 'client', client, expected=client['version'])
        before = conn.execute('SELECT COUNT(*) AS n FROM revisions').fetchone()['n']
    projected = api.get('/api/v1/clients/client-1/kyc').json()
    assert projected['riskAssessment']['isConfirmedByStaff'] is False
    assert projected['riskAssessment']['isProvisional'] is True
    assert projected['riskAssessment']['previousConfirmation']['confirmedBand'] == 'LOW'
    assert projected['reviewVersion'] == confirmed['reviewVersion']
    with db.tx() as conn:
        assert records.load(conn, 'kyc', 'client-1')['riskAssessment']['isConfirmedByStaff'] is True
        assert conn.execute('SELECT COUNT(*) AS n FROM revisions').fetchone()['n'] == before

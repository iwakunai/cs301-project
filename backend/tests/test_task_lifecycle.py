"""Real task versions, dismissal and previously queued reminder fencing."""
from datetime import datetime, timedelta, timezone
from app import db, features, jobs, records, risk
from test_features import api


def create_task(api):
    response = api.post('/api/v1/clients/client-1/tasks', json={
        'title': 'Review original statement', 'description': 'Synthetic Agent follow-up.',
        'dueDate': risk.project_today().isoformat(), 'priority': 'MEDIUM'})
    assert response.status_code == 201, response.text
    return response.json()


def test_edit_task_preserves_identity_and_rejects_stale_write(api):
    task = create_task(api)
    path = f"/api/v1/clients/client-1/tasks/{task['id']}"
    response = api.patch(path, json={'expectedVersion': task['version'],
        'title': 'Check receipt of the current statement', 'priority': 'HIGH',
        'dueDate': (risk.project_today() + timedelta(days=3)).isoformat()})
    assert response.status_code == 200, response.text
    edited = response.json()
    assert edited['id'] == task['id'] and edited['status'] == 'PENDING'
    assert edited['title'] == 'Check receipt of the current statement'
    assert edited['version'] > task['version']
    assert api.patch(path, json={'expectedVersion': task['version'], 'status': 'CANCELLED'}).status_code == 409
    assert len(api.get('/api/v1/clients/client-1/tasks').json()) == 1


def test_dismissal_preserves_history_and_suppresses_queued_reminder(api):
    task = create_task(api)
    with db.tx() as conn:
        features.sweep_due(conn, at=datetime.now(risk.PROJECT_TIMEZONE))
        row = conn.execute("SELECT id FROM jobs WHERE kind='REMINDER'").fetchone()
        assert row
        queued = jobs.get(conn, row['id'])
    response = api.patch(f"/api/v1/clients/client-1/tasks/{task['id']}", json={
        'expectedVersion': task['version'], 'status': 'CANCELLED', 'inAppReminderEnabled': False})
    assert response.status_code == 200, response.text
    with db.tx() as conn:
        result = features.execute_job(conn, queued)
        assert result['suppressed'] is True
        assert not records.list_records(conn, 'reminder', 'client-1')
        assert features.sweep_due(conn, at=datetime.now(risk.PROJECT_TIMEZONE))['remindersQueued'] == 0
        assert records.load(conn, 'task', task['id'])['status'] == 'CANCELLED'
        assert conn.execute("SELECT COUNT(*) AS n FROM revisions WHERE kind='task' AND entity_id=?", (task['id'],)).fetchone()['n'] >= 2
    dismissed = response.json()
    restored = api.patch(f"/api/v1/clients/client-1/tasks/{task['id']}", json={
        'expectedVersion': dismissed['version'], 'status': 'PENDING', 'inAppReminderEnabled': True})
    assert restored.status_code == 200
    with db.tx() as conn:
        assert features.sweep_due(conn, at=datetime.now(risk.PROJECT_TIMEZONE))['remindersQueued'] == 1


def test_task_change_requires_current_owner_and_correct_parent(api):
    task = create_task(api)
    response = api.patch(f"/api/v1/clients/client-2/tasks/{task['id']}", json={
        'expectedVersion': task['version'], 'status': 'CANCELLED'})
    assert response.status_code == 403
    assert api.get('/api/v1/clients/client-1/tasks').json()[0]['status'] == 'PENDING'


def test_due_sweep_uses_singapore_calendar_at_utc_boundary(api):
    task=create_task(api)
    assert api.patch(f"/api/v1/clients/client-1/tasks/{task['id']}",json={
        'expectedVersion':task['version'],'dueDate':'2026-10-09'}).status_code==200
    with db.tx() as conn:
        assert features.sweep_due(conn,at=datetime(2026,10,8,15,59,tzinfo=timezone.utc))['remindersQueued']==0
        assert features.sweep_due(conn,at=datetime(2026,10,8,16,0,tzinfo=timezone.utc))['remindersQueued']==1

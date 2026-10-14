import React from 'react';
import { createRoot } from 'react-dom/client';
import { ApiContext } from '../../src/api';
import type { ApiClient } from '../../src/api/types';
import type { FollowUpTask } from '../../src/types';
import { FollowUpTasksTab } from '../../src/features/interactions/FollowUpTasksTab';
import '../../src/index.css';
import '../../src/design-system.css';

// Page-memory API only. Never contacts a server or changes a real client/demo.
const today = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Singapore', year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date());
let failNext = false;
let rows: FollowUpTask[] = [
  { id: 'completed', title: 'Completed address review', status: 'COMPLETED', dueDate: '2026-01-01', priority: 'LOW' },
  { id: 'pending', title: 'Send progress update', status: 'PENDING', dueDate: '2026-12-14', priority: 'HIGH' },
  { id: 'progress', title: 'Review payslip', status: 'IN_PROGRESS', dueDate: today, priority: 'MEDIUM' },
  { id: 'dismissed', title: 'Dismissed duplicate call', status: 'CANCELLED', dueDate: '2026-01-02', priority: 'LOW' },
  { id: 'overdue', title: 'Check overdue bill', status: 'PENDING', dueDate: '2026-01-03', priority: 'HIGH' },
].map(row => ({ ...row, clientId: 'fixture', description: `Synthetic task: ${row.title}.`, version: 1,
  inAppReminderEnabled: !['COMPLETED', 'CANCELLED'].includes(row.status), reminderNotice: 'Synthetic staff reminder',
  createdAt: '2026-01-01T00:00:00Z', updatedAt: '2026-01-01T00:00:00Z' })) as FollowUpTask[];
const fixtureApi = {
  listFollowUpTasks: async () => structuredClone(rows),
  listReminders: async () => rows.map(row => ({ id: `reminder:${row.id}:${row.version}`, taskId: row.id, title: row.title,
    status: 'DELIVERED', createdAt: '2026-01-01T00:00:00Z', notice: 'Synthetic reminder history only' })),
  updateFollowUpTask: async (_client: string, id: string, changes: Partial<FollowUpTask>, version: number) => {
    if (failNext) { failNext = false; throw new Error('Synthetic update failure: task unchanged.'); }
    const index = rows.findIndex(row => row.id === id);
    if (index < 0 || rows[index].version !== version) throw new Error('Synthetic version conflict.');
    rows[index] = { ...rows[index], ...changes, version: version + 1 };
    return structuredClone(rows[index]);
  },
  createFollowUpTask: async (_client: string, changes: FollowUpTask) => {
    const row = { ...changes, id: `created-${rows.length}`, clientId: 'fixture', version: 1,
      createdAt: new Date().toISOString(), updatedAt: new Date().toISOString() };
    rows.push(row); return structuredClone(row);
  },
} as unknown as ApiClient;
createRoot(document.getElementById('root')!).render(<ApiContext.Provider value={fixtureApi}>
  <main className="workspace-main" style={{ maxWidth: 1120, margin: '0 auto', padding: 16 }}>
    <aside className="mb-5 text-sm">Synthetic component check — changes exist only in this page. <button className="task-button task-button-secondary" onClick={() => { failNext = true; }}>Fail next update</button></aside>
    <FollowUpTasksTab clientId="fixture" />
  </main>
</ApiContext.Provider>);

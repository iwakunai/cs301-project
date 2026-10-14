import React, { useState, useEffect } from 'react';
import { useApi } from '../../api';
import { FollowUpTask, TaskStatus } from '../../types';
import { StatusBadge, Modal, Alert, PageHeader, SectionHeader, EmptyState, Skeleton } from '../../components/UI';
import './workspace.css';
import {
  CheckSquare,
  Clock,
  Bell,
  CheckCircle2,
  Plus,
  Pencil,
  Loader2,
  RefreshCw,
  AlertCircle,
  Info,
  Search,
  CalendarDays
} from 'lucide-react';

interface FollowUpTasksTabProps {
  clientId: string;
}

export const FollowUpTasksTab: React.FC<FollowUpTasksTabProps> = ({ clientId }) => {
  const api = useApi();

  const [tasks, setTasks] = useState<FollowUpTask[]>([]);
  const [reminders, setReminders] = useState<Array<{ id: string; taskId: string; title: string; status: string; createdAt: string; notice: string }>>([]);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [updatingTaskId, setUpdatingTaskId] = useState<string | null>(null);
  const [statusFilter, setStatusFilter] = useState<'ALL' | TaskStatus>('ALL');
  const [taskFilter, setTaskFilter] = useState<'all' | 'overdue' | 'today' | 'high'>('all');
  const [taskSearch, setTaskSearch] = useState('');
  const todayParts = new Intl.DateTimeFormat('en-SG', { year: 'numeric', month: '2-digit', day: '2-digit', timeZone: 'Asia/Singapore' }).formatToParts(new Date());
  const today = ['year', 'month', 'day'].map(part => todayParts.find(item => item.type === part)?.value).join('-');

  // Create Task Modal
  const [isCreateOpen, setIsCreateOpen] = useState<boolean>(false);
  const [editingTask, setEditingTask] = useState<FollowUpTask | null>(null);
  const [form, setForm] = useState({
    title: '',
    description: '',
    priority: 'MEDIUM' as 'LOW' | 'MEDIUM' | 'HIGH',
    dueDate: new Date(Date.now() + 7 * 86400000).toISOString().split('T')[0],
    inAppReminderEnabled: true
  });
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);

  const fetchTasks = async () => {
    setIsLoading(true);
    setErrorMessage(null);
    try {
      const [data, delivered] = await Promise.all([api.listFollowUpTasks(clientId), api.listReminders(clientId)]);
      setTasks(data);
      setReminders(delivered);
    } catch (err: any) {
      setErrorMessage(err.message || 'Failed to fetch tasks.');
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    fetchTasks();
  }, [clientId]);

  const handleUpdateStatus = async (taskId: string, newStatus: TaskStatus) => {
    const task = tasks.find(item => item.id === taskId);
    if (!task) { setErrorMessage('Refresh tasks before changing this task.'); return; }
    setUpdatingTaskId(taskId);
    setErrorMessage(null);
    try {
      const keepRemindersOff = ['COMPLETED', 'CANCELLED'].includes(newStatus) ||
        ['COMPLETED', 'CANCELLED'].includes(task.status);
      await api.updateFollowUpTask(clientId, taskId, {
        status: newStatus,
        inAppReminderEnabled: keepRemindersOff ? false : task.inAppReminderEnabled
      }, task.version || 1);
      await fetchTasks();
    } catch (err: any) {
      setErrorMessage(err.message || 'Failed to update task status.');
    } finally {
      setUpdatingTaskId(null);
    }
  };

  const handleCreateTask = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsSubmitting(true);
    setErrorMessage(null);
    try {
      const fields = {
        title: form.title,
        description: form.description,
        priority: form.priority,
        dueDate: form.dueDate,
        inAppReminderEnabled: form.inAppReminderEnabled,
      };
      if (editingTask) {
        await api.updateFollowUpTask(clientId, editingTask.id, fields, editingTask.version || 1);
      } else {
        await api.createFollowUpTask(clientId, { ...fields,
        status: 'PENDING',
        reminderNotice: form.inAppReminderEnabled
          ? `Enabled for due-date dispatch on ${form.dueDate}; in-app staff only.`
          : 'Reminders disabled'
        });
      }
      setIsCreateOpen(false);
      setEditingTask(null);
      setForm({
        title: '',
        description: '',
        priority: 'MEDIUM',
        dueDate: new Date(Date.now() + 7 * 86400000).toISOString().split('T')[0],
        inAppReminderEnabled: true
      });
      fetchTasks();
    } catch (err: any) {
      setErrorMessage(err.message || 'Failed to create task.');
    } finally {
      setIsSubmitting(false);
    }
  };

  const resetFilters = () => { setStatusFilter('ALL'); setTaskFilter('all'); setTaskSearch(''); };
  const hasFilters = statusFilter !== 'ALL' || taskFilter !== 'all' || taskSearch !== '';
  const showActiveShortcuts = !['COMPLETED', 'CANCELLED'].includes(statusFilter);
  const statusOptions = [
    { value: 'ALL', label: 'All tasks' },
    { value: 'PENDING', label: 'Pending' },
    { value: 'IN_PROGRESS', label: 'In progress' },
    { value: 'COMPLETED', label: 'Completed' },
    { value: 'CANCELLED', label: 'Dismissed' },
  ] as const;
  const visibleTasks = tasks.filter((t) => {
    const closed = ['COMPLETED', 'CANCELLED'].includes(t.status);
    if (statusFilter === 'ALL' ? t.status === 'CANCELLED' : t.status !== statusFilter) return false;
    if (taskFilter === 'overdue' && (closed || t.dueDate >= today)) return false;
    if (taskFilter === 'today' && (closed || t.dueDate !== today)) return false;
    if (taskFilter === 'high' && (closed || t.priority !== 'HIGH')) return false;
    return `${t.title} ${t.description}`.toLowerCase().includes(taskSearch.toLowerCase());
  }).sort((a, b) => Number(a.status === 'COMPLETED') - Number(b.status === 'COMPLETED') ||
    a.dueDate.localeCompare(b.dueDate) || a.id.localeCompare(b.id));
  const visibleReminders = reminders.filter(reminder => visibleTasks.some(task => task.id === reminder.taskId));

  const openEdit = (task: FollowUpTask) => {
    setEditingTask(task);
    setForm({title:task.title, description:task.description, priority:task.priority,
      dueDate:task.dueDate, inAppReminderEnabled:task.inAppReminderEnabled});
    setErrorMessage(null);
    setIsCreateOpen(true);
  };

  return (
    <div className="interaction-task-workspace space-y-5">
      <PageHeader eyebrow="Relationship workspace" title="Follow-up tasks" description="Turn client commitments into clear next steps, with dates and staff reminders." actions={<button onClick={() => {
          setEditingTask(null); setErrorMessage(null);
          setForm({title:'',description:'',priority:'MEDIUM',dueDate:new Date(Date.now()+7*86400000).toISOString().split('T')[0],inAppReminderEnabled:true});
          setIsCreateOpen(true);
        }} className="task-button task-button-primary"><Plus size={17} />Create task</button>} />

      {errorMessage && <Alert type="error" title="Task could not be updated" onDismiss={() => setErrorMessage(null)}>{errorMessage}</Alert>}

      <div className="task-filter-toolbar">
        <label className="interaction-search"><Search size={16} aria-hidden="true" /><input aria-label="Search follow-up tasks" value={taskSearch} onChange={event => setTaskSearch(event.target.value)} placeholder="Find a task" /></label>
        <label className="task-status-filter">Status
          <select aria-label="Task status" value={statusFilter} onChange={event => {
            setStatusFilter(event.target.value as 'ALL' | TaskStatus);
            if (['COMPLETED', 'CANCELLED'].includes(event.target.value)) setTaskFilter('all');
          }}>{statusOptions.map(option => <option key={option.value} value={option.value}>{option.label}</option>)}</select>
        </label>
        <button onClick={fetchTasks} disabled={isLoading || !!updatingTaskId} className="task-button task-button-secondary"><RefreshCw size={16} className={isLoading ? 'animate-spin' : ''} />Refresh</button>
      </div>
      <div className="task-filter-summary">
        <p role="status">{isLoading ? 'Loading tasks…' : `${visibleTasks.length} matching task${visibleTasks.length === 1 ? '' : 's'}`}</p>
        {hasFilters && <button onClick={resetFilters} className="task-button task-button-quiet">Reset filters</button>}
      </div>
      {showActiveShortcuts && <div className="task-active-shortcuts">
        <span>Quick filters · unfinished only</span>
        <div className="interaction-filter-group" aria-label="Filter unfinished tasks">{([{value:'all',label:'No shortcut'},{value:'overdue',label:'Overdue'},{value:'today',label:'Due today'},{value:'high',label:'High priority'}] as const).map(filter => <button key={filter.value} onClick={() => setTaskFilter(filter.value)} aria-pressed={taskFilter === filter.value}>{filter.label}</button>)}</div>
      </div>}

      <div className="task-reminder-note">
        <Info size={18} className="shrink-0 mt-0.5" />
        <div><p>Reminders notify staff in this workspace. They never message the client.</p>
          <details className="mt-1"><summary className="cursor-pointer text-sm font-medium text-neutral-600">How reminders and history work</summary>
            <p className="mt-2 text-sm leading-relaxed">Enabled reminders wait for the due date; delivered means the worker saved a notification. Completing or dismissing stops reminders. Restore keeps them off until you enable them using Edit.</p>
          </details>
        </div>
      </div>

      <section aria-label="Client follow-up tasks" aria-busy={isLoading} className="space-y-3">
        <SectionHeader title={statusOptions.find(option => option.value === statusFilter)!.label} description={`Dates follow the Singapore calendar. ${statusFilter === 'ALL' ? 'Unfinished tasks appear first; use Status to view dismissed tasks.' : ''}`} />
        {isLoading && !tasks.length ? <div role="status" aria-label="Loading tasks" className="space-y-3"><Skeleton className="w-full h-36" /><Skeleton className="w-full h-36" /></div> : !visibleTasks.length ? <EmptyState icon={<CheckSquare size={26} />} title={tasks.length ? 'No tasks match your filters' : 'No follow-up tasks yet'} description={tasks.length ? 'Reset the filters or choose another status, including Dismissed to find tasks you can restore.' : 'Create a commitment here or select a follow-up while reviewing an interaction draft.'} action={hasFilters ? <button className="task-button task-button-secondary" onClick={resetFilters}>Reset filters</button> : undefined} /> : visibleTasks.map(t => {
          const closed = ['COMPLETED', 'CANCELLED'].includes(t.status);
          const delivered = reminders.some(reminder => reminder.id === `reminder:${t.id}:${t.version || 1}`);
          const busy = updatingTaskId === t.id;
          return <article key={t.id} aria-label={`Task: ${t.title}`} className={`task-card ${closed ? 'task-card-closed' : ''}`}>
            <div className="task-card-body">
              <div className="flex flex-wrap gap-2 items-center mb-3"><StatusBadge status={t.status === 'CANCELLED' ? 'DISMISSED' : t.status} variant={t.status === 'COMPLETED' ? 'success' : t.status === 'IN_PROGRESS' ? 'warning' : closed ? 'neutral' : 'info'} />{!closed && t.dueDate < today && <StatusBadge status="OVERDUE" variant="danger" />}<span className={`task-priority ${t.priority === 'HIGH' ? 'text-rose-700' : 'text-neutral-500'}`}>{t.priority.toLowerCase()} priority</span></div>
              <h3 className="task-title">{t.title}</h3>
              <p className="task-description">{t.description}</p>
              <div className="task-metadata"><span><CalendarDays size={16} />Due {new Intl.DateTimeFormat('en-SG', {day:'numeric',month:'short',year:'numeric',timeZone:'Asia/Singapore'}).format(new Date(`${t.dueDate}T00:00:00+08:00`))}</span><span><Bell size={16} />{!t.inAppReminderEnabled ? 'Reminders off' : delivered ? 'Delivered in-app' : 'Reminder scheduled'}</span></div>
              <details className="task-reference"><summary>Task reference</summary><p>{t.id}</p></details>
            </div>
            <footer className="task-actions" aria-label={`Actions for ${t.title}`}>
              <div className="task-progress-actions">
                {t.status === 'PENDING' && <button disabled={!!updatingTaskId} onClick={() => handleUpdateStatus(t.id, 'IN_PROGRESS')} className="task-button task-button-secondary"><Clock size={16} />Start task</button>}
                {!closed && <button disabled={!!updatingTaskId} onClick={() => handleUpdateStatus(t.id, 'COMPLETED')} className="task-button task-button-primary">{busy ? <Loader2 size={16} className="animate-spin" /> : <CheckCircle2 size={16} />}Complete</button>}
                {closed && <button disabled={!!updatingTaskId} onClick={() => handleUpdateStatus(t.id, 'PENDING')} className="task-button task-button-secondary">{busy && <Loader2 size={16} className="animate-spin" />}Restore task</button>}
              </div>
              {!closed && <div className="task-manage-actions"><button disabled={!!updatingTaskId} onClick={() => openEdit(t)} className="task-button task-button-quiet"><Pencil size={16} />Edit</button><button disabled={!!updatingTaskId} onClick={() => handleUpdateStatus(t.id, 'CANCELLED')} className="task-button task-button-quiet">Dismiss task</button></div>}
            </footer>
          </article>;
        })}
      </section>

      {visibleReminders.length > 0 && <details className="interaction-delivered-reminders"><summary><Bell size={16} aria-hidden="true" />Delivered staff reminders <span>{visibleReminders.length}</span></summary><div className="space-y-3">{visibleReminders.map(reminder => <article key={reminder.id} className="border-b border-neutral-100 pb-3 text-sm"><div className="flex flex-wrap items-center justify-between gap-3"><strong>{reminder.title}</strong><StatusBadge status={reminder.status} variant="info" /></div><p className="text-xs text-neutral-500 mt-1">{new Intl.DateTimeFormat('en-SG', {day:'numeric',month:'short',year:'numeric',hour:'2-digit',minute:'2-digit',timeZone:'Asia/Singapore'}).format(new Date(reminder.createdAt))} · {reminder.notice}</p></article>)}</div></details>}
      {/* Create Task Modal */}
      <Modal
        isOpen={isCreateOpen}
        onClose={() => setIsCreateOpen(false)}
        title={editingTask ? 'Edit Follow-Up Task' : 'Create Follow-Up Task'}
        description={editingTask ? 'Change the action, date, priority or reminder settings.' : 'Adds an actionable item to the client relationship workspace.'}
      >
        <form onSubmit={handleCreateTask} className="space-y-4">
          {errorMessage && <Alert type="error" title="Task could not be saved">{errorMessage}</Alert>}
          <div>
            <label className="block text-sm font-semibold text-neutral-700 mb-1">Task Title</label>
            <input aria-label="Task Title"
              type="text"
              required
              maxLength={200}
              value={form.title}
              onChange={(e) => setForm({ ...form, title: e.target.value })}
              placeholder="e.g. Forward revised mandate form"
              className="w-full text-sm border border-neutral-300 rounded-lg px-3 py-2 focus:outline-hidden focus:ring-1 focus:ring-neutral-900"
            />
          </div>

          <div>
            <label className="block text-sm font-semibold text-neutral-700 mb-1">Task Description</label>
            <textarea aria-label="Task Description"
              rows={3}
              maxLength={4000}
              required
              value={form.description}
              onChange={(e) => setForm({ ...form, description: e.target.value })}
              placeholder="Describe concrete deliverables and staff instructions..."
              className="w-full text-sm border border-neutral-300 rounded-lg p-3 focus:outline-hidden focus:ring-1 focus:ring-neutral-900"
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-sm font-semibold text-neutral-700 mb-1">Priority</label>
              <select aria-label="Priority"
                value={form.priority}
                onChange={(e) => setForm({ ...form, priority: e.target.value as any })}
                className="w-full text-sm border border-neutral-300 rounded-lg px-3 py-2 bg-white focus:outline-hidden focus:ring-1 focus:ring-neutral-900"
              >
                <option value="LOW">Low</option>
                <option value="MEDIUM">Medium</option>
                <option value="HIGH">High</option>
              </select>
            </div>

            <div>
              <label className="block text-sm font-semibold text-neutral-700 mb-1">Due Date</label>
              <input aria-label="Due Date"
                type="date"
                required
                value={form.dueDate}
                onChange={(e) => setForm({ ...form, dueDate: e.target.value })}
                className="w-full text-sm border border-neutral-300 rounded-lg px-3 py-2 focus:outline-hidden focus:ring-1 focus:ring-neutral-900"
              />
            </div>
          </div>

          <div className="flex items-center gap-2 pt-2">
            <input
              type="checkbox"
              id="reminder-check"
              checked={form.inAppReminderEnabled}
              onChange={(e) => setForm({ ...form, inAppReminderEnabled: e.target.checked })}
              className="rounded border-neutral-300 text-neutral-900 focus:ring-0"
            />
            <label htmlFor="reminder-check" className="text-sm text-neutral-700 font-medium cursor-pointer">
              Enable in-app staff workspace reminder (Staff notice only)
            </label>
          </div>

          <div className="dialog-actions flex justify-end gap-2 pt-4 border-t border-neutral-100">
            <button data-dialog-cancel
              type="button"
              onClick={() => setIsCreateOpen(false)}
              className="px-4 py-2 text-sm font-medium text-neutral-600 hover:bg-neutral-100 rounded-lg transition-colors"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={isSubmitting}
              className="px-4 py-2 text-sm font-semibold text-white bg-blue-600 hover:bg-blue-700 rounded-lg transition-colors flex items-center gap-1.5 shadow-xs disabled:opacity-50"
            >
              {isSubmitting && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
              Save Task
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
};

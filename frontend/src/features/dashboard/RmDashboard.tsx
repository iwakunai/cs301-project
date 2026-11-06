import React, { useState, useEffect, useRef } from 'react';
import { useApi } from '../../api';
import { useAuth } from '../../auth/AuthContext';
import { ClientProfile, FollowUpTask } from '../../types';
import { StatusBadge, DataTable, Alert, PageHeader, EmptyState, SectionHeader, Skeleton } from '../../components/UI';
import { ArrowRight, ChevronRight, RefreshCw, FolderOpen, Clock, ShieldCheck, CheckSquare } from 'lucide-react';

interface RmDashboardProps {
  onNavigateToClients: () => void;
  onSelectClient: (clientId: string, tab?: string) => void;
}

export const RmDashboard: React.FC<RmDashboardProps> = ({ onNavigateToClients, onSelectClient }) => {
  const api = useApi();
  const { currentUser } = useAuth();
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [clients, setClients] = useState<ClientProfile[]>([]);
  const [totalClients, setTotalClients] = useState(0);
  const [tasks, setTasks] = useState<FollowUpTask[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [tasksLoaded, setTasksLoaded] = useState(false);
  const [clientsLoaded, setClientsLoaded] = useState(false);
  const requestSequence = useRef(0);

  const loadDashboardData = async () => {
    const sequence = ++requestSequence.current;
    setIsLoading(true);
    setErrorMessage(null);
    setTasksLoaded(false);
    setClientsLoaded(false);
    setTasks([]);
    try {
      const result = await api.listClients({ pageSize: 10 });
      if (sequence !== requestSequence.current) return;
      setClients(result.items);
      setTotalClients(result.total);
      setClientsLoaded(true);
      const followUps = await api.listFollowUpTasksForClients(result.items.map(client => client.id));
      if (sequence !== requestSequence.current) return;
      setTasks(followUps);
      setTasksLoaded(true);
    } catch (error: any) {
      if (sequence === requestSequence.current) setErrorMessage(error.message || 'Your workspace could not be refreshed. Try again.');
    } finally {
      if (sequence === requestSequence.current) setIsLoading(false);
    }
  };

  // Key on identity: every session refresh (60 s, focus) replaces the currentUser object.
  useEffect(() => { loadDashboardData(); }, [currentUser?.id]);

  const today = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Singapore', year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date());
  const openTasks = tasks.filter(task => ['PENDING', 'IN_PROGRESS'].includes(task.status)).sort((a, b) => a.dueDate.localeCompare(b.dueDate));
  const overdueCount = openTasks.filter(task => task.dueDate < today).length;
  const reviewClients = clients.filter(client => client.verificationStatus !== 'VERIFIED' || !client.riskConfirmed || client.riskBand === 'HIGH');
  const clientName = (id: string) => {
    const client = clients.find(item => item.id === id);
    return client ? `${client.firstName} ${client.lastName}` : 'Client follow-up';
  };

  return (
    <div className="space-y-6">
      <PageHeader eyebrow="Relationship management" title="Your working day" description={`Welcome back${currentUser?.name ? `, ${currentUser.name}` : ''}. Start with your commitments, then pick up the next client relationship.`} actions={<><button onClick={loadDashboardData} disabled={isLoading} className="task-button task-button-secondary"><RefreshCw size={16} className={isLoading ? 'animate-spin' : ''} />Refresh</button><button onClick={onNavigateToClients} className="task-button task-button-primary"><FolderOpen size={16} />My clients</button></>} />
      {errorMessage && <Alert type="error" title="Some workspace information is unavailable">{errorMessage} <button className="font-semibold underline ml-2" onClick={loadDashboardData}>Try again</button></Alert>}

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        {[
          { label: 'Clients in this overview', value: clientsLoaded ? clients.length : '—', note: clientsLoaded ? `${totalClients} in your assigned directory` : 'Client directory unavailable', icon: <FolderOpen size={18} /> },
          { label: 'Open commitments', value: tasksLoaded ? openTasks.length : '—', note: 'Across the clients shown below', icon: <CheckSquare size={18} /> },
          { label: 'Overdue commitments', value: tasksLoaded ? overdueCount : '—', note: 'Due before today in Singapore', icon: <Clock size={18} /> }
        ].map(metric => <div key={metric.label} className="dashboard-metric bg-white border border-neutral-200 rounded-lg p-5"><div className="flex items-center justify-between text-sm text-neutral-500"><span>{metric.label}</span>{metric.icon}</div>{isLoading ? <Skeleton className="h-9 w-16 my-2" /> : <div className="dashboard-metric-value text-3xl text-neutral-900 font-semibold tabular-nums mt-2">{metric.value}</div>}<p className="text-xs text-neutral-500 mt-2">{metric.note}</p></div>)}
      </div>
      <p className="dashboard-scope-note">This overview covers up to the first 10 assigned clients and their follow-ups. Open My clients for the complete directory.</p>

      <div className="grid grid-cols-1 xl:grid-cols-5 gap-6">
        <section className="xl:col-span-3 bg-white border border-neutral-200 rounded-lg p-5 space-y-4">
          <SectionHeader title="Commitments needing attention" description="Open tasks, ordered by due date. Open a task to review its client context." actions={<span className="text-xs text-neutral-500">Singapore dates</span>} />
          {isLoading ? <div className="space-y-3">{[1, 2, 3].map(item => <Skeleton key={item} className="h-24 w-full" />)}</div> : !tasksLoaded ? <EmptyState title="Follow-ups unavailable" description="Refresh your workspace to retrieve current commitments." action={<button onClick={loadDashboardData} className="task-button task-button-secondary">Try again</button>} /> : openTasks.length === 0 ? <EmptyState title="No open commitments in this overview" description="The clients shown have no pending or in-progress follow-ups. Other assigned clients may still have work due." icon={<CheckSquare size={24} />} /> : <div className="divide-y divide-neutral-100">{openTasks.slice(0, 5).map(task => {
            const overdue = task.dueDate < today;
            const dueToday = task.dueDate === today;
            return <button key={task.id} onClick={() => onSelectClient(task.clientId, 'tasks')} className="w-full text-left flex items-start justify-between gap-4 py-4 px-2 rounded-lg hover:bg-neutral-50 transition-colors"><div className="min-w-0"><p className="text-xs font-semibold text-neutral-500 mb-1">{clientName(task.clientId)}</p><h3 className="font-semibold text-sm text-neutral-900">{task.title}</h3><p className="text-sm text-neutral-500 line-clamp-2 mt-1">{task.description}</p><div className="flex flex-wrap items-center gap-2 mt-2"><StatusBadge status={task.status} variant="neutral" /><span className="text-xs text-neutral-500">{task.priority.toLowerCase()} priority</span></div></div><div className="shrink-0 text-right"><span className={`block text-xs font-semibold ${overdue ? 'text-rose-700' : dueToday ? 'text-amber-800' : 'text-neutral-500'}`}>{overdue ? 'Overdue' : dueToday ? 'Due today' : 'Upcoming'}</span><time className="block text-sm tabular-nums mt-1" dateTime={task.dueDate}>{task.dueDate}</time><ChevronRight size={16} className="ml-auto mt-3 text-neutral-400" /></div></button>;
          })}</div>}
        </section>
        <section className="xl:col-span-2 bg-white border border-neutral-200 rounded-lg p-5 space-y-4">
          <SectionHeader title="Relationship review" description="Identity and confirmed risk signals for the clients in this overview." />
          {isLoading ? <Skeleton className="h-48 w-full" /> : !clientsLoaded ? <EmptyState title="Review signals unavailable" description="The client directory could not be loaded, so no client has been checked. Refresh your workspace to try again." /> : clients.length === 0 ? <EmptyState title="No clients to review" description="No clients are assigned to you yet, so there is nothing to review." /> : reviewClients.length === 0 ? <EmptyState title="No review signals in this overview" description="These clients are verified and have confirmed low or medium risk." icon={<ShieldCheck size={24} />} /> : <div className="divide-y divide-neutral-100">{reviewClients.slice(0, 5).map(client => <button key={client.id} onClick={() => onSelectClient(client.id, client.verificationStatus !== 'VERIFIED' ? 'overview' : 'kyc')} className="flex items-center justify-between gap-3 py-4 w-full text-left hover:bg-neutral-50 rounded-lg px-2"><div><p className="font-semibold text-sm text-neutral-900">{client.firstName} {client.lastName}</p><p className="text-xs text-neutral-500 mt-1">{client.verificationStatus !== 'VERIFIED' ? 'Identity verification needs review' : !client.riskConfirmed ? 'Risk assessment awaits confirmation' : 'Confirmed high-risk relationship'}</p></div><ChevronRight size={16} className="text-neutral-400 shrink-0" /></button>)}</div>}
          <p className="text-xs leading-relaxed text-neutral-500 border-t border-neutral-100 pt-3">Review signals describe profile status. They do not establish a KYC deadline or an approved onboarding decision.</p>
        </section>
      </div>

      <section className="space-y-4">
        <SectionHeader title="Pick up a client relationship" description="Open Client 360 for profile, accounts, interactions and review work." actions={<button onClick={onNavigateToClients} className="task-button task-button-secondary">Complete directory<ArrowRight size={16} /></button>} />
        <DataTable columns={[{ key: 'name', label: 'Client' }, { key: 'status', label: 'Relationship' }, { key: 'verification', label: 'Identity' }, { key: 'risk', label: 'Confirmed risk' }, { key: 'actions', label: 'Client 360', align: 'right' }]} isLoading={isLoading} isEmpty={!clientsLoaded || clients.length === 0} emptyMessage={clientsLoaded ? 'No clients currently assigned to your staff account.' : 'Your client overview could not be loaded. Refresh to try again.'}>
          {clients.map(client => <tr key={client.id} className="hover:bg-neutral-50"><td className="py-4 px-4"><button onClick={() => onSelectClient(client.id)} className="text-left font-semibold text-neutral-900 hover:text-emerald-800">{client.lastName}, {client.firstName}</button><p className="text-xs text-neutral-500 mt-1" title={client.id}>{client.id}</p></td><td className="py-4 px-4"><StatusBadge status={client.status} variant={client.status === 'ACTIVE' ? 'success' : 'warning'} /></td><td className="py-4 px-4"><StatusBadge status={client.verificationStatus} variant={client.verificationStatus === 'VERIFIED' ? 'success' : 'warning'} /></td><td className="py-4 px-4"><StatusBadge status={client.riskConfirmed ? client.riskBand : 'AWAITING REVIEW'} variant={!client.riskConfirmed ? 'neutral' : client.riskBand === 'HIGH' ? 'danger' : client.riskBand === 'MEDIUM' ? 'warning' : 'success'} /></td><td className="py-4 px-4 text-right"><button aria-label={`Open Client 360 for ${client.firstName} ${client.lastName}`} onClick={() => onSelectClient(client.id)} className="task-button task-button-secondary">Open 360<ChevronRight size={16} /></button></td></tr>)}
        </DataTable>
      </section>
    </div>
  );
};

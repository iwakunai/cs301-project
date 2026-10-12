import React, { useState, useEffect } from 'react';
import { useApi } from '../../api';
import { useAuth } from '../../auth/AuthContext';
import { ClientProfile, FollowUpTask } from '../../types';
import { StatusBadge, DataTable, Alert } from '../../components/UI';
import {
  Users,
  ShieldAlert,
  Clock,
  CheckSquare,
  ArrowRight,
  ChevronRight,
  Sparkles,
  AlertTriangle,
  FolderOpen
} from 'lucide-react';

interface RmDashboardProps {
  onNavigateToClients: () => void;
  onSelectClient: (clientId: string, tab?: string) => void;
}

export const RmDashboard: React.FC<RmDashboardProps> = ({
  onNavigateToClients,
  onSelectClient
}) => {
  const api = useApi();
  const { currentUser } = useAuth();

  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [clients, setClients] = useState<ClientProfile[]>([]);
  const [tasks, setTasks] = useState<FollowUpTask[]>([]);
  const [isLoading, setIsLoading] = useState<boolean>(true);

  useEffect(() => {
    const loadDashboardData = async () => {
      setIsLoading(true);
      try {
        const clientRes = await api.listClients({ pageSize: 10 });
        setClients(clientRes.items);

        const taskLists = await Promise.all(clientRes.items.map(client => api.listFollowUpTasks(client.id)));
        setTasks(taskLists.flat());
      } catch (err: any) {
        setErrorMessage(err.message || 'Dashboard could not be loaded. Refresh to retry.');
      } finally {
        setIsLoading(false);
      }
    };
    loadDashboardData();
  }, [currentUser]);

  const activeCount = clients.filter((c) => c.status === 'ACTIVE' && c.verificationStatus === 'VERIFIED').length;
  const pendingReviewCount = clients.filter((c) => c.verificationStatus === 'PENDING_REVIEW' || c.verificationStatus === 'UNVERIFIED').length;
  const highRiskCount = clients.filter((c) => c.riskConfirmed && c.riskBand === 'HIGH').length;
  const pendingTasksCount = tasks.filter((t) => t.status === 'PENDING' || t.status === 'IN_PROGRESS').length;

  return (
    <div className="space-y-6">
      {errorMessage && <Alert type="error" title="Workspace data unavailable">{errorMessage}</Alert>}
      {/* Welcome Banner */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-neutral-200 pb-4">
        <div>
          <h1 className="text-xl font-bold text-neutral-900 tracking-tight">
            Your relationship workspace
          </h1>
          <p className="text-sm text-neutral-500 mt-1">
            Welcome back, <span className="font-semibold text-neutral-800">{currentUser?.name}</span>.
            Review client portfolios and pending compliance actions.
          </p>
        </div>

        <button
          onClick={onNavigateToClients}
          className="px-3.5 py-2 bg-blue-600 text-white rounded-lg text-sm font-semibold hover:bg-blue-700 flex items-center gap-1.5 transition-colors shadow-xs shrink-0"
        >
          <FolderOpen className="w-3.5 h-3.5" />
          <span>View All Clients</span>
        </button>
      </div>

      {/* Metrics Row (Zero-Pill, Single-Level Depth, Tabular Figures) */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="dashboard-metric bg-white border border-neutral-200 rounded-lg p-5 shadow-2xs space-y-1">
          <div className="flex items-center justify-between text-neutral-500 text-sm font-medium">
            <span>Active clients</span>
            <Users className="w-4 h-4 text-neutral-400" />
          </div>
          <div className="dashboard-metric-value font-sans text-2xl font-bold text-neutral-900 tabular-nums">
            {activeCount}
          </div>
          <div className="text-sm text-neutral-400 font-sans">
            Verified, active relationships
          </div>
        </div>

        <div className="dashboard-metric bg-white border border-neutral-200 rounded-lg p-5 shadow-2xs space-y-1">
          <div className="flex items-center justify-between text-neutral-500 text-sm font-medium">
            <span>Pending identity reviews</span>
            <Clock className="w-4 h-4 text-amber-500" />
          </div>
          <div className="dashboard-metric-value font-sans text-2xl font-bold text-neutral-900 tabular-nums">
            {pendingReviewCount}
          </div>
          <div className="text-sm text-neutral-400 font-sans">
            Ready for your verification
          </div>
        </div>

        <div className="dashboard-metric bg-white border border-neutral-200 rounded-lg p-5 shadow-2xs space-y-1">
          <div className="flex items-center justify-between text-neutral-500 text-sm font-medium">
            <span>High-risk clients</span>
            <ShieldAlert className="w-4 h-4 text-rose-500" />
          </div>
          <div className="dashboard-metric-value font-sans text-2xl font-bold text-rose-700 tabular-nums">
            {highRiskCount}
          </div>
          <div className="text-sm text-neutral-400 font-sans">
            Clients requiring closer review
          </div>
        </div>

        <div className="dashboard-metric bg-white border border-neutral-200 rounded-lg p-5 shadow-2xs space-y-1">
          <div className="flex items-center justify-between text-neutral-500 text-sm font-medium">
            <span>Open follow-ups</span>
            <CheckSquare className="w-4 h-4 text-neutral-400" />
          </div>
          <div className="dashboard-metric-value font-sans text-2xl font-bold text-neutral-900 tabular-nums">
            {pendingTasksCount}
          </div>
          <div className="text-sm text-neutral-400 font-sans">
            Pending and in-progress tasks
          </div>
        </div>
      </div>

      <p className="dashboard-scope-note">Summary of the first 10 assigned clients. Open My Clients for your complete directory.</p>
      {/* Two Column Section: Priority Clients & Quick Tasks */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Assigned Clients Priority List */}
        <div className="lg:col-span-2 bg-white border border-neutral-200 rounded-lg p-5 shadow-2xs space-y-4">
          <div className="flex items-center justify-between border-b border-neutral-100 pb-3">
            <div>
              <h3 className="text-sm font-semibold text-neutral-900">Your client portfolio</h3>
              <p className="text-sm text-neutral-500">Profiles, conversations and evidence</p>
            </div>
            <button
              onClick={onNavigateToClients}
              className="text-sm text-neutral-600 hover:text-neutral-900 font-medium flex items-center gap-1"
            >
              <span>Directory</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </button>
          </div>

          <DataTable
            columns={[
              { key: 'name', label: 'Client Name' },
              { key: 'status', label: 'Status' },
              { key: 'verification', label: 'Verification' },
              { key: 'risk', label: 'Risk' },
              { key: 'actions', label: 'Client 360', align: 'right' }
            ]}
            isLoading={isLoading}
            isEmpty={clients.length === 0}
            emptyMessage="No clients currently assigned to your staff identity."
          >
            {clients.map((c) => (
              <tr
                key={c.id}
                onClick={() => onSelectClient(c.id)}
                className="hover:bg-neutral-50/80 cursor-pointer transition-colors"
              >
                <td className="py-3 px-4 text-sm font-medium text-neutral-900">
                  <div className="font-semibold text-neutral-900">
                    {c.lastName}, {c.firstName}
                  </div>
                  <div className="text-sm text-neutral-400 font-sans mt-0.5" title={c.id}>{c.id.length > 18 ? c.id.slice(0, 8) : c.id}</div>
                </td>
                <td className="py-3 px-4">
                  <StatusBadge
                    status={c.status}
                    variant={c.status === 'ACTIVE' ? 'success' : 'warning'}
                  />
                </td>
                <td className="py-3 px-4">
                  <StatusBadge
                    status={c.verificationStatus}
                    variant={c.verificationStatus === 'VERIFIED' ? 'success' : 'warning'}
                  />
                </td>
                <td className="py-3 px-4">
                  <StatusBadge
                    status={c.riskConfirmed ? c.riskBand : 'AWAITING REVIEW'}
                    variant={!c.riskConfirmed ? 'neutral' : c.riskBand === 'LOW' ? 'success' : c.riskBand === 'MEDIUM' ? 'warning' : 'danger'}
                  />
                </td>
                <td className="py-3 px-4 text-right">
                  <button
                    onClick={(e) => {
                      e.stopPropagation();
                      onSelectClient(c.id);
                    }}
                    className="inline-flex items-center gap-1 px-2.5 py-1 text-sm font-medium text-neutral-700 border border-neutral-200 rounded hover:bg-neutral-100 transition-colors"
                  >
                    <span>Open 360</span>
                    <ChevronRight className="w-3.5 h-3.5" />
                  </button>
                </td>
              </tr>
            ))}
          </DataTable>
        </div>

        {/* Priority Action Tasks Card */}
        <div className="lg:col-span-1 bg-white border border-neutral-200 rounded-lg p-5 shadow-2xs space-y-4 flex flex-col justify-between">
          <div className="space-y-4">
            <div className="border-b border-neutral-100 pb-3">
              <h3 className="text-sm font-semibold text-neutral-900">Next actions</h3>
              <p className="text-sm text-neutral-500">Tasks requiring RM follow-up</p>
            </div>

            <div className="space-y-2.5">
              {tasks.length === 0 ? (
                <p className="text-sm text-neutral-500 text-center py-4">
                  No pending action items.
                </p>
              ) : (
                tasks.filter(task => ['PENDING','IN_PROGRESS'].includes(task.status)).sort((a,b) => a.dueDate.localeCompare(b.dueDate)).slice(0, 3).map((t) => (
                  <div
                    key={t.id}
                    onClick={() => onSelectClient(t.clientId, 'tasks')}
                    className="p-3 bg-neutral-50/80 border border-neutral-200/80 rounded-lg hover:border-neutral-300 cursor-pointer transition-colors space-y-1"
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-sm text-neutral-900 truncate min-w-0">
                        {t.title}
                      </span>
                      <span className="font-sans text-xs text-neutral-500 whitespace-nowrap shrink-0 ml-2">
                        {t.dueDate}
                      </span>
                    </div>
                    <p className="text-sm text-neutral-600 line-clamp-2">
                      {t.description}
                    </p>
                  </div>
                ))
              )}
            </div>
          </div>

          <div className="p-3 bg-blue-50/70 border border-blue-100 rounded-lg text-sm text-amber-900 space-y-1 mt-4">
            <div className="flex items-center gap-1.5 font-semibold text-neutral-900">
              <Sparkles className="w-3.5 h-3.5 text-blue-600" />
              <span>Your interaction assistant</span>
            </div>
            <p className="text-sm leading-relaxed text-neutral-700">
              Capture interactions, prepare a local draft and approve summaries from inside Client 360.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
};

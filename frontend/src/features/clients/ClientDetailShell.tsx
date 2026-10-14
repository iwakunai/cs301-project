import React, { useState, useEffect, useRef, lazy, Suspense } from 'react';
import { useApi } from '../../api';
import { useAuth } from '../../auth/AuthContext';
import { ClientProfile } from '../../types';
import { StatusBadge, Skeleton, Alert } from '../../components/UI';
import {
  User,
  CreditCard,
  History,
  FileCheck,
  ShieldAlert,
  CheckSquare,
  MessageSquare,
  ArrowLeft,
  Lock
} from 'lucide-react';

const ClientOverview = lazy(() => import('./ClientOverview').then(module => ({ default: module.ClientOverview })));
const AccountsTab = lazy(() => import('../accounts/AccountsTab').then(module => ({ default: module.AccountsTab })));
const TransactionsTab = lazy(() => import('../transactions/TransactionsTab').then(module => ({ default: module.TransactionsTab })));
const InteractionsTab = lazy(() => import('../interactions/InteractionsTab').then(module => ({ default: module.InteractionsTab })));
const FollowUpTasksTab = lazy(() => import('../interactions/FollowUpTasksTab').then(module => ({ default: module.FollowUpTasksTab })));
const EvidenceReviewTab = lazy(() => import('../onboarding/EvidenceReviewTab').then(module => ({ default: module.EvidenceReviewTab })));
const KycTab = lazy(() => import('../kyc/KycTab').then(module => ({ default: module.KycTab })));

interface ClientDetailShellProps {
  clientId: string;
  activeTab?: string;
  onTabChange: (tab: string) => void;
  onBackToList: () => void;
}

export const ClientDetailShell: React.FC<ClientDetailShellProps> = ({
  clientId,
  activeTab = 'overview',
  onTabChange,
  onBackToList
}) => {
  const api = useApi();
  const { role } = useAuth();

  const [client, setClient] = useState<ClientProfile | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [isForbiddenOwnership, setIsForbiddenOwnership] = useState<boolean>(false);
  const requestSequence = useRef(0);
  const currentClientId = useRef(clientId);
  currentClientId.current = clientId;

  // Cross-tab account selection for transactions view
  const [selectedAccountId, setSelectedAccountId] = useState<string | undefined>(undefined);

  const fetchClientData = async () => {
    const sequence = ++requestSequence.current;
    setIsLoading(true);
    setClient(null);
    setErrorMessage(null);
    setIsForbiddenOwnership(false);
    try {
      const data = await api.getClient(clientId);
      if (sequence !== requestSequence.current) return;
      setClient(data);
    } catch (err: any) {
      if (sequence !== requestSequence.current) return;
      if (err.status === 403 || err.code === 'FORBIDDEN_OWNERSHIP') {
        setIsForbiddenOwnership(true);
      }
      setErrorMessage(err.message || 'Failed to load client 360 context.');
    } finally {
      if (sequence === requestSequence.current) setIsLoading(false);
    }
  };

  useEffect(() => {
    fetchClientData();
    return () => { requestSequence.current += 1; };
  }, [clientId, role, activeTab]);

  const refreshClientContext = async () => {
    if (currentClientId.current !== clientId) return;
    const sequence = requestSequence.current;
    try {
      const updated = await api.getClient(clientId);
      if (sequence === requestSequence.current && currentClientId.current === clientId) {
        setClient(updated); setErrorMessage(null);
      }
    } catch (error: any) {
      if (sequence !== requestSequence.current || currentClientId.current !== clientId) return;
      if (error.status === 403) setIsForbiddenOwnership(true);
      setErrorMessage('The review decision was saved, but the client header could not be refreshed. Reopen Overview to retrieve the current profile.');
    }
  };

  useEffect(() => { setSelectedAccountId(undefined); }, [clientId]);

  const handleSelectAccountForTransactions = (accId: string) => {
    setSelectedAccountId(accId);
    onTabChange('transactions');
  };

  if (isLoading) {
    return (
      <div className="space-y-6" role="status" aria-label="Loading client profile">
        <div className="bg-white border border-neutral-200 rounded-lg p-6 space-y-4"><Skeleton className="h-8 w-64" /><Skeleton className="h-5 w-full max-w-xl" /><Skeleton className="h-12 w-full" /></div>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">{[1, 2, 3].map(item => <Skeleton key={item} className="h-48 w-full" />)}</div>
        <p className="text-sm text-neutral-500">Loading the current client profile…</p>
      </div>
    );
  }

  if (isForbiddenOwnership || (errorMessage && !client)) {
    return (
      <div className="bg-white border border-neutral-200 rounded-xl p-8 max-w-xl mx-auto shadow-xs text-center space-y-4">
        <div className="w-12 h-12 rounded-full bg-rose-50 text-rose-600 flex items-center justify-center mx-auto border border-rose-200">
          <Lock className="w-6 h-6" />
        </div>
        <h2 className="text-lg font-bold text-neutral-900 tracking-tight">
          {isForbiddenOwnership ? 'Client access restricted' : 'Client profile unavailable'}
        </h2>
        <p className="text-sm text-neutral-600 leading-relaxed">
          {errorMessage ||
            'This client is assigned to another relationship manager. Open your directory to select a currently assigned client.'}
        </p>
        <div className="pt-2">
          <button
            onClick={onBackToList}
            className="px-4 py-2 bg-blue-600 text-white rounded-lg text-sm font-semibold hover:bg-blue-700 transition-colors inline-flex items-center gap-2 shadow-xs"
          >
            <ArrowLeft className="w-4 h-4" />
            <span>Return to client directory</span>
          </button>
          {!isForbiddenOwnership && <button className="task-button task-button-secondary ml-2" onClick={fetchClientData}>Try again</button>}
        </div>
      </div>
    );
  }

  if (!client) return null;

  const allTabs = [
    { id: 'overview', description: 'The approved client profile, identity status and assigned Agent. Edit details and complete manual verification here.', label: 'Overview', icon: <User className="w-4 h-4" /> },
    { id: 'accounts', description: 'Accounts linked to this client and their latest imported balances. Open an account to inspect its transactions.', label: 'Accounts', icon: <CreditCard className="w-4 h-4" /> },
    { id: 'transactions', description: 'Filter the imported transaction history for a linked account. Monetary changes come from the banking source.', label: 'Transactions', icon: <History className="w-4 h-4" /> },
    { id: 'interactions', description: 'Capture notes, meetings and inbound messages. Review AI drafts before saving an approved summary or selecting follow-up tasks.', label: 'Interactions', icon: <MessageSquare className="w-4 h-4" /> },
    { id: 'evidence', description: 'Upload originals, record client declarations and inspect OCR candidates before approving the evidence review. This does not activate the client.', label: 'Documents', icon: <FileCheck className="w-4 h-4" /> },
    { id: 'kyc', description: "Review current risk factors and periodic KYC, record contact separately from the client's response, and resolve missing evidence before completion.", label: 'KYC & Risk', icon: <ShieldAlert className="w-4 h-4" /> },
    { id: 'tasks', description: 'Manage staff actions and due dates. Tasks can come from an approved interaction or be created manually; reminders notify staff only.', label: 'Follow-ups', icon: <CheckSquare className="w-4 h-4" /> }
  ];
  const tabs = role === 'ADMIN' ? allTabs.filter(tab => tab.id === 'overview') : allTabs;
  const displayedTab = tabs.some(tab => tab.id === activeTab) ? activeTab : 'overview';

  return (
    <div className="space-y-6">
      {/* Top Header Card: Shared Client Context Banner */}
      {errorMessage && <Alert type="warning" title="Client context needs refresh">{errorMessage}</Alert>}
      <div className="client-context-card bg-white border border-neutral-200 rounded-lg p-4 shadow-2xs space-y-3">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div className="flex min-w-0 items-start gap-3">
            <button
              onClick={onBackToList}
              className="p-2 border border-neutral-200 rounded-lg hover:bg-neutral-100 text-neutral-600 transition-colors shrink-0 mt-0.5"
              title="Return to Client List"
              aria-label="Return to client directory"
            >
              <ArrowLeft className="w-4 h-4" />
            </button>

            <div className="min-w-0">
              <p className="text-xs font-semibold uppercase tracking-widest text-emerald-800 mb-2">Client 360 · Relationship workspace</p>
              <div className="flex flex-wrap items-center gap-2.5">
                <h1 className="text-2xl font-serif text-neutral-900 tracking-tight">
                  {client.lastName}, {client.firstName}
                </h1>
                <StatusBadge
                  status={client.status}
                  variant={
                    client.status === 'ACTIVE'
                      ? 'success'
                      : client.status === 'INACTIVE'
                      ? 'warning'
                      : 'danger'
                  }
                />
                <StatusBadge
                  status={client.verificationStatus}
                  variant={
                    client.verificationStatus === 'VERIFIED'
                      ? 'success'
                      : client.verificationStatus === 'PENDING_REVIEW'
                      ? 'warning'
                      : 'neutral'
                  }
                />
                <StatusBadge
                  status={client.riskConfirmed ? `Risk: ${client.riskBand}` : 'Risk: awaiting review'}
                  variant={
                    !client.riskConfirmed ? 'neutral' : client.riskBand === 'LOW'
                      ? 'success'
                      : client.riskBand === 'MEDIUM'
                      ? 'warning'
                      : 'danger'
                  }
                />
              </div>

              {/* Clean unboxed metadata with typographic separators */}
              <div className="flex flex-wrap items-center gap-2 text-sm text-neutral-500 font-sans mt-1.5">
                <span title={client.id} className="font-semibold text-neutral-800">{client.id.length > 18 ? `Client ${client.id.slice(0,8)}` : client.id}</span>
                <span aria-hidden="true">·</span>
                <span>v{client.version}</span>
                <span aria-hidden="true">·</span>
                <span className="break-all">{client.email}</span>
                <span aria-hidden="true">·</span>
                <span>{client.phone}</span>
                <span aria-hidden="true">·</span>
                <span>{client.country}</span>
              </div>
            </div>
          </div>

          <div className="client-owner text-right text-sm font-sans self-start md:self-auto border-t md:border-t-0 pt-2 md:pt-0 border-neutral-100">
            <span className="text-neutral-400 block">Assigned Relationship Manager</span>
            <span className="font-semibold text-neutral-800 text-sm">{client.assignedAgentName}</span>
            <span className="block text-xs text-neutral-500 mt-1">Updated {client.updatedAt ? client.updatedAt.replace('T', ' ').slice(0, 16) : 'not recorded'}</span>
          </div>
        </div>

        {/* Tab Navigation Strip */}
        <label className="client-section-picker">Client section<select value={displayedTab} onChange={e => onTabChange(e.target.value)}>{tabs.map(tab => <option key={tab.id} value={tab.id}>{tab.label}</option>)}</select></label>
        <nav aria-label="Client sections" className="client-tabs flex items-center gap-1 border-b border-neutral-200 pt-2 overflow-x-auto">
          {tabs.map((tab) => {
            const isActive = displayedTab === tab.id;
            return (
              <button
                key={tab.id}
                aria-current={isActive ? 'page' : undefined}
                onClick={() => onTabChange(tab.id)}
                className={`flex items-center gap-2 px-3.5 py-2 text-sm font-semibold whitespace-nowrap border-b-2 transition-colors -mb-px ${
                  isActive
                    ? 'border-blue-600 text-blue-700'
                    : 'border-transparent text-neutral-500 hover:text-neutral-800 hover:border-neutral-300'
                }`}
              >
                {tab.icon}
                <span>{tab.label}</span>
              </button>
            );
          })}
        </nav>
        <div className="client-section-help">
          {role === 'ADMIN' ? <p>Read-only client identity, status and assignment. Financial records and client workflow decisions are restricted to the assigned Agent.</p> : <details><summary>About this section</summary><p>{tabs.find(tab => tab.id === displayedTab)?.description}</p><dl className="client-tab-guide">{allTabs.map(tab => <div key={tab.id}><dt>{tab.label}</dt><dd>{tab.description}</dd></div>)}</dl></details>}
        </div>
      </div>

      {/* Tab Content Rendering */}
      <Suspense fallback={<div className="space-y-4" role="status" aria-live="polite"><p className="text-sm text-neutral-500">Loading {tabs.find(tab => tab.id === displayedTab)?.label.toLowerCase()} section…</p><Skeleton className="h-24 w-full" /><Skeleton className="h-64 w-full" /></div>}>
        {displayedTab === 'overview' && (
          <ClientOverview
            client={client}
            onClientUpdated={(updated) => setClient(updated)}
            onClientDeleted={onBackToList}
            onNavigate={onTabChange}
          />
        )}

        {displayedTab === 'accounts' && (
          <AccountsTab
            clientId={client.id}
            clientVerified={client.verificationStatus === 'VERIFIED'}
            onSelectAccountForTransactions={handleSelectAccountForTransactions}
          />
        )}

        {displayedTab === 'transactions' && (
          <TransactionsTab
            clientId={client.id}
            selectedAccountId={selectedAccountId}
          />
        )}

        {displayedTab === 'interactions' && (
          <InteractionsTab key={client.id} clientName={`${client.lastName}, ${client.firstName}`} clientId={client.id} onClientChanged={refreshClientContext} />
        )}

        {displayedTab === 'evidence' && (
          <EvidenceReviewTab key={client.id} clientName={`${client.lastName}, ${client.firstName}`} clientId={client.id} onClientChanged={refreshClientContext} />
        )}

        {displayedTab === 'kyc' && (
          <KycTab clientId={client.id} onClientChanged={refreshClientContext} />
        )}

        {displayedTab === 'tasks' && (
          <FollowUpTasksTab clientId={client.id} />
        )}
      </Suspense>
    </div>
  );
};

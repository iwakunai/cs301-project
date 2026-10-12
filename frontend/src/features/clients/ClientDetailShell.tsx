import React, { useState, useEffect } from 'react';
import { useApi } from '../../api';
import { useAuth } from '../../auth/AuthContext';
import { ClientProfile } from '../../types';
import { StatusBadge, Alert } from '../../components/UI';
import { ClientOverview } from './ClientOverview';
import { AccountsTab } from '../accounts/AccountsTab';
import { TransactionsTab } from '../transactions/TransactionsTab';
import { InteractionsTab } from '../interactions/InteractionsTab';
import { FollowUpTasksTab } from '../interactions/FollowUpTasksTab';
import { EvidenceReviewTab } from '../onboarding/EvidenceReviewTab';
import { KycTab } from '../kyc/KycTab';
import {
  User,
  CreditCard,
  History,
  FileCheck,
  ShieldAlert,
  CheckSquare,
  MessageSquare,
  ArrowLeft,
  Loader2,
  Clock,
  Sparkles,
  Lock,
  Layers
} from 'lucide-react';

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
  const { role, currentUser } = useAuth();

  const [client, setClient] = useState<ClientProfile | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [isForbiddenOwnership, setIsForbiddenOwnership] = useState<boolean>(false);

  // Cross-tab account selection for transactions view
  const [selectedAccountId, setSelectedAccountId] = useState<string | undefined>(undefined);

  const fetchClientData = async () => {
    setIsLoading(true);
    setClient(null);
    setErrorMessage(null);
    setIsForbiddenOwnership(false);
    try {
      const data = await api.getClient(clientId);
      setClient(data);
    } catch (err: any) {
      if (err.status === 403 || err.code === 'FORBIDDEN_OWNERSHIP') {
        setIsForbiddenOwnership(true);
      }
      setErrorMessage(err.message || 'Failed to load client 360 context.');
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    fetchClientData();
  }, [clientId, role, activeTab]);

  const handleSelectAccountForTransactions = (accId: string) => {
    setSelectedAccountId(accId);
    onTabChange('transactions');
  };

  if (isLoading) {
    return (
      <div className="p-16 text-center text-neutral-500 flex flex-col items-center justify-center gap-3">
        <Loader2 className="w-8 h-8 animate-spin text-neutral-400" />
        <p className="text-sm font-medium">Resolving Client 360 Context ({clientId})...</p>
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
          Portfolio Access Denied (403 Forbidden)
        </h2>
        <p className="text-sm text-neutral-600 leading-relaxed">
          {errorMessage ||
            `Client ${clientId} is assigned to another Relationship Manager. Under course security invariants, Agents manage only currently assigned client portfolios.`}
        </p>
        <div className="pt-2">
          <button
            onClick={onBackToList}
            className="px-4 py-2 bg-blue-600 text-white rounded-lg text-sm font-semibold hover:bg-blue-700 transition-colors inline-flex items-center gap-2 shadow-xs"
          >
            <ArrowLeft className="w-4 h-4" />
            <span>Return to Assigned Clients</span>
          </button>
        </div>
      </div>
    );
  }

  if (!client) return null;

  const allTabs = [
    { id: 'overview', description: 'The approved client profile, identity status and assigned Agent. Edit details and complete manual verification here.', label: 'Overview', icon: <User className="w-4 h-4" /> },
    { id: 'accounts', description: 'Accounts linked to this client and their latest imported balances. Open an account to inspect its transactions.', label: 'Accounts', icon: <CreditCard className="w-4 h-4" /> },
    { id: 'transactions', description: 'Filter the imported transaction history for a linked account. Monetary changes come from the banking source.', label: 'Transactions', icon: <History className="w-4 h-4" /> },
    { id: 'interactions', description: 'Capture notes, meetings and inbound messages. Review AI drafts before saving an approved summary or selecting follow-up tasks.', label: 'Interactions & AI', icon: <MessageSquare className="w-4 h-4" /> },
    { id: 'evidence', description: 'Upload originals, record client declarations and inspect OCR candidates before approving the evidence review. This does not activate the client.', label: 'Documents & Onboarding', icon: <FileCheck className="w-4 h-4" /> },
    { id: 'kyc', description: "Review current risk factors and periodic KYC, record contact separately from the client's response, and resolve missing evidence before completion.", label: 'KYC & Risk', icon: <ShieldAlert className="w-4 h-4" /> },
    { id: 'tasks', description: 'Manage staff actions and due dates. Tasks can come from an approved interaction or be created manually; reminders notify staff only.', label: 'Follow-Up Tasks', icon: <CheckSquare className="w-4 h-4" /> }
  ];
  const tabs = role === 'ADMIN' ? allTabs.filter(tab => tab.id === 'overview') : allTabs;
  const displayedTab = tabs.some(tab => tab.id === activeTab) ? activeTab : 'overview';

  return (
    <div className="space-y-6">
      {/* Top Header Card: Shared Client Context Banner */}
      <div className="client-context-card bg-white border border-neutral-200 rounded-xl p-6 shadow-2xs space-y-4">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div className="flex min-w-0 items-start gap-3">
            <button
              onClick={onBackToList}
              className="p-2 border border-neutral-200 rounded-lg hover:bg-neutral-100 text-neutral-600 transition-colors shrink-0 mt-0.5"
              title="Return to Client List"
            >
              <ArrowLeft className="w-4 h-4" />
            </button>

            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2.5">
                <h1 className="text-xl font-bold text-neutral-900 tracking-tight">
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
          <p>{role === 'ADMIN' ? 'Read-only client identity, status and assignment. Financial records and client workflow decisions are restricted to the assigned Agent.' : tabs.find(tab => tab.id === displayedTab)?.description}</p>
          {role === 'AGENT' && <details><summary>What is each tab for?</summary><dl className="client-tab-guide">{allTabs.map(tab => <div key={tab.id}><dt>{tab.label}</dt><dd>{tab.description}</dd></div>)}</dl></details>}
        </div>
      </div>

      {/* Tab Content Rendering */}
      <div>
        {displayedTab === 'overview' && (
          <ClientOverview
            client={client}
            onClientUpdated={(updated) => setClient(updated)}
            onClientDeleted={onBackToList}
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
          <InteractionsTab clientId={client.id} />
        )}

        {displayedTab === 'evidence' && (
          <EvidenceReviewTab clientId={client.id} />
        )}

        {displayedTab === 'kyc' && (
          <KycTab clientId={client.id} />
        )}

        {displayedTab === 'tasks' && (
          <FollowUpTasksTab clientId={client.id} />
        )}
      </div>
    </div>
  );
};

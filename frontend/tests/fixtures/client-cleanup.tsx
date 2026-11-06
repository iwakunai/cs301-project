import React, { useState } from 'react';
import { createRoot } from 'react-dom/client';
import { AuthProvider } from '../../src/auth/AuthContext';
import { ApiContext } from '../../src/api';
import type { ApiClient } from '../../src/api/types';
import type { BankAccount, ClientProfile, Transaction } from '../../src/types';
import { ClientDetailShell } from '../../src/features/clients/ClientDetailShell';
import { ClientList } from '../../src/features/clients/ClientList';
import '../../src/index.css';
import '../../src/design-system.css';

// Browser-memory-only fixtures: no requests to application business endpoints.
const mode = new URLSearchParams(location.search);
const client: ClientProfile = {
  id: 'CL-FIXTURE-0205', version: 27, assignedAgentName: 'Tan Wei Ming', firstName: 'Daniel', lastName: 'Lim',
  dateOfBirth: '1990-04-15', gender: 'Male', email: 'daniel@example.test', phone: '+6590000205',
  address: '10 Synthetic Avenue', city: 'Singapore', state: 'Central', country: 'Singapore', postalCode: '018953',
  status: mode.has('deleted') ? 'DELETED' : 'ACTIVE', verificationStatus: 'VERIFIED', riskBand: 'MEDIUM',
  riskConfirmed: false, riskStatus: 'AWAITING_REVIEW', createdAt: '2026-10-08T00:00:00Z', updatedAt: '2026-10-16T00:00:00Z',
};
const accounts: BankAccount[] = [0, 1].map(index => ({
  id: `internal-account-${index}`, clientId: client.id, version: 8, accountNumber: `DEMO-SGD-020${index + 5}`,
  accountType: 'CHECKING', currency: 'SGD', status: mode.has('closed-accounts') ? 'CLOSED' : 'ACTIVE', balanceDecimal: '0.00', balanceFormatted: '0.00 SGD',
  openingDate: '2026-10-08', initialDepositDecimal: '0.00', branch: 'Synthetic branch',
  snapshotTimestamp: '2026-10-16T00:00:00Z', isStaleSnapshot: false,
}));
const transactions: Transaction[] = [0, 1].map(index => ({
  referenceId: index ? 'REFERENCE-DIFFERENT-DATE' : 'REFERENCE-SAME-DATE', type: 'CREDIT', status: 'POSTED',
  amountDecimal: '12.34', currency: 'SGD', amountFormatted: '12.34 SGD', description: index ? 'Later value date' : 'Same date deposit',
  bookingDate: '2026-10-08', valueDate: index ? '2026-10-09' : '2026-10-08',
}));
let failAccountCheck = mode.has('accounts-error');

function Fixture() {
  const [tab, setTab] = useState(mode.get('tab') || 'overview');
  const [lastCommand, setLastCommand] = useState('none');
  const [deleted, setDeleted] = useState(false);
  const api = {
    getClient: async () => client,
    listClients: async (query?: { search?: string }) => {
      if (mode.has('search-error') && query?.search) throw { status: 500, code: 'INTERNAL_ERROR', message: 'Synthetic directory request failed.' };
      return { items: !query?.search || `${client.firstName} ${client.lastName}`.toLowerCase().includes(query.search.toLowerCase()) ? [client] : [],
        total: !query?.search || `${client.firstName} ${client.lastName}`.toLowerCase().includes(query.search.toLowerCase()) ? 1 : 0, page: 1, pageSize: 20, hasMore: false };
    },
    updateClient: async (id: string, updates: Partial<ClientProfile>, version: number) => {
      Object.assign(client, updates, { version: version + 1 });
      setLastCommand(`update:${id}:${version}`);
      return { ...client };
    },
    listAccounts: async () => {
      if (failAccountCheck) { failAccountCheck = false; throw new Error('Synthetic account lookup failure.'); }
      return accounts;
    },
    listTransactions: async (accountId: string) => {
      setLastCommand(`history:${accountId}`);
      return { items: transactions, total: 2, page: 1, pageSize: 20, hasMore: false };
    },
    closeAccount: async (id: string, reason: string, version: number) => {
      setLastCommand(`close:${id}:${version}:${reason}`);
      return { success: true, message: 'Account closed.' };
    },
    softDeleteClient: async (id: string, reason: string, version: number) => {
      setLastCommand(`delete:${id}:${version}:${reason}`);
      if (mode.has('delete-error')) throw new Error('Close all client accounts before deleting this client.');
      return { success: true };
    },
  } as unknown as ApiClient;
  return <AuthProvider><ApiContext.Provider value={api}>
    <main className="p-4 md:p-8"><h1 className="text-xl mb-4">Client cleanup fixture</h1>
      <output aria-label="Last fixture command">{lastCommand}</output>
      {deleted ? <p>Returned to client directory</p> : mode.has('list') ? <ClientList onSelectClient={() => {}} /> :
        <ClientDetailShell clientId={client.id} activeTab={tab} onTabChange={setTab} onBackToList={() => setDeleted(true)} />}
    </main>
  </ApiContext.Provider></AuthProvider>;
}
createRoot(document.getElementById('root')!).render(<Fixture />);

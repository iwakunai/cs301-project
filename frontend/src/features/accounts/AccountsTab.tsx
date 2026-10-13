import React, { useState, useEffect } from 'react';
import { useApi } from '../../api';
import { useAuth } from '../../auth/AuthContext';
import { AccountType, BankAccount } from '../../types';
import { DataTable, StatusBadge, Modal, Alert, SectionHeader, Skeleton } from '../../components/UI';
import {
  Building2,
  Lock,
  AlertTriangle,
  RefreshCw,
  Loader2,
  Info
} from 'lucide-react';

interface AccountsTabProps {
  clientId: string;
  clientVerified: boolean;
  onSelectAccountForTransactions?: (accountId: string) => void;
}

export const AccountsTab: React.FC<AccountsTabProps> = ({
  clientId,
  clientVerified,
  onSelectAccountForTransactions
}) => {
  const api = useApi();
  const { role } = useAuth();

  const [accounts, setAccounts] = useState<BankAccount[]>([]);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [successNotice, setSuccessNotice] = useState<string | null>(null);

  const [isCreateOpen, setIsCreateOpen] = useState(false);
  const [creating, setCreating] = useState(false);
  const [accountForm, setAccountForm] = useState({accountType: 'CHECKING' as AccountType, currency: 'SGD', branch: 'Singapore Main', initialDepositDecimal: '0.00'});
  const createAccount = async (event: React.FormEvent) => {
    event.preventDefault(); setCreating(true); setErrorMessage(null);
    try { await api.createAccount(clientId, accountForm); setIsCreateOpen(false); setSuccessNotice('Account created. Its balance will come from an authoritative ledger snapshot.'); await fetchAccounts(); }
    catch (error: any) { setErrorMessage(error.message || 'Account could not be created.'); }
    finally { setCreating(false); }
  };

  // Close Account Modal
  const [accountToClose, setAccountToClose] = useState<BankAccount | null>(null);
  const [closeReason, setCloseReason] = useState<string>('');
  const [isSubmittingClose, setIsSubmittingClose] = useState<boolean>(false);

  const fetchAccounts = async () => {
    setIsLoading(true);
    setErrorMessage(null);
    try {
      const data = await api.listAccounts(clientId);
      setAccounts(data);
    } catch (err: any) {
      setErrorMessage(err.message || 'Failed to retrieve accounts.');
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    fetchAccounts();
  }, [clientId, role]);

  const handleConfirmClose = async () => {
    if (!accountToClose) return;
    setIsSubmittingClose(true);
    setErrorMessage(null);
    try {
      const res = await api.closeAccount(accountToClose.id, closeReason, accountToClose.version || 1);
      setSuccessNotice(res.message);
      setAccountToClose(null);
      setCloseReason('');
      fetchAccounts();
    } catch (err: any) {
      setErrorMessage(err.message || 'Account closure rejected by authoritative backend guard.');
    } finally {
      setIsSubmittingClose(false);
    }
  };

  if (role === 'ADMIN') {
    return (
      <div className="bg-white border border-neutral-200 rounded-lg p-8 text-center space-y-3">
        <Lock className="w-8 h-8 text-neutral-400 mx-auto" />
        <h3 className="text-base font-semibold text-neutral-900">Restricted Financial Surface</h3>
        <p className="text-sm text-neutral-500 max-w-md mx-auto leading-relaxed">
          Operations Admins are restricted by security policy from receiving bank balances, account financial details, or transaction ledgers.
          This view is permitted only to assigned Relationship Managers.
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Notifications */}
      {errorMessage && (
        <Alert type="error" title="Account Operation Guard" onDismiss={() => setErrorMessage(null)}>
          {errorMessage}
        </Alert>
      )}
      {successNotice && (
        <Alert type="success" title="Success" onDismiss={() => setSuccessNotice(null)}>
          {successNotice}
        </Alert>
      )}

      <SectionHeader title="Accounts" description="Account records and the latest imported ledger balance for this relationship." actions={<><button onClick={fetchAccounts} disabled={isLoading} className="task-button task-button-secondary"><RefreshCw size={16} className={isLoading ? 'animate-spin' : ''} />Refresh</button><button className="task-button task-button-primary" disabled={!clientVerified} title={clientVerified ? 'Open account' : 'Verify identity in Overview first'} onClick={() => setIsCreateOpen(true)}><Building2 size={16} />Open account</button></>} />

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        {[
          { label: 'Linked accounts', value: accounts.length, note: 'Includes closed account records' },
          { label: 'Active accounts', value: accounts.filter(account => account.status === 'ACTIVE').length, note: 'Current account lifecycle status' },
          { label: 'Stale balance snapshots', value: accounts.filter(account => account.isStaleSnapshot).length, note: 'Await an updated source ledger' }
        ].map(item => <div key={item.label} className="bg-white border border-neutral-200 rounded-lg p-4"><p className="text-sm text-neutral-500">{item.label}</p>{isLoading ? <Skeleton className="h-7 w-12 my-2" /> : <p className="text-2xl tabular-nums font-semibold text-neutral-900 mt-2">{item.value}</p>}<p className="text-xs text-neutral-500 mt-1">{item.note}</p></div>)}
      </div>

      {/* Contract Policy Callout */}
      <div className="p-3.5 bg-neutral-100/60 border border-neutral-200 rounded-lg text-sm text-neutral-600 flex items-start gap-2.5">
        <Info className="w-4 h-4 text-neutral-500 shrink-0 mt-0.5" />
        <div className="space-y-1">
          <p className="font-semibold text-neutral-800">Account closure requirements</p>
          <p>
            This CRM cannot transfer or deposit money. Closing an account requires a current ledger snapshot with a zero balance.
          </p>
        </div>
      </div>

      <Modal isOpen={isCreateOpen} onClose={() => setIsCreateOpen(false)} title="Open a bank account" description="Create the account record. This CRM does not initiate transfers or deposit money.">
        <form onSubmit={createAccount} className="space-y-4">
          {errorMessage && <Alert type="error" title="Account not opened">{errorMessage}</Alert>}
          <SectionHeader title="Account setup" description="Select the product, currency and servicing branch. The deposit is a declaration, not a movement of funds." />
          <label className="block text-sm">Account type<select className="mt-1 w-full rounded-lg border border-neutral-300 p-3" value={accountForm.accountType} onChange={event => setAccountForm({...accountForm,accountType:event.target.value as AccountType})}>{['CHECKING','HIGH_YIELD_SAVINGS','BUSINESS_OPERATING','MULTI_CURRENCY'].map(type => <option key={type} value={type}>{type.replaceAll('_',' ')}</option>)}</select></label>
          <label className="block text-sm">Currency<select className="mt-1 w-full rounded-lg border border-neutral-300 p-3" value={accountForm.currency} onChange={event => setAccountForm({...accountForm,currency:event.target.value})}>{['SGD','USD','EUR','GBP'].map(currency => <option key={currency}>{currency}</option>)}</select></label>
          <label className="block text-sm">Branch<input className="mt-1 w-full rounded-lg border border-neutral-300 p-3" required value={accountForm.branch} onChange={event => setAccountForm({...accountForm,branch:event.target.value})} /></label>
          <label className="block text-sm">Initial deposit declaration<input className="mt-1 w-full rounded-lg border border-neutral-300 p-3" required pattern="[0-9]+(\.[0-9]{1,2})?" inputMode="decimal" value={accountForm.initialDepositDecimal} onChange={event => setAccountForm({...accountForm,initialDepositDecimal:event.target.value})} /><span className="block mt-1 text-neutral-500 text-sm">Declaration only; funds are confirmed through the imported ledger.</span></label>
          <div className="flex justify-end gap-2"><button data-dialog-cancel type="button" onClick={() => setIsCreateOpen(false)} className="px-4 py-2 rounded-lg border">Cancel</button><button type="submit" disabled={creating} className="px-4 py-2 rounded-lg bg-blue-600 text-white disabled:opacity-50">{creating ? 'Opening…' : 'Open account'}</button></div>
        </form>
      </Modal>
      {!clientVerified && <Alert type="info">Verify this client’s identity in Overview before opening an account.</Alert>}
      {/* Accounts Data Table */}
      <DataTable
        columns={[
          { key: 'account', label: 'Account' },
          { key: 'status', label: 'Status' },
          { key: 'balance', label: 'Ledger balance', align: 'right' },
          { key: 'branch', label: 'Branch & Opening Date' },
          { key: 'freshness', label: 'Snapshot status' },
          { key: 'actions', label: 'Actions', align: 'right' }
        ]}
        isLoading={isLoading}
        isEmpty={accounts.length === 0}
        emptyMessage={errorMessage ? 'Accounts could not be retrieved. Refresh to try again.' : 'No bank accounts registered for this client.'}
      >
        {accounts.map((acc) => {
          const isZeroBalance = /^-?0+(?:\.0+)?$/.test(acc.balanceDecimal);
          const isClosed = acc.status === 'CLOSED';

          return (
            <tr key={acc.id} className="hover:bg-neutral-50/70 transition-colors">
              <td className="py-3.5 px-4">
                <div className="font-sans text-sm font-semibold text-neutral-900">{acc.accountNumber}</div>
                <div className="text-sm text-neutral-600 font-medium mt-0.5">
                  {acc.accountType.replace(/_/g, ' ')}
                </div>
                <details className="text-xs text-neutral-500 mt-1"><summary className="cursor-pointer">Account reference</summary><p className="break-all mt-1">{acc.id}</p></details>
              </td>
              <td className="py-3.5 px-4">
                <StatusBadge
                  status={acc.status}
                  variant={acc.status === 'ACTIVE' ? 'success' : acc.status === 'DORMANT' ? 'warning' : 'neutral'}
                />
              </td>
              <td className="py-3.5 px-4 text-right">
                <div className="font-sans text-sm font-bold text-neutral-900 tabular-nums">
                  {acc.balanceFormatted}
                </div>
                <div className="text-sm text-neutral-400 font-sans">
                  Declared initial deposit: {acc.initialDepositDecimal} {acc.currency}
                </div>
              </td>
              <td className="py-3.5 px-4 text-sm text-neutral-600">
                <div className="font-medium text-neutral-800">{acc.branch}</div>
                <div className="text-neutral-400 font-sans mt-0.5">Opened: {acc.openingDate}</div>
              </td>
              <td className="py-3.5 px-4 text-sm">
                {acc.isStaleSnapshot ? (
                  <span className="inline-flex items-center gap-1 text-rose-700 bg-rose-50 border border-rose-200 px-1.5 py-0.5 rounded font-sans text-sm">
                    <AlertTriangle className="w-3 h-3" />
                    Stale Snapshot
                  </span>
                ) : (
                  <span className="font-sans text-sm text-neutral-500">
                    {acc.snapshotTimestamp ? `Reconciled ${acc.snapshotTimestamp.slice(0, 10)}` : 'Snapshot not recorded'}
                  </span>
                )}
              </td>
              <td className="py-3.5 px-4 text-right">
                <div className="inline-flex items-center gap-2">
                  {onSelectAccountForTransactions && (
                    <button
                      onClick={() => onSelectAccountForTransactions(acc.id)}
                      className="px-2.5 py-1 text-sm font-medium text-neutral-700 border border-neutral-200 rounded hover:bg-neutral-100 transition-colors"
                      aria-label={`Transactions for account ${acc.accountNumber}`}
                    >
                      Transactions
                    </button>
                  )}
                  {!isClosed && (
                    <button
                      disabled={!!acc.isStaleSnapshot || !isZeroBalance}
                      title={acc.isStaleSnapshot ? 'Wait for a fresh ledger snapshot before closing' : !isZeroBalance ? 'The balance must be zero before closing' : 'Close account'}
                      onClick={() => {
                        setAccountToClose(acc);
                        setCloseReason('');
                      }}
                      className="px-2.5 py-1 text-sm font-medium text-rose-600 hover:text-rose-800 hover:bg-rose-50 border border-rose-200 rounded transition-colors disabled:opacity-40 disabled:cursor-not-allowed"
                    >
                      Close Account
                    </button>
                  )}
                </div>
              </td>
            </tr>
          );
        })}
      </DataTable>

      {/* Close Account Modal */}
      <Modal
        isOpen={!!accountToClose}
        onClose={() => setAccountToClose(null)}
        title={`Close Account: ${accountToClose?.accountNumber}`}
        description="Closure is checked against the current account version and a fresh, exactly zero ledger balance."
      >
        <div className="space-y-4">
          {errorMessage && <Alert type="error" title="Account not closed">{errorMessage}</Alert>}
          <div className="p-3 bg-neutral-50 border border-neutral-200 rounded-lg text-sm space-y-2">
            <div className="flex justify-between">
              <span className="text-neutral-500">Account Type:</span>
              <span className="font-semibold text-neutral-800">{accountToClose?.accountType}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-neutral-500">Ledger balance:</span>
              <span className="font-sans font-bold text-neutral-900">{accountToClose?.balanceFormatted}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-neutral-500">Snapshot Status:</span>
              <span className="font-sans text-neutral-700">
                {accountToClose?.isStaleSnapshot ? 'STALE (Closure will be rejected)' : 'FRESH'}
              </span>
            </div>
          </div>

          {accountToClose && !/^-?0+(?:\.0+)?$/.test(accountToClose.balanceDecimal) && (
            <Alert type="warning" title="Non-Zero Balance Warning">
              This account currently has a balance of {accountToClose?.balanceFormatted}. The Core API guard will reject closure unless balance is transferred to zero.
            </Alert>
          )}

          {accountToClose?.isStaleSnapshot && (
            <Alert type="error" title="Stale Snapshot Warning">
              The balance snapshot timestamp is stale. Closure will be blocked until fresh EOD ledger reconciliation.
            </Alert>
          )}

          <div>
            <label className="block text-sm font-semibold text-neutral-700 mb-1">
              Closure Reason &amp; Customer Authorization (Mandatory)
            </label>
            <textarea aria-label="Closure Reason &amp; Customer Authorization (Mandatory)"
              rows={3}
              required
              value={closeReason}
              onChange={(e) => setCloseReason(e.target.value)}
              placeholder="e.g. Account consolidation requested by client during annual review."
              className="w-full text-sm border border-neutral-300 rounded-lg p-3 focus:ring-1 focus:ring-neutral-900 focus:outline-hidden"
            />
          </div>

          <div className="flex justify-end gap-2 pt-2 border-t border-neutral-100">
            <button data-dialog-cancel
              onClick={() => setAccountToClose(null)}
              className="px-4 py-2 text-sm font-medium text-neutral-600 hover:bg-neutral-100 rounded-lg transition-colors"
            >
              Cancel
            </button>
            <button
              disabled={isSubmittingClose || closeReason.trim().length < 5}
              onClick={handleConfirmClose}
              className="px-4 py-2 text-sm font-semibold text-white bg-rose-600 hover:bg-rose-700 rounded-lg transition-colors flex items-center gap-1.5 shadow-xs disabled:opacity-50"
            >
              {isSubmittingClose && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
              Submit Closure
            </button>
          </div>
        </div>
      </Modal>
    </div>
  );
};

import React, { useState, useEffect } from 'react';
import { useApi } from '../../api';
import { useAuth } from '../../auth/AuthContext';
import { Transaction, TransactionType, TransactionStatus, BankAccount } from '../../types';
import { DataTable, StatusBadge, Alert, SegmentedControl } from '../../components/UI';
import {
  CreditCard,
  Lock,
  Calendar,
  Filter,
  RefreshCw,
  Clock,
  ArrowDownLeft,
  ArrowUpRight,
  ShieldAlert,
  Info
} from 'lucide-react';

interface TransactionsTabProps {
  clientId: string;
  selectedAccountId?: string;
}

export const TransactionsTab: React.FC<TransactionsTabProps> = ({
  clientId,
  selectedAccountId
}) => {
  const api = useApi();
  const { role } = useAuth();

  const [accounts, setAccounts] = useState<BankAccount[]>([]);
  const [activeAccountId, setActiveAccountId] = useState<string>('');
  const [transactions, setTransactions] = useState<Transaction[]>([]);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  // Filters
  const [typeFilter, setTypeFilter] = useState<string>('ALL');
  const [statusFilter, setStatusFilter] = useState<string>('ALL');

  useEffect(() => {
    if (role === 'ADMIN') return;
    const loadAccounts = async () => {
      try {
        const accs = await api.listAccounts(clientId);
        setAccounts(accs);
        if (accs.length > 0) {
          const initialId = selectedAccountId || accs[0].id;
          setActiveAccountId(initialId);
        }
      } catch (err: any) {
        setErrorMessage(err.message || 'Failed to load client accounts.');
      }
    };
    loadAccounts();
  }, [clientId, selectedAccountId, role]);

  const fetchTransactions = async () => {
    if (!activeAccountId || role === 'ADMIN') return;
    setIsLoading(true);
    setErrorMessage(null);
    try {
      const res = await api.listTransactions(activeAccountId, {
        type: typeFilter !== 'ALL' ? (typeFilter as TransactionType) : undefined,
        status: statusFilter !== 'ALL' ? (statusFilter as TransactionStatus) : undefined
      });
      setTransactions(res.items);
    } catch (err: any) {
      setErrorMessage(err.message || 'Failed to fetch account transactions.');
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    if (activeAccountId) {
      fetchTransactions();
    }
  }, [activeAccountId, typeFilter, statusFilter]);

  if (role === 'ADMIN') {
    return (
      <div className="bg-white border border-neutral-200 rounded-lg p-8 text-center space-y-3">
        <Lock className="w-8 h-8 text-neutral-400 mx-auto" />
        <h3 className="text-base font-semibold text-neutral-900">Restricted Transaction Ledger</h3>
        <p className="text-sm text-neutral-500 max-w-md mx-auto leading-relaxed">
          Operations Admins are restricted by security policy from receiving bank balances, account financial details, or transactions.
          This view is permitted only to assigned Relationship Managers.
        </p>
      </div>
    );
  }

  const activeAccount = accounts.find((a) => a.id === activeAccountId);

  return (
    <div className="space-y-6">
      {/* Account Selector Strip */}
      <div className="transaction-account-controls flex flex-wrap items-center justify-between gap-4 bg-white p-4 border border-neutral-200 rounded-lg shadow-2xs">
        <div className="transaction-account-selector flex items-center gap-2 min-w-0">
          <CreditCard className="w-4 h-4 text-neutral-500" />
          <span className="text-sm font-semibold text-neutral-700">Select Account:</span>
          <select aria-label="Bank account"
            value={activeAccountId}
            onChange={(e) => setActiveAccountId(e.target.value)}
            className="text-sm font-medium bg-neutral-50 border border-neutral-300 rounded px-2.5 py-1.5 focus:outline-hidden"
          >
            {accounts.map((a) => (
              <option key={a.id} value={a.id}>
                {a.accountNumber} ({a.accountType}) · {a.balanceFormatted}
              </option>
            ))}
          </select>
        </div>

        {activeAccount && (
          <div className="transaction-account-summary flex items-center gap-4 text-sm font-mono">
            <div>
              <span className="text-neutral-500">Balance: </span>
              <span className="font-bold text-neutral-900">{activeAccount.balanceFormatted}</span>
            </div>
            <div className="text-neutral-400">·</div>
            <div>
              <span className="text-neutral-500">Snapshot: </span>
              <span className="text-neutral-700">{activeAccount.snapshotTimestamp.slice(0, 10)}</span>
            </div>
          </div>
        )}
      </div>

      {errorMessage && (
        <Alert type="error" title="Transaction Ledger Error" onDismiss={() => setErrorMessage(null)}>
          {errorMessage}
        </Alert>
      )}

      {/* Snapshot Freshness Warning Callout */}
      <div className="p-3.5 bg-neutral-100/60 border border-neutral-200 rounded-lg text-sm text-neutral-600 flex items-start gap-2.5">
        <Info className="w-4 h-4 text-neutral-500 shrink-0 mt-0.5" />
        <div className="space-y-1">
          <p className="font-semibold text-neutral-800">Imported history, not live payments</p>
          <p>
            Transactions come from daily exports supplied by the separate mock banking source.
            The account snapshot date shows when its balance was last reconciled; it may differ from a transaction's booking date.
            This CRM cannot make payments or move money.
          </p>
        </div>
      </div>

      {/* Filter Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 bg-white p-3 border border-neutral-200 rounded-lg">
        <div className="transaction-filters flex items-center gap-2">
          <span className="text-sm font-medium text-neutral-500">Transaction Type:</span>
          <select aria-label="Transaction type"
            value={typeFilter}
            onChange={(e) => setTypeFilter(e.target.value)}
            className="text-sm bg-neutral-50 border border-neutral-300 rounded px-2 py-1"
          >
            <option value="ALL">All Types</option>
            <option value="CREDIT">Credits</option>
            <option value="DEBIT">Debits</option>
            <option value="FEE">Fees</option>
            <option value="INTEREST">Interest</option>
          </select>

          <span className="text-sm font-medium text-neutral-500 ml-2">Status:</span>
          <select aria-label="Transaction status"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="text-sm bg-neutral-50 border border-neutral-300 rounded px-2 py-1"
          >
            <option value="ALL">All Statuses</option>
            <option value="POSTED">Posted</option>
            <option value="PENDING">Pending</option>
            <option value="REVERSED">Reversed</option>
          </select>
        </div>

        <button
          onClick={fetchTransactions}
          className="px-2.5 py-1 text-sm text-neutral-600 hover:text-neutral-900 border border-neutral-200 rounded flex items-center gap-1 transition-colors"
        >
          <RefreshCw className="w-3 h-3" />
          <span>Refresh Ledger</span>
        </button>
      </div>

      {/* Transactions Data Table */}
      <DataTable
        columns={[
          { key: 'date', label: 'Booking & Value Date' },
          { key: 'desc', label: 'Transaction Description & Reference' },
          { key: 'type', label: 'Type' },
          { key: 'status', label: 'Status' },
          { key: 'amount', label: 'Amount', align: 'right' }
        ]}
        isLoading={isLoading}
        isEmpty={transactions.length === 0}
        emptyMessage={typeFilter !== 'ALL' || statusFilter !== 'ALL' ? 'No transactions match these filters.' : 'No transactions recorded for this account.'}
      >
        {transactions.map((t) => {
          const isCredit = t.type === 'CREDIT' || t.type === 'INTEREST';

          return (
            <tr key={t.id} className="hover:bg-neutral-50/70 transition-colors">
              <td className="py-3 px-4 font-mono text-sm">
                <div className="font-semibold text-neutral-800">{t.bookingDate}</div>
                <div className="text-sm text-neutral-400">Val: {t.valueDate}</div>
              </td>
              <td className="py-3 px-4 text-sm">
                <div className="font-medium text-neutral-900">{t.description}</div>
                <div className="text-sm text-neutral-400 font-mono mt-0.5">
                  Ref: {t.referenceId} · {t.id}
                </div>
              </td>
              <td className="py-3 px-4">
                <span className="text-sm font-mono font-medium text-neutral-700 bg-neutral-100 border border-neutral-200 px-1.5 py-0.5 rounded">
                  {t.type}
                </span>
              </td>
              <td className="py-3 px-4">
                <StatusBadge
                  status={t.status}
                  variant={t.status === 'POSTED' ? 'success' : t.status === 'PENDING' ? 'warning' : 'danger'}
                />
              </td>
              <td className="py-3 px-4 text-right font-mono text-sm tabular-nums font-bold">
                <span className={isCredit ? 'text-emerald-700' : 'text-neutral-900'}>
                  {t.amountFormatted}
                </span>
              </td>
            </tr>
          );
        })}
      </DataTable>
    </div>
  );
};

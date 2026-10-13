import React, { useState, useEffect, useRef } from 'react';
import { useApi } from '../../api';
import { useAuth } from '../../auth/AuthContext';
import { Transaction, TransactionType, TransactionStatus, BankAccount } from '../../types';
import { DataTable, StatusBadge, Alert, SectionHeader, EmptyState, Skeleton } from '../../components/UI';
import { CreditCard, Lock, RefreshCw, ArrowDownLeft, ArrowUpRight, Info } from 'lucide-react';

interface TransactionsTabProps { clientId: string; selectedAccountId?: string; }

export const TransactionsTab: React.FC<TransactionsTabProps> = ({ clientId, selectedAccountId }) => {
  const api = useApi();
  const { role } = useAuth();
  const [accounts, setAccounts] = useState<BankAccount[]>([]);
  const [activeAccountId, setActiveAccountId] = useState('');
  const [transactions, setTransactions] = useState<Transaction[]>([]);
  const [total, setTotal] = useState(0);
  const [isLoading, setIsLoading] = useState(false);
  const [accountsLoading, setAccountsLoading] = useState(true);
  const [accountError, setAccountError] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [typeFilter, setTypeFilter] = useState('ALL');
  const [statusFilter, setStatusFilter] = useState('ALL');
  const accountSequence = useRef(0);
  const transactionSequence = useRef(0);

  const loadAccounts = async () => {
    if (role === 'ADMIN') return;
    const sequence = ++accountSequence.current;
    setAccountsLoading(true);
    setAccountError(null);
    setAccounts([]);
    setActiveAccountId('');
    setTransactions([]);
    transactionSequence.current++;
    try {
      const result = await api.listAccounts(clientId);
      if (sequence !== accountSequence.current) return;
      setAccounts(result);
      setActiveAccountId(result.find(account => account.id === selectedAccountId)?.id || result[0]?.id || '');
    } catch (error: any) {
      if (sequence === accountSequence.current) setAccountError(error.message || 'Client accounts could not be retrieved.');
    } finally {
      if (sequence === accountSequence.current) setAccountsLoading(false);
    }
  };
  useEffect(() => { loadAccounts(); }, [clientId, selectedAccountId, role]);

  const fetchTransactions = async () => {
    if (!activeAccountId || role === 'ADMIN') return;
    const sequence = ++transactionSequence.current;
    setIsLoading(true);
    setErrorMessage(null);
    try {
      const result = await api.listTransactions(activeAccountId, {
        type: typeFilter !== 'ALL' ? typeFilter as TransactionType : undefined,
        status: statusFilter !== 'ALL' ? statusFilter as TransactionStatus : undefined
      });
      if (sequence !== transactionSequence.current) return;
      setTransactions(result.items);
      setTotal(result.total);
    } catch (error: any) {
      if (sequence === transactionSequence.current) setErrorMessage(error.message || 'Account transactions could not be retrieved.');
    } finally {
      if (sequence === transactionSequence.current) setIsLoading(false);
    }
  };
  useEffect(() => { if (activeAccountId) fetchTransactions(); }, [activeAccountId, typeFilter, statusFilter]);

  if (role === 'ADMIN') return <EmptyState title="Transaction access restricted" description="Financial records are available to the currently assigned relationship manager. Operations administrators have client identity and assignment access." icon={<Lock size={24} />} />;

  const activeAccount = accounts.find(account => account.id === activeAccountId);
  return (
    <div className="space-y-5">
      <SectionHeader title="Transaction history" description="Read-only source transactions, with booking dates, references and currency preserved." actions={<button onClick={accounts.length ? fetchTransactions : loadAccounts} disabled={accountsLoading || isLoading} className="task-button task-button-secondary"><RefreshCw size={16} className={isLoading ? 'animate-spin' : ''} />Refresh</button>} />
      {accountError && <Alert type="error" title="Accounts unavailable">{accountError}<button onClick={loadAccounts} className="ml-2 underline font-semibold">Try again</button></Alert>}
      {errorMessage && <Alert type="error" title="Transactions unavailable" onDismiss={() => setErrorMessage(null)}>{errorMessage}<button onClick={fetchTransactions} className="ml-2 underline font-semibold">Try again</button></Alert>}
      {accountsLoading ? <Skeleton className="h-28 w-full" /> : !accounts.length ? !accountError && <EmptyState title="No linked accounts" description="This client has no accounts to display. Open the Accounts section to review or create a bank account." icon={<CreditCard size={24} />} /> : <>
        <div className="transaction-account-controls bg-white border border-neutral-200 rounded-lg p-5 flex flex-col lg:flex-row lg:items-center justify-between gap-5">
          <label className="transaction-account-selector min-w-0 text-sm font-semibold text-neutral-700"><span className="block mb-2">Account</span><select aria-label="Bank account" value={activeAccountId} onChange={event => { setTransactions([]); setActiveAccountId(event.target.value); }} className="w-full lg:min-w-72 border border-neutral-300 bg-white rounded-lg px-3 py-2.5">{accounts.map(account => <option key={account.id} value={account.id}>{account.accountNumber} · {account.accountType.replaceAll('_', ' ')} · {account.currency}</option>)}</select></label>
          {activeAccount && <div className="transaction-account-summary flex flex-wrap items-start gap-x-8 gap-y-3"><div><p className="text-xs text-neutral-500 mb-1">Imported ledger balance</p><p className="text-lg font-semibold tabular-nums text-neutral-900">{activeAccount.balanceFormatted}</p></div><div><p className="text-xs text-neutral-500 mb-1">Balance snapshot</p><p className="text-sm tabular-nums text-neutral-700">{activeAccount.snapshotTimestamp ? activeAccount.snapshotTimestamp.replace('T', ' ').slice(0, 16) : 'Not recorded'}</p>{activeAccount.isStaleSnapshot && <StatusBadge status="STALE SNAPSHOT" variant="warning" />}</div><div><p className="text-xs text-neutral-500 mb-1">Account status</p><StatusBadge status={activeAccount.status} variant={activeAccount.status === 'ACTIVE' ? 'success' : 'neutral'} /></div></div>}
        </div>
        <div className="flex items-start gap-2 text-sm text-neutral-500"><Info size={16} className="shrink-0 mt-0.5" /><p>Imported history from the synthetic banking source. The snapshot is not a live balance, and this workspace does not move money.</p></div>
        <div className="flex flex-wrap items-end justify-between gap-4 bg-white border border-neutral-200 rounded-lg p-4">
          <div className="transaction-filters flex flex-wrap items-end gap-4"><label className="text-xs font-semibold text-neutral-500">Transaction type<select aria-label="Transaction type" value={typeFilter} onChange={event => setTypeFilter(event.target.value)} className="block mt-1.5 text-sm border border-neutral-300 rounded-lg px-3 py-2"><option value="ALL">All types</option><option value="CREDIT">Credits</option><option value="DEBIT">Debits</option><option value="FEE">Fees</option><option value="INTEREST">Interest</option><option value="DIVIDEND">Dividends</option><option value="TAX">Tax</option></select></label><label className="text-xs font-semibold text-neutral-500">Posting status<select aria-label="Transaction status" value={statusFilter} onChange={event => setStatusFilter(event.target.value)} className="block mt-1.5 text-sm border border-neutral-300 rounded-lg px-3 py-2"><option value="ALL">All statuses</option><option value="POSTED">Posted</option><option value="PENDING">Pending</option><option value="REVERSED">Reversed</option></select></label>{(typeFilter !== 'ALL' || statusFilter !== 'ALL') && <button className="task-button task-button-secondary" onClick={() => { setTypeFilter('ALL'); setStatusFilter('ALL'); }}>Reset filters</button>}</div>
          <p className="text-xs text-neutral-500">{isLoading ? 'Retrieving transactions…' : `${transactions.length} displayed · ${total} matching records`}</p>
        </div>
        <DataTable columns={[{ key: 'date', label: 'Booking / value date' }, { key: 'description', label: 'Description / reference' }, { key: 'type', label: 'Type' }, { key: 'status', label: 'Status' }, { key: 'amount', label: 'Amount', align: 'right' }]} isLoading={isLoading} isEmpty={transactions.length === 0} emptyMessage={errorMessage ? 'Transactions could not be retrieved. Refresh to try again.' : typeFilter !== 'ALL' || statusFilter !== 'ALL' ? 'No transactions match these filters. Reset the filters to see the account history.' : 'No imported transactions are recorded for this account.'}>
          {transactions.map(transaction => {
            const credit = ['CREDIT', 'INTEREST', 'DIVIDEND'].includes(transaction.type);
            return <tr key={transaction.id} className="hover:bg-neutral-50"><td className="py-4 px-4 tabular-nums"><time className="font-medium text-neutral-800" dateTime={transaction.bookingDate}>{transaction.bookingDate}</time><p className="text-xs text-neutral-500 mt-1">Value: {transaction.valueDate}</p></td><td className="py-4 px-4"><p className="font-medium text-neutral-900">{transaction.description}</p><p className="text-xs text-neutral-500 mt-1">Ref: {transaction.referenceId}</p><details className="text-xs text-neutral-500 mt-1"><summary className="cursor-pointer">Record reference</summary><p className="break-all mt-1">{transaction.id}</p></details></td><td className="py-4 px-4"><span className="inline-flex items-center gap-1.5 text-xs font-semibold text-neutral-600">{credit ? <ArrowDownLeft size={15} className="text-emerald-700" /> : <ArrowUpRight size={15} />}{transaction.type}</span></td><td className="py-4 px-4"><StatusBadge status={transaction.status} variant={transaction.status === 'POSTED' ? 'success' : transaction.status === 'PENDING' ? 'warning' : 'neutral'} /></td><td className={`py-4 px-4 text-right tabular-nums font-semibold whitespace-nowrap ${credit ? 'text-emerald-800' : 'text-neutral-900'}`}>{transaction.amountFormatted}</td></tr>;
          })}
        </DataTable>
      </>}
    </div>
  );
};

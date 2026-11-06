import React, { useState, useEffect, useRef } from 'react';
import { useApi } from '../../api';
import { useAuth } from '../../auth/AuthContext';
import { RequestError } from '../../components/Feedback';
import type { ApiError } from '../../api/types';
import { ClientProfile, ClientStatus, RiskBand, Gender } from '../../types';
import { DataTable, StatusBadge, Pagination, Modal, Alert, PageHeader, SectionHeader } from '../../components/UI';
import {
  UserPlus,
  Search,
  RefreshCw,
  ChevronRight,
  Loader2
} from 'lucide-react';

interface ClientListProps {
  onSelectClient: (clientId: string) => void;
}

export const ClientList: React.FC<ClientListProps> = ({ onSelectClient }) => {
  const api = useApi();
  const { role, currentUser } = useAuth();

  const [clients, setClients] = useState<ClientProfile[]>([]);
  const [total, setTotal] = useState<number>(0);
  const [page, setPage] = useState<number>(1);
  const pageSize = 8;
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [requestError, setRequestError] = useState<Partial<ApiError> | null>(null);

  // Search & Filters
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [appliedSearch, setAppliedSearch] = useState('');
  const requestSequence = useRef(0);
  const [statusFilter, setStatusFilter] = useState<string>('ALL');
  const [riskFilter, setRiskFilter] = useState<string>('ALL');

  // Create Client Modal
  const [isCreateOpen, setIsCreateOpen] = useState<boolean>(false);
  const [form, setForm] = useState({
    firstName: '',
    lastName: '',
    dateOfBirth: '',
    gender: 'Male' as Gender,
    email: '',
    phone: '+65',
    address: '',
    city: 'Singapore',
    state: 'Singapore',
    country: 'Singapore',
    postalCode: ''
  });
  const [formError, setFormError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);

  const fetchClients = async () => {
    const sequence = ++requestSequence.current;
    setIsLoading(true);
    setErrorMessage(null);
    setRequestError(null);
    try {
      const res = await api.listClients({
        search: appliedSearch || undefined,
        status: statusFilter !== 'ALL' ? (statusFilter as ClientStatus) : undefined,
        riskBand: riskFilter !== 'ALL' ? (riskFilter as RiskBand) : undefined,
        page,
        pageSize
      });
      if (sequence !== requestSequence.current) return;
      setClients(res.items);
      setTotal(res.total);
    } catch (err: any) {
      if (sequence === requestSequence.current) {
        setClients([]);
        setTotal(0);
        setErrorMessage(err.message || 'Failed to load client directory.');
        setRequestError(err);
      }
    } finally {
      if (sequence === requestSequence.current) setIsLoading(false);
    }
  };

  useEffect(() => {
    fetchClients();
    return () => { requestSequence.current += 1; };
  }, [page, statusFilter, riskFilter, appliedSearch, role]);

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setPage(1);
    setAppliedSearch(searchQuery.trim());
    if (page === 1 && appliedSearch === searchQuery.trim()) fetchClients();
  };

  const handleCreateSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsSubmitting(true);
    setFormError(null);
    try {
      const newClient = await api.createClient(form);
      setIsCreateOpen(false);
      // Navigate to the newly onboarded client context
      onSelectClient(newClient.id);
    } catch (err: any) {
      setFormError(err.message || 'Failed to create client.');
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader eyebrow={role === 'ADMIN' ? 'Operations · Read-only directory' : 'Relationship management'} title={role === 'ADMIN' ? 'Client directory' : 'My clients'} description={role === 'ADMIN' ? 'Review client identity, relationship status and staff assignment.' : `Find a relationship, prepare for a conversation or start onboarding${currentUser?.name ? ` with ${currentUser.name}` : ''}.`} actions={<>
        <button onClick={fetchClients} disabled={isLoading} className="task-button task-button-secondary"><RefreshCw size={16} className={isLoading ? 'animate-spin' : ''} />Refresh</button>
        {role === 'AGENT' && (
          <button
            onClick={() => setIsCreateOpen(true)}
            className="px-3.5 py-2 bg-blue-600 text-white rounded-lg text-sm font-semibold hover:bg-blue-700 flex items-center gap-1.5 transition-colors shadow-xs shrink-0"
          >
            <UserPlus className="w-3.5 h-3.5" />
            Add client
          </button>
        )}</>} />

      {requestError && <RequestError error={requestError} onRetry={fetchClients} />}

      {/* Filter and Search Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 bg-white p-3.5 border border-neutral-200 rounded-lg shadow-2xs">
        <form onSubmit={handleSearchSubmit} className="flex items-center gap-2 flex-1 min-w-0 w-full sm:min-w-[240px] max-w-md">
          <div className="relative min-w-0 flex-1"><Search className="w-4 h-4 text-neutral-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="search"
            aria-label="Search clients by ID, name or email"
            placeholder="Name, email or client reference"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full text-sm pl-9 pr-3 py-2 border border-neutral-300 rounded-md focus:outline-hidden focus:ring-1 focus:ring-neutral-900"
          /></div><button className="task-button task-button-secondary" type="submit">Search</button>
        </form>

        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-1.5 text-sm text-neutral-500 font-medium">
            <span>Status:</span>
            <select
              aria-label="Client status"
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setPage(1);
              }}
              className="text-sm bg-neutral-50 border border-neutral-300 rounded px-2 py-1.5 focus:outline-hidden"
            >
              <option value="ALL">All Statuses</option>
              <option value="ACTIVE">Active</option>
              <option value="INACTIVE">Inactive</option>
              <option value="DELETED">Deleted</option>
            </select>
          </div>

          <div className="flex items-center gap-1.5 text-sm text-neutral-500 font-medium">
            <span>Confirmed risk:</span>
            <select
              aria-label="Confirmed client risk"
              value={riskFilter}
              onChange={(e) => {
                setRiskFilter(e.target.value);
                setPage(1);
              }}
              className="text-sm bg-neutral-50 border border-neutral-300 rounded px-2 py-1.5 focus:outline-hidden"
            >
              <option value="ALL">All / awaiting review</option>
              <option value="LOW">Low</option>
              <option value="MEDIUM">Medium</option>
              <option value="HIGH">High</option>
            </select>
          </div>

          <button
            onClick={() => {
              setSearchQuery('');
              setAppliedSearch('');
              setStatusFilter('ALL');
              setRiskFilter('ALL');
              setPage(1);
            }}
            className="p-1.5 text-neutral-400 hover:text-neutral-700 hover:bg-neutral-100 rounded text-sm transition-colors"
            title="Reset Filters"
            aria-label="Reset search and filters"
          >
            <RefreshCw className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      <SectionHeader title="Client relationships" description={isLoading ? 'Retrieving current records…' : requestError ? 'Results unavailable for the current search and filters.' : `${total} matching ${total === 1 ? 'relationship' : 'relationships'}${appliedSearch ? ` for “${appliedSearch}”` : ''}. ${role === 'ADMIN' ? 'Identity and assignment access only.' : 'Your current staff assignment determines access.'}`} />

      {/* Client Records Table */}
      <DataTable
        columns={[
          { key: 'id', label: 'Client ID & Name' },
          { key: 'contact', label: 'Email & Mobile' },
          { key: 'status', label: 'Status' },
          { key: 'verification', label: 'Client Verification' },
          { key: 'risk', label: 'Risk Band' },
          { key: 'agent', label: 'Assigned RM' },
          { key: 'actions', label: 'Context', align: 'right' }
        ]}
        isLoading={isLoading}
        isEmpty={clients.length === 0}
        emptyMessage={errorMessage ? 'The client directory could not be loaded. Try again using Refresh.' : appliedSearch || statusFilter !== 'ALL' || riskFilter !== 'ALL' ? 'No clients match these filters. Reset search and filters to see your directory.' : 'No clients are currently available in this directory.'}
      >
        {clients.map((c) => (
          <tr
            key={c.id}
            onClick={() => onSelectClient(c.id)}
            className="hover:bg-neutral-50/80 cursor-pointer transition-colors group"
          >
            <td className="py-3.5 px-4 font-medium text-neutral-900">
              <div className="flex items-center gap-3">
                <span aria-hidden="true" className="w-9 h-9 shrink-0 rounded-lg bg-emerald-50 text-emerald-800 inline-flex items-center justify-center font-semibold text-xs">{c.firstName.charAt(0)}{c.lastName.charAt(0)}</span>
                <span className="font-semibold text-neutral-900 group-hover:text-blue-600 transition-colors">
                  {c.lastName}, {c.firstName}
                </span>
                {c.status === 'DELETED' && (
                  <span className="text-sm font-sans text-rose-700 bg-rose-50 border border-rose-200 px-1 rounded">
                    DELETED
                  </span>
                )}
              </div>
              <div className="text-sm text-neutral-500 font-sans mt-0.5" title={c.id}>{c.id.length > 18 ? c.id.slice(0, 8) : c.id}</div>
            </td>
            <td className="py-3.5 px-4 text-sm text-neutral-600">
              <div>{c.email}</div>
              <div className="text-neutral-400 mt-0.5">{c.phone}</div>
            </td>
            <td className="py-3.5 px-4">
              <StatusBadge
                status={c.status}
                variant={c.status === 'ACTIVE' ? 'success' : c.status === 'INACTIVE' ? 'warning' : 'danger'}
              />
            </td>
            <td className="py-3.5 px-4">
              <StatusBadge
                status={c.verificationStatus}
                variant={
                  c.verificationStatus === 'VERIFIED'
                    ? 'success'
                    : c.verificationStatus === 'PENDING_REVIEW'
                    ? 'warning'
                    : 'neutral'
                }
              />
            </td>
            <td className="py-3.5 px-4">
              <StatusBadge
                status={c.riskConfirmed ? c.riskBand : 'AWAITING REVIEW'}
                variant={!c.riskConfirmed ? 'neutral' : c.riskBand === 'LOW' ? 'success' : c.riskBand === 'MEDIUM' ? 'warning' : 'danger'}
              />
            </td>
            <td className="py-3.5 px-4 text-sm text-neutral-600">
              <span className="font-medium text-neutral-800">{c.assignedAgentName}</span>
            </td>
            <td className="py-3.5 px-4 text-right">
              <button
                aria-label={`Open Client 360 for ${c.firstName} ${c.lastName}`}
                onClick={(e) => {
                  e.stopPropagation();
                  onSelectClient(c.id);
                }}
                className="inline-flex items-center gap-1 px-2.5 py-1 text-sm font-medium text-neutral-700 border border-neutral-200 rounded-md hover:bg-neutral-100 hover:border-neutral-300 transition-colors"
              >
                <span>Client 360</span>
                <ChevronRight className="w-3.5 h-3.5" />
              </button>
            </td>
          </tr>
        ))}
      </DataTable>

      {/* Pagination Bar */}
      {!requestError && <Pagination page={page} total={total} pageSize={pageSize} onPageChange={setPage} />}

      {/* Onboard New Client Modal */}
      <Modal
        isOpen={isCreateOpen}
        onClose={() => setIsCreateOpen(false)}
        title="Start a client relationship"
        description="Create the profile first. The client remains inactive until identity verification is completed."
        maxWidth="max-w-2xl"
      >
        <form onSubmit={handleCreateSubmit} className="space-y-4">
          {formError && (
            <Alert type="error" title="Validation Error">
              {formError}
            </Alert>
          )}

          <SectionHeader title="01 · Personal details" description="Use the client's legal name and date of birth." />

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-sm font-semibold text-neutral-700 mb-1">
                First Name (2–50 alphabetic)
              </label>
              <input aria-label="First Name (2–50 alphabetic)"
                type="text"
                required
                value={form.firstName}
                onChange={(e) => setForm({ ...form, firstName: e.target.value })}
                placeholder="e.g. Wei Ming"
                className="w-full text-sm border border-neutral-300 rounded-lg px-3 py-2 focus:ring-1 focus:ring-neutral-900 focus:outline-hidden"
              />
            </div>
            <div>
              <label className="block text-sm font-semibold text-neutral-700 mb-1">
                Last Name (2–50 alphabetic)
              </label>
              <input aria-label="Last Name (2–50 alphabetic)"
                type="text"
                required
                value={form.lastName}
                onChange={(e) => setForm({ ...form, lastName: e.target.value })}
                placeholder="e.g. Lim"
                className="w-full text-sm border border-neutral-300 rounded-lg px-3 py-2 focus:ring-1 focus:ring-neutral-900 focus:outline-hidden"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-sm font-semibold text-neutral-700 mb-1">
                Date of Birth (Age 18–100)
              </label>
              <input aria-label="Date of Birth (Age 18–100)"
                type="date"
                required
                value={form.dateOfBirth}
                onChange={(e) => setForm({ ...form, dateOfBirth: e.target.value })}
                className="w-full text-sm border border-neutral-300 rounded-lg px-3 py-2 focus:ring-1 focus:ring-neutral-900 focus:outline-hidden"
              />
            </div>
            <div>
              <label className="block text-sm font-semibold text-neutral-700 mb-1">Gender</label>
              <select aria-label="Gender"
                value={form.gender}
                onChange={(e) => setForm({ ...form, gender: e.target.value as Gender })}
                className="w-full text-sm border border-neutral-300 rounded-lg px-3 py-2 bg-white focus:ring-1 focus:ring-neutral-900 focus:outline-hidden"
              >
                <option value="Male">Male</option>
                <option value="Female">Female</option>
                <option value="Non-binary">Non-binary</option>
                <option value="Prefer not to say">Prefer not to say</option>
              </select>
            </div>
          </div>

          <SectionHeader title="02 · Contact details" description="Use the client's current contact information." />
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-sm font-semibold text-neutral-700 mb-1">Email address</label>
              <input aria-label="Email address"
                type="email"
                required
                value={form.email}
                onChange={(e) => setForm({ ...form, email: e.target.value })}
                placeholder="client@example.com"
                className="w-full text-sm border border-neutral-300 rounded-lg px-3 py-2 focus:ring-1 focus:ring-neutral-900 focus:outline-hidden"
              />
            </div>
            <div>
              <label className="block text-sm font-semibold text-neutral-700 mb-1">
                Mobile Number (10–15 digits)
              </label>
              <input aria-label="Mobile Number (10–15 digits)"
                type="tel"
                required
                value={form.phone}
                onChange={(e) => setForm({ ...form, phone: e.target.value })}
                placeholder="+6591234567"
                className="w-full text-sm border border-neutral-300 rounded-lg px-3 py-2 font-sans focus:ring-1 focus:ring-neutral-900 focus:outline-hidden"
              />
            </div>
          </div>

          <SectionHeader title="03 · Residential address" description="Record the client's declared domicile." />
          <div>
            <label className="block text-sm font-semibold text-neutral-700 mb-1">
              Residential Address (5–100 characters)
            </label>
            <input aria-label="Residential Address (5–100 characters)"
              type="text"
              required
              value={form.address}
              onChange={(e) => setForm({ ...form, address: e.target.value })}
              placeholder="e.g. 10 Marina Boulevard, #28-01"
              className="w-full text-sm border border-neutral-300 rounded-lg px-3 py-2 focus:ring-1 focus:ring-neutral-900 focus:outline-hidden"
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            <div>
              <label className="block text-sm font-semibold text-neutral-700 mb-1">City</label>
              <input aria-label="City"
                type="text"
                required
                value={form.city}
                onChange={(e) => setForm({ ...form, city: e.target.value })}
                className="w-full text-sm border border-neutral-300 rounded-lg px-3 py-2 focus:ring-1 focus:ring-neutral-900 focus:outline-hidden"
              />
            </div>
            <div>
              <label className="block text-sm font-semibold text-neutral-700 mb-1">State / Region</label>
              <input aria-label="State / Region"
                type="text"
                required
                value={form.state}
                onChange={(e) => setForm({ ...form, state: e.target.value })}
                placeholder="Singapore"
                className="w-full text-sm border border-neutral-300 rounded-lg px-3 py-2 focus:ring-1 focus:ring-neutral-900 focus:outline-hidden"
              />
            </div>
            <div>
              <label className="block text-sm font-semibold text-neutral-700 mb-1">Country</label>
              <input aria-label="Country"
                type="text"
                disabled
                value={form.country}
                className="w-full text-sm border border-neutral-200 bg-neutral-100 rounded-lg px-3 py-2 text-neutral-500"
              />
            </div>
            <div>
              <label className="block text-sm font-semibold text-neutral-700 mb-1">Postal Code (4–10)</label>
              <input aria-label="Postal Code (4–10)"
                type="text"
                required
                value={form.postalCode}
                onChange={(e) => setForm({ ...form, postalCode: e.target.value })}
                placeholder="018983"
                className="w-full text-sm border border-neutral-300 rounded-lg px-3 py-2 font-sans focus:ring-1 focus:ring-neutral-900 focus:outline-hidden"
              />
            </div>
          </div>

          <div className="p-3 bg-neutral-50 border border-neutral-200 rounded-lg text-sm text-neutral-600 space-y-1">
            <p className="font-semibold text-neutral-800">Compliance &amp; Identity Policy</p>
            <p>
              National ID (NRIC) is excluded from profile creation. Official identity verification will be conducted via
              passport/evidence OCR upload and human agent disposition.
            </p>
          </div>

          <div className="flex justify-end gap-2 pt-2 border-t border-neutral-100">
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
              Save &amp; Open Client 360
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
};

import React, { useRef, useState } from 'react';
import { useApi } from '../../api';
import { useAuth } from '../../auth/AuthContext';
import { ClientProfile } from '../../types';
import { StatusBadge, Alert, Modal, SectionHeader } from '../../components/UI';
import { singaporeDay } from '../../components/singaporeDate';
import {
  UserCheck,
  Trash2,
  Edit3,
  Save,
  X,
  Loader2
} from 'lucide-react';

interface ClientOverviewProps {
  client: ClientProfile;
  onClientUpdated: (updated: ClientProfile) => void;
  onClientDeleted: () => void;
  onNavigate?: (tab: string) => void;
}

export const ClientOverview: React.FC<ClientOverviewProps> = ({
  client,
  onClientUpdated,
  onClientDeleted,
  onNavigate
}) => {
  const api = useApi();
  const { role } = useAuth();

  const [isEditing, setIsEditing] = useState<boolean>(false);
  const [form, setForm] = useState({
    firstName: client.firstName,
    lastName: client.lastName,
    phone: client.phone,
    email: client.email,
    address: client.address,
    city: client.city,
    state: client.state || 'Singapore',
    postalCode: client.postalCode
  });
  const [isSaving, setIsSaving] = useState<boolean>(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  // Manual Verification Modal
  const [isVerifyOpen, setIsVerifyOpen] = useState<boolean>(false);
  const [verifyNotes, setVerifyNotes] = useState<string>('');
  const [isSubmittingVerify, setIsSubmittingVerify] = useState<boolean>(false);

  // Soft Deletion Modal
  const [isDeleteOpen, setIsDeleteOpen] = useState<boolean>(false);
  const [deleteReason, setDeleteReason] = useState<string>('');
  const [isSubmittingDelete, setIsSubmittingDelete] = useState<boolean>(false);
  const [openAccountCount, setOpenAccountCount] = useState<number | null>(null);
  const [isCheckingDeleteAccounts, setIsCheckingDeleteAccounts] = useState(false);
  const [deleteAccountError, setDeleteAccountError] = useState<string | null>(null);
  const deleteCheckSequence = useRef(0);

  const checkDeleteAccounts = async () => {
    const sequence = ++deleteCheckSequence.current;
    setIsCheckingDeleteAccounts(true);
    setOpenAccountCount(null);
    setDeleteAccountError(null);
    try {
      const accounts = await api.listAccounts(client.id);
      if (sequence === deleteCheckSequence.current) setOpenAccountCount(accounts.filter(account => account.status !== 'CLOSED').length);
    } catch {
      if (sequence === deleteCheckSequence.current) setDeleteAccountError('Account status could not be checked. Try again before deleting this client.');
    } finally {
      if (sequence === deleteCheckSequence.current) setIsCheckingDeleteAccounts(false);
    }
  };

  const openDelete = () => {
    setErrorMessage(null);
    setDeleteReason('');
    setIsDeleteOpen(true);
    void checkDeleteAccounts();
  };

  const closeDelete = () => {
    deleteCheckSequence.current += 1;
    setIsDeleteOpen(false);
  };

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsSaving(true);
    setErrorMessage(null);
    try {
      const updated = await api.updateClient(
        client.id,
        {
          firstName: form.firstName,
          lastName: form.lastName,
          phone: form.phone,
          email: form.email,
          address: form.address,
          city: form.city,
          state: form.state,
          postalCode: form.postalCode
        },
        client.version
      );
      setIsEditing(false);
      setSuccessMessage('Client profile updated. The latest record is now displayed.');
      onClientUpdated(updated);
    } catch (err: any) {
      setErrorMessage(err.message || 'Failed to save client changes.');
    } finally {
      setIsSaving(false);
    }
  };

  const handleManualVerification = async () => {
    setIsSubmittingVerify(true);
    setErrorMessage(null);
    try {
      const updated = await api.manualVerification(client.id, verifyNotes, client.version);
      setIsVerifyOpen(false);
      setVerifyNotes('');
      setSuccessMessage('Client manual verification recorded with audit reason.');
      onClientUpdated(updated);
    } catch (err: any) {
      setErrorMessage(err.message || 'Manual verification failed.');
    } finally {
      setIsSubmittingVerify(false);
    }
  };

  const handleSoftDelete = async () => {
    if (isSubmittingDelete || isCheckingDeleteAccounts || openAccountCount !== 0 || deleteAccountError) return;
    setIsSubmittingDelete(true);
    setErrorMessage(null);
    try {
      await api.softDeleteClient(client.id, deleteReason, client.version);
      setIsDeleteOpen(false);
      onClientDeleted();
    } catch (err: any) {
      setErrorMessage(err.message || 'The client could not be deleted.');
    } finally {
      setIsSubmittingDelete(false);
    }
  };

  const isAgent = role === 'AGENT';

  return (
    <div className="space-y-6">
      {/* Alert Notices */}
      {errorMessage && (
        <Alert type="error" title="Client action could not be completed" onDismiss={() => setErrorMessage(null)}>
          {errorMessage}
        </Alert>
      )}
      {successMessage && (
        <Alert type="success" title="Client record saved" onDismiss={() => setSuccessMessage(null)}>
          {successMessage}
        </Alert>
      )}

      {isAgent && onNavigate && <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {[
          { tab: 'interactions', title: 'Prepare your conversation', description: 'Review approved interactions and capture a new note.', action: 'Open interactions' },
          { tab: 'evidence', title: 'Check supporting evidence', description: 'Client declarations, original documents and reviewed facts.', action: 'Review documents' },
          { tab: 'tasks', title: 'Keep the next commitment', description: 'Follow-up actions, due dates and completion status.', action: 'Open follow-ups' }
        ].map(item => <button key={item.tab} onClick={() => onNavigate(item.tab)} className="bg-white border border-neutral-200 rounded-lg p-5 text-left hover:border-emerald-700 transition-colors"><h2 className="font-semibold text-sm text-neutral-900">{item.title}</h2><p className="text-sm text-neutral-500 mt-2 leading-relaxed">{item.description}</p><span className="inline-block text-xs font-semibold text-emerald-800 mt-4">{item.action} →</span></button>)}
      </div>}

      {/* Main Profile Card */}
      <form onSubmit={handleSaveProfile} className="bg-white border border-neutral-200 rounded-lg p-6 shadow-2xs space-y-6">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-neutral-100 pb-4">
          <div>
            <h2 className="text-base font-semibold text-neutral-900 tracking-tight">
              Client profile
            </h2>
            <p className="text-sm text-neutral-500 mt-0.5">
              {isEditing ? 'Update contact and address details.' : 'Personal, contact and address details.'}
            </p>
          </div>

          {isAgent && client.status !== 'DELETED' && (
            <div className="flex flex-wrap items-center gap-2">
              {!isEditing && <details className="relative" onKeyDown={event => {
                if (event.key === 'Escape') { event.currentTarget.open = false; event.currentTarget.querySelector('summary')?.focus(); }
              }}>
                <summary className="task-button task-button-secondary cursor-pointer">Client actions</summary>
                <div className="absolute right-0 z-20 mt-2 min-w-44 rounded-lg border border-neutral-200 bg-white p-1 shadow-lg">
                  <button type="button" onClick={openDelete} className="flex w-full items-center gap-2 rounded-md px-3 py-2 text-left text-sm text-rose-700 hover:bg-rose-50">
                    <Trash2 size={16} />Delete client
                  </button>
                </div>
              </details>}
              {!isEditing ? (
                <>
                  <button
                    type="button"
                    onClick={() => { setForm({ firstName: client.firstName, lastName: client.lastName, phone: client.phone, email: client.email, address: client.address, city: client.city, state: client.state || 'Singapore', postalCode: client.postalCode }); setIsEditing(true); setErrorMessage(null); }}
                    className="px-3 py-1.5 border border-neutral-300 rounded-lg text-sm font-medium text-neutral-700 hover:bg-neutral-50 flex items-center gap-1.5 transition-colors"
                  >
                    <Edit3 className="w-3.5 h-3.5" />
                    Edit profile
                  </button>
                  {client.verificationStatus !== 'VERIFIED' && (
                    <button
                      type="button"
                      onClick={() => setIsVerifyOpen(true)}
                      className="px-3 py-1.5 bg-emerald-50 text-emerald-800 border border-emerald-200 rounded-lg text-sm font-medium hover:bg-emerald-100 flex items-center gap-1.5 transition-colors"
                    >
                      <UserCheck className="w-3.5 h-3.5" />
                      Verify identity
                    </button>
                  )}
                </>
              ) : (
                <>
                  <button data-dialog-cancel
                    type="button"
                    onClick={() => setIsEditing(false)}
                    className="px-3 py-1.5 text-sm text-neutral-600 hover:bg-neutral-100 rounded-lg transition-colors flex items-center gap-1"
                  >
                    <X className="w-3.5 h-3.5" />
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={isSaving}
                    className="px-3.5 py-1.5 bg-blue-600 text-white rounded-lg text-sm font-semibold hover:bg-blue-700 flex items-center gap-1.5 transition-colors shadow-xs disabled:opacity-50"
                  >
                    {isSaving ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Save className="w-3.5 h-3.5" />}
                    Save Changes
                  </button>
                </>
              )}
            </div>
          )}
        </div>

        {/* Profile Fields Display / Edit Grid */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-6 text-sm">
          {/* Column 1: Identity */}
          <div className="space-y-4">
            <h3 className="text-xs uppercase tracking-widest font-semibold text-emerald-800 border-b border-neutral-100 pb-3">Personal details</h3>
            <div>
              <span className="text-sm font-semibold text-neutral-500 block">Client ID</span>
              <span className="font-sans text-sm font-semibold text-neutral-900">{client.id}</span>
            </div>

            <div>
              <span className="text-sm font-semibold text-neutral-500 block">First Name</span>
              {isEditing ? (
                <input
                  aria-label="First name"
                  type="text"
                  value={form.firstName}
                  onChange={(e) => setForm({ ...form, firstName: e.target.value })}
                  className="mt-1 w-full text-sm border border-neutral-300 rounded px-2.5 py-1.5 focus:outline-hidden focus:ring-1 focus:ring-neutral-900"
                />
              ) : (
                <span className="text-neutral-800 font-medium">{client.firstName}</span>
              )}
            </div>

            <div>
              <span className="text-sm font-semibold text-neutral-500 block">Last Name</span>
              {isEditing ? (
                <input
                  aria-label="Last name"
                  type="text"
                  value={form.lastName}
                  onChange={(e) => setForm({ ...form, lastName: e.target.value })}
                  className="mt-1 w-full text-sm border border-neutral-300 rounded px-2.5 py-1.5 focus:outline-hidden focus:ring-1 focus:ring-neutral-900"
                />
              ) : (
                <span className="text-neutral-800 font-medium">{client.lastName}</span>
              )}
            </div>

            <div>
              <span className="text-sm font-semibold text-neutral-500 block">Date of Birth &amp; Gender</span>
              <span className="text-neutral-800 font-sans text-sm">
                {client.dateOfBirth} · {client.gender}
              </span>
            </div>
          </div>

          {/* Column 2: Contact Information */}
          <div className="space-y-4">
            <h3 className="text-xs uppercase tracking-widest font-semibold text-emerald-800 border-b border-neutral-100 pb-3">Contact &amp; relationship</h3>
            <div>
              <span className="text-sm font-semibold text-neutral-500 block">Primary Email</span>
              {isEditing ? (
                <input
                  aria-label="Primary email"
                  type="email"
                  value={form.email}
                  onChange={(e) => setForm({ ...form, email: e.target.value })}
                  className="mt-1 w-full text-sm border border-neutral-300 rounded px-2.5 py-1.5 focus:outline-hidden focus:ring-1 focus:ring-neutral-900"
                />
              ) : (
                <span className="font-sans text-neutral-800 text-sm">{client.email}</span>
              )}
            </div>

            <div>
              <span className="text-sm font-semibold text-neutral-500 block">Mobile Phone</span>
              {isEditing ? (
                <input
                  aria-label="Mobile phone"
                  type="tel"
                  value={form.phone}
                  onChange={(e) => setForm({ ...form, phone: e.target.value })}
                  className="mt-1 w-full text-sm border border-neutral-300 rounded px-2.5 py-1.5 font-sans focus:outline-hidden focus:ring-1 focus:ring-neutral-900"
                />
              ) : (
                <span className="font-sans text-neutral-800 text-sm">{client.phone}</span>
              )}
            </div>

            <div>
              <span className="text-sm font-semibold text-neutral-500 block">Assigned Relationship Manager</span>
              <span className="text-neutral-800 font-medium">{client.assignedAgentName}</span>
            </div>

          </div>

          {/* Column 3: Address & Verification */}
          <div className="space-y-4">
            <h3 className="text-xs uppercase tracking-widest font-semibold text-emerald-800 border-b border-neutral-100 pb-3">Address &amp; identity</h3>
            <div>
              <span className="text-sm font-semibold text-neutral-500 block">Residential Address</span>
              {isEditing ? (
                <textarea
                  aria-label="Residential address"
                  rows={2}
                  value={form.address}
                  onChange={(e) => setForm({ ...form, address: e.target.value })}
                  className="mt-1 w-full text-sm border border-neutral-300 rounded p-2 focus:outline-hidden focus:ring-1 focus:ring-neutral-900"
                />
              ) : (
                <span className="text-neutral-800">{client.address}</span>
              )}
            </div>

            <div>
              <span className="text-sm font-semibold text-neutral-500 block">City, State / Region, Country &amp; Postal Code</span>
              {isEditing ? (
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 mt-1">
                  <div>
                    <label className="block text-xs text-neutral-500 mb-0.5">City</label>
                    <input
                      aria-label="City"
                      type="text"
                      value={form.city}
                      onChange={(e) => setForm({ ...form, city: e.target.value })}
                      className="w-full text-sm border border-neutral-300 rounded px-2 py-1"
                    />
                  </div>
                  <div>
                    <label className="block text-xs text-neutral-500 mb-0.5">State / Region</label>
                    <input
                      aria-label="State / Region"
                      type="text"
                      value={form.state}
                      onChange={(e) => setForm({ ...form, state: e.target.value })}
                      className="w-full text-sm border border-neutral-300 rounded px-2 py-1"
                    />
                  </div>
                  <div>
                    <label className="block text-xs text-neutral-500 mb-0.5">Postal Code</label>
                    <input
                      aria-label="Postal code"
                      type="text"
                      value={form.postalCode}
                      onChange={(e) => setForm({ ...form, postalCode: e.target.value })}
                      className="w-full text-sm border border-neutral-300 rounded px-2 py-1 font-sans"
                    />
                  </div>
                </div>
              ) : (
                <span className="text-neutral-800 font-sans text-sm">
                  {client.city}{client.state ? `, ${client.state}` : ''}, {client.country} {client.postalCode}
                </span>
              )}
            </div>

            <div>
              <span className="text-sm font-semibold text-neutral-500 block">Client Verification State</span>
              <div className="mt-1">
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
              </div>
            </div>

            <div>
              <span className="text-sm font-semibold text-neutral-500 block">Relationship created</span>
              <span className="font-sans text-sm text-neutral-500">
                {client.createdAt ? singaporeDay(client.createdAt) : 'Not recorded'}
              </span>
            </div>
          </div>
        </div>
      </form>


      {/* Manual Verification Modal */}
      <Modal
        isOpen={isVerifyOpen}
        onClose={() => setIsVerifyOpen(false)}
        title="Manual Identity Verification"
        description="Records an explicit agent manual verification decision. This is captured independently in the audit log."
      >
        <div className="space-y-4">
          {errorMessage && <Alert type="error" title="Identity verification not recorded">{errorMessage}</Alert>}
          <Alert type="info">
            Manual verification should only be executed after inspecting physical proof of identity or primary government records.
          </Alert>

          <div>
            <label className="block text-sm font-semibold text-neutral-700 mb-1">
              Verification Notes &amp; Evidence Reference (Mandatory)
            </label>
            <textarea aria-label="Verification Notes &amp; Evidence Reference (Mandatory)"
              rows={3}
              value={verifyNotes}
              onChange={(e) => setVerifyNotes(e.target.value)}
              placeholder="e.g. Sighted and verified original Singapore passport in branch on 2026-10-02."
              className="w-full text-sm border border-neutral-300 rounded-lg p-3 focus:ring-1 focus:ring-neutral-900 focus:outline-hidden"
            />
          </div>

          <div className="flex justify-end gap-2 pt-2 border-t border-neutral-100">
            <button data-dialog-cancel
              onClick={() => setIsVerifyOpen(false)}
              className="px-4 py-2 text-sm font-medium text-neutral-600 hover:bg-neutral-100 rounded-lg transition-colors"
            >
              Cancel
            </button>
            <button
              disabled={isSubmittingVerify || verifyNotes.trim().length < 5}
              onClick={handleManualVerification}
              className="px-4 py-2 text-sm font-semibold text-white bg-emerald-700 hover:bg-emerald-800 rounded-lg transition-colors flex items-center gap-1.5 shadow-xs disabled:opacity-50"
            >
              {isSubmittingVerify && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
              Confirm Verification
            </button>
          </div>
        </div>
      </Modal>

      {/* Soft Delete Modal */}
      <Modal
        isOpen={isDeleteOpen}
        busy={isSubmittingDelete}
        onClose={closeDelete}
        title="Delete client?"
        description="This client will be marked as deleted. Their record and history will be retained."
      >
        <div className="space-y-4">
          {errorMessage && <Alert type="error" title="Client record not deleted">{errorMessage}</Alert>}
          {isCheckingDeleteAccounts ? <p role="status">Checking linked account status…</p> : deleteAccountError ? <Alert type="error" title="Deletion unavailable">{deleteAccountError}</Alert> : openAccountCount !== null && openAccountCount > 0 ? <Alert type="warning" title="Close accounts first">
            {openAccountCount} {openAccountCount === 1 ? 'account needs' : 'accounts need'} closure before this client can be deleted. Account closure requires a current zero balance and no pending transactions.
          </Alert> : <Alert type="info" title="Accounts checked">No open accounts were found. Account status will be checked again by the server when you submit.</Alert>}
          <button type="button" onClick={checkDeleteAccounts} disabled={isCheckingDeleteAccounts || isSubmittingDelete} className="task-button task-button-secondary">Check accounts again</button>

          <div>
            <label className="block text-sm font-semibold text-neutral-700 mb-1">
              Reason for deletion
            </label>
            <textarea aria-label="Reason for deletion"
              rows={3}
              value={deleteReason}
              onChange={(e) => setDeleteReason(e.target.value)}
              placeholder="e.g. Client requested closure of the relationship."
              className="w-full text-sm border border-neutral-300 rounded-lg p-3 focus:ring-1 focus:ring-neutral-900 focus:outline-hidden"
            />
          </div>

          <div className="flex justify-end gap-2 pt-2 border-t border-neutral-100">
            <button data-dialog-cancel
              onClick={closeDelete}
              className="px-4 py-2 text-sm font-medium text-neutral-600 hover:bg-neutral-100 rounded-lg transition-colors"
            >
              Cancel
            </button>
            <button
              disabled={isSubmittingDelete || isCheckingDeleteAccounts || openAccountCount !== 0 || !!deleteAccountError || deleteReason.trim().length < 5}
              onClick={handleSoftDelete}
              className="px-4 py-2 text-sm font-semibold text-white bg-rose-600 hover:bg-rose-700 rounded-lg transition-colors flex items-center gap-1.5 shadow-xs disabled:opacity-50"
            >
              {isSubmittingDelete && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
              Delete client
            </button>
          </div>
        </div>
      </Modal>
    </div>
  );
};

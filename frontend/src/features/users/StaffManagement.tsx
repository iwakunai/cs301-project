import React, { useState, useEffect } from 'react';
import { useApi } from '../../api';
import { useAuth } from '../../auth/AuthContext';
import { AppUser, UserRole } from '../../types';
import { StatusBadge, Modal, Alert } from '../../components/UI';
import {
  UserPlus,
  KeyRound,
  UserX,
  ShieldAlert,
  Loader2,
  RefreshCw,
  CheckCircle2,
  Info
} from 'lucide-react';

export const StaffManagement: React.FC = () => {
  const api = useApi();
  const { role, currentUser } = useAuth();

  const [search, setSearch] = useState('');
  const [recoveringId, setRecoveringId] = useState<string | null>(null);
  const [users, setUsers] = useState<AppUser[]>([]);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [successNotice, setSuccessNotice] = useState<string | null>(null);
  const [editingUser, setEditingUser] = useState<AppUser | null>(null);
  const [editedName, setEditedName] = useState('');
  const [isSavingName, setIsSavingName] = useState(false);
  const saveStaffName = async (event: React.FormEvent) => {
    event.preventDefault(); if (!editingUser) return; setErrorMessage(null); setIsSavingName(true);
    try { await api.updateUser(editingUser.id, { name: editedName.trim() }, editingUser.version || 1); setEditingUser(null); setSuccessNotice('Staff name updated.'); await fetchUsers(); }
    catch (error: any) { setErrorMessage(error.message || 'The staff name could not be updated.'); }
    finally { setIsSavingName(false); }
  };

  // Modals state
  const [isCreateModalOpen, setIsCreateModalOpen] = useState<boolean>(false);
  const [createForm, setCreateForm] = useState({
    name: '',
    email: '',
    role: role === 'ROOT' ? ('ADMIN' as UserRole) : ('AGENT' as UserRole)
  });
  const [isSubmittingCreate, setIsSubmittingCreate] = useState<boolean>(false);

  // Deactivate & Reassign Modal
  const [selectedUserToDeactivate, setSelectedUserToDeactivate] = useState<AppUser | null>(null);
  const [reassignTargetUserId, setReassignTargetUserId] = useState<string>('');
  const [deactivationReason, setDeactivationReason] = useState<string>('');
  const [isSubmittingDeactivation, setIsSubmittingDeactivation] = useState<boolean>(false);

  const fetchUsers = async () => {
    setIsLoading(true);
    setErrorMessage(null);
    try {
      const data = await api.listUsers();
      setUsers(data);
    } catch (err: any) {
      setErrorMessage(err.message || 'Failed to load workforce directory.');
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    fetchUsers();
  }, [role]);

  const handleCreateStaff = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsSubmittingCreate(true);
    setErrorMessage(null);
    try {
      const created = await api.provisionUser({
        name: createForm.name,
        email: createForm.email,
        role: role === 'ROOT' ? 'ADMIN' : 'AGENT'
      });
      setSuccessNotice(`Staff member ${created.name} provisioned successfully in status ${created.status}.`);
      setIsCreateModalOpen(false);
      setCreateForm({ name: '', email: '', role: role === 'ROOT' ? 'ADMIN' : 'AGENT' });
      fetchUsers();
    } catch (err: any) {
      setErrorMessage(err.message || 'Failed to provision staff member.');
    } finally {
      setIsSubmittingCreate(false);
    }
  };

  const handleTriggerPasswordRecovery = async (user: AppUser) => {
    setErrorMessage(null); setRecoveringId(user.id);
    try {
      const result = await api.requestPasswordRecovery(user.id);
      setSuccessNotice(result.notice);
    } catch (err: any) {
      setErrorMessage(err.message || 'Failed to initiate password recovery.');
    } finally { setRecoveringId(null); }
  };

  const handleConfirmDeactivation = async () => {
    if (!selectedUserToDeactivate) return;
    setIsSubmittingDeactivation(true);
    setErrorMessage(null);
    try {
      const result = await api.disableAndReassign(
        selectedUserToDeactivate.id,
        reassignTargetUserId || undefined,
        deactivationReason,
        selectedUserToDeactivate.version || 1
      );
      setSuccessNotice(
        `Staff account disabled. Reassigned ${result.reassignedCount} client portfolio(s) to active RM.`
      );
      setSelectedUserToDeactivate(null);
      setDeactivationReason('');
      setReassignTargetUserId('');
      fetchUsers();
    } catch (err: any) {
      setErrorMessage(err.message || 'Deactivation and reassignment failed.');
    } finally {
      setIsSubmittingDeactivation(false);
    }
  };

  // Potential active agents to reassign to
  const availableAgents = users.filter(
    (u) => u.role === 'AGENT' && u.status === 'ACTIVE' && u.id !== selectedUserToDeactivate?.id
  );

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-neutral-200 pb-4">
        <div>
          <h1 className="text-xl font-bold text-neutral-900 tracking-tight">
            {role === 'ROOT' ? 'Admin management' : 'Agent management'}
          </h1>
          <p className="text-sm text-neutral-500 mt-1">
            {role === 'ROOT'
              ? 'Create and manage Operations Admin accounts. Your Root account is protected.'
              : 'Manage Agents, recovery emails and client handover when someone leaves.'}
          </p>
        </div>
        <div className="flex items-center gap-3">
          <button
            onClick={fetchUsers}
            className="px-3 py-1.5 border border-neutral-300 rounded-lg text-sm font-medium text-neutral-700 hover:bg-neutral-100 flex items-center gap-1.5 transition-colors"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            Refresh
          </button>
          <button
            onClick={() => { setErrorMessage(null); setIsCreateModalOpen(true); }}
            className="px-3.5 py-1.5 bg-blue-600 text-white rounded-lg text-sm font-semibold hover:bg-blue-700 flex items-center gap-1.5 transition-colors shadow-xs"
          >
            <UserPlus className="w-3.5 h-3.5" />
            {role === 'ROOT' ? 'Add admin' : 'Add agent'}
          </button>
        </div>
      </div>

      {/* Notifications */}
      {errorMessage && (
        <Alert type="error" title="Action could not be completed" onDismiss={() => setErrorMessage(null)}>
          {errorMessage}
        </Alert>
      )}
      {successNotice && (
        <Alert type="success" title="Success" onDismiss={() => setSuccessNotice(null)}>
          {successNotice}
        </Alert>
      )}

      {/* Contract Explanatory Callout */}
      <div className="p-3.5 bg-neutral-100/60 border border-neutral-200 rounded-lg text-sm text-neutral-600 flex items-start gap-2.5">
        <Info className="w-4 h-4 text-neutral-500 shrink-0 mt-0.5" />
        <div className="space-y-1">
          <p className="font-semibold text-neutral-800">Staff responsibilities</p>
          <p>
            Root manages Admin accounts only; Admin manages Agent accounts. Recovery emails are captured in the local Mailpit inbox with an expiring, single-use link. AWS Cognito is integrated during migration. Reassignment modifies client portfolio ownership with version checks.
          </p>
        </div>
      </div>

      <label className="staff-search">Find staff<input type="search" value={search} onChange={e => setSearch(e.target.value)} placeholder="Search name or email" /></label>
      <section className="staff-card-grid" aria-label="Staff directory" aria-busy={isLoading}>
        {isLoading ? <div role="status" className="task-empty"><Loader2 className="animate-spin" />Loading staff…</div> : users.filter(u => `${u.name} ${u.email}`.toLowerCase().includes(search.toLowerCase())).map(u => {
          const canManage = (role === 'ROOT' && u.role === 'ADMIN') || (role === 'ADMIN' && u.role === 'AGENT');
          const disabled = u.status === 'DISABLED';
          return <article key={u.id} className="staff-card" aria-label={`Staff: ${u.name}`}>
            <div className="staff-card-heading"><div><h2>{u.name}</h2><p>{u.role === 'ROOT' ? 'Root administrator · protected' : u.role === 'ADMIN' ? 'Operations administrator' : 'Agent · relationship manager'}</p></div><StatusBadge status={u.status} variant={disabled ? 'danger' : u.status === 'ACTIVE' ? 'success' : 'warning'} /></div>
            <p className="staff-email">{u.email}</p>
            <dl className="staff-card-meta"><div><dt>Client portfolio</dt><dd>{u.role === 'AGENT' ? `${u.assignedClientCount ?? 0} clients` : 'Not applicable'}</dd></div><div><dt>Last recorded sign-in</dt><dd>{u.lastLoginAt && u.lastLoginAt !== 'Never' ? u.lastLoginAt.replace('T', ' ').slice(0,16) : 'Not recorded'}</dd></div></dl>
            <details className="task-reference"><summary>Staff reference</summary><p>{u.id}</p></details>
            {canManage && !disabled && <footer className="staff-card-actions"><button className="task-button task-button-secondary" onClick={() => { setErrorMessage(null); setEditingUser(u); setEditedName(u.name); }}>Edit name</button><button className="task-button task-button-secondary" disabled={!!recoveringId} onClick={() => handleTriggerPasswordRecovery(u)}><KeyRound size={16} />{recoveringId === u.id ? 'Sending…' : 'Send recovery email'}</button><button className="task-button task-button-quiet" onClick={() => {setErrorMessage(null); setSelectedUserToDeactivate(u); setReassignTargetUserId(''); setDeactivationReason('');}}>Deactivate</button></footer>}
            {!canManage && <p className="staff-protected-note">This account cannot be changed from this workspace.</p>}
          </article>;
        })}
        {!isLoading && !users.some(u => `${u.name} ${u.email}`.toLowerCase().includes(search.toLowerCase())) && <p className="task-empty">No staff match your search.</p>}
      </section>

      <Modal isOpen={!!editingUser} onClose={() => setEditingUser(null)} title="Edit staff name" description="The name is version-checked by the server. Role and email remain unchanged."><form onSubmit={saveStaffName} className="space-y-4">{errorMessage && <Alert type="error" title="Name not saved">{errorMessage}</Alert>}<label className="block text-sm font-medium">Staff name<input required maxLength={120} value={editedName} onChange={event => setEditedName(event.target.value)} className="w-full border border-neutral-300 rounded-lg p-3 mt-2" /></label><button disabled={isSavingName || !editedName.trim()} className="bg-blue-600 text-white rounded-lg px-4 py-2 disabled:opacity-50">{isSavingName ? 'Saving…' : 'Save name'}</button></form></Modal>
      {/* Provision Staff Modal */}
      <Modal
        isOpen={isCreateModalOpen}
        onClose={() => setIsCreateModalOpen(false)}
        title={role === 'ROOT' ? 'Add Operations Admin' : 'Add Agent'}
        description="Creates a local prototype staff account. Cognito provisioning will replace this adapter during AWS migration."
      >
        <form onSubmit={handleCreateStaff} className="space-y-4">
          {errorMessage && <Alert type="error" title="Staff account not created">{errorMessage}</Alert>}
          <div>
            <label className="block text-sm font-semibold text-neutral-700 mb-1">Full Legal Name</label>
            <input aria-label="Full Legal Name"
              type="text"
              required
              value={createForm.name}
              onChange={(e) => setCreateForm({ ...createForm, name: e.target.value })}
              placeholder="e.g. Jason Wong"
              className="w-full text-sm border border-neutral-300 rounded-lg px-3 py-2 focus:ring-1 focus:ring-neutral-900 focus:outline-hidden"
            />
          </div>
          <div>
            <label className="block text-sm font-semibold text-neutral-700 mb-1">Corporate Staff Email</label>
            <input aria-label="Corporate Staff Email"
              type="email"
              required
              value={createForm.email}
              onChange={(e) => setCreateForm({ ...createForm, email: e.target.value })}
              placeholder="jason.wong@staff.cs301-crm.internal"
              className="w-full text-sm border border-neutral-300 rounded-lg px-3 py-2 focus:ring-1 focus:ring-neutral-900 focus:outline-hidden"
            />
          </div>
          <div className="p-3 bg-neutral-50 border border-neutral-200 rounded-lg text-sm text-neutral-600 space-y-1">
            <p className="font-semibold text-neutral-800">Target Role Assignment:</p>
            <p className="font-sans text-neutral-700">
              {role === 'ROOT' ? 'ADMIN (Operations Admin)' : 'AGENT (Relationship Manager)'}
            </p>
          </div>
          <div className="flex justify-end gap-2 pt-2 border-t border-neutral-100">
            <button
              type="button"
              onClick={() => setIsCreateModalOpen(false)}
              className="px-4 py-2 text-sm font-medium text-neutral-600 hover:bg-neutral-100 rounded-lg transition-colors"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={isSubmittingCreate}
              className="px-4 py-2 text-sm font-semibold text-white bg-blue-600 hover:bg-blue-700 rounded-lg transition-colors flex items-center gap-1.5 shadow-xs disabled:opacity-50"
            >
              {isSubmittingCreate && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
              Create account
            </button>
          </div>
        </form>
      </Modal>

      {/* Deactivate & Reassign Modal */}
      <Modal
        isOpen={!!selectedUserToDeactivate}
        onClose={() => setSelectedUserToDeactivate(null)}
        title={`Deactivate Staff Account: ${selectedUserToDeactivate?.name}`}
        description={selectedUserToDeactivate?.role === 'AGENT' ? 'Records staff departure, revokes local sessions and safely reassigns client portfolios.' : 'Records the Admin departure and revokes their active local sessions.'}
      >
        <div className="space-y-4">
          {errorMessage && <Alert type="error" title="Account not deactivated">{errorMessage}</Alert>}
          <Alert type="warning" title="Check staff handover">
            {selectedUserToDeactivate?.role === 'AGENT'
              ? 'Deactivation revokes active local sessions immediately. If this Agent currently manages clients, select an active replacement Agent.'
              : 'Deactivation revokes this Admin’s active local sessions. Admins do not own client portfolios, so no client reassignment is needed.'}
          </Alert>

          {selectedUserToDeactivate?.role === 'AGENT' && (
            <div>
              <label className="block text-sm font-semibold text-neutral-700 mb-1">
                Reassign Portfolio ({selectedUserToDeactivate.assignedClientCount ?? 0} Clients) To:
              </label>
              <select aria-label="Replacement Agent"
                value={reassignTargetUserId}
                onChange={(e) => setReassignTargetUserId(e.target.value)}
                className="w-full text-sm border border-neutral-300 rounded-lg px-3 py-2 bg-white focus:ring-1 focus:ring-neutral-900 focus:outline-hidden"
              >
                <option value="">-- Select Active Replacement Agent --</option>
                {availableAgents.map((ag) => (
                  <option key={ag.id} value={ag.id}>
                    {ag.name} ({ag.assignedClientCount ?? 0} existing clients)
                  </option>
                ))}
              </select>
            </div>
          )}

          <div>
            <label className="block text-sm font-semibold text-neutral-700 mb-1">
              Mandatory Justification / Departure Reason
            </label>
            <textarea aria-label="Mandatory Justification / Departure Reason"
              rows={3}
              required
              value={deactivationReason}
              onChange={(e) => setDeactivationReason(e.target.value)}
              placeholder="e.g. Employee resignation effective 2026-10-15; handover completed."
              className="w-full text-sm border border-neutral-300 rounded-lg p-3 focus:ring-1 focus:ring-neutral-900 focus:outline-hidden"
            />
          </div>

          <div className="flex justify-end gap-2 pt-2 border-t border-neutral-100">
            <button
              type="button"
              onClick={() => setSelectedUserToDeactivate(null)}
              className="px-4 py-2 text-sm font-medium text-neutral-600 hover:bg-neutral-100 rounded-lg transition-colors"
            >
              Cancel
            </button>
            <button
              type="button"
              disabled={
                isSubmittingDeactivation ||
                deactivationReason.trim().length < 5 ||
                (selectedUserToDeactivate?.role === 'AGENT' &&
                  (selectedUserToDeactivate.assignedClientCount ?? 0) > 0 &&
                  !reassignTargetUserId)
              }
              onClick={handleConfirmDeactivation}
              className="px-4 py-2 text-sm font-semibold text-white bg-rose-600 hover:bg-rose-700 rounded-lg transition-colors flex items-center gap-1.5 shadow-xs disabled:opacity-50"
            >
              {isSubmittingDeactivation && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
              Confirm Deactivation
            </button>
          </div>
        </div>
      </Modal>
    </div>
  );
};

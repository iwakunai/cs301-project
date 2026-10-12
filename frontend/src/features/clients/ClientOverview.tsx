import React, { useState } from 'react';
import { useApi } from '../../api';
import { useAuth } from '../../auth/AuthContext';
import { ClientProfile, Gender } from '../../types';
import { StatusBadge, Alert, Modal } from '../../components/UI';
import {
  UserCheck,
  Trash2,
  Edit3,
  Save,
  X,
  AlertTriangle,
  Loader2,
  ShieldCheck,
  CheckCircle2
} from 'lucide-react';

interface ClientOverviewProps {
  client: ClientProfile;
  onClientUpdated: (updated: ClientProfile) => void;
  onClientDeleted: () => void;
}

export const ClientOverview: React.FC<ClientOverviewProps> = ({
  client,
  onClientUpdated,
  onClientDeleted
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
          postalCode: form.postalCode
        },
        client.version
      );
      setIsEditing(false);
      setSuccessMessage('Client profile successfully updated (version incremented).');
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
    setIsSubmittingDelete(true);
    setErrorMessage(null);
    try {
      await api.softDeleteClient(client.id, deleteReason, client.version);
      setIsDeleteOpen(false);
      onClientDeleted();
    } catch (err: any) {
      setErrorMessage(err.message || 'Soft deletion failed.');
    } finally {
      setIsSubmittingDelete(false);
    }
  };

  const isAgent = role === 'AGENT';

  return (
    <div className="space-y-6">
      {/* Alert Notices */}
      {errorMessage && (
        <Alert type="error" title="Client Profile Guard" onDismiss={() => setErrorMessage(null)}>
          {errorMessage}
        </Alert>
      )}
      {successMessage && (
        <Alert type="success" title="Committed to Core API" onDismiss={() => setSuccessMessage(null)}>
          {successMessage}
        </Alert>
      )}

      {/* Main Profile Card */}
      <div className="bg-white border border-neutral-200 rounded-lg p-6 shadow-2xs space-y-6">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-neutral-100 pb-4">
          <div>
            <h2 className="text-base font-semibold text-neutral-900 tracking-tight">
              Personal Identification &amp; Domicile Record
            </h2>
            <p className="text-sm text-neutral-500 mt-0.5">
              Authoritative client entity record · Domicile prototype: Singapore
            </p>
          </div>

          {isAgent && (
            <div className="flex items-center gap-2">
              {!isEditing ? (
                <>
                  <button
                    onClick={() => setIsEditing(true)}
                    className="px-3 py-1.5 border border-neutral-300 rounded-lg text-sm font-medium text-neutral-700 hover:bg-neutral-50 flex items-center gap-1.5 transition-colors"
                  >
                    <Edit3 className="w-3.5 h-3.5" />
                    Edit Fields
                  </button>
                  {client.verificationStatus !== 'VERIFIED' && (
                    <button
                      onClick={() => setIsVerifyOpen(true)}
                      className="px-3 py-1.5 bg-emerald-50 text-emerald-800 border border-emerald-200 rounded-lg text-sm font-medium hover:bg-emerald-100 flex items-center gap-1.5 transition-colors"
                    >
                      <UserCheck className="w-3.5 h-3.5" />
                      Manual Verification
                    </button>
                  )}
                  {client.status !== 'DELETED' && (
                    <button
                      onClick={() => setIsDeleteOpen(true)}
                      className="px-3 py-1.5 text-rose-600 hover:text-rose-800 hover:bg-rose-50 border border-rose-200 rounded-lg text-sm font-medium flex items-center gap-1.5 transition-colors"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                      Soft Delete
                    </button>
                  )}
                </>
              ) : (
                <>
                  <button
                    onClick={() => setIsEditing(false)}
                    className="px-3 py-1.5 text-sm text-neutral-600 hover:bg-neutral-100 rounded-lg transition-colors flex items-center gap-1"
                  >
                    <X className="w-3.5 h-3.5" />
                    Cancel
                  </button>
                  <button
                    onClick={handleSaveProfile}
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
            <div>
              <span className="text-sm font-semibold text-neutral-500 block">Client ID (System Generated)</span>
              <span className="font-sans text-sm font-semibold text-neutral-900">{client.id}</span>
            </div>

            <div>
              <span className="text-sm font-semibold text-neutral-500 block">First Name</span>
              {isEditing ? (
                <input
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
            <div>
              <span className="text-sm font-semibold text-neutral-500 block">Primary Email</span>
              {isEditing ? (
                <input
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
              <span className="text-sm text-neutral-400 font-sans block">{client.assignedAgentId}</span>
            </div>

            <div>
              <span className="text-sm font-semibold text-neutral-500 block">Authoritative Version</span>
              <span className="font-sans text-sm font-semibold text-neutral-700">v{client.version}</span>
            </div>
          </div>

          {/* Column 3: Address & Verification */}
          <div className="space-y-4">
            <div>
              <span className="text-sm font-semibold text-neutral-500 block">Residential Address</span>
              {isEditing ? (
                <textarea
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
              <span className="text-sm font-semibold text-neutral-500 block">City, Country &amp; Postal Code</span>
              {isEditing ? (
                <div className="grid grid-cols-2 gap-2 mt-1">
                  <input
                    type="text"
                    value={form.city}
                    onChange={(e) => setForm({ ...form, city: e.target.value })}
                    className="text-sm border border-neutral-300 rounded px-2 py-1"
                  />
                  <input
                    type="text"
                    value={form.postalCode}
                    onChange={(e) => setForm({ ...form, postalCode: e.target.value })}
                    className="text-sm border border-neutral-300 rounded px-2 py-1 font-sans"
                  />
                </div>
              ) : (
                <span className="text-neutral-800 font-sans text-sm">
                  {client.city}, {client.country} {client.postalCode}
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
              <span className="text-sm font-semibold text-neutral-500 block">Onboarding Timestamp</span>
              <span className="font-sans text-sm text-neutral-500">
                {client.createdAt ? client.createdAt.slice(0, 10) : '2026-02-10'}
              </span>
            </div>
          </div>
        </div>
      </div>

      {/* Manual Verification Modal */}
      <Modal
        isOpen={isVerifyOpen}
        onClose={() => setIsVerifyOpen(false)}
        title="Manual Identity Verification"
        description="Records an explicit agent manual verification decision. This is captured independently in the audit log."
      >
        <div className="space-y-4">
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
            <button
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
        onClose={() => setIsDeleteOpen(false)}
        title="Soft Delete Client Record"
        description="Preserves client revision history in PostgreSQL while setting status to DELETED."
      >
        <div className="space-y-4">
          <Alert type="warning" title="Strict Financial Guard">
            Client soft deletion requires that ALL associated bank accounts are closed and hold zero balances. If the client holds any positive non-zero balance, the Core API will block this action.
          </Alert>

          <div>
            <label className="block text-sm font-semibold text-neutral-700 mb-1">
              Audit Reason for Deletion (Mandatory)
            </label>
            <textarea aria-label="Audit Reason for Deletion (Mandatory)"
              rows={3}
              value={deleteReason}
              onChange={(e) => setDeleteReason(e.target.value)}
              placeholder="e.g. Client requested account closure and data retention offboarding."
              className="w-full text-sm border border-neutral-300 rounded-lg p-3 focus:ring-1 focus:ring-neutral-900 focus:outline-hidden"
            />
          </div>

          <div className="flex justify-end gap-2 pt-2 border-t border-neutral-100">
            <button
              onClick={() => setIsDeleteOpen(false)}
              className="px-4 py-2 text-sm font-medium text-neutral-600 hover:bg-neutral-100 rounded-lg transition-colors"
            >
              Cancel
            </button>
            <button
              disabled={isSubmittingDelete || deleteReason.trim().length < 5}
              onClick={handleSoftDelete}
              className="px-4 py-2 text-sm font-semibold text-white bg-rose-600 hover:bg-rose-700 rounded-lg transition-colors flex items-center gap-1.5 shadow-xs disabled:opacity-50"
            >
              {isSubmittingDelete && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
              Confirm Soft Deletion
            </button>
          </div>
        </div>
      </Modal>
    </div>
  );
};

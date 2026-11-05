import React, { useState, useEffect, useRef } from 'react';
import { useApi } from '../../api';
import { useAuth } from '../../auth/AuthContext';
import { AuditEvent, AuditAction } from '../../types';
import { DataTable, StatusBadge, Pagination, Alert, PageHeader, SectionHeader } from '../../components/UI';
import {
  Lock,
  RefreshCw,
  Info
} from 'lucide-react';

export const AuditViewer: React.FC = () => {
  const api = useApi();
  const { role } = useAuth();

  const [events, setEvents] = useState<AuditEvent[]>([]);
  const [total, setTotal] = useState<number>(0);
  const [page, setPage] = useState<number>(1);
  const pageSize = 12;
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  // Filters
  const requestSequence = useRef(0);
  const [actorFilter, setActorFilter] = useState('');
  const [actorQuery, setActorQuery] = useState<string>('');
  const [actionFilter, setActionFilter] = useState<string>('ALL');
  const [actionQuery, setActionQuery] = useState('');
  const [entityFilter, setEntityFilter] = useState<string>('ALL');
  const [outcomeFilter, setOutcomeFilter] = useState<string>('ALL');

  const fetchAuditEvents = async () => {
    if (role !== 'ADMIN' && role !== 'ROOT') return;
    const sequence = ++requestSequence.current;
    setIsLoading(true);
    setErrorMessage(null);
    try {
      const res = await api.queryAuditEvents({
        actor: actorFilter || undefined,
        action: actionFilter !== 'ALL' ? (actionFilter as AuditAction) : undefined,
        entityType: entityFilter !== 'ALL' ? entityFilter : undefined,
        outcome: outcomeFilter !== 'ALL' ? outcomeFilter : undefined,
        cursor: String((page - 1) * pageSize),
        limit: pageSize
      });
      if (sequence !== requestSequence.current) return;
      setEvents(res.items);
      setTotal(res.total);
    } catch (err: any) {
      if (sequence === requestSequence.current) setErrorMessage(err.message || 'Failed to query protected audit events.');
    } finally {
      if (sequence === requestSequence.current) setIsLoading(false);
    }
  };

  useEffect(() => {
    fetchAuditEvents();
  }, [role, page, actorFilter, actionFilter, entityFilter, outcomeFilter]);

  if (role !== 'ADMIN' && role !== 'ROOT') {
    return (
      <div className="bg-white border border-neutral-200 rounded-lg p-10 max-w-lg mx-auto text-center space-y-3">
        <Lock className="w-8 h-8 text-rose-600 mx-auto" />
        <h2 className="text-base font-bold text-neutral-900 tracking-tight">
          Protected Audit Log Restricted
        </h2>
        <p className="text-sm text-neutral-600 leading-relaxed">
          The Protected Business Audit Viewer is restricted to Operations Administrators and the Root Administrator.
          Relationship Managers do not have audit read access under separation-of-duties invariants.
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader eyebrow="Operations · Protected records" title="Audit log" description="Review who performed an operation, which record was affected and how the operation concluded." actions={
        <button
          onClick={fetchAuditEvents}
          disabled={isLoading}
          className="px-3 py-1.5 border border-neutral-300 rounded-lg text-sm font-medium text-neutral-700 hover:bg-neutral-100 flex items-center gap-1.5 transition-colors self-start sm:self-auto"
        >
          <RefreshCw className="w-3.5 h-3.5" />
          <span>Refresh records</span>
        </button>
      } />

      {errorMessage && (
        <Alert type="error" title="Audit Query Error" onDismiss={() => setErrorMessage(null)}>
          {errorMessage}
          <button onClick={fetchAuditEvents} className="underline font-semibold ml-2">Try again</button>
        </Alert>
      )}

      {/* Contract Policy Callout */}
      <div className="p-3.5 bg-neutral-100/60 border border-neutral-200 rounded-lg text-sm text-neutral-600 flex items-start gap-2.5">
        <Info className="w-4 h-4 text-neutral-500 shrink-0 mt-0.5" />
        <div className="space-y-1">
          <p className="font-semibold text-neutral-800">Protected operational history</p>
          <p>
            Records exclude balances and raw identity evidence. Access to this viewer is restricted to administrators, and every query is itself audited. Operations Administrators do not see Root Administrator activity.
          </p>
        </div>
      </div>

      {/* Search and Filter Strip */}
      <div className="flex flex-wrap items-center justify-between gap-3 bg-white p-3.5 border border-neutral-200 rounded-lg shadow-2xs">
        <form onSubmit={e => {e.preventDefault(); setPage(1); setActorFilter(actorQuery.trim()); setActionFilter(actionQuery.trim() || 'ALL'); if (page === 1 && actorFilter === actorQuery.trim() && actionFilter === (actionQuery.trim() || 'ALL')) fetchAuditEvents();}} className="audit-search flex flex-wrap items-end gap-3 flex-1 min-w-0">
          <label className="min-w-0 flex-1 text-xs font-semibold text-neutral-500">Staff reference
          <input
            type="text"
            aria-label="Exact staff ID" placeholder="Exact staff ID (optional)"
            value={actorQuery}
            onChange={(e) => setActorQuery(e.target.value)}
            className="block mt-1.5 w-full min-w-0 text-sm py-2.5 px-3 border border-neutral-300 rounded focus:outline-hidden focus:ring-1 focus:ring-neutral-900"
          /></label>
          <label className="min-w-0 flex-1 text-xs font-semibold text-neutral-500">Exact action code<input aria-label="Exact audit action code" value={actionQuery} onChange={event => setActionQuery(event.target.value)} placeholder="e.g. CLIENT_UPDATED" className="block mt-1.5 w-full text-sm py-2.5 px-3 border border-neutral-300 rounded-lg" /></label>
          <button className="task-button task-button-secondary" type="submit">Search</button>
        </form>

        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-1.5 text-sm text-neutral-500 font-medium">
            <span>Entity:</span>
            <select
              value={entityFilter}
              aria-label="Audit entity" onChange={(e) => {setPage(1); setEntityFilter(e.target.value);}}
              className="text-sm bg-neutral-50 border border-neutral-300 rounded px-2 py-1.5"
            >
              <option value="ALL">All Entities</option>
              <option value="CLIENT">Client</option>
              <option value="ACCOUNT">Account</option>
              <option value="USER">User / Staff</option>
              <option value="KYC_REVIEW">KYC Review</option>
              <option value="EVIDENCE">Evidence</option>
              <option value="AI_PROPOSAL">AI Proposal</option>
              <option value="IMPORT">Import run</option>
              <option value="JOB">Background job</option>
              <option value="AUDIT_LOG">Audit access</option>
            </select>
          </div>

          <div className="flex items-center gap-1.5 text-sm text-neutral-500 font-medium">
            <span>Outcome:</span>
            <select
              value={outcomeFilter}
              aria-label="Audit outcome" onChange={(e) => {setPage(1); setOutcomeFilter(e.target.value);}}
              className="text-sm bg-neutral-50 border border-neutral-300 rounded px-2 py-1.5"
            >
              <option value="ALL">All Outcomes</option>
              <option value="SUCCESS">Success</option>
              <option value="DENIED">Denied</option>
              <option value="FAILED">Failed</option>
              <option value="CONFLICT">Conflict</option>
            </select>
          </div>
        </div>
        {(actorFilter || actionFilter !== 'ALL' || entityFilter !== 'ALL' || outcomeFilter !== 'ALL') && <button className="task-button task-button-secondary" onClick={() => { setPage(1); setActorFilter(''); setActorQuery(''); setActionFilter('ALL'); setActionQuery(''); setEntityFilter('ALL'); setOutcomeFilter('ALL'); }}>Clear filters</button>}
      </div>

      <SectionHeader title="Recorded operations" description={isLoading ? 'Retrieving protected audit records…' : `${total} matching records · newest first. Outcomes include denied, failed and conflicting requests.`} />

      {/* Audit Log Table */}
      <DataTable
        columns={[
          { key: 'timestamp', label: 'Recorded at' },
          { key: 'actor', label: 'Staff member' },
          { key: 'action', label: 'Operation' },
          { key: 'entity', label: 'Affected record' },
          { key: 'outcome', label: 'Outcome' },
          { key: 'summary', label: 'Recorded summary' }
        ]}
        isLoading={isLoading}
        isEmpty={events.length === 0}
        emptyMessage={errorMessage ? 'Audit records could not be loaded. Refresh to try again.' : 'No audit records match these criteria. Try a different staff reference or clear the filters.'}
      >
        {events.map((ev) => (
          <tr key={ev.id} className="hover:bg-neutral-50/70 transition-colors">
            <td className="py-4 px-4 tabular-nums text-sm">
              <div className="font-semibold text-neutral-900">{ev.timestamp.replace('T', ' ').slice(0, 19)}</div>
              <details className="text-xs text-neutral-500 mt-1"><summary className="cursor-pointer">Event reference</summary><p className="break-all mt-1">{ev.id}</p></details>
            </td>
            <td className="py-4 px-4 text-sm">
              <div className="font-medium text-neutral-800">{ev.actorName}</div>
              <div className="text-sm text-neutral-500 mt-0.5">
                {ev.actorRole}
              </div>
              <details className="text-xs text-neutral-500 mt-1"><summary className="cursor-pointer">Staff reference</summary><p className="break-all mt-1">{ev.actorUserId}</p><p className="mt-1">Source IP: {ev.ipAddress}</p></details>
            </td>
            <td className="py-4 px-4 text-sm">
              <span className="font-semibold text-neutral-800 capitalize">{ev.action.toLowerCase().replaceAll('_', ' ')}</span>
              <details className="text-xs text-neutral-500 mt-1"><summary className="cursor-pointer">Action code</summary><p className="break-all mt-1">{ev.action}</p></details>
            </td>
            <td className="py-4 px-4 text-sm text-neutral-600">
              <div className="font-medium">{ev.entityType}</div>
              <details className="text-xs text-neutral-500 mt-1"><summary className="cursor-pointer">Record reference</summary><p className="break-all mt-1">{ev.entityId}</p></details>
            </td>
            <td className="py-3 px-4">
              <StatusBadge
                status={ev.outcome}
                variant={
                  ev.outcome === 'SUCCESS'
                    ? 'success'
                    : ev.outcome === 'DENIED'
                    ? 'warning'
                    : 'danger'
                }
              />
            </td>
            <td className="py-3 px-4 text-sm text-neutral-700 leading-relaxed max-w-md">
              {ev.safeSummary}
              {ev.processing && (
                <details className="mt-2">
                  <summary className="cursor-pointer font-medium">Import processing outcome</summary>
                  <div className="mt-1 space-y-1">
                    <div>{ev.processing.status} · Accepted {ev.processing.acceptedCount ?? 0} · Rejected {ev.processing.rejectedCount ?? 0} · Processed {ev.processing.totalRecordsProcessed ?? 0}</div>
                    <div>Started: {ev.processing.startedAt ?? 'Not recorded'}</div>
                    <div>Completed: {ev.processing.completedAt ?? 'In progress'}</div>
                    {ev.processing.rejectionDetails?.map((item, index) => <div key={index}>Row {item.recordRef}: {item.reason}</div>)}
                    {ev.processing.failureReason && <div>{ev.processing.failureReason}</div>}
                  </div>
                </details>
              )}
              {ev.clientReference && (
                <span className="text-sm text-neutral-400 font-mono block mt-0.5">
                  Ref: {ev.clientReference}
                </span>
              )}
            </td>
          </tr>
        ))}
      </DataTable>

      <p className="text-xs text-neutral-500">Newest records first. Each query is itself audited; new events can shift records between pages.</p>
      {/* Pagination */}
      <Pagination page={page} total={total} pageSize={pageSize} onPageChange={setPage} />
    </div>
  );
};

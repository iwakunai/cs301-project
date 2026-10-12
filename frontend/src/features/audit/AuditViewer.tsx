import React, { useState, useEffect, useRef } from 'react';
import { useApi } from '../../api';
import { useAuth } from '../../auth/AuthContext';
import { AuditEvent, AuditAction } from '../../types';
import { DataTable, StatusBadge, Pagination, Alert } from '../../components/UI';
import {
  Shield,
  Search,
  Filter,
  Lock,
  RefreshCw,
  Eye,
  Calendar,
  AlertTriangle,
  Info
} from 'lucide-react';

export const AuditViewer: React.FC = () => {
  const api = useApi();
  const { role, currentUser } = useAuth();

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
  const [entityFilter, setEntityFilter] = useState<string>('ALL');
  const [outcomeFilter, setOutcomeFilter] = useState<string>('ALL');

  const fetchAuditEvents = async () => {
    if (role !== 'ADMIN') return;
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

  if (role !== 'ADMIN') {
    return (
      <div className="bg-white border border-neutral-200 rounded-lg p-10 max-w-lg mx-auto text-center space-y-3">
        <Lock className="w-8 h-8 text-rose-600 mx-auto" />
        <h2 className="text-base font-bold text-neutral-900 tracking-tight">
          Protected Audit Log Restricted
        </h2>
        <p className="text-sm text-neutral-600 leading-relaxed">
          The Protected Business Audit Viewer is restricted strictly to Operations Administrators.
          Relationship Managers and Root Administrators do not have audit read access under separation-of-duties invariants.
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Top Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-neutral-200 pb-4">
        <div>
          <div className="flex items-center gap-2">
            <Shield className="w-5 h-5 text-amber-600" />
            <h1 className="text-xl font-bold text-neutral-900 tracking-tight">
              Audit log
            </h1>
          </div>
          <p className="text-sm text-neutral-500 mt-1">
            Independent post-operation audit capture. Local SQL and files do not provide AWS Object Lock protection.
          </p>
        </div>

        <button
          onClick={fetchAuditEvents}
          className="px-3 py-1.5 border border-neutral-300 rounded-lg text-sm font-medium text-neutral-700 hover:bg-neutral-100 flex items-center gap-1.5 transition-colors self-start sm:self-auto"
        >
          <RefreshCw className="w-3.5 h-3.5" />
          <span>Refresh Audit Stream</span>
        </button>
      </div>

      {errorMessage && (
        <Alert type="error" title="Audit Query Error" onDismiss={() => setErrorMessage(null)}>
          {errorMessage}
        </Alert>
      )}

      {/* Contract Policy Callout */}
      <div className="p-3.5 bg-neutral-100/60 border border-neutral-200 rounded-lg text-sm text-neutral-600 flex items-start gap-2.5">
        <Info className="w-4 h-4 text-neutral-500 shrink-0 mt-0.5" />
        <div className="space-y-1">
          <p className="font-semibold text-neutral-800">Shared audit redaction</p>
          <p>
            Audit payloads exclude monetary balances and raw unredacted identity evidence.
            Querying audit records independently emits an AUDIT_READ log entry to maintain chain-of-custody.
          </p>
        </div>
      </div>

      {/* Search and Filter Strip */}
      <div className="flex flex-wrap items-center justify-between gap-3 bg-white p-3.5 border border-neutral-200 rounded-lg shadow-2xs">
        <form onSubmit={e => {e.preventDefault(); setPage(1); setActorFilter(actorQuery.trim());}} className="audit-search flex flex-wrap items-center gap-2 flex-1 min-w-0 max-w-md">
          <Search className="w-4 h-4 text-neutral-400" />
          <input
            type="text"
            aria-label="Exact staff ID" placeholder="Exact staff ID (optional)"
            value={actorQuery}
            onChange={(e) => setActorQuery(e.target.value)}
            className="min-w-0 flex-1 text-sm py-2.5 px-3 border border-neutral-300 rounded focus:outline-hidden focus:ring-1 focus:ring-neutral-900"
          />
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
              <option value="USER">User / Staff</option>
              <option value="KYC_REVIEW">KYC Review</option>
              <option value="EVIDENCE">Evidence</option>
              <option value="AI_PROPOSAL">AI Proposal</option>
              <option value="IMPORT">Import run</option>
              <option value="JOB">Background job</option>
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
      </div>

      {/* Audit Log Table */}
      <DataTable
        columns={[
          { key: 'timestamp', label: 'Timestamp & Event ID' },
          { key: 'actor', label: 'Actor Name & Role' },
          { key: 'action', label: 'Audit Action Code' },
          { key: 'entity', label: 'Target Entity' },
          { key: 'outcome', label: 'Outcome' },
          { key: 'summary', label: 'Sanitized Business Summary' }
        ]}
        isLoading={isLoading}
        isEmpty={events.length === 0}
        emptyMessage="No audit events matched query criteria."
      >
        {events.map((ev) => (
          <tr key={ev.id} className="hover:bg-neutral-50/70 transition-colors">
            <td className="py-3 px-4 font-mono text-sm">
              <div className="font-semibold text-neutral-900">{ev.timestamp.replace('T', ' ').slice(0, 19)}</div>
              <div className="text-sm text-neutral-400 mt-0.5">{ev.id}</div>
            </td>
            <td className="py-3 px-4 text-sm font-mono">
              <div className="font-medium text-neutral-800">{ev.actorName}</div>
              <div className="text-sm text-neutral-500 mt-0.5">
                {ev.actorRole} · {ev.ipAddress}
              </div>
            </td>
            <td className="py-3 px-4 text-sm font-mono">
              <span className="font-semibold text-neutral-800 bg-neutral-100 px-1.5 py-0.5 rounded border border-neutral-200">
                {ev.action}
              </span>
            </td>
            <td className="py-3 px-4 text-sm font-mono text-neutral-600">
              <div className="font-medium">{ev.entityType}</div>
              <div className="text-sm text-neutral-400 mt-0.5">{ev.entityId}</div>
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
      {total > pageSize && (
        <Pagination page={page} total={total} pageSize={pageSize} onPageChange={setPage} />
      )}
    </div>
  );
};

import React, { useState, useEffect } from 'react';
import { useApi } from '../../api';
import { useAuth } from '../../auth/AuthContext';
import { ImportRunSummary } from '../../types';
import { DataTable, StatusBadge, Modal, Alert } from '../../components/UI';
import {
  FileSpreadsheet,
  CheckCircle2,
  AlertTriangle,
  Clock,
  RefreshCw,
  Eye,
  Info,
  Layers,
  ShieldCheck
} from 'lucide-react';

export const ImportRunsView: React.FC = () => {
  const api = useApi();
  const { role, currentUser } = useAuth();

  const [importDate, setImportDate] = useState(new Date().toISOString().slice(0, 10));
  const [startingImport, setStartingImport] = useState(false);
  const [runs, setRuns] = useState<ImportRunSummary[]>([]);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [selectedRun, setSelectedRun] = useState<ImportRunSummary | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const fetchRuns = async () => {
    setIsLoading(true);
    setErrorMessage(null);
    try {
      const res = await api.listImportRuns();
      setRuns(res.items);
    } catch (err: any) {
      setErrorMessage(err.message || 'Failed to retrieve import runs.');
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    fetchRuns();
  }, [role]);

  const startImport = async (event: React.FormEvent) => {
    event.preventDefault(); setStartingImport(true); setErrorMessage(null);
    try { await api.startImportRun(importDate); await fetchRuns(); }
    catch (error: any) { setErrorMessage(error.message || 'Import could not be queued.'); }
    finally { setStartingImport(false); }
  };
  useEffect(() => {
    if (!runs.some(run => ['PENDING','RUNNING'].includes(run.status))) return;
    const timer = setInterval(() => api.listImportRuns().then(result => setRuns(result.items)).catch(error => setErrorMessage(error.message)), 2000);
    return () => clearInterval(timer);
  }, [runs.map(run => `${run.id}:${run.status}`).join(',')]);

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-neutral-200 pb-4">
        <div>
          <h1 className="text-xl font-bold text-neutral-900 tracking-tight">
            {role === 'AGENT' ? 'Your transaction imports' : 'Data imports'}
          </h1>
          <p className="text-sm text-neutral-500 mt-1">
            {role === 'AGENT'
              ? `Import results for clients currently assigned to ${currentUser?.name}.`
              : 'Review import progress and rejected records. Financial data stays in the assigned client portfolio.'}
          </p>
        </div>

        <button
          onClick={fetchRuns}
          className="px-3 py-1.5 border border-neutral-300 rounded-lg text-sm font-medium text-neutral-700 hover:bg-neutral-100 flex items-center gap-1.5 transition-colors self-start sm:self-auto"
        >
          <RefreshCw className="w-3.5 h-3.5" />
          <span>Refresh</span>
        </button>
      </div>

      {errorMessage && (
        <Alert type="error" title="Import Discovery Error" onDismiss={() => setErrorMessage(null)}>
          {errorMessage}
        </Alert>
      )}

      {/* Contract Explanatory Callout */}
      <div className="p-3.5 bg-neutral-100/60 border border-neutral-200 rounded-lg text-sm text-neutral-600 flex items-start gap-2.5">
        <Info className="w-4 h-4 text-neutral-500 shrink-0 mt-0.5" />
        <div className="space-y-1">
          <p className="font-semibold text-neutral-800">What you can see</p>
          <p>
            {role === 'AGENT'
              ? 'Agents receive run IDs and counters computed ONLY from current-owned client rows. Whole-run totals and other clients’ rejection errors are strictly excluded.'
              : 'Admins see operational progress and row counts without balances or raw customer evidence.'}
            {' '}Imports run in the background. This local prototype uses workers; AWS migration replaces them with the planned Lambda processors.
          </p>
        </div>
      </div>

      {role === 'ADMIN' && <form onSubmit={startImport} className="bg-white p-4 border border-neutral-200 rounded-xl flex flex-wrap items-end gap-3"><label className="text-sm font-medium">Synthetic source export date<input className="block border border-neutral-300 rounded-lg p-2 mt-1" type="date" required value={importDate} onChange={event => setImportDate(event.target.value)} /></label><button className="px-4 py-2 bg-blue-600 text-white rounded-lg text-sm disabled:opacity-50" disabled={startingImport} type="submit">{startingImport ? 'Queuing…' : 'Queue local import'}</button><p className="text-sm text-neutral-500">Runs against the separate synthetic source provider.</p></form>}
      {/* Import Runs Table */}
      <DataTable
        columns={[
          { key: 'runId', label: 'Run ID & Source Feed' },
          { key: 'status', label: 'Ingestion State' },
          { key: 'progress', label: 'Execution Progress' },
          { key: 'counts', label: 'Accepted / Rejected' },
          { key: 'timestamps', label: 'Start & Completion' },
          { key: 'actions', label: 'Details', align: 'right' }
        ]}
        isLoading={isLoading}
        isEmpty={runs.length === 0}
        emptyMessage="No import runs recorded in the current window."
      >
        {runs.map((run) => (
          <tr key={run.id} className="hover:bg-neutral-50/70 transition-colors">
            <td className="py-3.5 px-4">
              <div className="font-sans text-sm font-semibold text-neutral-900">{run.id}</div>
              <div className="text-sm text-neutral-500 font-sans mt-0.5">{run.sourceFilename}</div>
            </td>
            <td className="py-3.5 px-4">
              <StatusBadge
                status={run.status}
                variant={
                  run.status === 'COMPLETED'
                    ? 'success'
                    : run.status === 'RUNNING'
                    ? 'info'
                    : run.status === 'PARTIAL'
                    ? 'warning'
                    : 'danger'
                }
              />
            </td>
            <td className="py-3.5 px-4">
              <div className="flex items-center gap-2">
                <div className="w-24 bg-neutral-200 h-2 rounded-full overflow-hidden">
                  <div
                    className={`h-full ${
                      run.status === 'COMPLETED'
                        ? 'bg-emerald-600'
                        : run.status === 'PARTIAL'
                        ? 'bg-amber-500'
                        : 'bg-neutral-800'
                    }`}
                    style={{ width: `${run.progressPercent}%` }}
                  />
                </div>
                <span className="font-sans text-sm tabular-nums text-neutral-600">
                  {run.progressPercent}%
                </span>
              </div>
            </td>
            <td className="py-3.5 px-4 font-sans text-sm tabular-nums">
              <div className="text-emerald-700 font-semibold">{run.acceptedCount} accepted</div>
              <div className={run.rejectedCount > 0 ? 'text-rose-700' : 'text-neutral-400'}>
                {run.rejectedCount} rejected
              </div>
            </td>
            <td className="py-3.5 px-4 text-sm font-sans text-neutral-500">
              <div>Started: {run.startedAt.replace('T', ' ').slice(0, 16)}</div>
              {run.completedAt && (
                <div className="text-neutral-400 mt-0.5">
                  Ended: {run.completedAt.replace('T', ' ').slice(0, 16)}
                </div>
              )}
            </td>
            <td className="py-3.5 px-4 text-right">
              <button
                onClick={() => setSelectedRun(run)}
                className="px-2.5 py-1 text-sm font-medium text-neutral-700 border border-neutral-200 rounded hover:bg-neutral-100 flex items-center gap-1 transition-colors inline-flex"
              >
                <Eye className="w-3.5 h-3.5" />
                <span>View Details</span>
              </button>
            </td>
          </tr>
        ))}
      </DataTable>

      {/* Run Details Modal */}
      <Modal
        isOpen={!!selectedRun}
        onClose={() => setSelectedRun(null)}
        title={`Import Run Details: ${selectedRun?.id}`}
        description="Bounded projection of batch ingestion outcome."
      >
        <div className="space-y-4">
          <div className="p-4 bg-neutral-50 border border-neutral-200 rounded-lg text-sm space-y-2">
            <div className="flex justify-between">
              <span className="text-neutral-500">Source Object:</span>
              <span className="font-sans font-semibold text-neutral-800">{selectedRun?.sourceFilename}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-neutral-500">Ingestion Status:</span>
              <span className="font-sans font-semibold text-neutral-800">{selectedRun?.status}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-neutral-500">Permitted Projection Total:</span>
              <span className="font-sans font-semibold text-neutral-900">{selectedRun?.totalRecordsProcessed} records</span>
            </div>
            <div className="flex justify-between">
              <span className="text-neutral-500">Accepted Records:</span>
              <span className="font-sans text-emerald-700 font-bold">{selectedRun?.acceptedCount}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-neutral-500">Rejected / Quarantine:</span>
              <span className="font-sans text-rose-700 font-bold">{selectedRun?.rejectedCount}</span>
            </div>
          </div>

          {selectedRun?.failureReason && (
            <Alert type="warning" title="Ingestion Notice">
              {selectedRun.failureReason}
            </Alert>
          )}

          {/* Rejection Details */}
          <div>
            <h4 className="text-sm font-semibold text-neutral-800 mb-2">
              Permitted Rejection Details ({selectedRun?.rejectionDetails?.length || 0})
            </h4>
            {selectedRun?.rejectionDetails && selectedRun.rejectionDetails.length > 0 ? (
              <div className="border border-neutral-200 rounded-lg overflow-hidden divide-y divide-neutral-100 text-sm">
                {selectedRun.rejectionDetails.map((rej, idx) => (
                  <div key={idx} className="p-3 bg-white flex items-start justify-between gap-4">
                    <span className="font-sans font-semibold text-neutral-800">{rej.recordRef}</span>
                    <span className="text-neutral-600 text-right">{rej.reason}</span>
                  </div>
                ))}
              </div>
            ) : (
              <div className="p-3 bg-neutral-50 border border-neutral-200 rounded-lg text-sm text-neutral-500 text-center">
                No rejections in this permitted projection.
              </div>
            )}
          </div>

          <div className="flex justify-end pt-2 border-t border-neutral-100">
            <button
              onClick={() => setSelectedRun(null)}
              className="px-4 py-2 text-sm font-medium text-neutral-700 hover:bg-neutral-100 rounded-lg transition-colors"
            >
              Close
            </button>
          </div>
        </div>
      </Modal>
    </div>
  );
};

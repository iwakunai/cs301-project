import React, { useState, useEffect } from 'react';
import { useApi } from '../../api';
import { useAuth } from '../../auth/AuthContext';
import { singaporeDay } from '../../components/singaporeDate';
import { cognitoMode } from '../../auth/cognito';
import { ImportRunSummary } from '../../types';
import { DataTable, StatusBadge, Modal, Alert, PageHeader, SectionHeader, SegmentedControl, Skeleton } from '../../components/UI';
import {
  FileSpreadsheet,
  RefreshCw,
  Eye,
  Info
} from 'lucide-react';

export const ImportRunsView: React.FC = () => {
  const api = useApi();
  const { role, currentUser } = useAuth();
  // Agents see blanked counts, and runs saved before the per-day export change have no new/unchanged split.
  const hasNewCounts = (run?: ImportRunSummary | null) => role !== 'AGENT' && run?.newCount !== undefined;

  const [importDate, setImportDate] = useState(() => singaporeDay());
  const [startingImport, setStartingImport] = useState(false);
  const [runs, setRuns] = useState<ImportRunSummary[]>([]);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [selectedRun, setSelectedRun] = useState<ImportRunSummary | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [view, setView] = useState('ALL');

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
    // Cloud: a PENDING run waits for the next scheduled source pull (daily), so poll only while one is RUNNING.
    const active = cognitoMode ? ['RUNNING'] : ['PENDING', 'RUNNING'];
    if (!runs.some(run => active.includes(run.status))) return;
    const timer = setInterval(() => api.listImportRuns().then(result => setRuns(result.items)).catch(error => setErrorMessage(error.message)), cognitoMode ? 10000 : 2000);
    return () => clearInterval(timer);
  }, [runs.map(run => `${run.id}:${run.status}`).join(',')]);

  const visibleRuns = runs.filter(run => view === 'ALL' || (view === 'PROCESSING' ? ['PENDING', 'RUNNING'].includes(run.status) : ['PARTIAL', 'FAILED'].includes(run.status) || run.rejectedCount > 0));
  const runDetail = selectedRun ? runs.find(run => run.id === selectedRun.id) || selectedRun : null;

  return (
    <div className="space-y-6">
      <PageHeader eyebrow="Banking operations" title={role === 'AGENT' ? 'Your transaction imports' : 'Data imports'} description={role === 'AGENT' ? `Import results for clients currently assigned to ${currentUser?.name || 'you'}.` : 'Monitor incoming banking exports and investigate records that need attention.'} actions={
        <button
          onClick={fetchRuns}
          disabled={isLoading}
          className="px-3 py-1.5 border border-neutral-300 rounded-lg text-sm font-medium text-neutral-700 hover:bg-neutral-100 flex items-center gap-1.5 transition-colors self-start sm:self-auto"
        >
          <RefreshCw className="w-3.5 h-3.5" />
          <span>Refresh</span>
        </button>
      } />

      {errorMessage && (
        <Alert type="error" title="Import Discovery Error" onDismiss={() => setErrorMessage(null)}>
          {errorMessage}
          <button onClick={fetchRuns} className="ml-2 underline font-semibold">Try again</button>
        </Alert>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        {[
          { label: 'Processing', value: runs.filter(run => ['PENDING', 'RUNNING'].includes(run.status)).length, note: 'Queued or currently running' },
          { label: 'Completed', value: runs.filter(run => run.status === 'COMPLETED').length, note: 'Completed runs in this list' },
          { label: 'Needs attention', value: runs.filter(run => ['PARTIAL', 'FAILED'].includes(run.status) || run.rejectedCount > 0).length, note: 'Failed, partial or rejected records' }
        ].map(item => <div key={item.label} className="bg-white border border-neutral-200 rounded-lg p-4"><p className="text-sm text-neutral-500">{item.label}</p>{isLoading ? <Skeleton className="h-7 w-12 my-2" /> : <p className="text-2xl font-semibold tabular-nums text-neutral-900 mt-2">{item.value}</p>}<p className="text-xs text-neutral-500 mt-1">{item.note}</p></div>)}
      </div>

      {/* Contract Explanatory Callout */}
      <div className="p-3.5 bg-neutral-100/60 border border-neutral-200 rounded-lg text-sm text-neutral-600 flex items-start gap-2.5">
        <Info className="w-4 h-4 text-neutral-500 shrink-0 mt-0.5" />
        <div className="space-y-1">
          <p className="font-semibold text-neutral-800">What you can see</p>
          <p>
            {role === 'AGENT'
              ? 'Counts and rejection details cover only clients currently assigned to you. They are not whole-run totals.'
              : 'Admins see operational progress and row counts without balances or raw customer evidence.'}
            {' '}Processing runs in the background; active runs refresh automatically.
          </p>
        </div>
      </div>

      {role === 'ADMIN' && <section className="bg-white border border-neutral-200 rounded-lg p-5 space-y-4"><SectionHeader title="Start an import" description="Request a dated export from the banking source." /><form onSubmit={startImport} className="flex flex-wrap items-end gap-4"><label className="text-sm font-medium text-neutral-700">Export date<input className="block border border-neutral-300 rounded-lg px-3 py-2.5 mt-2" type="date" required value={importDate} onChange={event => setImportDate(event.target.value)} /></label><button className="task-button task-button-primary" disabled={startingImport} type="submit"><FileSpreadsheet size={16} />{startingImport ? 'Queuing…' : 'Queue import'}</button><p className="text-xs text-neutral-500 max-w-sm">{cognitoMode ? 'Queued runs are fetched at the next scheduled source pull (daily, 02:00 Singapore time). The run status below confirms its outcome.' : 'Queueing requests processing. The run status below confirms its outcome.'}</p></form></section>}
      <div className="flex flex-wrap items-center justify-between gap-3"><SectionHeader title="Import history" description="Counts describe the runs currently returned for your role." /><SegmentedControl value={view} onChange={setView} options={[{ value: 'ALL', label: 'All runs', count: runs.length }, { value: 'PROCESSING', label: 'Processing' }, { value: 'ATTENTION', label: 'Needs attention' }]} /></div>
      {/* Import Runs Table */}
      <DataTable
        columns={[
          { key: 'runId', label: 'Run ID & Source Feed' },
          { key: 'status', label: 'Ingestion State' },
          { key: 'progress', label: 'Execution Progress' },
          { key: 'counts', label: 'Results' },
          { key: 'timestamps', label: 'Start & Completion' },
          { key: 'actions', label: 'Details', align: 'right' }
        ]}
        isLoading={isLoading}
        isEmpty={visibleRuns.length === 0}
        emptyMessage={errorMessage ? 'Import history could not be loaded. Refresh to try again.' : view === 'ALL' ? 'No import runs are available in this view.' : 'No returned runs match this status. Select All runs to see the complete returned list.'}
      >
        {visibleRuns.map((run) => (
          <tr key={run.id} className="hover:bg-neutral-50/70 transition-colors">
            <td className="py-3.5 px-4">
              <div className="font-sans text-sm font-semibold text-neutral-900 break-all">{run.sourceFilename}</div>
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
                    : run.status === 'PENDING' ? 'neutral' : 'danger'
                }
              />
            </td>
            <td className="py-3.5 px-4">
              <div className="flex items-center gap-2">
                <div role="progressbar" aria-label={`Import progress: ${run.sourceFilename}`} aria-valuenow={run.progressPercent} aria-valuemin={0} aria-valuemax={100} className="w-24 bg-neutral-200 h-2 rounded-full overflow-hidden">
                  <div
                    className={`h-full ${
                      run.status === 'COMPLETED'
                        ? 'bg-emerald-600'
                        : run.status === 'PARTIAL'
                        ? 'bg-amber-500'
                        : 'bg-neutral-800'
                    }`}
                    style={{ width: `${Math.max(0, Math.min(100, run.progressPercent))}%` }}
                  />
                </div>
                <span className="font-sans text-sm tabular-nums text-neutral-600">
                  {run.progressPercent}%
                </span>
              </div>
            </td>
            <td className="py-3.5 px-4 font-sans text-sm tabular-nums">
              {hasNewCounts(run) ? (
                <>
                  <div className="text-emerald-700 font-semibold">{run.newCount} new</div>
                  <div className="text-neutral-500">{run.unchangedCount} unchanged</div>
                </>
              ) : (
                <div className="text-emerald-700 font-semibold">{run.acceptedCount} accepted</div>
              )}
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
              {!run.completedAt && <p className="text-xs text-neutral-500 mt-1">{['PENDING', 'RUNNING'].includes(run.status) ? 'Awaiting completion' : 'Completion not recorded'}</p>}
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
        title="Import run details"
        description={role === 'AGENT' ? 'Processing results for your currently assigned client rows.' : 'Source export, processing results and reported exceptions.'}
      >
        <div className="space-y-4">
          <div className="p-4 bg-neutral-50 border border-neutral-200 rounded-lg text-sm space-y-2">
            <div className="flex justify-between">
              <span className="text-neutral-500">Source file:</span>
              <span className="font-sans font-semibold text-neutral-800 break-all text-right">{runDetail?.sourceObject ?? (runDetail?.sourceObject === null ? 'No export file for this day' : runDetail?.sourceFilename)}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-neutral-500">Import status:</span>
              <span className="font-sans font-semibold text-neutral-800">{runDetail?.status}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-neutral-500">Records processed in your view:</span>
              <span className="font-sans font-semibold text-neutral-900">{runDetail?.totalRecordsProcessed} records</span>
            </div>
            {hasNewCounts(runDetail) ? (
              <>
                <div className="flex justify-between">
                  <span className="text-neutral-500">New records:</span>
                  <span className="font-sans text-emerald-700 font-bold">{runDetail?.newCount}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-neutral-500">Unchanged (already imported):</span>
                  <span className="font-sans text-neutral-800 font-bold">{runDetail?.unchangedCount}</span>
                </div>
              </>
            ) : (
              <div className="flex justify-between">
                <span className="text-neutral-500">Accepted Records:</span>
                <span className="font-sans text-emerald-700 font-bold">{runDetail?.acceptedCount}</span>
              </div>
            )}
            <div className="flex justify-between">
              <span className="text-neutral-500">Rejected / Quarantine:</span>
              <span className="font-sans text-rose-700 font-bold">{runDetail?.rejectedCount}</span>
            </div>
          </div>

          {runDetail?.failureReason && (
            <Alert type="warning" title="Ingestion Notice">
              {runDetail.failureReason}
            </Alert>
          )}

          {/* New records: references only, no amounts or descriptions */}
          {hasNewCounts(runDetail) && (
            <div>
              <h4 className="text-sm font-semibold text-neutral-800 mb-2">New records ({runDetail?.newCount})</h4>
              {runDetail?.newRecordRefs && runDetail.newRecordRefs.length > 0 ? (
                <div className="border border-neutral-200 rounded-lg max-h-48 overflow-y-auto divide-y divide-neutral-100 text-sm">
                  {runDetail.newRecordRefs.map(ref => (
                    <div key={ref} className="px-3 py-2 bg-white font-sans text-neutral-800 break-all">{ref}</div>
                  ))}
                </div>
              ) : (
                <div className="p-3 bg-neutral-50 border border-neutral-200 rounded-lg text-sm text-neutral-500 text-center">
                  {runDetail?.totalRecordsProcessed === 0 ? 'This export contained no records.' : `No new records. ${runDetail?.unchangedCount ?? 0} already imported and kept the same.`}
                </div>
              )}
            </div>
          )}

          {/* Rejection Details */}
          <div>
            <h4 className="text-sm font-semibold text-neutral-800 mb-2">
              Reported rejection details ({runDetail?.rejectionDetails?.length || 0})
            </h4>
            {runDetail?.rejectionDetails && runDetail.rejectionDetails.length > 0 ? (
              <div className="border border-neutral-200 rounded-lg overflow-hidden divide-y divide-neutral-100 text-sm">
                {runDetail.rejectionDetails.map((rej, idx) => (
                  <div key={idx} className="p-3 bg-white flex items-start justify-between gap-4">
                    <span className="font-sans font-semibold text-neutral-800">{rej.recordRef}</span>
                    <span className="text-neutral-600 text-right">{rej.reason}</span>
                  </div>
                ))}
              </div>
            ) : (
              <div className="p-3 bg-neutral-50 border border-neutral-200 rounded-lg text-sm text-neutral-500 text-center">
                No rejection details are reported in your view.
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

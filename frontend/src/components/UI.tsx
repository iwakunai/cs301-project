import React, { useEffect, useRef, useId } from 'react';
import { LoadingState } from './Feedback';
import { Mascot } from '../brand/Brand';
import {
  AlertCircle,
  CheckCircle2,
  Clock,
  XCircle,
  HelpCircle,
  ChevronRight,
  Loader2,
  FolderOpen,
  X
} from 'lucide-react';

// Status Badge Component adhering to WCAG and Zero-Pill discipline:
// Subtle background, legible text, accompanied by semantic indicator
export interface StatusBadgeProps {
  status: string;
  variant?: 'neutral' | 'success' | 'warning' | 'danger' | 'info';
  size?: 'sm' | 'md';
}

export const StatusBadge: React.FC<StatusBadgeProps> = ({ status, variant = 'neutral', size = 'sm' }) => {
  const variantStyles = {
    neutral: 'bg-neutral-100 text-neutral-700 border-neutral-200',
    success: 'bg-emerald-50 text-emerald-800 border-emerald-200',
    warning: 'bg-amber-50 text-amber-800 border-amber-200',
    danger: 'bg-rose-50 text-rose-800 border-rose-200',
    info: 'bg-sky-50 text-sky-800 border-sky-200'
  };

  const sizeStyles = {
    sm: 'text-sm px-2 py-0.5',
    md: 'text-sm px-2.5 py-1'
  };

  return (
    <span
      className={`status-badge inline-flex shrink-0 items-center gap-1.5 font-medium border rounded-md font-sans ${variantStyles[variant]} ${sizeStyles[size]}`}
    >
      <span className="w-1.5 h-1.5 rounded-full bg-current opacity-80" />
      {status.replace(/_/g, ' ')}
    </span>
  );
};

// Alert Box for Important Messages, Guard Violations, Conflicts
export const Alert: React.FC<{
  type?: 'info' | 'success' | 'warning' | 'error';
  title?: string;
  children: React.ReactNode;
  onDismiss?: () => void;
}> = ({ type = 'info', title, children, onDismiss }) => {
  const styles = {
    info: {
      bg: 'bg-sky-50/70 border-sky-200 text-sky-900',
      icon: <HelpCircle className="w-5 h-5 text-sky-600 shrink-0 mt-0.5" />
    },
    success: {
      bg: 'bg-emerald-50/70 border-emerald-200 text-emerald-900',
      icon: <CheckCircle2 className="w-5 h-5 text-emerald-600 shrink-0 mt-0.5" />
    },
    warning: {
      bg: 'bg-amber-50/70 border-amber-200 text-amber-900',
      icon: <Clock className="w-5 h-5 text-amber-600 shrink-0 mt-0.5" />
    },
    error: {
      bg: 'bg-rose-50/80 border-rose-200 text-rose-900',
      icon: <AlertCircle className="w-5 h-5 text-rose-600 shrink-0 mt-0.5" />
    }
  };

  const current = styles[type];

  return (
    <div role={type === 'error' ? 'alert' : 'status'} className={`feedback-message feedback-${type} p-3.5 border rounded-lg flex items-start gap-3 text-sm ${current.bg} transition-all`}>
      {current.icon}
      <div className="flex-1 space-y-1">
        {title && <p className="font-semibold">{title}</p>}
        <div className="leading-relaxed opacity-95">{children}</div>
      </div>
      {onDismiss && (
        <button
          type="button"
          onClick={onDismiss}
          className="text-neutral-500 hover:text-neutral-800 p-1 rounded transition-colors"
          aria-label="Dismiss message"
        >
          <X className="w-4 h-4" />
        </button>
      )}
    </div>
  );
};

// Accessible Modal Dialog
export const Modal: React.FC<{
  isOpen: boolean;
  onClose: () => void;
  title: string;
  description?: string;
  children: React.ReactNode;
  maxWidth?: string;
  unsavedChanges?: boolean;
  busy?: boolean;
  discardMessage?: string;
}> = ({ isOpen, onClose, title, description, children, maxWidth = 'max-w-xl', unsavedChanges, busy = false, discardMessage = 'Discard the unsaved changes in this dialog?' }) => {
  const dialog = useRef<HTMLDialogElement>(null);
  const dirty = useRef(false);
  const initialFields = useRef('');
  const close = useRef(onClose);
  close.current = onClose;
  const titleId = useId();
  const descriptionId = useId();
  const fields = () => JSON.stringify(Array.from(dialog.current?.querySelectorAll<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>('input,textarea,select') || []).map(element => [element.id || element.name, element.value, 'checked' in element ? element.checked : null]));
  const hasUnsavedChanges = () => {
    if (unsavedChanges !== undefined) return unsavedChanges;
    if (dialog.current?.querySelector('[role="alert"], .alert-error')) return false;
    return dirty.current && fields() !== initialFields.current;
  };
  const requestClose = () => {
    if (!busy && (!hasUnsavedChanges() || window.confirm(discardMessage))) close.current();
  };
  useEffect(() => {
    if (!isOpen) return;
    dirty.current = false;
    const previous = document.activeElement as HTMLElement | null;
    const overflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    if (dialog.current && !dialog.current.open) dialog.current.showModal();
    initialFields.current = fields();
    const first = Array.from(dialog.current?.querySelectorAll<HTMLElement>('input:not(:disabled):not([type=hidden]), textarea:not(:disabled), select:not(:disabled), button:not(:disabled), a[href]') || []).find(element => element.getClientRects().length > 0);
    first?.focus();
    const warn = (event: BeforeUnloadEvent) => { if (hasUnsavedChanges()) { event.preventDefault(); event.returnValue = ''; } };
    window.addEventListener('beforeunload', warn);
    return () => { dialog.current?.close(); document.body.style.overflow = overflow; window.removeEventListener('beforeunload', warn); previous?.focus(); };
  }, [isOpen]);
  if (!isOpen) return null;

  return (
    <dialog onCancel={event => { event.preventDefault(); requestClose(); }} onClick={event => {
      const bounds = dialog.current?.getBoundingClientRect();
      if (event.target === dialog.current && bounds && (event.clientX < bounds.left || event.clientX > bounds.right || event.clientY < bounds.top || event.clientY > bounds.bottom)) requestClose();
    }} onClickCapture={event => {
      const cancel = (event.target as Element).closest('button[data-dialog-cancel]');
      if (cancel && (busy || (hasUnsavedChanges() && !window.confirm(discardMessage)))) {
        event.preventDefault(); event.stopPropagation();
      }
    }} onChangeCapture={() => { dirty.current = true; }}
          ref={dialog}
          className={`crm-dialog w-full ${maxWidth} bg-white rounded-xl shadow-xl border border-neutral-200 p-6 space-y-5`}
          role="dialog"
          aria-modal="true"
          aria-labelledby={titleId}
          aria-describedby={description ? descriptionId : undefined}
        >
          <div className="flex items-start justify-between border-b border-neutral-100 pb-3">
            <div>
              <h2 id={titleId} className="text-lg font-semibold text-neutral-900 tracking-tight">{title}</h2>
              {description && <p id={descriptionId} className="text-sm text-neutral-500 mt-0.5">{description}</p>}
            </div>
            <button
              onClick={requestClose}
              type="button"
              className="text-neutral-400 hover:text-neutral-700 p-1.5 rounded-lg hover:bg-neutral-100 transition-colors"
              aria-label="Close dialog"
              disabled={busy}
            >
              <X className="w-5 h-5" />
            </button>
          </div>
          <div>{children}</div>
    </dialog>
  );
};

// Segmented Control / Filter Tabs
export const SegmentedControl: React.FC<{
  options: Array<{ value: string; label: string; count?: number }>;
  value: string;
  onChange: (value: string) => void;
}> = ({ options, value, onChange }) => {
  return (
    <div className="segmented-control inline-flex items-center gap-1 p-1 bg-neutral-100/90 rounded-lg border border-neutral-200/80 text-sm" role="group" aria-label="View options">
      {options.map((opt) => {
        const active = opt.value === value;
        return (
          <button
            type="button"
            aria-pressed={active}
            key={opt.value}
            onClick={() => onChange(opt.value)}
            className={`px-3 py-1.5 font-medium rounded-md transition-colors whitespace-nowrap flex items-center gap-1.5 ${
              active
                ? 'bg-white text-neutral-900 shadow-xs border border-neutral-200/70 font-semibold'
                : 'text-neutral-600 hover:text-neutral-900 hover:bg-neutral-200/50'
            }`}
          >
            <span>{opt.label}</span>
            {opt.count !== undefined && (
              <span className={`text-sm px-1.5 py-0.2 rounded font-sans ${active ? 'bg-neutral-100 text-neutral-800' : 'bg-neutral-200/70 text-neutral-600'}`}>
                {opt.count}
              </span>
            )}
          </button>
        );
      })}
    </div>
  );
};

// Data Table Shell with Empty and Loading States
export const DataTable: React.FC<{
  columns: Array<{ key: string; label: string; align?: 'left' | 'right' | 'center' }>;
  children: React.ReactNode;
  isLoading?: boolean;
  isEmpty?: boolean;
  emptyMessage?: string;
}> = ({ columns, children, isLoading, isEmpty, emptyMessage = 'No matching records found.' }) => {
  return (
    <div className="data-table w-full border border-neutral-200 rounded-lg overflow-hidden bg-white shadow-xs">
      <p className="table-scroll-hint">Scroll sideways to see all columns and actions.</p>
      <div className="overflow-x-auto" role="region" aria-label="Scrollable data table" tabIndex={0}>
        <table className="w-full text-left text-sm border-collapse">
          <thead>
            <tr className="border-b border-neutral-200 bg-neutral-50/80 text-neutral-600 text-sm font-semibold tracking-wide">
              {columns.map((col) => (
                <th
                  scope="col"
                  key={col.key}
                  className={`py-3 px-4 ${
                    col.align === 'right' ? 'text-right' : col.align === 'center' ? 'text-center' : 'text-left'
                  }`}
                >
                  {col.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-neutral-100">
            {isLoading ? (
              <tr>
                <td colSpan={columns.length} className="py-12 text-center text-neutral-500">
                  <LoadingState label="Retrieving authorized records…" compact />
                </td>
              </tr>
            ) : isEmpty ? (
              <tr>
                <td colSpan={columns.length} className="py-12 text-center text-neutral-500">
                  <p className="text-sm">{emptyMessage}</p>
                </td>
              </tr>
            ) : (
              children
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
};

export function PageHeader({ eyebrow, title, description, actions, children }: { eyebrow?: string; title: React.ReactNode; description?: React.ReactNode; actions?: React.ReactNode; children?: React.ReactNode }) {
  return <header className="page-header"><div className="page-header-main"><div>{eyebrow && <p className="eyebrow">{eyebrow}</p>}<h1>{title}</h1>{description && <p className="page-description">{description}</p>}</div>{actions && <div className="page-actions">{actions}</div>}</div>{children}</header>;
}

export function SectionHeader({ title, description, actions }: { title: React.ReactNode; description?: React.ReactNode; actions?: React.ReactNode }) {
  return <div className="section-header"><div><h2>{title}</h2>{description && <p>{description}</p>}</div>{actions && <div className="section-actions">{actions}</div>}</div>;
}

export function EmptyState({ title, description, action, icon }: { title: string; description: React.ReactNode; action?: React.ReactNode; icon?: React.ReactNode }) {
  return <div className="empty-state"><div className="empty-state-icon" aria-hidden="true">{icon || <Mascot />}</div><h3>{title}</h3><p>{description}</p>{action && <div className="empty-state-action">{action}</div>}</div>;
}

export function Skeleton({ className = '' }: { className?: string }) { return <span className={`skeleton ${className}`} aria-hidden="true" />; }

// Pagination Bar
export const Pagination: React.FC<{
  page: number;
  total: number;
  pageSize: number;
  onPageChange: (newPage: number) => void;
}> = ({ page, total, pageSize, onPageChange }) => {
  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  return (
    <div className="flex flex-wrap gap-3 items-center justify-between px-2 py-3 text-sm text-neutral-600">
      <div>
        Showing <span className="font-sans tabular-nums font-semibold">{total === 0 ? 0 : (page - 1) * pageSize + 1}</span> to{' '}
        <span className="font-sans tabular-nums font-semibold">{Math.min(page * pageSize, total)}</span> of{' '}
        <span className="font-sans tabular-nums font-semibold">{total}</span> entries
      </div>
      <div className="flex items-center gap-2">
        <button
          onClick={() => onPageChange(page - 1)}
          disabled={page <= 1}
          className="px-2.5 py-1 border border-neutral-300 rounded hover:bg-neutral-50 disabled:opacity-40 disabled:cursor-not-allowed font-medium transition-colors"
        >
          Previous
        </button>
        <span className="font-sans tabular-nums font-medium">
          {page} / {totalPages}
        </span>
        <button
          onClick={() => onPageChange(page + 1)}
          disabled={page >= totalPages}
          className="px-2.5 py-1 border border-neutral-300 rounded hover:bg-neutral-50 disabled:opacity-40 disabled:cursor-not-allowed font-medium transition-colors"
        >
          Next
        </button>
      </div>
    </div>
  );
};

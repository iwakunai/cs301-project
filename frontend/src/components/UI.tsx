import React, { useEffect, useRef, useId } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  Clock,
  XCircle,
  HelpCircle,
  ChevronRight,
  Loader2,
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
      className={`inline-flex shrink-0 items-center gap-1.5 font-medium border rounded-md font-sans ${variantStyles[variant]} ${sizeStyles[size]}`}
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
    <div role={type === 'error' ? 'alert' : 'status'} className={`p-3.5 border rounded-lg flex items-start gap-3 text-sm ${current.bg} transition-all`}>
      {current.icon}
      <div className="flex-1 space-y-1">
        {title && <p className="font-semibold">{title}</p>}
        <div className="leading-relaxed opacity-95">{children}</div>
      </div>
      {onDismiss && (
        <button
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
}> = ({ isOpen, onClose, title, description, children, maxWidth = 'max-w-xl' }) => {
  const dialog = useRef<HTMLDivElement>(null);
  const titleId = useId();
  useEffect(() => {
    if (!isOpen) return;
    const previous = document.activeElement as HTMLElement | null;
    const overflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    dialog.current?.querySelector<HTMLElement>('button, input, textarea, select, a[href]')?.focus();
    const handleKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose();
      if (event.key !== 'Tab') return;
      const elements = Array.from(dialog.current?.querySelectorAll<HTMLElement>('button:not(:disabled), input:not(:disabled), textarea:not(:disabled), select:not(:disabled), a[href]') || []);
      const first = elements[0], last = elements[elements.length - 1];
      if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last?.focus(); }
      if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first?.focus(); }
    };
    document.addEventListener('keydown', handleKey);
    return () => { document.body.style.overflow = overflow; document.removeEventListener('keydown', handleKey); previous?.focus(); };
  }, [isOpen]);
  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 overflow-y-auto">
      <div className="fixed inset-0 bg-neutral-900/40 backdrop-blur-xs transition-opacity" onClick={onClose} />
      <div className="flex min-h-full items-center justify-center p-4">
        <div
          ref={dialog}
          className={`crm-dialog relative w-full ${maxWidth} bg-white rounded-xl shadow-xl border border-neutral-200 p-6 z-10 space-y-5 animate-in fade-in zoom-in-95 duration-150`}
          role="dialog"
          aria-modal="true"
          aria-labelledby={titleId}
        >
          <div className="flex items-start justify-between border-b border-neutral-100 pb-3">
            <div>
              <h2 id={titleId} className="text-lg font-semibold text-neutral-900 tracking-tight">{title}</h2>
              {description && <p className="text-sm text-neutral-500 mt-0.5">{description}</p>}
            </div>
            <button
              onClick={onClose}
              className="text-neutral-400 hover:text-neutral-700 p-1.5 rounded-lg hover:bg-neutral-100 transition-colors"
              aria-label="Close dialog"
            >
              <X className="w-5 h-5" />
            </button>
          </div>
          <div>{children}</div>
        </div>
      </div>
    </div>
  );
};

// Segmented Control / Filter Tabs
export const SegmentedControl: React.FC<{
  options: Array<{ value: string; label: string; count?: number }>;
  value: string;
  onChange: (value: string) => void;
}> = ({ options, value, onChange }) => {
  return (
    <div className="inline-flex items-center gap-1 p-1 bg-neutral-100/90 rounded-lg border border-neutral-200/80 text-sm">
      {options.map((opt) => {
        const active = opt.value === value;
        return (
          <button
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
                  <div className="flex flex-col items-center justify-center gap-2">
                    <Loader2 className="w-6 h-6 animate-spin text-neutral-400" />
                    <p className="text-sm">Retrieving authorized records...</p>
                  </div>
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

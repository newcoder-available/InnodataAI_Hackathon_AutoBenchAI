import React from 'react';

const STATUS_STYLES: Record<string, string> = {
  APPROVED: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
  VALIDATION_PASSED: 'bg-teal-500/15 text-teal-300 border-teal-500/30',
  COMPLETED: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
  SUCCEEDED: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
  ANALYZED: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
  VALIDATED: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
  PARTIAL_SUCCESS: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
  UNDER_REVIEW: 'bg-sky-500/15 text-sky-300 border-sky-500/30',
  GENERATED: 'bg-indigo-500/15 text-indigo-300 border-indigo-500/30',
  RUNNING: 'bg-indigo-500/15 text-indigo-300 border-indigo-500/30',
  RETRYING: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
  VALIDATION_FAILED: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
  REJECTED: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
  FAILED: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
  low: 'bg-sky-500/15 text-sky-300 border-sky-500/30',
  medium: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
  high: 'bg-fuchsia-500/15 text-fuchsia-300 border-fuchsia-500/30',
};

export const StatusBadge: React.FC<{ value: string; className?: string }> = ({ value, className = '' }) => {
  const style = STATUS_STYLES[value] || 'bg-slate-800 text-slate-300 border-slate-700';
  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 rounded-md text-xs font-mono font-medium border ${style} ${className}`}
    >
      {value}
    </span>
  );
};

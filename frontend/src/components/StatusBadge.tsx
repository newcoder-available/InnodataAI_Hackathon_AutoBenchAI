import React from 'react';

const STATUS_STYLES: Record<string, string> = {
  APPROVED: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  PASS: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  VALIDATION_PASSED: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  COMPLETED: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  SUCCEEDED: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  ANALYZED: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  VALIDATED: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  PARTIAL_SUCCESS: 'bg-amber-50 text-amber-800 border-amber-200',
  UNDER_REVIEW: 'bg-sky-50 text-sky-700 border-sky-200',
  GENERATED: 'bg-blue-50 text-[#0052A3] border-blue-200',
  RUNNING: 'bg-blue-50 text-[#0052A3] border-blue-200',
  RETRYING: 'bg-amber-50 text-amber-800 border-amber-200',
  VALIDATION_FAILED: 'bg-rose-50 text-rose-700 border-rose-200',
  REJECTED: 'bg-rose-50 text-rose-700 border-rose-200',
  FAILED: 'bg-rose-50 text-rose-700 border-rose-200',
  low: 'bg-sky-50 text-sky-700 border-sky-200',
  medium: 'bg-amber-50 text-amber-800 border-amber-200',
  high: 'bg-orange-50 text-orange-800 border-orange-200',
  Python: 'bg-blue-50 text-[#0052A3] border-blue-200',
  TypeScript: 'bg-sky-50 text-sky-700 border-sky-200',
  'C++': 'bg-slate-100 text-slate-700 border-slate-300',
};

export const StatusBadge: React.FC<{ value: string; className?: string }> = ({ value, className = '' }) => {
  const style = STATUS_STYLES[value] || 'bg-slate-100 text-slate-700 border-slate-200';
  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 rounded-md text-[11px] font-mono font-medium border ${style} ${className}`}
    >
      {value}
    </span>
  );
};

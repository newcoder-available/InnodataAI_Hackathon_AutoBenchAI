import React from 'react';

interface DiffViewerProps {
  diff: string;
}

export const DiffViewer: React.FC<DiffViewerProps> = ({ diff }) => {
  const lines = diff.split('\n');
  return (
    <div className="rounded-lg border border-slate-200 bg-white overflow-hidden font-mono text-xs">
      <div className="max-h-[540px] overflow-auto">
        <table className="w-full border-collapse">
          <tbody>
            {lines.map((line, idx) => {
              let rowClass = 'text-slate-700 bg-white';
              let gutterClass = 'text-slate-400 bg-slate-50/70 border-slate-200';
              if (line.startsWith('+++') || line.startsWith('---') || line.startsWith('diff --git')) {
                rowClass = 'bg-slate-100 text-slate-900 font-semibold';
                gutterClass = 'text-slate-500 bg-slate-100 border-slate-200';
              } else if (line.startsWith('@@')) {
                rowClass = 'bg-blue-50/90 text-[#0052A3] font-medium';
                gutterClass = 'text-blue-400 bg-blue-50 border-blue-100';
              } else if (line.startsWith('+')) {
                rowClass = 'bg-emerald-50/80 text-emerald-900';
                gutterClass = 'text-emerald-600/80 bg-emerald-50 border-emerald-100';
              } else if (line.startsWith('-')) {
                rowClass = 'bg-rose-50/80 text-rose-900';
                gutterClass = 'text-rose-600/80 bg-rose-50 border-rose-100';
              }
              return (
                <tr key={idx} className={rowClass}>
                  <td className={`select-none text-right pr-3 pl-2 py-0.5 w-12 border-r tabular-nums ${gutterClass}`}>
                    {idx + 1}
                  </td>
                  <td className="px-3 py-0.5 whitespace-pre">{line || ' '}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
};

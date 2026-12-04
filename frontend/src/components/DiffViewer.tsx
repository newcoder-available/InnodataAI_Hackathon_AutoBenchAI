import React from 'react';

interface DiffViewerProps {
  diff: string;
}

export const DiffViewer: React.FC<DiffViewerProps> = ({ diff }) => {
  const lines = diff.split('\n');
  return (
    <div className="rounded-lg border border-slate-800 bg-[#070b12] overflow-hidden font-mono text-xs">
      <div className="max-h-[540px] overflow-auto">
        <table className="w-full border-collapse">
          <tbody>
            {lines.map((line, idx) => {
              let rowClass = 'text-slate-300';
              if (line.startsWith('+++') || line.startsWith('---') || line.startsWith('diff --git')) {
                rowClass = 'bg-slate-900/90 text-indigo-300 font-semibold';
              } else if (line.startsWith('@@')) {
                rowClass = 'bg-indigo-950/50 text-sky-300';
              } else if (line.startsWith('+')) {
                rowClass = 'bg-emerald-950/40 text-emerald-300';
              } else if (line.startsWith('-')) {
                rowClass = 'bg-rose-950/40 text-rose-300';
              }
              return (
                <tr key={idx} className={rowClass}>
                  <td className="select-none text-right pr-3 pl-2 py-0.5 text-slate-600 w-12 border-r border-slate-800/70">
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

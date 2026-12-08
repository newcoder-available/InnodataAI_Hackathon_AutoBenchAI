import React, { useEffect, useState } from 'react';
import { Bot, Clock, Cpu, Play, Terminal } from 'lucide-react';
import { api } from '../api/client';
import type { AuditEventItem, RepositoryItem, TaskSummary, WorkflowItem } from '../types/api';
import { StatusBadge } from '../components/StatusBadge';

interface Props {
  mode: 'workspace' | 'monitor';
  repos: RepositoryItem[];
  workflows: WorkflowItem[];
  selectedRepoId: string | null;
  onSelectRepo: (id: string) => void;
  onRefresh: () => Promise<void>;
  onSelectTask: (id: string, subtab?: string) => void;
}

export const WorkspaceView: React.FC<Props> = ({
  mode,
  repos,
  workflows,
  selectedRepoId,
  onSelectRepo,
  onRefresh,
  onSelectTask,
}) => {
  const [numTasks, setNumTasks] = useState(3);
  const [complexity, setComplexity] = useState<'mixed' | 'low' | 'medium' | 'high'>('mixed');
  const [idemKey, setIdemKey] = useState('');
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lastResult, setLastResult] = useState<{ workflow: WorkflowItem; tasks: TaskSummary[] } | null>(null);
  const [selectedWfId, setSelectedWfId] = useState<string | null>(workflows[0]?.id || null);
  const [events, setEvents] = useState<AuditEventItem[]>([]);

  const targetRepoId = selectedRepoId || repos[0]?.id || '';
  const activeWf = workflows.find((w) => w.id === selectedWfId) || workflows[0] || null;

  useEffect(() => {
    if (!selectedWfId && workflows.length > 0) {
      setSelectedWfId(workflows[0].id);
    }
  }, [workflows, selectedWfId]);

  useEffect(() => {
    if (!activeWf) return;
    api
      .getWorkflowEvents(activeWf.id)
      .then((res) => setEvents(res.events))
      .catch(() => setEvents([]));
  }, [activeWf?.id]);

  const handleRunFactory = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!targetRepoId) return;
    setRunning(true);
    setError(null);
    try {
      const res = await api.generateTasks({
        repository_id: targetRepoId,
        num_tasks: numTasks,
        complexity_preference: complexity,
        idempotency_key: idemKey.trim() || undefined,
      });
      setLastResult(res);
      setSelectedWfId(res.workflow.id);
      await onRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Workflow failed');
    } finally {
      setRunning(false);
    }
  };

  return (
    <div className="space-y-6">
      {mode === 'workspace' && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <form onSubmit={handleRunFactory} className="panel p-5 space-y-4 lg:col-span-1">
            <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
              <Cpu className="w-4 h-4 text-[#0066CC]" />
              Configure Task Generation Run
            </div>

            {error && (
              <div className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-rose-800 text-xs">
                {error}
              </div>
            )}

            <div>
              <label className="block text-xs font-medium text-slate-600 mb-1">Target Repository</label>
              <select
                value={targetRepoId}
                onChange={(e) => onSelectRepo(e.target.value)}
                className="input-field"
              >
                {repos.length === 0 && <option value="">No repositories available</option>}
                {repos.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.name} ({r.latest_snapshot?.commit_sha.slice(0, 8) || r.status})
                  </option>
                ))}
              </select>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">Tasks to Generate</label>
                <select
                  value={numTasks}
                  onChange={(e) => setNumTasks(Number(e.target.value))}
                  className="input-field"
                >
                  {[1, 2, 3, 4, 5].map((n) => (
                    <option key={n} value={n}>
                      {n} {n === 1 ? 'task' : 'tasks'}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">Complexity Preference</label>
                <select
                  value={complexity}
                  onChange={(e) => setComplexity(e.target.value as 'mixed' | 'low' | 'medium' | 'high')}
                  className="input-field"
                >
                  <option value="mixed">Mixed (Recommended)</option>
                  <option value="low">Low</option>
                  <option value="medium">Medium</option>
                  <option value="high">High</option>
                </select>
              </div>
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-600 mb-1">Idempotency Key (optional)</label>
              <input
                value={idemKey}
                onChange={(e) => setIdemKey(e.target.value)}
                placeholder="e.g. sprint-42-batch-1"
                className="input-field font-mono"
              />
            </div>

            <button type="submit" disabled={running || !targetRepoId} className="btn-primary w-full">
              <Play className="w-4 h-4" />
              {running ? 'Running 7-Agent Factory Pipeline...' : 'Generate & Independently Validate'}
            </button>

            <div className="text-[11px] text-slate-500 space-y-1 pt-3 border-t border-slate-200">
              <div className="font-semibold text-slate-700">Pipeline Stages Executed:</div>
              <div>1. Agent 2 — Feature-level Task Synthesis</div>
              <div>2. Agent 6 — Semantic + Structural Diversity Gate</div>
              <div>3. Agent 3 — Isolated Reference Implementation Patch</div>
              <div>4. Agent 4 — Blinded Independent Test Suite</div>
              <div>5. Agent 5 — Baseline, Feature, Regression &amp; Mutation Tests</div>
              <div>6. Quality Scorer + Agent 7 — Reproducible ZIP Package</div>
            </div>
          </form>

          <div className="panel p-5 lg:col-span-2 space-y-4">
            <h3 className="text-sm font-semibold text-slate-900">Latest Workflow Output</h3>
            {!lastResult ? (
              <div className="py-12 text-center text-sm text-slate-500">
                Launch a workflow to generate, independently test, validate, and package coding challenges.
              </div>
            ) : (
              <div className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2 p-3 rounded-lg bg-slate-50 border border-slate-200">
                  <div className="font-mono text-xs text-slate-700">
                    Workflow <span className="text-[#0052A3] font-semibold">{lastResult.workflow.correlation_id}</span> ·{' '}
                    {((lastResult.workflow.duration_ms || 0) / 1000).toFixed(1)}s
                  </div>
                  <StatusBadge value={lastResult.workflow.status} />
                </div>
                <div className="space-y-2.5">
                  {lastResult.tasks.map((t) => (
                    <div
                      key={t.id}
                      onClick={() => onSelectTask(t.id, 'validation')}
                      className="p-3.5 rounded-lg bg-slate-50/70 hover:bg-slate-100/80 border border-slate-200 cursor-pointer flex items-center justify-between gap-3 transition-colors"
                    >
                      <div className="min-w-0">
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-xs font-semibold text-[#0052A3]">{t.task_code}</span>
                          <StatusBadge value={t.complexity} />
                          <span className="text-xs text-slate-500 font-mono">{t.category}</span>
                        </div>
                        <div className="text-sm font-medium text-slate-900 mt-1 truncate">{t.title}</div>
                      </div>
                      <div className="text-right shrink-0 space-y-1">
                        <StatusBadge value={t.status} />
                        <div className="text-xs font-mono text-slate-500">
                          Score: {t.overall_quality_score ?? '—'}/100
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Agent Execution Monitor */}
      <div className="panel p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
            <Bot className="w-4 h-4 text-[#0066CC]" />
            Agent Execution Monitor &amp; Correlation Audit Trail
          </div>
          <select
            value={activeWf?.id || ''}
            onChange={(e) => setSelectedWfId(e.target.value)}
            className="input-field w-auto min-w-[260px] font-mono text-xs"
          >
            {workflows.length === 0 && <option value="">No workflows recorded</option>}
            {workflows.map((w) => (
              <option key={w.id} value={w.id}>
                {w.correlation_id} · {w.repository_name} · {w.status}
              </option>
            ))}
          </select>
        </div>

        {activeWf ? (
          <>
            <div className="overflow-x-auto rounded-lg border border-slate-200">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 text-slate-500 uppercase font-mono border-b border-slate-200">
                  <tr>
                    <th className="px-3.5 py-2.5 font-semibold">Agent</th>
                    <th className="px-3.5 py-2.5 font-semibold">Activity / Step</th>
                    <th className="px-3.5 py-2.5 font-semibold">Status</th>
                    <th className="px-3.5 py-2.5 font-semibold">Attempts</th>
                    <th className="px-3.5 py-2.5 font-semibold">Duration</th>
                    <th className="px-3.5 py-2.5 font-semibold">Output / Error Summary</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {activeWf.agent_executions.map((ae) => (
                    <tr key={ae.id} className="hover:bg-slate-50/80">
                      <td className="px-3.5 py-2.5 font-mono text-[#0052A3] font-semibold">{ae.agent_name}</td>
                      <td className="px-3.5 py-2.5 text-slate-700 font-mono">{ae.step_name}</td>
                      <td className="px-3.5 py-2.5">
                        <StatusBadge value={ae.status} />
                      </td>
                      <td className="px-3.5 py-2.5 font-mono text-slate-600 tabular-nums">
                        {ae.attempt}/{ae.max_attempts}
                      </td>
                      <td className="px-3.5 py-2.5 font-mono text-slate-700 tabular-nums">
                        <span className="inline-flex items-center gap-1">
                          <Clock className="w-3 h-3 text-slate-400" />
                          {ae.duration_ms ?? 0}ms
                        </span>
                      </td>
                      <td className="px-3.5 py-2.5 font-mono text-[11px] text-slate-500 max-w-md truncate">
                        {ae.error_message ? (
                          <span className="text-rose-700 font-medium">{ae.error_message}</span>
                        ) : (
                          JSON.stringify(ae.output_summary)
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {/* Workflow Events Stream */}
            <div className="space-y-2">
              <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-700">
                <Terminal className="w-3.5 h-3.5 text-[#0066CC]" />
                Audit Event Stream ({events.length} events · Correlation ID: {activeWf.correlation_id})
              </div>
              <div className="max-h-56 overflow-y-auto rounded-lg bg-[#F8FAFC] border border-slate-200 p-3 font-mono text-[11px] space-y-1.5">
                {events.map((ev) => (
                  <div key={ev.id} className="flex items-start gap-2.5">
                    <span className="text-slate-400 shrink-0 tabular-nums">{ev.created_at.slice(11, 19)}</span>
                    <span
                      className={`shrink-0 font-semibold ${
                        ev.severity === 'ERROR'
                          ? 'text-rose-700'
                          : ev.severity === 'WARNING'
                            ? 'text-amber-700'
                            : 'text-emerald-700'
                      }`}
                    >
                      [{ev.event_type}]
                    </span>
                    <span className="text-[#0052A3] font-medium shrink-0">{ev.actor}:</span>
                    <span className="text-slate-700">{ev.message}</span>
                  </div>
                ))}
              </div>
            </div>
          </>
        ) : (
          <p className="text-sm text-slate-500 py-6 text-center">No agent executions recorded yet.</p>
        )}
      </div>
    </div>
  );
};

import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  Award,
  Bug,
  CheckCircle2,
  Download,
  EyeOff,
  FileCode2,
  PackageCheck,
  RefreshCw,
  Search,
  ShieldAlert,
  ShieldCheck,
  Terminal,
  XCircle,
} from 'lucide-react';
import {
  PolarAngleAxis,
  PolarGrid,
  Radar,
  RadarChart,
  ResponsiveContainer,
  Tooltip,
} from 'recharts';
import { api } from '../api/client';
import { DiffViewer } from '../components/DiffViewer';
import { StatusBadge } from '../components/StatusBadge';
import type { TaskDetail, TaskSummary } from '../types/api';

interface TasksViewProps {
  mode: 'tasks' | 'patch_viewer' | 'test_console' | 'validation_reports';
  tasks: TaskSummary[];
  selectedTaskId: string | null;
  onSelectTask: (id: string) => void;
  onNavigateMode: (mode: 'tasks' | 'patch_viewer' | 'test_console' | 'validation_reports', taskId?: string) => void;
  onRefresh: () => Promise<void>;
}

export const TasksView: React.FC<TasksViewProps> = ({
  mode,
  tasks,
  selectedTaskId,
  onSelectTask,
  onNavigateMode,
  onRefresh,
}) => {
  const [search, setSearch] = useState('');
  const [complexityFilter, setComplexityFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [detail, setDetail] = useState<TaskDetail | null>(null);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [actionBusy, setActionBusy] = useState(false);
  const [banner, setBanner] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);

  const activeTaskId = selectedTaskId || tasks[0]?.id || null;

  const loadDetail = async (id: string) => {
    setLoadingDetail(true);
    try {
      const d = await api.getTask(id);
      setDetail(d);
    } catch (err) {
      setBanner({ type: 'err', text: (err as Error).message });
    } finally {
      setLoadingDetail(false);
    }
  };

  useEffect(() => {
    if (mode !== 'tasks' && activeTaskId) {
      loadDetail(activeTaskId);
    }
  }, [mode, activeTaskId]);

  const filteredTasks = tasks.filter((t) => {
    if (complexityFilter && t.complexity !== complexityFilter) return false;
    if (statusFilter && t.status !== statusFilter) return false;
    if (search.trim()) {
      const q = search.toLowerCase();
      return (
        t.title.toLowerCase().includes(q) ||
        t.task_code.toLowerCase().includes(q) ||
        t.category.toLowerCase().includes(q) ||
        t.repository_name.toLowerCase().includes(q)
      );
    }
    return true;
  });

  const handleRetry = async (taskId: string) => {
    setActionBusy(true);
    setBanner(null);
    try {
      const updated = await api.retryTask(taskId, true, false);
      setDetail(updated);
      await onRefresh();
      setBanner({ type: 'ok', text: `Task ${updated.task_code} retried — status: ${updated.status}.` });
    } catch (err) {
      setBanner({ type: 'err', text: (err as Error).message });
    } finally {
      setActionBusy(false);
    }
  };

  const handleTestBrokenImplementation = async () => {
    if (!detail?.reference_implementation) return;
    setActionBusy(true);
    setBanner(null);
    try {
      const orig = detail.reference_implementation.patch_diff;
      let broken = orig.replace('CustomerTier.GOLD: 0.10,', 'CustomerTier.GOLD: 0.99,');
      if (broken === orig) broken = orig.replace('round(', 'round(0 * ');
      if (broken === orig) broken = orig.replace('return ', 'return None  # broken\n+        # ');
      const updated = await api.validateTask(detail.id, broken);
      setDetail(updated);
      await onRefresh();
      const passed = updated.validation_report?.overall_passed;
      setBanner({
        type: passed ? 'err' : 'ok',
        text: passed
          ? 'Warning: broken patch unexpectedly passed.'
          : `Negative Validation Proven! Independent validator REJECTED the intentionally broken implementation (${updated.validation_report?.failure_reasons[0] || 'feature tests failed'}).`,
      });
    } catch (err) {
      setBanner({ type: 'err', text: (err as Error).message });
    } finally {
      setActionBusy(false);
    }
  };

  const handleDownload = async (id: string, pkgName: string) => {
    try {
      await api.downloadTaskPackage(id, pkgName);
    } catch (err) {
      setBanner({ type: 'err', text: (err as Error).message });
    }
  };

  // ==================== 6. GENERATED TASK EXPLORER ====================
  if (mode === 'tasks') {
    return (
      <div className="space-y-5">
        {banner && (
          <div
            className={`p-3 rounded-lg border text-xs ${
              banner.type === 'ok'
                ? 'bg-emerald-950/40 border-emerald-500/40 text-emerald-300'
                : 'bg-rose-950/40 border-rose-500/40 text-rose-300'
            }`}
          >
            {banner.text}
          </div>
        )}

        <div className="panel p-4 flex flex-wrap items-center gap-3">
          <div className="relative flex-1 min-w-[220px]">
            <Search className="w-4 h-4 text-slate-500 absolute left-3 top-2.5" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search by task code, title, category, or repository..."
              className="input-field pl-9"
            />
          </div>
          <select
            value={complexityFilter}
            onChange={(e) => setComplexityFilter(e.target.value)}
            className="input-field w-40"
          >
            <option value="">All Complexities</option>
            <option value="low">Low</option>
            <option value="medium">Medium</option>
            <option value="high">High</option>
          </select>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="input-field w-48"
          >
            <option value="">All Statuses</option>
            <option value="APPROVED">APPROVED</option>
            <option value="VALIDATION_PASSED">VALIDATION_PASSED</option>
            <option value="VALIDATION_FAILED">VALIDATION_FAILED</option>
            <option value="REJECTED">REJECTED</option>
            <option value="UNDER_REVIEW">UNDER_REVIEW</option>
          </select>
        </div>

        <div className="panel overflow-hidden">
          {filteredTasks.length === 0 ? (
            <div className="p-10 text-center text-sm text-slate-500">
              No coding tasks match the current filter. Generate tasks from the Task Generation Workspace.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-950/80 text-slate-400 border-b border-slate-800 uppercase">
                  <tr>
                    <th className="py-3 px-4">Task</th>
                    <th className="py-3 px-3">Repo / SHA</th>
                    <th className="py-3 px-3">Category</th>
                    <th className="py-3 px-3">Complexity</th>
                    <th className="py-3 px-3">Quality</th>
                    <th className="py-3 px-3">Diversity</th>
                    <th className="py-3 px-3">Status</th>
                    <th className="py-3 px-4 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {filteredTasks.map((t) => (
                    <tr key={t.id} className="hover:bg-slate-900/50">
                      <td className="py-3 px-4 max-w-sm">
                        <div className="font-mono text-[11px] text-indigo-400">{t.task_code}</div>
                        <div className="font-medium text-slate-100 mt-0.5 truncate">{t.title}</div>
                      </td>
                      <td className="py-3 px-3 font-mono text-slate-400">
                        <div>{t.repository_name}</div>
                        <div className="text-[11px] text-slate-500">{t.baseline_commit_sha.slice(0, 10)}</div>
                      </td>
                      <td className="py-3 px-3 font-mono text-slate-300">{t.category}</td>
                      <td className="py-3 px-3">
                        <StatusBadge value={t.complexity} />
                      </td>
                      <td className="py-3 px-3 font-mono font-semibold text-white">
                        {t.overall_quality_score != null ? `${t.overall_quality_score.toFixed(1)}` : '—'}
                      </td>
                      <td className="py-3 px-3 font-mono text-slate-300">
                        {t.diversity_score != null ? `${t.diversity_score.toFixed(1)}` : '—'}
                      </td>
                      <td className="py-3 px-3">
                        <StatusBadge value={t.status} />
                      </td>
                      <td className="py-3 px-4 text-right whitespace-nowrap space-x-2">
                        <button
                          onClick={() => onNavigateMode('patch_viewer', t.id)}
                          className="text-indigo-400 hover:text-indigo-300 font-medium"
                        >
                          Patch
                        </button>
                        <button
                          onClick={() => onNavigateMode('test_console', t.id)}
                          className="text-sky-400 hover:text-sky-300 font-medium"
                        >
                          Tests
                        </button>
                        <button
                          onClick={() => onNavigateMode('validation_reports', t.id)}
                          className="text-amber-400 hover:text-amber-300 font-medium"
                        >
                          Report
                        </button>
                        {t.has_package && t.package_name && (
                          <button
                            onClick={() => handleDownload(t.id, t.package_name!)}
                            className="inline-flex items-center gap-1 px-2 py-1 rounded bg-emerald-600/20 text-emerald-300 hover:bg-emerald-600/30 border border-emerald-500/30"
                          >
                            <Download className="w-3 h-3" /> ZIP
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    );
  }

  // Shared Task Selector Header for Modes 7, 8, 9
  const selectorBar = (
    <div className="panel p-4 flex flex-wrap items-center justify-between gap-3">
      <div className="flex flex-wrap items-center gap-3">
        <span className="text-xs font-medium text-slate-400 uppercase">Inspecting Task:</span>
        <select
          value={activeTaskId || ''}
          onChange={(e) => onSelectTask(e.target.value)}
          className="input-field w-96 text-xs"
        >
          {tasks.map((t) => (
            <option key={t.id} value={t.id}>
              [{t.task_code}] {t.title} ({t.status})
            </option>
          ))}
        </select>
        {detail && <StatusBadge value={detail.status} />}
      </div>
      {detail && (
        <div className="flex items-center gap-2">
          <button onClick={() => handleRetry(detail.id)} disabled={actionBusy} className="btn-secondary text-xs">
            <RefreshCw className={`w-3.5 h-3.5 ${actionBusy ? 'animate-spin' : ''}`} />
            Retry Task
          </button>
          {detail.artifact && (
            <button
              onClick={() => handleDownload(detail.id, detail.artifact!.package_name)}
              className="btn-primary text-xs"
            >
              <Download className="w-3.5 h-3.5" />
              Download ZIP
            </button>
          )}
        </div>
      )}
    </div>
  );

  if (!activeTaskId || (!detail && !loadingDetail)) {
    return (
      <div className="space-y-4">
        {selectorBar}
        <div className="panel p-10 text-center text-sm text-slate-500">
          Select or generate a task to inspect its patch, independent tests, and validation report.
        </div>
      </div>
    );
  }

  if (loadingDetail || !detail) {
    return (
      <div className="space-y-4">
        {selectorBar}
        <div className="panel p-10 text-center text-sm text-slate-400">Loading task artifacts...</div>
      </div>
    );
  }

  // ==================== 7. CODE & PATCH VIEWER ====================
  if (mode === 'patch_viewer') {
    return (
      <div className="space-y-6">
        {selectorBar}
        {banner && (
          <div className="p-3 rounded-lg bg-slate-900 border border-indigo-500/40 text-xs text-slate-200">
            {banner.text}
          </div>
        )}

        <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
          <div className="panel p-5 space-y-4">
            <div>
              <div className="flex items-center gap-2">
                <span className="font-mono text-xs text-indigo-400">{detail.task_code}</span>
                <StatusBadge value={detail.complexity} />
                <span className="font-mono text-[11px] text-slate-500">{detail.generation_mode}</span>
              </div>
              <h3 className="text-base font-semibold text-white mt-1">{detail.title}</h3>
              <p className="text-xs font-mono text-slate-500 mt-1">
                Baseline SHA: {detail.baseline_commit_sha}
              </p>
            </div>

            <div>
              <h4 className="text-xs font-semibold text-slate-400 uppercase mb-1">Business Scenario</h4>
              <p className="text-xs text-slate-300 leading-relaxed">{detail.business_scenario}</p>
            </div>

            <div>
              <h4 className="text-xs font-semibold text-slate-400 uppercase mb-1">Problem Statement</h4>
              <p className="text-xs text-slate-300 leading-relaxed">{detail.problem_statement}</p>
            </div>

            <div>
              <h4 className="text-xs font-semibold text-slate-400 uppercase mb-1.5">
                Acceptance Criteria ({detail.acceptance_criteria.length})
              </h4>
              <div className="space-y-2">
                {detail.acceptance_criteria.map((ac) => (
                  <div key={ac.id} className="p-2.5 rounded bg-slate-950 border border-slate-800/80 text-xs space-y-1">
                    <div className="flex items-center justify-between">
                      <span className="font-mono font-semibold text-indigo-300">{ac.criterion_code}</span>
                      <span className="font-mono text-[10px] text-slate-500 uppercase">{ac.verification_type}</span>
                    </div>
                    <p className="text-slate-300">{ac.description}</p>
                    {ac.mapped_tests.length > 0 && (
                      <div className="text-[11px] font-mono text-emerald-400">
                        Tests: {ac.mapped_tests.join(', ')}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          </div>

          <div className="xl:col-span-2 panel p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-semibold text-white flex items-center gap-2">
                <FileCode2 className="w-4 h-4 text-indigo-400" />
                Reference Implementation Unified Git Diff (Agent 3)
              </h3>
              {detail.reference_implementation && <StatusBadge value={detail.reference_implementation.status} />}
            </div>

            {detail.reference_implementation ? (
              <>
                <p className="text-xs text-slate-300 bg-slate-950/70 p-3 rounded-lg border border-slate-800">
                  {detail.reference_implementation.explanation}
                </p>
                <div className="flex flex-wrap gap-1.5">
                  {detail.reference_implementation.modified_files.map((f) => (
                    <span
                      key={f}
                      className="px-2 py-0.5 rounded bg-slate-900 border border-slate-700 font-mono text-xs text-sky-300"
                    >
                      {f}
                    </span>
                  ))}
                </div>
                <DiffViewer diff={detail.reference_implementation.patch_diff} />
              </>
            ) : (
              <p className="text-sm text-slate-500">No reference implementation generated for this task.</p>
            )}
          </div>
        </div>
      </div>
    );
  }

  // ==================== 8. TEST EXECUTION CONSOLE ====================
  if (mode === 'test_console') {
    return (
      <div className="space-y-6">
        {selectorBar}
        {banner && (
          <div
            className={`p-3.5 rounded-lg border text-xs ${
              banner.type === 'ok'
                ? 'bg-emerald-950/40 border-emerald-500/40 text-emerald-300'
                : 'bg-rose-950/40 border-rose-500/40 text-rose-300'
            }`}
          >
            {banner.text}
          </div>
        )}

        {/* Negative Validation Proof Banner */}
        <div className="panel p-4 border-amber-500/30 bg-amber-950/15 flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div className="space-y-1">
            <h4 className="text-sm font-semibold text-amber-200 flex items-center gap-2">
              <Bug className="w-4 h-4 text-amber-400" />
              Interactive Negative Validation Bench (Broken Solution Detection)
            </h4>
            <p className="text-xs text-slate-400">
              Prove AutoBench AI does not blindly approve code: inject a faulty patch against Agent 4&apos;s independent
              test suite and watch Agent 5 deterministically catch and reject it.
            </p>
          </div>
          <button
            onClick={handleTestBrokenImplementation}
            disabled={actionBusy || !detail.reference_implementation}
            className="btn-secondary border-amber-500/40 text-amber-200 hover:bg-amber-950/50 shrink-0"
          >
            <Bug className="w-4 h-4" />
            {actionBusy ? 'Executing Sandbox...' : 'Submit Intentionally Broken Patch'}
          </button>
        </div>

        {/* Independent Test Suite (Agent 4) */}
        {detail.test_suite && (
          <div className="panel p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-semibold text-white flex items-center gap-2">
                <EyeOff className="w-4 h-4 text-emerald-400" />
                Independent Blinded Test Suite (Agent 4 · {detail.test_suite.total_tests} Tests)
              </h3>
              <span className="px-2 py-0.5 rounded bg-emerald-500/15 text-emerald-300 border border-emerald-500/30 font-mono text-xs">
                BLINDED_FROM_REFERENCE_PATCH = TRUE
              </span>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
              {detail.test_suite.test_case_descriptions.map((tc, i) => (
                <div key={i} className="p-3 rounded-lg bg-slate-950 border border-slate-800 text-xs space-y-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-sky-300 font-medium truncate">{tc.test_name}</span>
                    <StatusBadge value={tc.category} />
                  </div>
                  <p className="text-slate-400">{tc.description}</p>
                  <div className="font-mono text-[11px] text-indigo-300">
                    Criteria: {tc.criterion_codes.join(', ')}
                  </div>
                </div>
              ))}
            </div>

            {Object.entries(detail.test_suite.test_files).map(([fname, code]) => (
              <div key={fname} className="space-y-1.5">
                <div className="font-mono text-xs text-slate-400">{fname}</div>
                <pre className="p-4 rounded-lg bg-[#070b12] border border-slate-800 text-xs font-mono text-slate-300 overflow-x-auto max-h-80">
                  {code}
                </pre>
              </div>
            ))}
          </div>
        )}

        {/* Sandbox Execution Logs per Phase */}
        <div className="panel p-5 space-y-4">
          <h3 className="text-sm font-semibold text-white flex items-center gap-2">
            <Terminal className="w-4 h-4 text-sky-400" />
            Deterministic Sandbox Execution Logs ({detail.test_executions.length} Runs)
          </h3>
          <div className="space-y-4">
            {detail.test_executions.map((ex) => (
              <div key={ex.id} className="rounded-lg border border-slate-800 bg-slate-950 overflow-hidden">
                <div className="px-4 py-2.5 bg-slate-900/90 border-b border-slate-800 flex flex-wrap items-center justify-between gap-2 text-xs">
                  <div className="flex items-center gap-2">
                    <span className="font-mono font-semibold text-indigo-300 uppercase">{ex.phase}</span>
                    <span className="font-mono text-slate-400">$ {ex.command}</span>
                  </div>
                  <div className="flex items-center gap-3 font-mono">
                    <span className="text-emerald-400">{ex.passed_count} passed</span>
                    <span className="text-rose-400">{ex.failed_count} failed</span>
                    <span className="text-amber-400">{ex.error_count} errors</span>
                    <span className="text-slate-400">exit={ex.exit_code}</span>
                    <span className="text-slate-500">{ex.duration_ms}ms</span>
                    <span
                      className={`px-1.5 py-0.5 rounded text-[10px] ${
                        ex.is_fully_isolated
                          ? 'bg-emerald-500/15 text-emerald-300'
                          : 'bg-amber-500/15 text-amber-300'
                      }`}
                    >
                      {ex.sandbox_backend}
                    </span>
                  </div>
                </div>
                <pre className="p-3.5 text-[11px] font-mono text-slate-300 overflow-x-auto max-h-64 whitespace-pre-wrap">
                  {ex.stdout || ex.stderr || '(no output)'}
                </pre>
              </div>
            ))}
          </div>
        </div>
      </div>
    );
  }

  // ==================== 9. VALIDATION REPORTS & QUALITY SCORE ====================
  const vr = detail.validation_report;
  const qs = detail.quality_score;
  const radarData = qs
    ? [
        { dim: 'Clarity', score: qs.requirement_clarity },
        { dim: 'Solvability', score: qs.solvability },
        { dim: 'Testability', score: qs.testability },
        { dim: 'Test Quality', score: qs.test_quality },
        { dim: 'Regression', score: qs.regression_safety },
        { dim: 'Diversity', score: qs.diversity },
        { dim: 'Reproducible', score: qs.reproducibility },
      ]
    : [];

  const checks = vr
    ? [
        { label: 'Baseline Repository Reproducible (Existing Tests Pass)', ok: vr.baseline_reproducible },
        { label: 'Anti-Vacuous Check (Independent Tests FAIL on Unpatched Baseline)', ok: vr.baseline_tests_failed_as_expected },
        { label: 'Reference Patch Applies Cleanly to Baseline Commit', ok: vr.patch_applied_cleanly },
        { label: 'Independent Feature Test Suite PASSES on Patched Code', ok: vr.feature_tests_passed },
        { label: 'Existing Regression Test Suite PASSES Zero Regressions', ok: vr.regression_tests_passed },
        { label: 'Static AST & Security Analysis Clean', ok: vr.static_analysis_passed },
        { label: 'Negative Mutation Verification (Broken Code Caught)', ok: vr.mutation_check_passed },
      ]
    : [];

  return (
    <div className="space-y-6">
      {selectorBar}

      {qs && !qs.mandatory_gate_passed && (
        <div className="p-4 rounded-xl bg-rose-950/40 border border-rose-500/40 space-y-1.5">
          <div className="flex items-center gap-2 text-sm font-semibold text-rose-300">
            <AlertTriangle className="w-4 h-4" />
            Mandatory Quality Gate Override — Task Cannot Be Approved
          </div>
          {qs.mandatory_override_reasons.map((r, i) => (
            <p key={i} className="text-xs text-rose-200 font-mono">
              • {r}
            </p>
          ))}
        </div>
      )}

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
        {/* Deterministic Validation Checklist */}
        <div className="panel p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-white flex items-center gap-2">
              {vr?.is_fully_isolated ? (
                <ShieldCheck className="w-4 h-4 text-emerald-400" />
              ) : (
                <ShieldAlert className="w-4 h-4 text-amber-400" />
              )}
              Deterministic Validation Gates (Agent 5)
            </h3>
            {vr && <StatusBadge value={vr.overall_passed ? 'VALIDATION_PASSED' : 'VALIDATION_FAILED'} />}
          </div>
          {vr && !vr.is_fully_isolated && (
            <p className="text-xs text-amber-300 bg-amber-950/30 border border-amber-500/30 p-2.5 rounded">
              Executed via <span className="font-mono">{vr.sandbox_backend}</span> (non-isolated local dev mode). Enable
              Docker daemon for full container isolation.
            </p>
          )}
          <div className="space-y-2">
            {checks.map((c) => (
              <div
                key={c.label}
                className="flex items-center justify-between gap-3 p-3 rounded-lg bg-slate-950 border border-slate-800 text-xs"
              >
                <span className="text-slate-200">{c.label}</span>
                {c.ok ? (
                  <span className="inline-flex items-center gap-1 text-emerald-400 font-mono font-semibold shrink-0">
                    <CheckCircle2 className="w-4 h-4" /> PASS
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1 text-rose-400 font-mono font-semibold shrink-0">
                    <XCircle className="w-4 h-4" /> FAIL
                  </span>
                )}
              </div>
            ))}
          </div>
        </div>

        {/* 7-Dimension Explainable Quality Score */}
        <div className="panel p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-white flex items-center gap-2">
              <Award className="w-4 h-4 text-amber-400" />
              Explainable 7-Dimension Quality Score
            </h3>
            {qs && (
              <div className="flex items-center gap-2">
                <span className="text-lg font-mono font-bold text-white">{qs.overall_score.toFixed(1)}</span>
                <span className="text-xs text-slate-400">/ 100</span>
                <StatusBadge value={qs.verdict} />
              </div>
            )}
          </div>

          {qs && (
            <>
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <RadarChart data={radarData}>
                    <PolarGrid stroke="#1f2937" />
                    <PolarAngleAxis dataKey="dim" tick={{ fill: '#94a3b8', fontSize: 11 }} />
                    <Radar dataKey="score" stroke="#818cf8" fill="#6366f1" fillOpacity={0.35} />
                    <Tooltip
                      contentStyle={{ backgroundColor: '#0f172a', borderColor: '#334155', fontSize: '12px' }}
                    />
                  </RadarChart>
                </ResponsiveContainer>
              </div>
              <div className="space-y-1.5 text-xs">
                {Object.entries(qs.dimension_explanations).map(([dim, desc]) => (
                  <div key={dim} className="p-2 rounded bg-slate-950 border border-slate-800/80">
                    <span className="font-mono text-indigo-300">{dim}: </span>
                    <span className="text-slate-300">{desc}</span>
                  </div>
                ))}
              </div>
            </>
          )}
        </div>
      </div>

      {/* Reproducible Artifact Manifest */}
      {detail.artifact && (
        <div className="panel p-5 space-y-3 border-emerald-500/30">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h3 className="text-sm font-semibold text-white flex items-center gap-2">
                <PackageCheck className="w-4 h-4 text-emerald-400" />
                Reproducible Evaluation Package (Agent 7) — {detail.artifact.package_name}
              </h3>
              <p className="text-xs font-mono text-slate-400 mt-1">
                SHA-256: {detail.artifact.sha256} · Size: {(detail.artifact.size_bytes / 1024).toFixed(1)} KB
              </p>
            </div>
            <button
              onClick={() => handleDownload(detail.id, detail.artifact!.package_name)}
              className="btn-primary text-xs"
            >
              <Download className="w-4 h-4" /> Download Reproducible Package (.zip)
            </button>
          </div>
          <div className="flex flex-wrap gap-1.5">
            {detail.artifact.manifest.map((f) => (
              <span
                key={f}
                className="px-2 py-0.5 rounded bg-slate-950 border border-slate-800 font-mono text-[11px] text-slate-300"
              >
                {f}
              </span>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};

import React from 'react';
import {
  Activity,
  Award,
  CheckCircle2,
  Clock,
  FolderGit2,
  Layers,
  Play,
  ShieldCheck,
  XCircle,
} from 'lucide-react';
import type { AnalyticsOverview, RepositoryItem, TaskSummary, WorkflowItem } from '../types/api';
import { StatusBadge } from '../components/StatusBadge';

interface Props {
  analytics: AnalyticsOverview | null;
  repos: RepositoryItem[];
  tasks: TaskSummary[];
  workflows: WorkflowItem[];
  onNavigate: (tab: string) => void;
  onSelectTask: (id: string, subtab?: string) => void;
  onQuickDemo: () => Promise<void>;
  busy: boolean;
}

export const DashboardView: React.FC<Props> = ({
  analytics,
  tasks,
  workflows,
  onNavigate,
  onSelectTask,
  onQuickDemo,
  busy,
}) => {
  const k = analytics?.kpis;

  const cards = [
    {
      label: 'Repositories Analysed',
      value: k ? `${k.analyzed_repositories} / ${k.total_repositories}` : '0 / 0',
      icon: FolderGit2,
      iconBg: 'bg-blue-50 text-[#0066CC] border-blue-100',
    },
    {
      label: 'Tasks Generated',
      value: String(k?.total_tasks_generated ?? 0),
      icon: Layers,
      iconBg: 'bg-slate-100 text-slate-700 border-slate-200',
    },
    {
      label: 'Tasks Approved',
      value: String(k?.tasks_approved ?? 0),
      icon: CheckCircle2,
      iconBg: 'bg-emerald-50 text-emerald-700 border-emerald-100',
    },
    {
      label: 'Tasks Rejected / Failed',
      value: String(k?.tasks_rejected ?? 0),
      icon: XCircle,
      iconBg: 'bg-rose-50 text-rose-700 border-rose-100',
    },
    {
      label: 'Validation Success Rate',
      value: `${k?.validation_success_rate ?? 0}%`,
      icon: ShieldCheck,
      iconBg: 'bg-emerald-50 text-emerald-700 border-emerald-100',
    },
    {
      label: 'Avg Quality Score',
      value: `${k?.average_quality_score ?? 0} / 100`,
      icon: Award,
      iconBg: 'bg-amber-50 text-amber-700 border-amber-100',
    },
    {
      label: 'Avg Generation Time',
      value: k?.average_generation_time_ms ? `${(k.average_generation_time_ms / 1000).toFixed(1)}s` : '—',
      icon: Clock,
      iconBg: 'bg-slate-100 text-slate-700 border-slate-200',
    },
    {
      label: 'Test Runs (Pass / Fail)',
      value: k
        ? `${k.feature_and_regression_tests_passed}P / ${k.feature_and_regression_tests_failed}F`
        : '0P / 0F',
      icon: Activity,
      iconBg: 'bg-blue-50 text-[#0066CC] border-blue-100',
    },
  ];

  return (
    <div className="space-y-6">
      {/* Clean Overview Header */}
      <div className="panel p-6 border-t-[3px] border-t-[#0066CC]">
        <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
          <div className="space-y-1.5">
            <div className="inline-flex items-center gap-1.5 text-[11px] font-mono font-semibold text-[#0052A3] bg-blue-50 border border-blue-200 px-2.5 py-0.5 rounded-md">
              <ShieldCheck className="w-3.5 h-3.5" />
              7-AGENT VALIDATED CODING TASK FACTORY
            </div>
            <h2 className="text-lg font-semibold text-slate-900 tracking-tight">
              Transform Git Repositories into Independently Verified Benchmarks
            </h2>
            <p className="text-sm text-slate-600 max-w-2xl leading-relaxed">
              Repository AST intelligence, diverse task synthesis, isolated reference implementation,
              blinded test generation, deterministic sandbox validation, and reproducible package export.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2.5 shrink-0">
            <button onClick={onQuickDemo} disabled={busy} className="btn-primary">
              <Play className="w-4 h-4" />
              {busy ? 'Running End-to-End Demo...' : 'Run 1-Click OrderFlow Demo'}
            </button>
            <button onClick={() => onNavigate('onboarding')} className="btn-secondary">
              Onboard Repository
            </button>
          </div>
        </div>
      </div>

      {/* Live KPI Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {cards.map((c) => {
          const Icon = c.icon;
          return (
            <div key={c.label} className="panel p-4 flex items-start justify-between">
              <div>
                <div className="text-xs font-medium text-slate-500">{c.label}</div>
                <div className="text-2xl font-semibold font-mono tabular-nums text-slate-900 mt-1.5">{c.value}</div>
              </div>
              <div className={`p-2 rounded-lg border ${c.iconBg}`}>
                <Icon className="w-4 h-4" />
              </div>
            </div>
          );
        })}
      </div>

      {/* Recent Tasks & Recent Workflows */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="panel p-5">
          <div className="flex items-center justify-between pb-3 mb-3 border-b border-slate-100">
            <h3 className="text-sm font-semibold text-slate-900">Latest Generated Tasks</h3>
            <button
              onClick={() => onNavigate('tasks')}
              className="text-xs font-medium text-[#0066CC] hover:text-[#0052A3]"
            >
              View All →
            </button>
          </div>
          {tasks.length === 0 ? (
            <p className="text-sm text-slate-500 py-8 text-center">
              No coding tasks generated yet. Run the 1-Click Demo or onboard a Git repository.
            </p>
          ) : (
            <div className="space-y-2.5">
              {tasks.slice(0, 6).map((t) => (
                <div
                  key={t.id}
                  onClick={() => onSelectTask(t.id, 'validation')}
                  className="p-3 rounded-lg bg-slate-50/70 hover:bg-slate-100/70 border border-slate-200/80 cursor-pointer transition-colors"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-xs font-semibold text-[#0052A3]">{t.task_code}</span>
                    <div className="flex items-center gap-1.5">
                      <StatusBadge value={t.complexity} />
                      <StatusBadge value={t.status} />
                    </div>
                  </div>
                  <div className="text-sm font-medium text-slate-900 mt-1 truncate">{t.title}</div>
                  <div className="flex items-center justify-between mt-1.5 text-xs text-slate-500 font-mono">
                    <span>{t.repository_name} @ {t.baseline_commit_sha.slice(0, 8)}</span>
                    <span>Score: {t.overall_quality_score !== null ? `${t.overall_quality_score}/100` : '—'}</span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="panel p-5">
          <div className="flex items-center justify-between pb-3 mb-3 border-b border-slate-100">
            <h3 className="text-sm font-semibold text-slate-900">Recent Factory Workflows</h3>
            <button
              onClick={() => onNavigate('monitor')}
              className="text-xs font-medium text-[#0066CC] hover:text-[#0052A3]"
            >
              Agent Monitor →
            </button>
          </div>
          {workflows.length === 0 ? (
            <p className="text-sm text-slate-500 py-8 text-center">No workflows executed yet.</p>
          ) : (
            <div className="space-y-2.5">
              {workflows.slice(0, 6).map((w) => (
                <div
                  key={w.id}
                  onClick={() => onNavigate('monitor')}
                  className="p-3 rounded-lg bg-slate-50/70 hover:bg-slate-100/70 border border-slate-200/80 cursor-pointer transition-colors"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-xs text-slate-700 font-medium">{w.correlation_id}</span>
                    <StatusBadge value={w.status} />
                  </div>
                  <div className="text-sm font-medium text-slate-900 mt-1">
                    {w.repository_name} · {w.agent_executions.length} agent executions
                  </div>
                  <div className="flex items-center justify-between mt-1 text-xs text-slate-500 font-mono">
                    <span>Mode: {w.generation_mode} | Sandbox: {w.execution_backend}</span>
                    <span>{w.duration_ms ? `${(w.duration_ms / 1000).toFixed(1)}s` : 'running'}</span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

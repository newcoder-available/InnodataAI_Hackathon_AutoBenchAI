import React, { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  Award,
  BarChart3,
  ChevronRight,
  Container,
  Cpu,
  ExternalLink,
  FileCode2,
  FolderGit2,
  GitCompare,
  LayoutDashboard,
  ListChecks,
  Microscope,
  RefreshCw,
  Settings,
  ShieldCheck,
  Terminal,
} from 'lucide-react';
import { api, getTeamId } from './api/client';
import type {
  AnalyticsOverview,
  RepositoryItem,
  SystemConfig,
  TaskSummary,
  WorkflowItem,
} from './types/api';
import { AnalyticsView } from './views/AnalyticsView';
import { ConfigView } from './views/ConfigView';
import { DashboardView } from './views/DashboardView';
import { RepositoriesView } from './views/RepositoriesView';
import { TasksView } from './views/TasksView';
import { Track1FactoryView, type Track1Screen } from './views/Track1FactoryView';
import { WorkspaceView } from './views/WorkspaceView';

type TabId =
  | Track1Screen
  | 'dashboard'
  | 'onboarding'
  | 'analysis'
  | 'workspace'
  | 'monitor'
  | 'tasks'
  | 'patch_viewer'
  | 'test_console'
  | 'validation_reports'
  | 'analytics'
  | 'config';

const NAV_ITEMS: Array<{
  id: TabId;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
  section: string;
}> = [
  { id: 't1_repo_config', label: '1. Repo Config & Baseline', icon: FolderGit2, section: 'Track 1 Harbor Factory' },
  { id: 't1_repo_intel', label: '2. Repo Intelligence', icon: Microscope, section: 'Track 1 Harbor Factory' },
  { id: 't1_task_gen', label: '3. 5-Task Generation', icon: Cpu, section: 'Track 1 Harbor Factory' },
  { id: 't1_ref_impl', label: '4. Ref Impl & Tests', icon: GitCompare, section: 'Track 1 Harbor Factory' },
  { id: 't1_harbor_val', label: '5. Harbor Validation', icon: Container, section: 'Track 1 Harbor Factory' },
  { id: 't1_submission', label: '6. Final Submission', icon: Award, section: 'Track 1 Harbor Factory' },
  { id: 'dashboard', label: 'Dashboard Overview', icon: LayoutDashboard, section: 'Platform Explorer' },
  { id: 'onboarding', label: 'Custom Repo Onboarding', icon: FolderGit2, section: 'Platform Explorer' },
  { id: 'analysis', label: 'Custom Repo Analysis', icon: Microscope, section: 'Platform Explorer' },
  { id: 'workspace', label: 'Custom Task Workspace', icon: Cpu, section: 'Platform Explorer' },
  { id: 'monitor', label: 'Agent Execution Monitor', icon: Activity, section: 'Platform Explorer' },
  { id: 'tasks', label: 'Generated Task Explorer', icon: ListChecks, section: 'Platform Explorer' },
  { id: 'patch_viewer', label: 'Code & Patch Viewer', icon: GitCompare, section: 'Platform Explorer' },
  { id: 'test_console', label: 'Test Execution Console', icon: Terminal, section: 'Platform Explorer' },
  { id: 'validation_reports', label: 'Validation Reports', icon: ShieldCheck, section: 'Platform Explorer' },
  { id: 'analytics', label: 'Evaluation Analytics', icon: BarChart3, section: 'Insights' },
  { id: 'config', label: 'System Configuration', icon: Settings, section: 'Insights' },
];

export default function App() {
  const [activeTab, setActiveTab] = useState<TabId>('t1_repo_config');
  const [repos, setRepos] = useState<RepositoryItem[]>([]);
  const [tasks, setTasks] = useState<TaskSummary[]>([]);
  const [workflows, setWorkflows] = useState<WorkflowItem[]>([]);
  const [analytics, setAnalytics] = useState<AnalyticsOverview | null>(null);
  const [config, setConfig] = useState<SystemConfig | null>(null);

  const [selectedRepoId, setSelectedRepoId] = useState<string | null>(null);
  const [selectedTaskId, setSelectedTaskId] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [demoBusy, setDemoBusy] = useState(false);
  const [globalError, setGlobalError] = useState<string | null>(null);

  const refreshAll = useCallback(async () => {
    setRefreshing(true);
    setGlobalError(null);
    try {
      const [repoRes, taskRes, wfRes, anaRes, cfgRes] = await Promise.all([
        api.listRepositories(),
        api.listTasks(),
        api.listWorkflows(),
        api.getAnalyticsOverview(),
        api.getConfig(),
      ]);
      setRepos(repoRes.items);
      setTasks(taskRes.items);
      setWorkflows(wfRes.items);
      setAnalytics(anaRes);
      setConfig(cfgRes);
    } catch (err) {
      setGlobalError(`Backend unreachable or error: ${(err as Error).message}`);
    } finally {
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    refreshAll();
  }, [refreshAll]);

  const handleQuickDemo = async () => {
    setDemoBusy(true);
    setGlobalError(null);
    try {
      const repo = await api.onboardRepositoryUrl({
        url: 'demo://orderflow',
        target_language: 'python',
        auto_analyze: true,
      });
      setSelectedRepoId(repo.id);
      const gen = await api.generateTasks({
        repository_id: repo.id,
        num_tasks: 3,
        complexity_preference: 'mixed',
      });
      if (gen.tasks[0]) setSelectedTaskId(gen.tasks[0].id);
      await refreshAll();
      setActiveTab('tasks');
    } catch (err) {
      setGlobalError((err as Error).message);
    } finally {
      setDemoBusy(false);
    }
  };

  const openTaskInTab = (taskId: string, subtab?: string) => {
    setSelectedTaskId(taskId);
    if (subtab === 'validation') setActiveTab('validation_reports');
    else if (subtab === 'tests') setActiveTab('test_console');
    else setActiveTab('patch_viewer');
  };

  const activeNav = NAV_ITEMS.find((n) => n.id === activeTab)!;

  return (
    <div className="min-h-screen flex bg-[#F8FAFC] text-slate-900">
      {/* Sidebar */}
      <aside className="w-64 shrink-0 border-r border-slate-200 bg-white flex flex-col">
        <div className="h-14 px-4 border-b border-slate-200 flex items-center gap-2.5">
          <div className="w-8 h-8 rounded-lg bg-[#0066CC] flex items-center justify-center shrink-0">
            <FileCode2 className="w-4 h-4 text-white" />
          </div>
          <div className="min-w-0">
            <h1 className="text-sm font-semibold text-slate-900 tracking-tight leading-tight">AutoBench AI</h1>
            <p className="text-[11px] text-slate-500 leading-tight">Coding Task Factory</p>
          </div>
        </div>

        <nav className="flex-1 px-3 py-3 space-y-0.5 overflow-y-auto">
          {NAV_ITEMS.map((item, idx) => {
            const Icon = item.icon;
            const showSection = idx === 0 || NAV_ITEMS[idx - 1].section !== item.section;
            const active = activeTab === item.id;
            return (
              <React.Fragment key={item.id}>
                {showSection && (
                  <div
                    className={`px-2.5 pb-1.5 text-[10px] font-semibold uppercase tracking-wider text-slate-400 ${
                      idx === 0 ? 'pt-1' : 'pt-4 mt-2 border-t border-slate-100'
                    }`}
                  >
                    {item.section}
                  </div>
                )}
                <button
                  onClick={() => setActiveTab(item.id)}
                  className={`relative w-full flex items-center gap-2.5 px-2.5 py-2 rounded-lg text-[13px] transition-colors ${
                    active
                      ? 'bg-blue-50/90 text-[#0052A3] font-semibold'
                      : 'text-slate-600 font-medium hover:text-slate-900 hover:bg-slate-100/80'
                  }`}
                >
                  {active && (
                    <span className="absolute left-0 top-1.5 bottom-1.5 w-[3px] rounded-r bg-[#0066CC]" />
                  )}
                  <Icon className={`w-4 h-4 shrink-0 ${active ? 'text-[#0066CC]' : 'text-slate-400'}`} />
                  <span className="truncate">{item.label}</span>
                </button>
              </React.Fragment>
            );
          })}
        </nav>

        <div className="p-3.5 border-t border-slate-200 bg-slate-50/70 text-[11px] font-mono text-slate-500 space-y-1.5">
          <div className="flex items-center justify-between">
            <span>Team Scope</span>
            <span className="text-slate-800 font-semibold">{getTeamId()}</span>
          </div>
          {config && (
            <div className="flex items-center justify-between">
              <span>Sandbox</span>
              <span
                className={`font-semibold ${
                  config.sandbox.is_fully_isolated ? 'text-emerald-700' : 'text-amber-700'
                }`}
              >
                {config.sandbox.effective_backend}
              </span>
            </div>
          )}
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-14 border-b border-slate-200 bg-white px-6 flex items-center justify-between sticky top-0 z-10">
          <div className="flex items-center gap-2 min-w-0 text-sm">
            <span className="text-slate-400 font-medium hidden sm:inline">{activeNav.section}</span>
            <ChevronRight className="w-3.5 h-3.5 text-slate-300 hidden sm:inline shrink-0" />
            <h2 className="font-semibold text-slate-900 truncate">{activeNav.label}</h2>
          </div>

          <div className="flex items-center gap-2.5 shrink-0">
            {config && (
              <span
                className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md border text-[11px] font-mono font-medium ${
                  config.llm.is_local_dev_mode
                    ? 'bg-slate-50 border-slate-200 text-slate-600'
                    : 'bg-emerald-50 border-emerald-200 text-emerald-700'
                }`}
              >
                <span
                  className={`w-1.5 h-1.5 rounded-full ${
                    config.llm.is_local_dev_mode ? 'bg-slate-400' : 'bg-emerald-500'
                  }`}
                />
                {config.llm.is_local_dev_mode
                  ? 'LLM: local_dev'
                  : `${config.llm.provider} · ${config.llm.model}`}
              </span>
            )}
            <a
              href="/docs"
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-medium text-slate-600 hover:text-slate-900 hover:bg-slate-100 transition-colors"
            >
              API Docs
              <ExternalLink className="w-3 h-3 text-slate-400" />
            </a>
            <button onClick={refreshAll} disabled={refreshing} className="btn-secondary py-1.5 px-3 text-xs">
              <RefreshCw className={`w-3.5 h-3.5 ${refreshing ? 'animate-spin' : ''}`} />
              Sync
            </button>
          </div>
        </header>

        <main className="flex-1 p-6 overflow-y-auto max-w-[1440px] w-full mx-auto">
          {globalError && (
            <div className="mb-5 p-3.5 rounded-lg bg-rose-50 border border-rose-200 text-rose-800 text-xs font-mono">
              {globalError}
            </div>
          )}

          {(activeTab === 't1_repo_config' ||
            activeTab === 't1_repo_intel' ||
            activeTab === 't1_task_gen' ||
            activeTab === 't1_ref_impl' ||
            activeTab === 't1_harbor_val' ||
            activeTab === 't1_submission') && (
            <Track1FactoryView
              screen={activeTab}
              onNavigateScreen={(s) => setActiveTab(s)}
            />
          )}

          {activeTab === 'dashboard' && (
            <DashboardView
              analytics={analytics}
              repos={repos}
              tasks={tasks}
              workflows={workflows}
              onNavigate={(tab) => setActiveTab(tab as TabId)}
              onSelectTask={openTaskInTab}
              onQuickDemo={handleQuickDemo}
              busy={demoBusy}
            />
          )}

          {(activeTab === 'onboarding' || activeTab === 'analysis') && (
            <RepositoriesView
              mode={activeTab}
              repos={repos}
              selectedRepoId={selectedRepoId}
              onSelectRepo={setSelectedRepoId}
              onRefresh={refreshAll}
              onNavigate={(tab) => setActiveTab(tab as TabId)}
            />
          )}

          {(activeTab === 'workspace' || activeTab === 'monitor') && (
            <WorkspaceView
              mode={activeTab}
              repos={repos}
              workflows={workflows}
              selectedRepoId={selectedRepoId}
              onSelectRepo={setSelectedRepoId}
              onRefresh={refreshAll}
              onSelectTask={openTaskInTab}
            />
          )}

          {(activeTab === 'tasks' ||
            activeTab === 'patch_viewer' ||
            activeTab === 'test_console' ||
            activeTab === 'validation_reports') && (
            <TasksView
              mode={activeTab}
              tasks={tasks}
              selectedTaskId={selectedTaskId}
              onSelectTask={setSelectedTaskId}
              onNavigateMode={(m, id) => {
                if (id) setSelectedTaskId(id);
                setActiveTab(m);
              }}
              onRefresh={refreshAll}
            />
          )}

          {activeTab === 'analytics' && <AnalyticsView analytics={analytics} />}

          {activeTab === 'config' && <ConfigView config={config} onRefresh={refreshAll} />}
        </main>
      </div>
    </div>
  );
}

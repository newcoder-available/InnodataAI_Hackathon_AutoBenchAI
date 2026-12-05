import React, { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  Award,
  BarChart3,
  Container,
  Cpu,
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
    <div className="min-h-screen flex bg-[#090d16] text-slate-100">
      {/* Sidebar */}
      <aside className="w-64 shrink-0 border-r border-slate-800/90 bg-[#0b101b] flex flex-col">
        <div className="p-4 border-b border-slate-800/90 flex items-center gap-2.5">
          <div className="w-8 h-8 rounded-lg bg-indigo-600 flex items-center justify-center shadow-lg shadow-indigo-500/20">
            <FileCode2 className="w-4 h-4 text-white" />
          </div>
          <div>
            <h1 className="text-sm font-bold text-white tracking-tight">AutoBench AI</h1>
            <p className="text-[11px] font-mono text-slate-400">Coding Task Factory</p>
          </div>
        </div>

        <nav className="flex-1 p-3 space-y-1 overflow-y-auto">
          {NAV_ITEMS.map((item, idx) => {
            const Icon = item.icon;
            const showSection = idx === 0 || NAV_ITEMS[idx - 1].section !== item.section;
            const active = activeTab === item.id;
            return (
              <React.Fragment key={item.id}>
                {showSection && (
                  <div className="px-2.5 pt-3 pb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                    {item.section}
                  </div>
                )}
                <button
                  onClick={() => setActiveTab(item.id)}
                  className={`w-full flex items-center gap-2.5 px-2.5 py-2 rounded-lg text-xs font-medium transition-colors ${
                    active
                      ? 'bg-indigo-600/20 text-indigo-300 border border-indigo-500/30'
                      : 'text-slate-400 hover:text-slate-100 hover:bg-slate-800/50 border border-transparent'
                  }`}
                >
                  <Icon className="w-4 h-4 shrink-0" />
                  <span className="truncate">{item.label}</span>
                </button>
              </React.Fragment>
            );
          })}
        </nav>

        <div className="p-3 border-t border-slate-800/90 text-[11px] font-mono text-slate-400 space-y-1">
          <div className="flex items-center justify-between">
            <span>Team Scope:</span>
            <span className="text-indigo-300">{getTeamId()}</span>
          </div>
          {config && (
            <div className="flex items-center justify-between">
              <span>Sandbox:</span>
              <span className={config.sandbox.is_fully_isolated ? 'text-emerald-300' : 'text-amber-300'}>
                {config.sandbox.effective_backend}
              </span>
            </div>
          )}
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-14 border-b border-slate-800/90 bg-[#0b101b]/80 backdrop-blur px-6 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <h2 className="text-sm font-semibold text-white">{activeNav.label}</h2>
            <span className="text-xs font-mono text-slate-500">· Innodata Frontier AI Track 1</span>
          </div>
          <div className="flex items-center gap-3">
            {config?.llm.is_local_dev_mode && (
              <span className="px-2 py-0.5 rounded bg-indigo-950/80 border border-indigo-500/30 text-[11px] font-mono text-indigo-300">
                LLM: local_dev
              </span>
            )}
            <a
              href="http://127.0.0.1:8000/docs"
              target="_blank"
              rel="noreferrer"
              className="text-xs font-mono text-slate-400 hover:text-indigo-300"
            >
              OpenAPI Docs
            </a>
            <button onClick={refreshAll} disabled={refreshing} className="btn-secondary py-1.5 text-xs">
              <RefreshCw className={`w-3.5 h-3.5 ${refreshing ? 'animate-spin' : ''}`} />
              Sync
            </button>
          </div>
        </header>

        <main className="flex-1 p-6 overflow-y-auto">
          {globalError && (
            <div className="mb-5 p-3.5 rounded-lg bg-rose-950/40 border border-rose-500/40 text-rose-300 text-xs font-mono">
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

import React, { useCallback, useEffect, useState } from 'react';
import {
  AlertTriangle,
  Award,
  CheckCircle2,
  Code2,
  Container,
  FileCode2,
  FolderCheck,
  GitCommit,
  Microscope,
  Play,
  RefreshCw,
  ShieldCheck,
  XCircle,
} from 'lucide-react';
import { DiffViewer } from '../components/DiffViewer';
import { StatusBadge } from '../components/StatusBadge';

export type Track1Screen =
  | 't1_repo_config'
  | 't1_repo_intel'
  | 't1_task_gen'
  | 't1_ref_impl'
  | 't1_harbor_val'
  | 't1_submission';

interface ApprovedRepo {
  repo_key: string;
  full_name: string;
  url: string;
  language: string;
  domain: string;
  license_spdx: string;
  test_runner: string;
  install_command: string;
  build_command: string;
  test_command: string;
  docker_base_image: string;
  default_stable_tag: string;
  default_base_commit: string;
}

interface CommitCandidate {
  tag: string | null;
  commit_sha: string;
  subject: string;
  commit_date: string;
}

interface Track1Run {
  run_id: string;
  started_at: string;
  completed_at: string | null;
  duration_ms: number;
  repo_key: string;
  repo_url: string;
  language: string;
  base_commit: string;
  harbor_version: string;
  generation_mode: string;
  baseline: {
    base_commit: string;
    selected_ref: string;
    working_tree_clean: boolean;
    install_command: string;
    build_command: string;
    test_command: string;
    passed_tests: number;
    failed_tests: number;
    skipped_tests: number;
    validated_in_docker: boolean;
    baseline_passed: boolean;
    existing_test_files: string[];
    duration_ms: number;
  };
  intelligence?: {
    architecture_summary: string;
    modules: Array<{ path: string; loc: number; is_test: boolean; symbols: Array<{ name: string }> }>;
    existing_tests: string[];
    existing_test_functions: number;
    task_opportunities: string[];
  };
  feature_discovery?: {
    evaluated_count: number;
    accepted_count: number;
    rejected_count: number;
    accepted_opportunities: Array<{
      slug: string;
      title: string;
      feature_category: string;
      affected_api: string;
      overall_rank_score: number;
      summary: string;
    }>;
    rejected_opportunities: Array<{
      slug: string;
      title: string;
      rejection_reason: string;
    }>;
  };
  diversity_report?: {
    total_tasks: number;
    unique_categories: number;
    unique_api_surfaces: number;
    max_pairwise_similarity: number;
    all_passed_diversity_gate: boolean;
  };
  tasks: Array<{
    spec: {
      task_id: string;
      slug: string;
      title: string;
      feature_category: string;
      complexity: string;
      problem_statement: string;
      behaviour_introduced: string;
      affected_api: string;
      acceptance_criteria: string[];
      edge_cases: string[];
      novelty_rationale: string;
      diversity_dimension: string;
    };
    reference_patch: {
      patch_diff: string;
      modified_files: string[];
      explanation: string;
      patch_verified_clean_apply: boolean;
    };
    test_bundle: {
      blinded_from_reference_patch: boolean;
      feature_test_files: Record<string, string>;
      fail_to_pass_nodeids: string[];
      pass_to_pass_targets: string[];
      total_feature_tests: number;
    };
    harbor_package: {
      task_id: string;
      task_dir: string;
      base_commit: string;
      harbor_version: string;
      files: string[];
      task_toml_valid: boolean;
    };
    harbor_validation?: {
      classification: string;
      failure_reasons: string[];
      nop: {
        command: string;
        reward: number | null;
        exit_code: number;
        regression_passed: boolean | null;
        feature_passed_count: number;
        feature_failed_count: number;
        regression_passed_count: number;
        regression_failed_count: number;
        duration_ms: number;
        exception_info: string | null;
      };
      oracle: {
        command: string;
        reward: number | null;
        exit_code: number;
        regression_passed: boolean | null;
        feature_passed_count: number;
        feature_failed_count: number;
        regression_passed_count: number;
        regression_failed_count: number;
        duration_ms: number;
        exception_info: string | null;
      };
    };
    mutation_test?: {
      mutation_description: string;
      mutation_applied: boolean;
      feature_tests_caught_mutation: boolean;
      exit_code: number;
      duration_ms: number;
    };
    final_status: string;
  }>;
  passed_tasks_count: number;
  all_five_passed: boolean;
  packages_root: string;
  evidence_root: string;
}

interface Props {
  screen: Track1Screen;
  onNavigateScreen: (s: Track1Screen) => void;
}

export const Track1FactoryView: React.FC<Props> = ({ screen, onNavigateScreen }) => {
  const [repos, setRepos] = useState<ApprovedRepo[]>([]);
  const [harborVersion, setHarborVersion] = useState('0.25.0');
  const [selectedRepo, setSelectedRepo] = useState('pallets/click');
  const [commits, setCommits] = useState<CommitCandidate[]>([]);
  const [selectedCommit, setSelectedCommit] = useState('cf19179e8e2fd54c601378cec9e0d21bb12b6fb1');
  const [run, setRun] = useState<Track1Run | null>(null);
  const [selectedTaskId, setSelectedTaskId] = useState('task_001');
  const [packageFiles, setPackageFiles] = useState<Record<string, string>>({});
  const [activePkgFile, setActivePkgFile] = useState('instruction.md');
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadInitial = useCallback(async () => {
    try {
      const [repoRes, latestRes] = await Promise.all([
        fetch('/api/v1/track1/repositories').then((r) => r.json()),
        fetch('/api/v1/track1/runs/latest').then((r) => r.json()),
      ]);
      setRepos(repoRes.items || []);
      setHarborVersion(repoRes.harbor_version || '0.25.0');
      if (latestRes.has_run && latestRes.run) {
        setRun(latestRes.run);
        setSelectedRepo(latestRes.run.repo_key);
        setSelectedCommit(latestRes.run.base_commit);
      }
    } catch (e) {
      setError((e as Error).message);
    }
  }, []);

  useEffect(() => {
    loadInitial();
  }, [loadInitial]);

  useEffect(() => {
    if (!run || !selectedTaskId) return;
    fetch(`/api/v1/track1/tasks/${selectedTaskId}/files`)
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (data?.files) {
          setPackageFiles(data.files);
          if (!data.files[activePkgFile]) {
            setActivePkgFile(Object.keys(data.files)[0] || 'instruction.md');
          }
        }
      })
      .catch(() => {});
  }, [run, selectedTaskId]);

  const handleDiscoverCommits = async () => {
    setBusy('commits');
    setError(null);
    try {
      const res = await fetch(`/api/v1/track1/commits?repo_key=${encodeURIComponent(selectedRepo)}&limit=6`);
      const data = await res.json();
      if (!res.ok) throw new Error(data?.error?.message || 'Failed to discover commits');
      setCommits(data.commits || []);
      if (data.commits?.[0]?.commit_sha) {
        setSelectedCommit(data.commits[0].commit_sha);
      }
      setNotice(`Discovered ${data.commits?.length || 0} stable release commits for ${selectedRepo}.`);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(null);
    }
  };

  const handleValidateBaseline = async () => {
    setBusy('baseline');
    setError(null);
    setNotice(null);
    try {
      const res = await fetch('/api/v1/track1/baseline/validate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ repo_key: selectedRepo, base_ref: selectedCommit || undefined, use_docker: true }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data?.error?.message || 'Baseline validation failed');
      setNotice(
        data.baseline_passed
          ? `Baseline PASSED in Docker at ${data.base_commit.slice(0, 12)}: ${data.passed_tests} passed, 0 failed (clean tree verified).`
          : `Baseline FAILED: ${data.error_message}`,
      );
      await loadInitial();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(null);
    }
  };

  const handleRunFactory = async () => {
    setBusy('factory');
    setError(null);
    setNotice(null);
    try {
      const res = await fetch('/api/v1/track1/runs', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          repo_key: selectedRepo,
          base_ref: selectedCommit || undefined,
          run_harbor_validation: true,
          run_mutation_tests: true,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data?.error?.message || 'Track 1 factory run failed');
      setRun(data);
      setNotice(`Run ${data.run_id} completed: ${data.passed_tasks_count}/5 tasks PASS Harbor 0.25.x NOP & Oracle validation.`);
      onNavigateScreen('t1_harbor_val');
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(null);
    }
  };

  const handleRevalidateTask = async (taskId: string) => {
    setBusy(`val_${taskId}`);
    setError(null);
    try {
      const res = await fetch(`/api/v1/track1/tasks/${taskId}/validate`, { method: 'POST' });
      const data = await res.json();
      if (!res.ok) throw new Error(data?.error?.message || 'Harbor validation failed');
      setNotice(
        `${taskId} Harbor validation: ${data.classification} (NOP=${data.nop.reward}, Oracle=${data.oracle.reward})`,
      );
      await loadInitial();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(null);
    }
  };

  const activeTask = run?.tasks.find((t) => t.spec.task_id === selectedTaskId) || run?.tasks[0] || null;
  const activeRepoMeta = repos.find((r) => r.repo_key === selectedRepo);

  const stages: Array<[Track1Screen, string, string]> = [
    ['t1_repo_config', '01', 'Repo Config'],
    ['t1_repo_intel', '02', 'Repo Intelligence'],
    ['t1_task_gen', '03', '5-Task Generation'],
    ['t1_ref_impl', '04', 'Ref Impl & Tests'],
    ['t1_harbor_val', '05', 'Harbor Validation'],
    ['t1_submission', '06', 'Final Submission'],
  ];

  return (
    <div className="space-y-6">
      {/* Top 6-Stage Pipeline Stepper */}
      <div className="panel p-2.5 flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-1">
          {stages.map(([id, num, label]) => {
            const active = screen === id;
            return (
              <button
                key={id}
                onClick={() => onNavigateScreen(id)}
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-colors ${
                  active
                    ? 'bg-[#0066CC] text-white shadow-[0_1px_2px_rgba(0,102,204,0.2)]'
                    : 'text-slate-600 hover:text-slate-900 hover:bg-slate-100'
                }`}
              >
                <span
                  className={`font-mono text-[10px] px-1 py-0.5 rounded ${
                    active ? 'bg-white/20 text-white' : 'bg-slate-100 text-slate-500'
                  }`}
                >
                  {num}
                </span>
                {label}
              </button>
            );
          })}
        </div>

        <div className="flex items-center gap-2 text-xs font-mono">
          <span className="px-2.5 py-1 rounded-md bg-slate-100 border border-slate-200 text-slate-700 font-medium">
            Harbor {harborVersion}
          </span>
          {run && (
            <span
              className={`px-2.5 py-1 rounded-md border font-semibold ${
                run.all_five_passed
                  ? 'bg-emerald-50 border-emerald-200 text-emerald-700'
                  : 'bg-amber-50 border-amber-200 text-amber-800'
              }`}
            >
              {run.passed_tasks_count}/5 PASS
            </span>
          )}
        </div>
      </div>

      {error && (
        <div className="p-3.5 rounded-lg bg-rose-50 border border-rose-200 text-rose-800 text-xs flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 shrink-0 text-rose-600" />
          <span>{error}</span>
        </div>
      )}
      {notice && (
        <div className="p-3.5 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0 text-emerald-600" />
          <span>{notice}</span>
        </div>
      )}

      {/* SCREEN 1: REPOSITORY CONFIGURATION */}
      {screen === 't1_repo_config' && (
        <div className="space-y-6">
          <div>
            <div className="flex items-center justify-between mb-3">
              <div>
                <h3 className="text-sm font-semibold text-slate-900">Approved Official Starter Repositories</h3>
                <p className="text-xs text-slate-500 mt-0.5">
                  Select one target repository to pin a stable commit, validate baseline tests in Docker, and generate 5 Harbor tasks.
                </p>
              </div>
              <span className="text-[11px] font-mono text-slate-500">Allowlist: 3 Official Repos</span>
            </div>
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
              {repos.map((r) => {
                const selected = r.repo_key === selectedRepo;
                return (
                  <div
                    key={r.repo_key}
                    onClick={() => {
                      setSelectedRepo(r.repo_key);
                      setSelectedCommit(r.default_base_commit || r.default_stable_tag);
                    }}
                    className={`panel p-5 cursor-pointer transition-all ${
                      selected
                        ? 'border-[#0066CC] ring-2 ring-[#0066CC]/15 bg-blue-50/30'
                        : 'hover:border-slate-300 hover:bg-slate-50/50'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-sm font-semibold text-slate-900">{r.full_name}</span>
                      <StatusBadge value={r.language} />
                    </div>
                    <p className="text-xs text-slate-600 mt-1.5">{r.domain}</p>
                    <div className="mt-4 pt-3 border-t border-slate-100 space-y-1.5 text-[11px] font-mono text-slate-500">
                      <div className="flex justify-between">
                        <span>Runner</span>
                        <span className="text-slate-800 font-medium">{r.test_runner}</span>
                      </div>
                      <div className="flex justify-between">
                        <span>Image</span>
                        <span className="text-slate-700">{r.docker_base_image}</span>
                      </div>
                      <div className="flex justify-between">
                        <span>Default Tag</span>
                        <span className="text-[#0052A3] font-semibold">{r.default_stable_tag}</span>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          <div className="panel p-5 space-y-4">
            <h3 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
              <GitCommit className="w-4 h-4 text-[#0066CC]" />
              Starting Commit &amp; Baseline Integrity Validation
            </h3>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <div className="md:col-span-2">
                <label className="block text-xs font-medium text-slate-600 mb-1.5">
                  Full 40-Character Base Commit SHA or Stable Tag
                </label>
                <input
                  value={selectedCommit}
                  onChange={(e) => setSelectedCommit(e.target.value)}
                  className="input-field font-mono"
                  placeholder="cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"
                />
              </div>
              <div className="flex items-end">
                <button onClick={handleDiscoverCommits} disabled={busy !== null} className="btn-secondary w-full">
                  {busy === 'commits' ? 'Discovering...' : 'Discover Stable Tags'}
                </button>
              </div>
            </div>

            {commits.length > 0 && (
              <div className="flex flex-wrap gap-2">
                {commits.map((c) => (
                  <button
                    key={c.commit_sha}
                    onClick={() => setSelectedCommit(c.commit_sha)}
                    className={`px-2.5 py-1 rounded-md border text-xs font-mono transition-colors ${
                      selectedCommit === c.commit_sha
                        ? 'bg-blue-50 border-[#0066CC] text-[#0052A3] font-semibold'
                        : 'bg-white border-slate-200 text-slate-600 hover:border-slate-300 hover:bg-slate-50'
                    }`}
                  >
                    {c.tag ? `${c.tag} · ` : ''}
                    {c.commit_sha.slice(0, 12)}
                  </button>
                ))}
              </div>
            )}

            {activeRepoMeta && (
              <div className="p-3.5 rounded-lg bg-slate-50 border border-slate-200/80 text-xs font-mono text-slate-600 space-y-1">
                <div>
                  URL: <span className="text-[#0052A3] font-medium">{activeRepoMeta.url}</span>
                </div>
                <div>
                  Install: <span className="text-slate-800">{activeRepoMeta.install_command}</span> · Tests:{' '}
                  <span className="text-emerald-700 font-medium">{activeRepoMeta.test_command}</span>
                </div>
              </div>
            )}

            <div className="flex flex-wrap gap-3 pt-1">
              <button onClick={handleValidateBaseline} disabled={busy !== null} className="btn-secondary">
                <ShieldCheck className="w-4 h-4 text-[#0066CC]" />
                {busy === 'baseline' ? 'Validating Baseline in Docker...' : 'Run Docker Baseline Integrity Check'}
              </button>
              <button onClick={handleRunFactory} disabled={busy !== null} className="btn-primary">
                <Play className="w-4 h-4" />
                {busy === 'factory'
                  ? 'Running Complete 5-Task Harbor Factory...'
                  : 'Execute Complete 5-Task Factory & Harbor Validation'}
              </button>
            </div>

            {run?.baseline && (
              <div className="p-4 rounded-lg bg-slate-50 border border-slate-200 grid grid-cols-2 lg:grid-cols-5 gap-4 text-xs font-mono">
                <div>
                  <span className="text-slate-500 block font-sans text-[11px] font-medium mb-0.5">Base Commit</span>
                  <span className="text-[#0052A3] font-semibold">{run.baseline.base_commit.slice(0, 16)}...</span>
                </div>
                <div>
                  <span className="text-slate-500 block font-sans text-[11px] font-medium mb-0.5">Working Tree</span>
                  <span className="text-emerald-700 font-semibold">
                    {run.baseline.working_tree_clean ? 'CLEAN' : 'DIRTY'}
                  </span>
                </div>
                <div>
                  <span className="text-slate-500 block font-sans text-[11px] font-medium mb-0.5">Baseline Tests</span>
                  <span className="text-emerald-700 font-semibold tabular-nums">
                    {run.baseline.passed_tests}P / {run.baseline.failed_tests}F
                  </span>
                </div>
                <div>
                  <span className="text-slate-500 block font-sans text-[11px] font-medium mb-0.5">Docker Isolated</span>
                  <span className="text-slate-800 font-semibold">{String(run.baseline.validated_in_docker)}</span>
                </div>
                <div>
                  <span className="text-slate-500 block font-sans text-[11px] font-medium mb-0.5">Status</span>
                  <StatusBadge value={run.baseline.baseline_passed ? 'APPROVED' : 'FAILED'} />
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* SCREEN 2: REPOSITORY INTELLIGENCE */}
      {screen === 't1_repo_intel' && (
        <div className="space-y-6">
          {!run?.intelligence ? (
            <div className="panel p-10 text-center text-sm text-slate-500">
              Run the Track 1 Factory to populate Repository Intelligence &amp; Feature Discovery evidence.
            </div>
          ) : (
            <>
              <div className="panel p-5 space-y-2 border-l-[3px] border-l-[#0066CC]">
                <h3 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
                  <Microscope className="w-4 h-4 text-[#0066CC]" />
                  Agent 1 Repository Intelligence — {run.repo_key} @ {run.base_commit.slice(0, 12)}
                </h3>
                <p className="text-sm text-slate-600 leading-relaxed">{run.intelligence.architecture_summary}</p>
              </div>

              <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                <div className="panel p-5 space-y-3">
                  <h4 className="text-sm font-semibold text-slate-900">
                    Discovered Modules &amp; Public APIs ({run.intelligence.modules.filter((m) => !m.is_test).length} source modules)
                  </h4>
                  <div className="space-y-2 max-h-96 overflow-y-auto pr-1">
                    {run.intelligence.modules
                      .filter((m) => !m.is_test)
                      .slice(0, 20)
                      .map((m) => (
                        <div key={m.path} className="p-3 rounded-lg bg-slate-50 border border-slate-200/80 text-xs">
                          <div className="flex justify-between font-mono">
                            <span className="text-[#0052A3] font-semibold">{m.path}</span>
                            <span className="text-slate-500 tabular-nums">{m.loc} LOC</span>
                          </div>
                          <div className="mt-1.5 flex flex-wrap gap-1">
                            {m.symbols.slice(0, 8).map((s) => (
                              <span
                                key={s.name}
                                className="px-1.5 py-0.5 rounded bg-white border border-slate-200 font-mono text-[10px] text-slate-700"
                              >
                                {s.name}
                              </span>
                            ))}
                          </div>
                        </div>
                      ))}
                  </div>
                </div>

                {run.feature_discovery && (
                  <div className="panel p-5 space-y-4">
                    <h4 className="text-sm font-semibold text-slate-900">
                      Agent 2 Feature Discovery &amp; Upstream-Absence Filter ({run.feature_discovery.accepted_count} accepted /{' '}
                      {run.feature_discovery.rejected_count} rejected)
                    </h4>
                    <div className="space-y-2.5">
                      {run.feature_discovery.accepted_opportunities.map((o) => (
                        <div key={o.slug} className="p-3 rounded-lg bg-emerald-50/70 border border-emerald-200 text-xs">
                          <div className="flex justify-between gap-2">
                            <span className="font-semibold text-emerald-900">{o.title}</span>
                            <span className="font-mono font-semibold text-emerald-700 shrink-0">
                              Rank {o.overall_rank_score}
                            </span>
                          </div>
                          <p className="text-slate-600 mt-1 leading-relaxed">{o.summary}</p>
                        </div>
                      ))}
                      {run.feature_discovery.rejected_opportunities.map((o) => (
                        <div key={o.slug} className="p-3 rounded-lg bg-rose-50/70 border border-rose-200 text-xs">
                          <div className="font-semibold text-rose-900">REJECTED: {o.title}</div>
                          <div className="text-rose-700 font-mono text-[11px] mt-0.5">{o.rejection_reason}</div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            </>
          )}
        </div>
      )}

      {/* SCREEN 3: 5-TASK GENERATION */}
      {screen === 't1_task_gen' && (
        <div className="space-y-5">
          {!run ? (
            <div className="panel p-10 text-center text-sm text-slate-500">No Track 1 run loaded yet.</div>
          ) : (
            <>
              {run.diversity_report && (
                <div className="panel p-4 grid grid-cols-2 lg:grid-cols-5 gap-4 text-xs">
                  <div>
                    <span className="text-slate-500 block font-medium mb-0.5">Tasks Generated</span>
                    <span className="text-slate-900 font-mono text-lg font-bold tabular-nums">
                      {run.diversity_report.total_tasks} / 5
                    </span>
                  </div>
                  <div>
                    <span className="text-slate-500 block font-medium mb-0.5">Unique Categories</span>
                    <span className="text-emerald-700 font-mono text-lg font-bold tabular-nums">
                      {run.diversity_report.unique_categories}
                    </span>
                  </div>
                  <div>
                    <span className="text-slate-500 block font-medium mb-0.5">Unique API Surfaces</span>
                    <span className="text-[#0066CC] font-mono text-lg font-bold tabular-nums">
                      {run.diversity_report.unique_api_surfaces}
                    </span>
                  </div>
                  <div>
                    <span className="text-slate-500 block font-medium mb-0.5">Max Pairwise Similarity</span>
                    <span className="text-slate-900 font-mono text-lg font-bold tabular-nums">
                      {run.diversity_report.max_pairwise_similarity}
                    </span>
                  </div>
                  <div>
                    <span className="text-slate-500 block font-medium mb-1">Diversity Gate</span>
                    <StatusBadge value={run.diversity_report.all_passed_diversity_gate ? 'APPROVED' : 'REJECTED'} />
                  </div>
                </div>
              )}

              <div className="space-y-3.5">
                {run.tasks.map((t) => (
                  <div key={t.spec.task_id} className="panel p-5 space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-xs text-[#0052A3] font-bold">{t.spec.task_id}</span>
                        <StatusBadge value={t.spec.complexity} />
                        <span className="px-2 py-0.5 rounded-md bg-slate-100 border border-slate-200 font-mono text-[11px] text-slate-700">
                          {t.spec.feature_category}
                        </span>
                      </div>
                      <StatusBadge value={t.final_status === 'PASS' ? 'APPROVED' : t.final_status} />
                    </div>
                    <h4 className="text-base font-semibold text-slate-900">{t.spec.title}</h4>
                    <p className="text-xs text-slate-600 leading-relaxed">{t.spec.problem_statement}</p>
                    <div className="text-xs font-mono text-slate-500 pt-1">
                      Affected API: <span className="text-[#0052A3] font-medium">{t.spec.affected_api}</span> · Diversity Dimension:{' '}
                      <span className="text-emerald-700 font-medium">{t.spec.diversity_dimension}</span>
                    </div>
                    <ul className="text-xs text-slate-600 list-disc pl-5 space-y-1">
                      {t.spec.acceptance_criteria.slice(0, 4).map((ac, i) => (
                        <li key={i}>{ac}</li>
                      ))}
                    </ul>
                  </div>
                ))}
              </div>
            </>
          )}
        </div>
      )}

      {/* SCREEN 4: REFERENCE IMPLEMENTATION & INDEPENDENT TESTS */}
      {screen === 't1_ref_impl' && (
        <div className="space-y-5">
          {!activeTask ? (
            <div className="panel p-10 text-center text-sm text-slate-500">No tasks available.</div>
          ) : (
            <>
              <div className="panel p-3.5 flex flex-wrap items-center gap-2">
                {run!.tasks.map((t) => (
                  <button
                    key={t.spec.task_id}
                    onClick={() => setSelectedTaskId(t.spec.task_id)}
                    className={`px-3 py-1.5 rounded-lg text-xs font-mono transition-colors ${
                      activeTask.spec.task_id === t.spec.task_id
                        ? 'bg-[#0066CC] text-white font-semibold'
                        : 'bg-slate-100 text-slate-700 hover:bg-slate-200/80'
                    }`}
                  >
                    {t.spec.task_id} · {t.spec.slug}
                  </button>
                ))}
              </div>

              <div className="panel p-5 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
                    <Code2 className="w-4 h-4 text-[#0066CC]" />
                    Agent 4 Reference Patch — {activeTask.spec.task_id}
                  </h3>
                  <span className="px-2 py-0.5 rounded-md bg-emerald-50 border border-emerald-200 text-xs font-mono font-semibold text-emerald-700">
                    git apply --check = {String(activeTask.reference_patch.patch_verified_clean_apply).toUpperCase()}
                  </span>
                </div>
                <p className="text-xs text-slate-600 leading-relaxed">{activeTask.reference_patch.explanation}</p>
                <DiffViewer diff={activeTask.reference_patch.patch_diff} />
              </div>

              <div className="panel p-5 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-sm font-semibold text-slate-900">
                    Agent 5 Blinded Independent Feature Tests ({activeTask.test_bundle.total_feature_tests} tests)
                  </h3>
                  <span className="px-2 py-0.5 rounded-md bg-emerald-50 border border-emerald-200 text-xs font-mono font-semibold text-emerald-700">
                    BLINDED_FROM_PATCH = {String(activeTask.test_bundle.blinded_from_reference_patch).toUpperCase()}
                  </span>
                </div>
                <div className="text-xs font-mono text-slate-500">
                  pass_to_pass regression suites: {activeTask.test_bundle.pass_to_pass_targets.join(', ')}
                </div>
                {Object.entries(activeTask.test_bundle.feature_test_files).map(([fname, code]) => (
                  <pre
                    key={fname}
                    className="p-4 rounded-lg bg-[#F8FAFC] border border-slate-200 text-xs font-mono text-slate-800 overflow-x-auto max-h-80"
                  >
                    {code}
                  </pre>
                ))}
              </div>
            </>
          )}
        </div>
      )}

      {/* SCREEN 5: HARBOR 0.25.x DOCKER VALIDATION */}
      {screen === 't1_harbor_val' && (
        <div className="space-y-5">
          {!run ? (
            <div className="panel p-10 text-center text-sm text-slate-500">No Harbor validation run recorded yet.</div>
          ) : (
            <div className="space-y-4">
              {run.tasks.map((t) => {
                const hv = t.harbor_validation;
                const mut = t.mutation_test;
                return (
                  <div key={t.spec.task_id} className="panel p-5 space-y-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <div className="flex items-center gap-2">
                          <Container className="w-4 h-4 text-[#0066CC]" />
                          <span className="font-mono text-sm font-bold text-slate-900">{t.spec.task_id}</span>
                          <span className="text-sm font-medium text-slate-700">— {t.spec.title}</span>
                        </div>
                        <div className="text-xs font-mono text-slate-500 mt-1">
                          Harbor {t.harbor_package.harbor_version} · base_commit={t.harbor_package.base_commit}
                        </div>
                      </div>
                      <div className="flex items-center gap-2">
                        <StatusBadge value={t.final_status === 'PASS' ? 'APPROVED' : t.final_status} />
                        <button
                          onClick={() => handleRevalidateTask(t.spec.task_id)}
                          disabled={busy !== null}
                          className="btn-secondary py-1.5 px-3 text-xs"
                        >
                          <RefreshCw className={`w-3 h-3 ${busy === `val_${t.spec.task_id}` ? 'animate-spin' : ''}`} />
                          Re-run Harbor
                        </button>
                      </div>
                    </div>

                    {hv && (
                      <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs font-mono">
                        <div className="p-3.5 rounded-lg bg-slate-50 border border-slate-200 space-y-1">
                          <div className="text-slate-500 uppercase text-[10px] font-sans font-semibold tracking-wider">
                            Validation A — NOP (Baseline)
                          </div>
                          <div className="text-lg font-bold text-slate-900 tabular-nums">
                            Reward:{' '}
                            <span className={hv.nop.reward === 0 ? 'text-emerald-700' : 'text-rose-700'}>
                              {String(hv.nop.reward)}
                            </span>
                          </div>
                          <div className="text-slate-600">
                            Feature: {hv.nop.feature_passed_count}P / {hv.nop.feature_failed_count}F · Reg:{' '}
                            {hv.nop.regression_passed_count}P / {hv.nop.regression_failed_count}F
                          </div>
                          <div className="text-slate-400">{(hv.nop.duration_ms / 1000).toFixed(1)}s</div>
                        </div>

                        <div className="p-3.5 rounded-lg bg-slate-50 border border-slate-200 space-y-1">
                          <div className="text-slate-500 uppercase text-[10px] font-sans font-semibold tracking-wider">
                            Validation B — Oracle (Ref Patch)
                          </div>
                          <div className="text-lg font-bold text-slate-900 tabular-nums">
                            Reward:{' '}
                            <span className={hv.oracle.reward === 1 ? 'text-emerald-700' : 'text-rose-700'}>
                              {String(hv.oracle.reward)}
                            </span>
                          </div>
                          <div className="text-slate-600">
                            Feature: {hv.oracle.feature_passed_count}P / {hv.oracle.feature_failed_count}F · Reg:{' '}
                            {hv.oracle.regression_passed_count}P / {hv.oracle.regression_failed_count}F
                          </div>
                          <div className="text-slate-400">{(hv.oracle.duration_ms / 1000).toFixed(1)}s</div>
                        </div>

                        <div className="p-3.5 rounded-lg bg-slate-50 border border-slate-200 space-y-1">
                          <div className="text-slate-500 uppercase text-[10px] font-sans font-semibold tracking-wider">
                            Docker Mutation Test
                          </div>
                          <div className="text-lg font-bold">
                            {mut?.feature_tests_caught_mutation ? (
                              <span className="text-emerald-700">FAULT CAUGHT</span>
                            ) : (
                              <span className="text-amber-700">{mut ? 'MISSED' : 'NOT RUN'}</span>
                            )}
                          </div>
                          <div className="text-slate-600 font-sans text-[11px] leading-snug">
                            {mut?.mutation_description || '—'}
                          </div>
                        </div>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}

      {/* SCREEN 6: FINAL SUBMISSION & PACKAGE BROWSER */}
      {screen === 't1_submission' && (
        <div className="space-y-6">
          {!run ? (
            <div className="panel p-10 text-center text-sm text-slate-500">No final Track 1 submission generated yet.</div>
          ) : (
            <>
              <div className="panel p-5 border-l-[4px] border-l-emerald-600 flex flex-wrap items-center justify-between gap-4">
                <div>
                  <h3 className="text-base font-semibold text-slate-900 flex items-center gap-2">
                    <Award className="w-5 h-5 text-emerald-600" />
                    Track 1 Final Submission Package — {run.repo_key} @ {run.base_commit.slice(0, 12)}
                  </h3>
                  <p className="text-xs font-mono text-slate-500 mt-1">
                    Packages Dir: {run.packages_root} · Evidence Dir: {run.evidence_root}
                  </p>
                </div>
                <div className="flex items-center gap-2 font-mono text-xs font-semibold">
                  {run.all_five_passed ? (
                    <span className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-50 text-emerald-800 border border-emerald-200">
                      <CheckCircle2 className="w-4 h-4 text-emerald-600" /> 5 / 5 HARBOR PACKAGES VERIFIED
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-amber-50 text-amber-800 border border-amber-200">
                      <XCircle className="w-4 h-4 text-amber-600" /> {run.passed_tasks_count} / 5 VERIFIED
                    </span>
                  )}
                </div>
              </div>

              {/* Interactive Package File Inspector */}
              <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
                <div className="lg:col-span-4 panel p-4 space-y-3">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 flex items-center gap-1.5">
                    <FolderCheck className="w-4 h-4 text-[#0066CC]" />
                    Select Task Package
                  </div>
                  <div className="space-y-1.5">
                    {run.tasks.map((t) => (
                      <button
                        key={t.spec.task_id}
                        onClick={() => setSelectedTaskId(t.spec.task_id)}
                        className={`w-full text-left p-2.5 rounded-lg border text-xs transition-colors ${
                          selectedTaskId === t.spec.task_id
                            ? 'bg-blue-50 border-[#0066CC] text-slate-900'
                            : 'bg-white border-slate-200 text-slate-700 hover:bg-slate-50'
                        }`}
                      >
                        <div className="flex justify-between font-mono font-semibold">
                          <span className="text-[#0052A3]">{t.spec.task_id}</span>
                          <span className="text-emerald-700">{t.final_status}</span>
                        </div>
                        <div className="truncate mt-0.5 text-slate-600">{t.spec.title}</div>
                      </button>
                    ))}
                  </div>

                  <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 pt-3 border-t border-slate-200">
                    Harbor 0.25.x Package Files
                  </div>
                  <div className="space-y-0.5 font-mono text-xs">
                    {Object.keys(packageFiles).map((rel) => (
                      <button
                        key={rel}
                        onClick={() => setActivePkgFile(rel)}
                        className={`w-full text-left px-2.5 py-1.5 rounded-md flex items-center gap-2 transition-colors ${
                          activePkgFile === rel
                            ? 'bg-blue-50 text-[#0052A3] font-semibold'
                            : 'text-slate-600 hover:text-slate-900 hover:bg-slate-100'
                        }`}
                      >
                        <FileCode2 className="w-3.5 h-3.5 shrink-0" />
                        <span className="truncate">{rel}</span>
                      </button>
                    ))}
                  </div>
                </div>

                <div className="lg:col-span-8 panel p-4 space-y-2.5">
                  <div className="flex items-center justify-between border-b border-slate-200 pb-2.5">
                    <span className="font-mono text-xs font-semibold text-[#0052A3]">
                      {selectedTaskId}/{activePkgFile}
                    </span>
                    <span className="font-mono text-[11px] text-slate-500">Harbor {harborVersion}</span>
                  </div>
                  <pre className="p-3.5 rounded-lg bg-[#F8FAFC] border border-slate-200 text-xs font-mono text-slate-800 overflow-auto max-h-[580px] whitespace-pre-wrap">
                    {packageFiles[activePkgFile] || 'Select a file to inspect.'}
                  </pre>
                </div>
              </div>
            </>
          )}
        </div>
      )}
    </div>
  );
};

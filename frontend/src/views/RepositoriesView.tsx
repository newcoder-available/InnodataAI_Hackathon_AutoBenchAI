import React, { useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Code2,
  FolderGit2,
  GitBranch,
  Package,
  RefreshCw,
  Sparkles,
  Upload,
} from 'lucide-react';
import { api } from '../api/client';
import type { RepositoryItem } from '../types/api';
import { StatusBadge } from '../components/StatusBadge';

interface Props {
  mode: 'onboarding' | 'analysis';
  repos: RepositoryItem[];
  selectedRepoId: string | null;
  onSelectRepo: (id: string) => void;
  onRefresh: () => Promise<void>;
  onNavigate: (tab: string) => void;
}

export const RepositoriesView: React.FC<Props> = ({
  mode,
  repos,
  selectedRepoId,
  onSelectRepo,
  onRefresh,
  onNavigate,
}) => {
  const [url, setUrl] = useState('');
  const [branch, setBranch] = useState('');
  const [commitSha, setCommitSha] = useState('');
  const [targetLang, setTargetLang] = useState('python');
  const [archiveFile, setArchiveFile] = useState<File | null>(null);
  const [archiveName, setArchiveName] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const selectedRepo = repos.find((r) => r.id === selectedRepoId) || repos[0] || null;
  const intel = selectedRepo?.latest_snapshot?.intelligence_report;

  const handleUrlSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const repo = await api.onboardRepositoryUrl({
        url,
        target_language: targetLang,
        branch: branch || undefined,
        commit_sha: commitSha || undefined,
        auto_analyze: true,
      });
      setUrl('');
      setBranch('');
      setCommitSha('');
      await onRefresh();
      onSelectRepo(repo.id);
      setNotice(`Repository "${repo.name}" onboarded and analyzed at commit ${repo.latest_snapshot?.commit_sha.slice(0, 12)}.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Onboarding failed');
    } finally {
      setBusy(false);
    }
  };

  const handleDemoOnboard = async () => {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const repo = await api.onboardRepositoryUrl({
        url: 'demo://orderflow',
        target_language: 'python',
        auto_analyze: true,
      });
      await onRefresh();
      onSelectRepo(repo.id);
      setNotice(`Bundled OrderFlow demo repository onboarded at baseline commit ${repo.latest_snapshot?.commit_sha.slice(0, 12)}.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Demo onboarding failed');
    } finally {
      setBusy(false);
    }
  };

  const handleArchiveSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!archiveFile) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const repo = await api.uploadRepositoryArchive(archiveFile, archiveName, targetLang, branch || 'main');
      setArchiveFile(null);
      setArchiveName('');
      await onRefresh();
      onSelectRepo(repo.id);
      setNotice(`Archive "${repo.name}" extracted safely and analyzed.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Archive upload failed');
    } finally {
      setBusy(false);
    }
  };

  const handleReanalyze = async (id: string) => {
    setBusy(true);
    setError(null);
    try {
      await api.analyzeRepository(id);
      await onRefresh();
      setNotice('Agent 1 (Repository Intelligence) re-analysis completed.');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Analysis failed');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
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

      {mode === 'onboarding' && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* GitHub URL Form */}
          <form onSubmit={handleUrlSubmit} className="panel p-5 space-y-4">
            <div className="flex items-center gap-2 text-slate-900 font-semibold text-sm">
              <FolderGit2 className="w-4 h-4 text-[#0066CC]" />
              Onboard via GitHub URL
            </div>
            <div className="space-y-3">
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">HTTPS Git Repository URL</label>
                <input
                  required
                  value={url}
                  onChange={(e) => setUrl(e.target.value)}
                  placeholder="https://github.com/org/repository.git"
                  className="input-field"
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-slate-600 mb-1">Target Language</label>
                  <select value={targetLang} onChange={(e) => setTargetLang(e.target.value)} className="input-field">
                    <option value="python">Python</option>
                    <option value="typescript">TypeScript</option>
                    <option value="javascript">JavaScript</option>
                    <option value="go">Go</option>
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-600 mb-1">Branch (optional)</label>
                  <input value={branch} onChange={(e) => setBranch(e.target.value)} placeholder="main" className="input-field" />
                </div>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">Pin Commit SHA (optional)</label>
                <input value={commitSha} onChange={(e) => setCommitSha(e.target.value)} placeholder="40-char SHA" className="input-field font-mono" />
              </div>
            </div>
            <button type="submit" disabled={busy} className="btn-primary w-full">
              {busy ? 'Cloning & Analyzing...' : 'Clone & Analyze Repository'}
            </button>
          </form>

          {/* ZIP Upload Form */}
          <form onSubmit={handleArchiveSubmit} className="panel p-5 space-y-4">
            <div className="flex items-center gap-2 text-slate-900 font-semibold text-sm">
              <Upload className="w-4 h-4 text-[#0066CC]" />
              Upload Repository Archive (.zip)
            </div>
            <p className="text-xs text-slate-600 leading-relaxed">
              Protected against zip-slip path traversal, symlink escape, and zip bombs. Automatically pinned to an immutable baseline Git commit.
            </p>
            <div className="space-y-3">
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">Repository Name</label>
                <input
                  value={archiveName}
                  onChange={(e) => setArchiveName(e.target.value)}
                  placeholder="my-service"
                  className="input-field"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">ZIP File (max 25 MB)</label>
                <input
                  type="file"
                  accept=".zip"
                  onChange={(e) => setArchiveFile(e.target.files?.[0] || null)}
                  className="block w-full text-xs text-slate-600 file:mr-3 file:py-2 file:px-3 file:rounded-lg file:border file:border-slate-300 file:bg-white file:text-slate-700 hover:file:bg-slate-50"
                />
              </div>
            </div>
            <button type="submit" disabled={busy || !archiveFile} className="btn-secondary w-full">
              {busy ? 'Extracting & Analyzing...' : 'Upload & Analyze Archive'}
            </button>
          </form>

          {/* 1-Click Demo Repo Card */}
          <div className="panel p-5 flex flex-col justify-between border-t-[3px] border-t-[#0066CC]">
            <div className="space-y-2.5">
              <div className="flex items-center gap-2 text-[#0052A3] font-semibold text-sm">
                <Sparkles className="w-4 h-4" />
                Deterministic Demo Repository
              </div>
              <p className="text-xs text-slate-600 leading-relaxed">
                Onboard <span className="font-mono font-semibold text-slate-900">OrderFlow</span> — a realistic Python e-commerce inventory, pricing, and order fulfillment codebase with 6 existing pytest regression tests and a documented README discrepancy.
              </p>
              <ul className="text-xs text-slate-500 space-y-1 font-mono bg-slate-50 p-3 rounded-lg border border-slate-200/80">
                <li>• orderflow/models.py</li>
                <li>• orderflow/inventory.py</li>
                <li>• orderflow/pricing.py</li>
                <li>• orderflow/service.py</li>
                <li>• tests/test_orderflow.py</li>
              </ul>
            </div>
            <button onClick={handleDemoOnboard} disabled={busy} className="btn-primary w-full mt-4">
              {busy ? 'Onboarding...' : 'Onboard OrderFlow Demo Repo'}
            </button>
          </div>
        </div>
      )}

      {/* Repository Explorer Table */}
      <div className="panel overflow-hidden">
        <div className="px-5 py-3.5 border-b border-slate-200 bg-slate-50/60 flex items-center justify-between">
          <h3 className="text-sm font-semibold text-slate-900">Onboarded Repositories ({repos.length})</h3>
          <span className="text-xs text-slate-500">Click a repository to inspect AST intelligence</span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-slate-500 uppercase font-mono border-b border-slate-200">
              <tr>
                <th className="px-4 py-3 font-semibold">Repository</th>
                <th className="px-4 py-3 font-semibold">Branch / Commit</th>
                <th className="px-4 py-3 font-semibold">Language / Framework</th>
                <th className="px-4 py-3 font-semibold">Baseline Tests</th>
                <th className="px-4 py-3 font-semibold">Coverage Est.</th>
                <th className="px-4 py-3 font-semibold">Status</th>
                <th className="px-4 py-3 font-semibold text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {repos.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-4 py-8 text-center text-slate-500">
                    No repositories onboarded yet.
                  </td>
                </tr>
              ) : (
                repos.map((r) => {
                  const snap = r.latest_snapshot;
                  const active = selectedRepo?.id === r.id;
                  return (
                    <tr
                      key={r.id}
                      onClick={() => onSelectRepo(r.id)}
                      className={`cursor-pointer transition-colors ${
                        active ? 'bg-blue-50/60' : 'hover:bg-slate-50/80'
                      }`}
                    >
                      <td className="px-4 py-3 font-medium text-slate-900">
                        <div>{r.name}</div>
                        <div className="text-[11px] font-mono text-slate-500">{r.source_type}</div>
                      </td>
                      <td className="px-4 py-3 font-mono text-slate-700">
                        <div className="flex items-center gap-1">
                          <GitBranch className="w-3 h-3 text-slate-400" />
                          {snap?.branch || r.default_branch}
                        </div>
                        <div className="text-[11px] text-[#0052A3] font-medium">{snap?.commit_sha.slice(0, 12) || '—'}</div>
                      </td>
                      <td className="px-4 py-3 text-slate-700">
                        <div>{r.detected_language || r.target_language}</div>
                        <div className="text-[11px] text-slate-500">{r.detected_framework || '—'}</div>
                      </td>
                      <td className="px-4 py-3 font-mono">
                        {snap ? (
                          <span className={snap.baseline_tests_passed ? 'text-emerald-700 font-semibold' : 'text-slate-600'}>
                            {snap.existing_test_count} tests ({snap.baseline_tests_passed ? 'PASS' : 'N/A'})
                          </span>
                        ) : (
                          '—'
                        )}
                      </td>
                      <td className="px-4 py-3 font-mono text-slate-700">
                        {snap?.test_coverage_estimate != null ? `${snap.test_coverage_estimate}%` : '—'}
                      </td>
                      <td className="px-4 py-3">
                        <StatusBadge value={r.status} />
                      </td>
                      <td className="px-4 py-3 text-right space-x-2" onClick={(e) => e.stopPropagation()}>
                        <button
                          onClick={() => handleReanalyze(r.id)}
                          disabled={busy}
                          className="btn-secondary py-1 px-2.5 text-xs"
                        >
                          <RefreshCw className="w-3 h-3" />
                          Analyze
                        </button>
                        <button
                          onClick={() => {
                            onSelectRepo(r.id);
                            onNavigate('workspace');
                          }}
                          className="btn-primary py-1 px-2.5 text-xs"
                        >
                          Generate Tasks
                        </button>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Repository Intelligence Deep Dive */}
      {selectedRepo && intel && (
        <div className="space-y-4">
          <div className="panel p-5 space-y-3 border-l-[3px] border-l-[#0066CC]">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-base font-semibold text-slate-900">
                  Agent 1 Intelligence Report — {selectedRepo.name}
                </h3>
                <p className="text-xs font-mono text-slate-500">
                  Pinned Baseline SHA: {intel.baseline_commit_sha} · {intel.primary_language} / {intel.framework}
                </p>
              </div>
              <button onClick={() => onNavigate('workspace')} className="btn-primary text-xs">
                Launch Task Factory →
              </button>
            </div>
            <p className="text-sm text-slate-600 leading-relaxed">{intel.architecture_summary}</p>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            {/* AST Module Map */}
            <div className="panel p-5 space-y-3">
              <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
                <Code2 className="w-4 h-4 text-[#0066CC]" />
                AST Module Map ({intel.modules?.length || 0} Python modules)
              </div>
              <div className="space-y-2 max-h-80 overflow-y-auto pr-1">
                {(intel.modules || []).map((m) => (
                  <div key={m.path} className="p-3 rounded-lg bg-slate-50 border border-slate-200/80">
                    <div className="flex items-center justify-between text-xs font-mono">
                      <span className="text-[#0052A3] font-semibold">{m.path}</span>
                      <span className="text-slate-500">
                        {m.loc} LOC {m.is_test ? '· TEST' : ''}
                      </span>
                    </div>
                    <div className="mt-1.5 flex flex-wrap gap-1.5">
                      {m.symbols.slice(0, 10).map((s) => (
                        <span
                          key={s.name}
                          className="px-1.5 py-0.5 rounded bg-white border border-slate-200 text-[11px] font-mono text-slate-700"
                        >
                          {s.name}
                        </span>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            </div>

            {/* README Verification & Task Opportunities */}
            <div className="space-y-4">
              <div className="panel p-5 space-y-3">
                <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
                  <AlertTriangle className="w-4 h-4 text-amber-600" />
                  README-vs-Code Verification
                </div>
                {intel.readme_verification?.discrepancies?.length > 0 ? (
                  <ul className="space-y-1.5 text-xs text-amber-900 bg-amber-50 border border-amber-200 p-3 rounded-lg">
                    {intel.readme_verification.discrepancies.map((d, i) => (
                      <li key={i}>• {d}</li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-xs text-emerald-700 font-medium">All inspected README claims matched code symbols.</p>
                )}
                {intel.readme_verification?.verified_against_code?.length > 0 && (
                  <div className="text-xs text-slate-600 space-y-1">
                    <div className="font-semibold text-slate-800">Verified Capabilities:</div>
                    {intel.readme_verification.verified_against_code.slice(0, 4).map((v, i) => (
                      <div key={i} className="text-emerald-700">✓ {v}</div>
                    ))}
                  </div>
                )}
              </div>

              <div className="panel p-5 space-y-2.5">
                <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
                  <Package className="w-4 h-4 text-[#0066CC]" />
                  Discovered Task Opportunities
                </div>
                <ul className="space-y-1.5 text-xs text-slate-700">
                  {(intel.task_opportunities || []).map((opp, i) => (
                    <li key={i} className="p-2.5 rounded-lg bg-slate-50 border border-slate-200/80">
                      {opp}
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

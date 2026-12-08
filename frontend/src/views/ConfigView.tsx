import React, { useEffect, useState } from 'react';
import { Save, ShieldAlert, ShieldCheck, Sliders, Users } from 'lucide-react';
import { api, getTeamId, setTeamId } from '../api/client';
import type { SystemConfig } from '../types/api';

interface ConfigViewProps {
  config: SystemConfig | null;
  onRefresh: () => Promise<void>;
}

export const ConfigView: React.FC<ConfigViewProps> = ({ config, onRefresh }) => {
  const [team, setTeam] = useState(getTeamId());
  const [minOverall, setMinOverall] = useState(70);
  const [minClarity, setMinClarity] = useState(60);
  const [minDiversity, setMinDiversity] = useState(55);
  const [maxDupSim, setMaxDupSim] = useState(0.78);
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);

  useEffect(() => {
    if (config) {
      setMinOverall(config.scoring_policy.min_overall_score);
      setMinClarity(config.scoring_policy.min_clarity_score);
      setMinDiversity(config.scoring_policy.min_diversity_score);
      setMaxDupSim(config.scoring_policy.max_duplicate_similarity);
    }
  }, [config]);

  const handleSavePolicy = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setMsg(null);
    try {
      await api.updateScoringPolicy({
        min_overall_score: minOverall,
        min_clarity_score: minClarity,
        min_diversity_score: minDiversity,
        max_duplicate_similarity: maxDupSim,
      });
      await onRefresh();
      setMsg('Quality scoring policy updated.');
    } catch (err) {
      setMsg((err as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const handleSwitchTeam = async (e: React.FormEvent) => {
    e.preventDefault();
    setTeamId(team);
    await onRefresh();
    setMsg(`Switched active tenant workspace to X-Team-ID='${getTeamId()}'.`);
  };

  if (!config) {
    return <div className="panel p-10 text-center text-sm text-slate-500">Loading configuration...</div>;
  }

  return (
    <div className="space-y-6">
      {msg && (
        <div className="p-3.5 rounded-lg bg-blue-50 border border-blue-200 text-[#0052A3] text-xs font-medium">
          {msg}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Runtime & Sandbox Security Posture */}
        <div className="panel p-5 space-y-4">
          <h3 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
            {config.sandbox.is_fully_isolated ? (
              <ShieldCheck className="w-4 h-4 text-emerald-600" />
            ) : (
              <ShieldAlert className="w-4 h-4 text-amber-600" />
            )}
            Execution Sandbox &amp; LLM Posture
          </h3>
          <dl className="grid grid-cols-2 gap-3 text-xs">
            <div className="p-3 rounded-lg bg-slate-50 border border-slate-200/80">
              <dt className="text-slate-500 font-medium">LLM Provider</dt>
              <dd className="font-mono font-semibold text-slate-900 mt-1">{config.llm.provider}</dd>
            </div>
            <div className="p-3 rounded-lg bg-slate-50 border border-slate-200/80">
              <dt className="text-slate-500 font-medium">Model</dt>
              <dd className="font-mono font-semibold text-slate-900 mt-1">
                {config.llm.is_local_dev_mode ? 'local_dev (deterministic)' : config.llm.model}
              </dd>
            </div>
            <div className="p-3 rounded-lg bg-slate-50 border border-slate-200/80">
              <dt className="text-slate-500 font-medium">Effective Sandbox</dt>
              <dd className="font-mono font-semibold text-slate-900 mt-1">{config.sandbox.effective_backend}</dd>
            </div>
            <div className="p-3 rounded-lg bg-slate-50 border border-slate-200/80">
              <dt className="text-slate-500 font-medium">Docker Resource Limits</dt>
              <dd className="font-mono font-semibold text-slate-900 mt-1">
                {config.sandbox.cpu_limit} CPU · {config.sandbox.memory_limit} · {config.sandbox.timeout_seconds}s
              </dd>
            </div>
            <div className="p-3 rounded-lg bg-slate-50 border border-slate-200/80">
              <dt className="text-slate-500 font-medium">Network Isolation</dt>
              <dd className="font-mono font-semibold text-emerald-700 mt-1">
                {config.sandbox.network_disabled ? '--network=none' : 'enabled'}
              </dd>
            </div>
            <div className="p-3 rounded-lg bg-slate-50 border border-slate-200/80">
              <dt className="text-slate-500 font-medium">Docker Daemon Reachable</dt>
              <dd className="font-mono font-semibold text-slate-900 mt-1">{String(config.sandbox.docker_daemon_available)}</dd>
            </div>
          </dl>

          <div className="p-3.5 rounded-lg bg-amber-50 border border-amber-200 space-y-1.5">
            <p className="text-xs font-semibold text-amber-900">Documented Security Limitations</p>
            {config.security_limitations.map((lim, i) => (
              <p key={i} className="text-xs text-amber-800">
                • {lim}
              </p>
            ))}
          </div>
        </div>

        {/* Scoring Policy & Tenant Isolation */}
        <div className="space-y-6">
          <form onSubmit={handleSavePolicy} className="panel p-5 space-y-4">
            <h3 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
              <Sliders className="w-4 h-4 text-[#0066CC]" />
              Configurable Quality Gate Policy ({config.scoring_policy.policy_version})
            </h3>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">Min Overall Score</label>
                <input
                  type="number"
                  step="1"
                  value={minOverall}
                  onChange={(e) => setMinOverall(Number(e.target.value))}
                  className="input-field font-mono"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">Min Clarity Score</label>
                <input
                  type="number"
                  step="1"
                  value={minClarity}
                  onChange={(e) => setMinClarity(Number(e.target.value))}
                  className="input-field font-mono"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">Min Diversity Score</label>
                <input
                  type="number"
                  step="1"
                  value={minDiversity}
                  onChange={(e) => setMinDiversity(Number(e.target.value))}
                  className="input-field font-mono"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">Max Duplicate Similarity (0-1)</label>
                <input
                  type="number"
                  step="0.02"
                  min="0.1"
                  max="1"
                  value={maxDupSim}
                  onChange={(e) => setMaxDupSim(Number(e.target.value))}
                  className="input-field font-mono"
                />
              </div>
            </div>
            <button type="submit" disabled={saving} className="btn-primary">
              <Save className="w-4 h-4" />
              {saving ? 'Saving...' : 'Save Quality Gate Thresholds'}
            </button>
          </form>

          <form onSubmit={handleSwitchTeam} className="panel p-5 space-y-3">
            <h3 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
              <Users className="w-4 h-4 text-[#0066CC]" />
              Team / Tenant Isolation Scope (<code className="font-mono text-xs text-slate-700">X-Team-ID</code>)
            </h3>
            <p className="text-xs text-slate-600 leading-relaxed">
              Repositories, tasks, workflows, and downloadable packages are strictly scoped by team ID so one
              team&apos;s artifacts are never exposed to another.
            </p>
            <div className="flex gap-2">
              <input
                type="text"
                value={team}
                onChange={(e) => setTeam(e.target.value)}
                className="input-field font-mono"
                placeholder="default"
              />
              <button type="submit" className="btn-secondary shrink-0">
                Switch Team
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
};

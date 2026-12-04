import React from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  PolarAngleAxis,
  PolarGrid,
  Radar,
  RadarChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import type { AnalyticsOverview } from '../types/api';

interface Props {
  analytics: AnalyticsOverview | null;
}

const PIE_COLORS = ['#10b981', '#f43f5e'];
const COMP_COLORS = ['#38bdf8', '#f59e0b', '#d946ef'];

export const AnalyticsView: React.FC<Props> = ({ analytics }) => {
  if (!analytics) {
    return <div className="panel p-12 text-center text-slate-400">Loading real-time backend analytics...</div>;
  }

  const valPie = [
    { name: 'Passed', value: analytics.validation_breakdown.passed },
    { name: 'Failed', value: analytics.validation_breakdown.failed },
  ];

  const radarData = Object.entries(analytics.average_dimension_scores).map(([dim, score]) => ({
    dimension: dim.replace(/_/g, ' '),
    score,
  }));

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Quality Score Distribution */}
        <div className="panel p-5">
          <h3 className="text-sm font-semibold text-white mb-4">Task Quality Score Distribution</h3>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={analytics.quality_distribution}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1f2937" />
                <XAxis dataKey="bucket" stroke="#94a3b8" fontSize={12} />
                <YAxis stroke="#94a3b8" fontSize={12} allowDecimals={false} />
                <Tooltip contentStyle={{ backgroundColor: '#0f172a', borderColor: '#334155', fontSize: 12 }} />
                <Bar dataKey="count" fill="#6366f1" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* 7-Dimension Average Radar */}
        <div className="panel p-5">
          <h3 className="text-sm font-semibold text-white mb-4">Average 7-Dimension Quality Profile</h3>
          {radarData.length === 0 ? (
            <div className="h-64 flex items-center justify-center text-sm text-slate-500">
              Generate tasks to populate dimension metrics.
            </div>
          ) : (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <RadarChart data={radarData}>
                  <PolarGrid stroke="#1f2937" />
                  <PolarAngleAxis dataKey="dimension" stroke="#94a3b8" fontSize={11} />
                  <Radar dataKey="score" stroke="#818cf8" fill="#6366f1" fillOpacity={0.35} />
                  <Tooltip contentStyle={{ backgroundColor: '#0f172a', borderColor: '#334155', fontSize: 12 }} />
                </RadarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        {/* Validation Pass/Fail Breakdown */}
        <div className="panel p-5">
          <h3 className="text-sm font-semibold text-white mb-4">Independent Validation Pass vs. Fail</h3>
          <div className="h-64 flex items-center justify-center">
            {valPie[0].value + valPie[1].value === 0 ? (
              <div className="text-sm text-slate-500">No validations executed yet.</div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie data={valPie} dataKey="value" nameKey="name" innerRadius={55} outerRadius={85} paddingAngle={4}>
                    {valPie.map((_, idx) => (
                      <Cell key={idx} fill={PIE_COLORS[idx]} />
                    ))}
                  </Pie>
                  <Tooltip contentStyle={{ backgroundColor: '#0f172a', borderColor: '#334155', fontSize: 12 }} />
                </PieChart>
              </ResponsiveContainer>
            )}
          </div>
          <div className="flex justify-center gap-6 text-xs font-mono">
            <span className="text-emerald-300">Passed: {analytics.validation_breakdown.passed}</span>
            <span className="text-rose-300">Failed: {analytics.validation_breakdown.failed}</span>
            <span className="text-amber-300">Duplicates Flagged: {analytics.kpis.duplicates_detected}</span>
          </div>
        </div>

        {/* Complexity Distribution */}
        <div className="panel p-5">
          <h3 className="text-sm font-semibold text-white mb-4">Task Complexity Diversity</h3>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={analytics.complexity_distribution}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1f2937" />
                <XAxis dataKey="complexity" stroke="#94a3b8" fontSize={12} />
                <YAxis stroke="#94a3b8" fontSize={12} allowDecimals={false} />
                <Tooltip contentStyle={{ backgroundColor: '#0f172a', borderColor: '#334155', fontSize: 12 }} />
                <Bar dataKey="count" radius={[6, 6, 0, 0]}>
                  {analytics.complexity_distribution.map((_, i) => (
                    <Cell key={i} fill={COMP_COLORS[i % COMP_COLORS.length]} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Agent Performance Table */}
      <div className="panel overflow-hidden">
        <div className="px-5 py-3.5 border-b border-slate-800">
          <h3 className="text-sm font-semibold text-white">Multi-Agent Execution Telemetry</h3>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs font-mono">
            <thead className="bg-slate-950 text-slate-400 uppercase">
              <tr>
                <th className="px-4 py-3">Agent Name</th>
                <th className="px-4 py-3">Runs</th>
                <th className="px-4 py-3">Succeeded</th>
                <th className="px-4 py-3">Failed</th>
                <th className="px-4 py-3">Success Rate</th>
                <th className="px-4 py-3">Avg Latency</th>
                <th className="px-4 py-3">Retries</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/80">
              {analytics.agent_performance.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-4 py-8 text-center text-slate-500">
                    No agent telemetry collected yet.
                  </td>
                </tr>
              ) : (
                analytics.agent_performance.map((a) => (
                  <tr key={a.agent_name} className="hover:bg-slate-900/50">
                    <td className="px-4 py-3 text-indigo-300">{a.agent_name}</td>
                    <td className="px-4 py-3 text-slate-200">{a.runs}</td>
                    <td className="px-4 py-3 text-emerald-300">{a.succeeded}</td>
                    <td className="px-4 py-3 text-rose-300">{a.failed}</td>
                    <td className="px-4 py-3 text-slate-200">{a.success_rate}%</td>
                    <td className="px-4 py-3 text-slate-300">{a.avg_duration_ms}ms</td>
                    <td className="px-4 py-3 text-amber-300">{a.retries}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};

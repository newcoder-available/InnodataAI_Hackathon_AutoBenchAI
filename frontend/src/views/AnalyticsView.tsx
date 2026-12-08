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

const PIE_COLORS = ['#059669', '#E11D48'];
const COMP_COLORS = ['#0066CC', '#D97706', '#0F766E'];

const TOOLTIP_STYLE = {
  backgroundColor: '#FFFFFF',
  borderColor: '#CBD5E1',
  borderRadius: '8px',
  color: '#0F172A',
  fontSize: '12px',
  boxShadow: '0 4px 12px rgba(15, 23, 42, 0.08)',
};

export const AnalyticsView: React.FC<Props> = ({ analytics }) => {
  if (!analytics) {
    return <div className="panel p-12 text-center text-sm text-slate-500">Loading real-time backend analytics...</div>;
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
          <h3 className="text-sm font-semibold text-slate-900 mb-4">Task Quality Score Distribution</h3>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={analytics.quality_distribution}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="bucket" stroke="#64748B" fontSize={12} />
                <YAxis stroke="#64748B" fontSize={12} allowDecimals={false} />
                <Tooltip contentStyle={TOOLTIP_STYLE} />
                <Bar dataKey="count" fill="#0066CC" radius={[5, 5, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* 7-Dimension Average Radar */}
        <div className="panel p-5">
          <h3 className="text-sm font-semibold text-slate-900 mb-4">Average 7-Dimension Quality Profile</h3>
          {radarData.length === 0 ? (
            <div className="h-64 flex items-center justify-center text-sm text-slate-500">
              Generate tasks to populate dimension metrics.
            </div>
          ) : (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <RadarChart data={radarData}>
                  <PolarGrid stroke="#E2E8F0" />
                  <PolarAngleAxis dataKey="dimension" stroke="#475569" fontSize={11} />
                  <Radar dataKey="score" stroke="#0066CC" fill="#0066CC" fillOpacity={0.2} />
                  <Tooltip contentStyle={TOOLTIP_STYLE} />
                </RadarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        {/* Validation Pass/Fail Breakdown */}
        <div className="panel p-5">
          <h3 className="text-sm font-semibold text-slate-900 mb-4">Independent Validation Pass vs. Fail</h3>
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
                  <Tooltip contentStyle={TOOLTIP_STYLE} />
                </PieChart>
              </ResponsiveContainer>
            )}
          </div>
          <div className="flex justify-center gap-6 text-xs font-mono pt-2 border-t border-slate-100">
            <span className="text-emerald-700 font-semibold">Passed: {analytics.validation_breakdown.passed}</span>
            <span className="text-rose-700 font-semibold">Failed: {analytics.validation_breakdown.failed}</span>
            <span className="text-amber-700 font-semibold">Duplicates Flagged: {analytics.kpis.duplicates_detected}</span>
          </div>
        </div>

        {/* Complexity Distribution */}
        <div className="panel p-5">
          <h3 className="text-sm font-semibold text-slate-900 mb-4">Task Complexity Diversity</h3>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={analytics.complexity_distribution}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="complexity" stroke="#64748B" fontSize={12} />
                <YAxis stroke="#64748B" fontSize={12} allowDecimals={false} />
                <Tooltip contentStyle={TOOLTIP_STYLE} />
                <Bar dataKey="count" radius={[5, 5, 0, 0]}>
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
        <div className="px-5 py-3.5 border-b border-slate-200 bg-slate-50/50">
          <h3 className="text-sm font-semibold text-slate-900">Multi-Agent Execution Telemetry</h3>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs font-mono">
            <thead className="bg-slate-50 text-slate-500 uppercase border-b border-slate-200">
              <tr>
                <th className="px-4 py-3 font-semibold">Agent Name</th>
                <th className="px-4 py-3 font-semibold">Runs</th>
                <th className="px-4 py-3 font-semibold">Succeeded</th>
                <th className="px-4 py-3 font-semibold">Failed</th>
                <th className="px-4 py-3 font-semibold">Success Rate</th>
                <th className="px-4 py-3 font-semibold">Avg Latency</th>
                <th className="px-4 py-3 font-semibold">Retries</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {analytics.agent_performance.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-4 py-8 text-center text-slate-500 font-sans">
                    No agent telemetry collected yet.
                  </td>
                </tr>
              ) : (
                analytics.agent_performance.map((a) => (
                  <tr key={a.agent_name} className="hover:bg-slate-50/80">
                    <td className="px-4 py-3 text-[#0052A3] font-semibold">{a.agent_name}</td>
                    <td className="px-4 py-3 text-slate-700 tabular-nums">{a.runs}</td>
                    <td className="px-4 py-3 text-emerald-700 font-semibold tabular-nums">{a.succeeded}</td>
                    <td className="px-4 py-3 text-rose-700 font-semibold tabular-nums">{a.failed}</td>
                    <td className="px-4 py-3 text-slate-800 tabular-nums">{a.success_rate}%</td>
                    <td className="px-4 py-3 text-slate-600 tabular-nums">{a.avg_duration_ms}ms</td>
                    <td className="px-4 py-3 text-amber-700 tabular-nums">{a.retries}</td>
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

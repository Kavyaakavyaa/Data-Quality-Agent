import Link from 'next/link';
import { useRouter } from 'next/router';
import { useQuery } from '@tanstack/react-query';
import ReactECharts from 'echarts-for-react';
import Layout from '@/components/Layout';
import PageHeader from '@/components/PageHeader';
import StepGuide from '@/components/StepGuide';
import ScoreGauge from '@/components/ScoreGauge';
import StatusBadge from '@/components/StatusBadge';
import HelpBox from '@/components/HelpBox';
import { dashboardApi } from '@/lib/api';
import { scoreBandLabels } from '@/lib/labels';

export default function DashboardPage() {
  const router = useRouter();
  const { data, isLoading } = useQuery({ queryKey: ['dashboard'], queryFn: dashboardApi.stats, refetchInterval: 30000 });

  if (isLoading) return <Layout><div className="text-center py-20 text-slate-500">Loading your overview...</div></Layout>;

  const score = data?.overall_score || 0;
  const bandHint = data?.score_band ? scoreBandLabels[data.score_band] || data.score_band : 'Run a scan to get your first score';

  const trendOption = {
    tooltip: { trigger: 'axis' },
    xAxis: { type: 'category', data: (data?.score_trend || []).map((d: { date: string }) => new Date(d.date).toLocaleDateString()) },
    yAxis: { type: 'value', min: 0, max: 100, name: 'Score' },
    series: [{ data: (data?.score_trend || []).map((d: { score: number }) => d.score), type: 'line', smooth: true, areaStyle: { opacity: 0.1 }, itemStyle: { color: '#3b82f6' } }],
  };

  const hasRuns = (data?.latest_runs || []).length > 0;

  return (
    <Layout>
      <PageHeader
        title="Overview"
        subtitle="A simple summary of how healthy your data is. Higher scores mean fewer problems."
      />

      <StepGuide currentPath={router.pathname} />

      {!hasRuns && (
        <HelpBox title="Welcome! You haven't run a scan yet." variant="info">
          <strong>Fastest path:</strong>{' '}
          <Link href="/ai-agent" className="underline font-medium">AI Agent</Link> — describe what you want in one sentence.
          <br className="my-1" />
          <strong>Manual path:</strong>{' '}
          <Link href="/connections" className="underline font-medium">connect</Link> →{' '}
          <Link href="/schema-explorer" className="underline font-medium">find tables</Link> →{' '}
          <Link href="/agent-run" className="underline font-medium">run a scan</Link>.
        </HelpBox>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 mb-6 mt-6">
        <div className="card">
          <h2 className="text-lg font-semibold mb-1">Data health score</h2>
          <p className="text-xs text-slate-500 mb-4">0 = many problems, 100 = no problems found</p>
          <ScoreGauge score={score} band={data?.score_band} />
          <p className="text-sm text-slate-600 text-center mt-2">{bandHint}</p>
        </div>
        <div className="card lg:col-span-2">
          <h2 className="text-lg font-semibold mb-1">Score over time</h2>
          <p className="text-xs text-slate-500 mb-4">How your data quality has changed after each scan</p>
          {(data?.score_trend || []).length > 0 ? (
            <ReactECharts option={trendOption} style={{ height: 250 }} />
          ) : (
            <p className="text-slate-400 text-center py-16">Run a scan to see your trend chart</p>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-6">
        <div className="card">
          <h2 className="text-lg font-semibold mb-1">Tables with the most problems</h2>
          <p className="text-xs text-slate-500 mb-4">Which tables have the most bad records</p>
          <ul className="space-y-2">
            {(data?.top_failing_tables || []).map((t: { table_name: string; failed_count: number }, i: number) => (
              <li key={i} className="flex justify-between text-sm">
                <span>{t.table_name}</span>
                <span className="text-danger font-medium">{t.failed_count} bad records</span>
              </li>
            ))}
            {!(data?.top_failing_tables?.length) && <p className="text-slate-400 text-sm">No problems found yet</p>}
          </ul>
        </div>
        <div className="card">
          <h2 className="text-lg font-semibold mb-1">Checks that failed most often</h2>
          <p className="text-xs text-slate-500 mb-4">Which types of problems appear most</p>
          <ul className="space-y-2">
            {(data?.top_failing_rules || []).map((r: { rule_name: string; failure_percentage: number }, i: number) => (
              <li key={i} className="flex justify-between text-sm">
                <span className="truncate mr-2">{r.rule_name}</span>
                <span className="text-danger font-medium">{r.failure_percentage?.toFixed(1)}% failed</span>
              </li>
            ))}
            {!(data?.top_failing_rules?.length) && <p className="text-slate-400 text-sm">No problems found yet</p>}
          </ul>
        </div>
      </div>

      {(data?.critical_failures || []).length > 0 && (
        <div className="card mb-6">
          <h2 className="text-lg font-semibold mb-1">Urgent issues</h2>
          <p className="text-xs text-slate-500 mb-4">Serious problems that need attention soon</p>
          <div className="table-container">
            <table className="data-table">
              <thead>
                <tr>
                  <th>What we checked</th>
                  <th>Table</th>
                  <th>How serious</th>
                  <th>Bad records</th>
                  <th>% failed</th>
                </tr>
              </thead>
              <tbody>
                {(data?.critical_failures || []).map((f: { rule_name: string; table_name: string; severity: string; failed_count: number; failure_percentage: number }, i: number) => (
                  <tr key={i}>
                    <td>{f.rule_name}</td>
                    <td>{f.table_name}</td>
                    <td><StatusBadge status={f.severity} /></td>
                    <td>{f.failed_count}</td>
                    <td>{f.failure_percentage?.toFixed(1)}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <div className="card">
        <h2 className="text-lg font-semibold mb-1">Recent scans</h2>
        <p className="text-xs text-slate-500 mb-4">Your scan history — click to see details</p>
        <div className="table-container">
          <table className="data-table">
            <thead>
              <tr>
                <th>Scan #</th>
                <th>Status</th>
                <th>When</th>
                <th>View</th>
              </tr>
            </thead>
            <tbody>
              {(data?.latest_runs || []).map((run: { run_id: number; run_status: string; started_at: string }) => (
                <tr key={run.run_id}>
                  <td>#{run.run_id}</td>
                  <td><StatusBadge status={run.run_status} /></td>
                  <td>{run.started_at ? new Date(run.started_at).toLocaleString() : '—'}</td>
                  <td>
                    <Link href={`/results/${run.run_id}`} className="text-primary-600 hover:underline text-sm mr-3">Details</Link>
                    <Link href={`/report/${run.run_id}`} className="text-primary-600 hover:underline text-sm">Summary report</Link>
                  </td>
                </tr>
              ))}
              {!hasRuns && (
                <tr>
                  <td colSpan={4} className="text-center text-slate-400 py-6">No scans yet — <Link href="/agent-run" className="text-primary-600 underline">run your first scan</Link></td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </Layout>
  );
}

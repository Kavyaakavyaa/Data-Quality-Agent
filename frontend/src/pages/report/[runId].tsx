import Link from 'next/link';
import { useRouter } from 'next/router';
import { useQuery } from '@tanstack/react-query';
import ReactECharts from 'echarts-for-react';
import Layout from '@/components/Layout';
import PageHeader from '@/components/PageHeader';
import ScoreGauge from '@/components/ScoreGauge';
import HelpBox from '@/components/HelpBox';
import { agentApi } from '@/lib/api';
import { dimensionLabels, scoreBandLabels } from '@/lib/labels';

export default function ReportPage() {
  const router = useRouter();
  const runId = Number(router.query.runId);

  const { data: reports = [], isLoading } = useQuery({
    queryKey: ['report', runId],
    queryFn: () => agentApi.report(runId),
    enabled: !!runId,
  });

  const latest = reports[reports.length - 1];
  const reportJson = latest?.report_json || {};
  const dimensions = reportJson.dimension_scores || {};
  const counts = reportJson.summary_counts || {};

  const radarOption = {
    tooltip: {},
    radar: {
      indicator: Object.keys(dimensions).map((d) => ({
        name: dimensionLabels[d] || d,
        max: 100,
      })),
    },
    series: [{
      type: 'radar',
      data: [{ value: Object.values(dimensions), name: 'Score', areaStyle: { opacity: 0.2 } }],
      itemStyle: { color: '#3b82f6' },
    }],
  };

  const depthOption = {
    tooltip: { trigger: 'axis' },
    xAxis: { type: 'category', data: reports.map((r: { recursion_depth: number }) => `Round ${r.recursion_depth + 1}`) },
    yAxis: { type: 'value', min: 0, max: 100, name: 'Score' },
    series: [{ data: reports.map((r: { overall_score: number }) => r.overall_score), type: 'bar', itemStyle: { color: '#3b82f6' } }],
  };

  const exportCsv = () => {
    const csv = `Metric,Value\nData Health Score,${latest?.overall_score}\nChecks Passed,${counts.passed}\nChecks Failed,${counts.failed}\nNeeds Review,${counts.warnings}\nErrors,${counts.errors}`;
    const blob = new Blob([csv], { type: 'text/csv' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `data-quality-report-${runId}.csv`;
    a.click();
  };

  const exportHtml = () => {
    const html = `<!DOCTYPE html><html><head><title>Data Quality Report #${runId}</title></head><body>
      <h1>Data Quality Report — Scan #${runId}</h1>
      <p>Score: ${latest?.overall_score} out of 100</p>
      <p>${latest?.report_summary || ''}</p>
      <h2>What might be causing problems</h2><ul>${(reportJson.root_cause_suggestions || []).map((s: string) => `<li>${s}</li>`).join('')}</ul>
    </body></html>`;
    const blob = new Blob([html], { type: 'text/html' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `data-quality-report-${runId}.html`;
    a.click();
  };

  if (!runId) return <Layout><p>Invalid scan number</p></Layout>;

  const bandText = reportJson.score_band ? scoreBandLabels[reportJson.score_band] || reportJson.score_band : '';

  return (
    <Layout>
      <PageHeader
        title={`Summary report — Scan #${runId}`}
        subtitle="A plain-English overview of your data quality. Share this with your team."
      />

      <div className="flex justify-end gap-2 mb-4">
        <button className="btn-secondary text-sm" onClick={exportCsv}>Download spreadsheet</button>
        <button className="btn-secondary text-sm" onClick={exportHtml}>Download web page</button>
        <Link href={`/results/${runId}`} className="btn-primary text-sm">See all details</Link>
      </div>

      {isLoading ? <p className="text-slate-500">Loading report...</p> : latest ? (
        <>
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 mb-6">
            <div className="card text-center">
              <h2 className="font-semibold mb-1">Your data health score</h2>
              <p className="text-xs text-slate-500 mb-4">100 = perfect, 0 = many problems</p>
              <ScoreGauge score={latest.overall_score || 0} band={reportJson.score_band} />
              {bandText && <p className="text-sm text-slate-600 mt-2">{bandText}</p>}
            </div>
            <div className="card lg:col-span-2">
              <h2 className="font-semibold mb-1">What this means</h2>
              <p className="text-xs text-slate-500 mb-3">Written summary of your scan results</p>
              <p className="text-slate-700 leading-relaxed">{latest.report_summary || 'Summary will appear here after a scan with AI enabled, or review the detailed results page.'}</p>
              {counts.total > 0 && (
                <div className="grid grid-cols-4 gap-3 mt-4 pt-4 border-t">
                  <div className="text-center"><p className="text-2xl font-bold text-success">{counts.passed}</p><p className="text-xs text-slate-500">Passed</p></div>
                  <div className="text-center"><p className="text-2xl font-bold text-danger">{counts.failed}</p><p className="text-xs text-slate-500">Failed</p></div>
                  <div className="text-center"><p className="text-2xl font-bold text-warning">{counts.warnings}</p><p className="text-xs text-slate-500">Review</p></div>
                  <div className="text-center"><p className="text-2xl font-bold">{counts.total}</p><p className="text-xs text-slate-500">Total checks</p></div>
                </div>
              )}
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-6">
            {Object.keys(dimensions).length > 0 && (
              <div className="card">
                <h2 className="font-semibold mb-1">Problems by type</h2>
                <p className="text-xs text-slate-500 mb-4">How well your data scores in each category</p>
                <ReactECharts option={radarOption} style={{ height: 300 }} />
              </div>
            )}
            {reports.length > 1 && (
              <div className="card">
                <h2 className="font-semibold mb-1">Score after each AI round</h2>
                <p className="text-xs text-slate-500 mb-4">How the score changed as AI found more issues</p>
                <ReactECharts option={depthOption} style={{ height: 300 }} />
              </div>
            )}
          </div>

          <div className="card">
            <h2 className="font-semibold mb-1">What might be causing the problems</h2>
            <p className="text-xs text-slate-500 mb-4">Suggestions for where to look first</p>
            {(reportJson.root_cause_suggestions || []).length > 0 ? (
              <ul className="space-y-3">
                {(reportJson.root_cause_suggestions || []).map((s: string, i: number) => (
                  <li key={i} className="flex items-start gap-3 text-sm bg-slate-50 rounded p-3">
                    <span className="flex-shrink-0 w-6 h-6 rounded-full bg-primary-100 text-primary-700 text-xs font-bold flex items-center justify-center">{i + 1}</span>
                    {s}
                  </li>
                ))}
              </ul>
            ) : (
              <HelpBox>No specific suggestions yet. Check the detailed results for failed checks.</HelpBox>
            )}
          </div>
        </>
      ) : (
        <HelpBox variant="warning" title="No report available">
          This scan may not have finished successfully. <Link href={`/results/${runId}`} className="underline">Check the scan details</Link> instead.
        </HelpBox>
      )}
    </Layout>
  );
}

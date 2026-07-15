import { Fragment } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/router';
import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import Layout from '@/components/Layout';
import PageHeader from '@/components/PageHeader';
import HelpBox from '@/components/HelpBox';
import StatusBadge from '@/components/StatusBadge';
import { agentApi, workflowApi } from '@/lib/api';
import { statusLabels } from '@/lib/labels';

export default function ResultsPage() {
  const router = useRouter();
  const runId = Number(router.query.runId);
  const workflowId = router.query.workflow ? Number(router.query.workflow) : null;
  const [statusFilter, setStatusFilter] = useState('');
  const [severityFilter, setSeverityFilter] = useState('');
  const [expandedId, setExpandedId] = useState<number | null>(null);

  const { data: run } = useQuery({ queryKey: ['run', runId], queryFn: () => agentApi.getRun(runId), enabled: !!runId });
  const { data: workflow } = useQuery({
    queryKey: ['workflow-session', workflowId],
    queryFn: () => workflowApi.getSession(workflowId!),
    enabled: !!workflowId,
  });
  const { data: report } = useQuery({
    queryKey: ['report', runId],
    queryFn: () => agentApi.report(runId),
    enabled: !!runId,
  });
  const { data: results = [], isLoading } = useQuery({
    queryKey: ['results', runId, statusFilter],
    queryFn: () => agentApi.results(runId, statusFilter ? { status_filter: statusFilter } : {}),
    enabled: !!runId,
  });

  const filtered = severityFilter ? results.filter((r: { severity: string }) => r.severity === severityFilter) : results;

  const passed = results.filter((r: { status: string }) => r.status === 'passed').length;
  const failed = results.filter((r: { status: string }) => r.status === 'failed').length;
  const warnings = results.filter((r: { status: string }) => r.status === 'warning').length;
  const errors = results.filter((r: { status: string }) => r.status === 'error').length;

  const scoreSteps = (workflow?.steps || []).filter(
    (s: { message: string; meta?: { score?: number } }) =>
      s.meta?.score != null || /Quality Score|Final Score/i.test(s.message),
  );

  const latestReport = report?.[report.length - 1];

  if (!runId) return <Layout><p>Invalid scan number</p></Layout>;

  return (
    <Layout>
      <PageHeader
        title={`Scan results #${runId}`}
        subtitle="Here's what we found. Click any row to see examples of bad records."
      />

      {workflow && (
        <div className="card mb-6 border-primary-200 bg-primary-50/50">
          <div className="flex flex-wrap justify-between items-start gap-4">
            <div>
              <p className="text-xs font-semibold text-primary-700 uppercase tracking-wide mb-1">
                AI Workflow Agent — completed
              </p>
              <p className="text-sm text-slate-700 mb-2 max-w-2xl">{workflow.prompt}</p>
              <p className="text-lg font-bold text-slate-900">
                Final score:{' '}
                <span className={workflow.final_score != null && workflow.final_score >= (workflow.score_threshold || 70) ? 'text-success' : 'text-danger'}>
                  {workflow.final_score != null ? workflow.final_score.toFixed(1) : 'N/A'}
                </span>
                <span className="text-sm font-normal text-slate-500 ml-2">
                  (target: {workflow.score_threshold})
                </span>
              </p>
              {scoreSteps.length > 1 && (
                <p className="text-xs text-slate-600 mt-2">
                  Score progression:{' '}
                  {scoreSteps
                    .map((s: { meta?: { score?: number }; message: string }) =>
                      s.meta?.score != null ? s.meta.score.toFixed(1) : null,
                    )
                    .filter(Boolean)
                    .join(' → ')}
                </p>
              )}
              <p className="text-xs text-slate-500 mt-1">
                {workflow.scans_completed} scan(s) completed
                {(workflow.run_ids || []).length > 1 &&
                  ` across runs ${(workflow.run_ids || []).join(', ')}`}
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              <Link href={`/report/${runId}`} className="btn-primary text-sm">Summary report</Link>
              <Link href={`/recommendations/${runId}`} className="btn-secondary text-sm">AI suggestions</Link>
              <Link href="/ai-agent" className="btn-secondary text-sm">Back to AI Agent</Link>
            </div>
          </div>
          {(workflow.alerts || []).length > 0 && (
            <div className="mt-4 pt-4 border-t border-amber-200">
              {(workflow.alerts || []).map((a: { title?: string; message?: string }, i: number) => (
                <HelpBox key={i} variant="warning" title={a.title || 'Alert'}>
                  {a.message}
                </HelpBox>
              ))}
            </div>
          )}
        </div>
      )}

      {latestReport?.report_summary && (
        <HelpBox title="AI summary" variant="info">
          {latestReport.report_summary}
        </HelpBox>
      )}

      <div className="flex justify-end gap-2 mb-4 mt-4">
        <Link href={`/report/${runId}`} className="btn-secondary">Plain-English summary</Link>
        <Link href={`/recommendations/${runId}`} className="btn-primary">AI suggestions</Link>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
        {[
          { label: 'Checks passed', value: passed, color: 'text-success', hint: 'No problems found' },
          { label: 'Checks failed', value: failed, color: 'text-danger', hint: 'Problems found' },
          { label: 'Needs review', value: warnings, color: 'text-warning', hint: 'Minor issues' },
          { label: 'Could not run', value: errors, color: 'text-danger', hint: 'Technical errors' },
        ].map((card) => (
          <div key={card.label} className="card text-center">
            <p className="text-xs text-slate-500">{card.label}</p>
            <p className={`text-3xl font-bold ${card.color}`}>{card.value}</p>
            <p className="text-xs text-slate-400 mt-1">{card.hint}</p>
          </div>
        ))}
      </div>

      {failed > 0 && (
        <HelpBox variant="warning" title={`${failed} check${failed > 1 ? 's' : ''} found problems`}>
          Click the arrow on any failed row below to see sample records that have issues.
        </HelpBox>
      )}

      <div className="card mb-4 flex flex-wrap gap-3 mt-4">
        <select className="input max-w-[180px]" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
          <option value="">Show all results</option>
          <option value="passed">Passed only</option>
          <option value="failed">Failed only</option>
          <option value="warning">Needs review only</option>
          <option value="error">Errors only</option>
        </select>
        <select className="input max-w-[180px]" value={severityFilter} onChange={(e) => setSeverityFilter(e.target.value)}>
          <option value="">All priorities</option>
          {['low', 'medium', 'high', 'critical'].map((s) => (
            <option key={s} value={s}>{statusLabels[s]}</option>
          ))}
        </select>
      </div>

      <div className="card">
        {isLoading ? <p className="text-slate-500">Loading results...</p> : filtered.length === 0 ? (
          <p className="text-center text-slate-500 py-12">No results match your filters.</p>
        ) : (
          <div className="table-container">
            <table className="data-table">
              <thead>
                <tr>
                  <th></th>
                  <th>What we checked</th>
                  <th>Table</th>
                  <th>Priority</th>
                  <th>Result</th>
                  <th>Bad records</th>
                  <th>% failed</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((r: { result_id: number; rule_name: string; table_name: string; severity: string; status: string; failed_count: number; failure_percentage: number; sample_failed_records: { records: Record<string, unknown>[] } }) => (
                  <Fragment key={r.result_id}>
                    <tr className="cursor-pointer hover:bg-slate-50" onClick={() => setExpandedId(expandedId === r.result_id ? null : r.result_id)}>
                      <td className="text-slate-400">{expandedId === r.result_id ? '▼' : '▶'}</td>
                      <td>{r.rule_name}</td>
                      <td>{r.table_name}</td>
                      <td><StatusBadge status={r.severity} /></td>
                      <td><StatusBadge status={r.status} /></td>
                      <td>{r.failed_count}</td>
                      <td>{r.failure_percentage?.toFixed(1)}%</td>
                    </tr>
                    {expandedId === r.result_id && r.sample_failed_records?.records && (
                      <tr>
                        <td colSpan={7} className="bg-slate-50">
                          <p className="text-xs font-medium text-slate-600 px-2 pt-2">Examples of problem records:</p>
                          <pre className="text-xs overflow-x-auto p-2">{JSON.stringify(r.sample_failed_records.records, null, 2)}</pre>
                        </td>
                      </tr>
                    )}
                  </Fragment>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </Layout>
  );
}

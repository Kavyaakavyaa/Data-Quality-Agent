import Link from 'next/link';
import { useRouter } from 'next/router';
import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import Layout from '@/components/Layout';
import PageHeader from '@/components/PageHeader';
import HelpBox from '@/components/HelpBox';
import StatusBadge from '@/components/StatusBadge';
import { recommendationsApi } from '@/lib/api';
import { dimensionLabels } from '@/lib/labels';

export default function RecommendationsPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const runId = Number(router.query.runId);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [bulkThreshold, setBulkThreshold] = useState(0.75);

  const { data: recommendations = [], isLoading } = useQuery({
    queryKey: ['recommendations', runId],
    queryFn: () => recommendationsApi.list(runId),
    enabled: !!runId,
  });

  const acceptMutation = useMutation({
    mutationFn: (id: number) => recommendationsApi.accept(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['recommendations', runId] }),
  });

  const rejectMutation = useMutation({
    mutationFn: (id: number) => recommendationsApi.reject(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['recommendations', runId] }),
  });

  const executeMutation = useMutation({
    mutationFn: (id: number) => recommendationsApi.execute(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['recommendations', runId] }),
  });

  const bulkMutation = useMutation({
    mutationFn: () => recommendationsApi.bulkAccept(runId, bulkThreshold),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['recommendations', runId] }),
  });

  const selected = recommendations.find((r: { recommendation_id: number }) => r.recommendation_id === selectedId);
  const recJson = selected?.recommendation_json || {};

  if (!runId) return <Layout><p>Invalid scan number</p></Layout>;

  return (
    <Layout>
      <PageHeader
        title={`AI suggestions — Scan #${runId}`}
        subtitle="The AI looked at your results and suggests extra checks you could run. Only available with AI-assisted scans."
      />

      <HelpBox title="What are these?">
        After an AI-assisted scan, the system suggests additional checks based on what it found.
        You can <strong>Accept</strong> a suggestion to save it, <strong>Reject</strong> to dismiss it,
        or <strong>Run it now</strong> to immediately check your data.
      </HelpBox>

      <div className="card mb-4 flex flex-wrap items-center gap-3 mt-4">
        <label className="text-sm text-slate-700">Accept all suggestions with confidence above:</label>
        <input type="number" className="input max-w-[80px]" min={0} max={1} step={0.05} value={bulkThreshold} onChange={(e) => setBulkThreshold(+e.target.value)} />
        <button className="btn-primary text-sm" onClick={() => bulkMutation.mutate()}>Accept all above threshold</button>
        <Link href={`/results/${runId}`} className="btn-secondary text-sm ml-auto">Back to results</Link>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="card lg:col-span-2">
          {isLoading ? <p className="text-slate-500">Loading suggestions...</p> : recommendations.length === 0 ? (
            <div className="text-center py-12 text-slate-500">
              <p className="mb-2">No AI suggestions for this scan.</p>
              <p className="text-sm">Try running a scan in <strong>AI-assisted</strong> mode with Ollama enabled.</p>
            </div>
          ) : (
            <div className="table-container">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Suggested check</th>
                    <th>Type</th>
                    <th>Priority</th>
                    <th>Confidence</th>
                    <th>Status</th>
                    <th>Your decision</th>
                  </tr>
                </thead>
                <tbody>
                  {recommendations.map((r: { recommendation_id: number; recommendation_json: Record<string, unknown>; confidence: number; accepted: boolean; rejected: boolean }) => {
                    const j = r.recommendation_json || {};
                    return (
                      <tr key={r.recommendation_id} className="cursor-pointer hover:bg-slate-50" onClick={() => setSelectedId(r.recommendation_id)}>
                        <td className="font-medium">{String(j.rule_name || '—')}</td>
                        <td>{dimensionLabels[String(j.dimension)] || String(j.dimension || '—')}</td>
                        <td><StatusBadge status={String(j.severity || 'medium')} /></td>
                        <td>{Math.round((r.confidence || 0) * 100)}%</td>
                        <td>
                          {r.accepted ? <StatusBadge status="completed" /> : r.rejected ? <StatusBadge status="cancelled" /> : <StatusBadge status="pending" />}
                        </td>
                        <td className="space-x-2" onClick={(e) => e.stopPropagation()}>
                          <button className="text-success text-xs hover:underline" onClick={() => acceptMutation.mutate(r.recommendation_id)}>Accept</button>
                          <button className="text-danger text-xs hover:underline" onClick={() => rejectMutation.mutate(r.recommendation_id)}>Dismiss</button>
                          <button className="text-primary-600 text-xs hover:underline" onClick={() => executeMutation.mutate(r.recommendation_id)}>Run now</button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>

        <div className="card">
          <h2 className="font-semibold mb-1">Details</h2>
          <p className="text-xs text-slate-500 mb-3">Click a suggestion on the left to see more</p>
          {selected ? (
            <div className="space-y-3">
              <p className="text-sm text-slate-700">{String(recJson.explanation || 'No explanation provided.')}</p>
              <div>
                <p className="text-xs font-medium text-slate-500 mb-1">Technical query (for your data team):</p>
                <pre className="bg-slate-900 text-green-400 p-3 rounded text-xs overflow-x-auto">{String(recJson.sql_check || '')}</pre>
              </div>
            </div>
          ) : (
            <p className="text-slate-400 text-sm">Select a suggestion to see why the AI recommended it</p>
          )}
        </div>
      </div>
    </Layout>
  );
}

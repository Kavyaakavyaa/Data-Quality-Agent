import { useEffect, useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/router';
import { useMutation, useQuery } from '@tanstack/react-query';
import Layout from '@/components/Layout';
import PageHeader from '@/components/PageHeader';
import StepGuide from '@/components/StepGuide';
import HelpBox from '@/components/HelpBox';
import FieldLabel from '@/components/FieldLabel';
import StatusBadge from '@/components/StatusBadge';
import { agentApi, connectionsApi } from '@/lib/api';
import { scanModes, severityOptions } from '@/lib/labels';

export default function AgentRunPage() {
  const router = useRouter();
  const [connectionId, setConnectionId] = useState<number | null>(null);
  const [selectedTables, setSelectedTables] = useState<string[]>([]);
  const [scanMode, setScanMode] = useState('standard');
  const [maxDepth, setMaxDepth] = useState(3);
  const [severityThreshold, setSeverityThreshold] = useState('');
  const [scheduledAt, setScheduledAt] = useState('');
  const [activeRunId, setActiveRunId] = useState<number | null>(null);

  const { data: connections = [] } = useQuery({ queryKey: ['connections'], queryFn: connectionsApi.list });
  const { data: tables = [] } = useQuery({
    queryKey: ['tables', connectionId],
    queryFn: () => connectionsApi.tables(connectionId!),
    enabled: !!connectionId,
  });

  const { data: progress, isError: progressError, error: progressQueryError } = useQuery({
    queryKey: ['progress', activeRunId],
    queryFn: () => agentApi.progress(activeRunId!),
    enabled: !!activeRunId,
    retry: false,
    refetchInterval: (query) => {
      const status = query.state.data?.run_status;
      return status && ['completed', 'failed', 'cancelled'].includes(status) ? false : 2000;
    },
  });

  const runMutation = useMutation({
    mutationFn: () => agentApi.run({
      connection_id: connectionId,
      tables: selectedTables,
      scan_mode: scanMode,
      recursion_enabled: scanMode === 'recursive',
      max_recursion_depth: maxDepth,
      severity_threshold: severityThreshold || null,
      scheduled_at: scheduledAt || null,
    }),
    onSuccess: (data) => setActiveRunId(data.run_id),
  });

  const cancelMutation = useMutation({
    mutationFn: () => agentApi.cancel(activeRunId!),
  });

  useEffect(() => {
    if (progress?.run_status === 'completed') {
      router.push(`/results/${activeRunId}`);
    }
  }, [progress, activeRunId, router]);

  const toggleTable = (name: string) => {
    setSelectedTables((prev) => prev.includes(name) ? prev.filter((t) => t !== name) : [...prev, name]);
  };

  const selectedMode = scanModes.find((m) => m.value === scanMode);

  return (
    <Layout>
      <PageHeader
        title="Run a Scan"
        subtitle="We'll check your data for missing values, bad formats, duplicates, and other common problems."
      />
      <StepGuide currentPath={router.pathname} />

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mt-6">
        <div className="card space-y-5">
          <div>
            <FieldLabel label="Which database?" hint="Pick the database you set up earlier" />
            <select className="input" value={connectionId || ''} onChange={(e) => { setConnectionId(+e.target.value || null); setSelectedTables([]); }}>
              <option value="">Choose a database...</option>
              {connections.map((c: { connection_id: number; connection_name: string }) => (
                <option key={c.connection_id} value={c.connection_id}>{c.connection_name}</option>
              ))}
            </select>
          </div>

          <div>
            <FieldLabel label="Which tables to check?" hint="Check the boxes for tables you want scanned" />
            {connectionId && tables.length === 0 && (
              <HelpBox variant="warning" title="No tables found">
                Go to <Link href="/schema-explorer" className="underline font-medium">Browse Data</Link> first and click{' '}
                <strong>Find my tables</strong> to load them.
              </HelpBox>
            )}
            <div className="border rounded max-h-48 overflow-y-auto p-2 space-y-1 mt-2">
              {tables.map((t: { table_id: number; table_name: string; schema_name: string }) => (
                <label key={t.table_id} className="flex items-center gap-2 text-sm py-1.5 px-1 rounded hover:bg-slate-50 cursor-pointer">
                  <input type="checkbox" checked={selectedTables.includes(t.table_name)} onChange={() => toggleTable(t.table_name)} />
                  <span>{t.table_name}</span>
                  <span className="text-slate-400 text-xs">({t.schema_name})</span>
                </label>
              ))}
            </div>
            {tables.length > 0 && (
              <button type="button" className="text-xs text-primary-600 mt-2 hover:underline" onClick={() => setSelectedTables(tables.map((t: { table_name: string }) => t.table_name))}>
                Select all tables
              </button>
            )}
          </div>

          <div>
            <FieldLabel label="How thorough should the scan be?" />
            <select className="input" value={scanMode} onChange={(e) => setScanMode(e.target.value)}>
              {scanModes.map((m) => (
                <option key={m.value} value={m.value}>{m.label}</option>
              ))}
            </select>
            {selectedMode && (
              <p className="text-xs text-slate-500 mt-2 leading-relaxed">{selectedMode.description}</p>
            )}
          </div>

          {scanMode === 'recursive' && (
            <div>
              <FieldLabel label={`How many follow-up rounds? (${maxDepth})`} hint="AI will suggest extra checks after each round. More rounds = deeper analysis." />
              <input type="range" min={1} max={5} value={maxDepth} onChange={(e) => setMaxDepth(+e.target.value)} className="w-full" />
            </div>
          )}

          <div>
            <FieldLabel label="Show only serious problems?" hint="Leave as 'All issues' to see everything" />
            <select className="input" value={severityThreshold} onChange={(e) => setSeverityThreshold(e.target.value)}>
              {severityOptions.map((s) => (
                <option key={s.value} value={s.value}>{s.label}</option>
              ))}
            </select>
          </div>

          <div>
            <FieldLabel label="Run later? (optional)" hint="Leave blank to run immediately" />
            <input type="datetime-local" className="input" value={scheduledAt} onChange={(e) => setScheduledAt(e.target.value)} />
          </div>

          <div className="flex gap-2 pt-2">
            <button
              className="btn-primary"
              onClick={() => runMutation.mutate()}
              disabled={!connectionId || selectedTables.length === 0 || runMutation.isPending}
            >
              {runMutation.isPending ? 'Starting scan...' : 'Start scan now'}
            </button>
            {activeRunId && progress?.run_status === 'running' && (
              <button className="btn-danger" onClick={() => cancelMutation.mutate()}>Stop scan</button>
            )}
          </div>
          {connectionId && selectedTables.length === 0 && (
            <p className="text-xs text-amber-700">Please select at least one table above.</p>
          )}
        </div>

        <div className="card">
          <h2 className="font-semibold mb-1">Scan progress</h2>
          <p className="text-xs text-slate-500 mb-4">Live updates while your data is being checked</p>
          {activeRunId && progress ? (
            <div className="space-y-4">
              <div className="flex items-center gap-3">
                <span className="text-sm text-slate-500">Scan #{activeRunId}</span>
                <StatusBadge status={progress.run_status} />
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div className="bg-slate-50 rounded p-3">
                  <p className="text-xs text-slate-500">Follow-up round</p>
                  <p className="text-2xl font-bold">{progress.current_depth}</p>
                </div>
                <div className="bg-slate-50 rounded p-3">
                  <p className="text-xs text-slate-500">Checks completed</p>
                  <p className="text-2xl font-bold">{progress.rules_executed}</p>
                </div>
                <div className="bg-slate-50 rounded p-3">
                  <p className="text-xs text-slate-500">Problems found</p>
                  <p className="text-2xl font-bold text-danger">{progress.failures_found}</p>
                </div>
                <div className="bg-slate-50 rounded p-3">
                  <p className="text-xs text-slate-500">Overall progress</p>
                  <p className="text-2xl font-bold">{progress.progress_pct}%</p>
                </div>
              </div>
              <div className="w-full bg-slate-200 rounded-full h-3">
                <div className="bg-primary-600 h-3 rounded-full transition-all" style={{ width: `${progress.progress_pct}%` }} />
              </div>
              {progress.run_status === 'running' && (
                <p className="text-xs text-slate-500 text-center">Please wait — this may take a few minutes for large tables.</p>
              )}
              {progressError && (
                <HelpBox variant="warning" title="Could not load progress">
                  {(progressQueryError as Error)?.message || 'Please refresh the page.'}
                </HelpBox>
              )}
              {progress.run_status === 'failed' && progress.error_message && (
                <HelpBox variant="warning" title="Scan did not finish">
                  {progress.error_message}
                </HelpBox>
              )}
            </div>
          ) : (
            <div className="text-center py-12 text-slate-400">
              <p className="mb-2">No scan running</p>
              <p className="text-sm">Choose your settings on the left and click &quot;Start scan now&quot;</p>
            </div>
          )}
        </div>
      </div>
    </Layout>
  );
}

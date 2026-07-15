import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import Layout from '@/components/Layout';
import PageHeader from '@/components/PageHeader';
import HelpBox from '@/components/HelpBox';
import FieldLabel from '@/components/FieldLabel';
import StatusBadge from '@/components/StatusBadge';
import { connectionsApi, rulesApi } from '@/lib/api';
import { dimensionLabels } from '@/lib/labels';

export default function RulesPage() {
  const queryClient = useQueryClient();
  const [showModal, setShowModal] = useState(false);
  const [filters, setFilters] = useState({ connection_id: '', table_name: '', severity: '', dimension: '' });
  const [validateMsg, setValidateMsg] = useState('');
  const [form, setForm] = useState({
    connection_id: 0, rule_name: '', schema_name: '', table_name: '', column_name: '',
    dimension: 'validity', severity: 'medium', sql_check: '', threshold_type: 'count', threshold_value: 0,
  });

  const { data: connections = [] } = useQuery({ queryKey: ['connections'], queryFn: connectionsApi.list });
  const { data: rules = [], isLoading } = useQuery({
    queryKey: ['rules', filters],
    queryFn: () => rulesApi.list(Object.fromEntries(Object.entries(filters).filter(([, v]) => v))),
  });

  const createMutation = useMutation({
    mutationFn: (data: Record<string, unknown>) => rulesApi.create(data),
    onSuccess: () => { queryClient.invalidateQueries({ queryKey: ['rules'] }); setShowModal(false); },
  });

  const toggleMutation = useMutation({
    mutationFn: ({ id, enabled }: { id: number; enabled: boolean }) => rulesApi.update(id, { enabled }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['rules'] }),
  });

  const baselineMutation = useMutation({
    mutationFn: (connectionId: number) => rulesApi.generateBaseline({ connection_id: connectionId }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['rules'] }),
  });

  const validateMutation = useMutation({
    mutationFn: () => rulesApi.validate({ connection_id: form.connection_id, sql_check: form.sql_check }),
    onSuccess: (data) => setValidateMsg(data.valid ? 'This check looks good!' : data.message),
  });

  const exportRules = async () => {
    const connId = filters.connection_id || connections[0]?.connection_id;
    if (!connId) return;
    const data = await rulesApi.list({ connection_id: connId });
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'quality-checks.json';
    a.click();
  };

  return (
    <Layout>
      <PageHeader
        title="Quality Checks"
        subtitle="These are the rules we use to find problems in your data. Most are created automatically when you run a scan."
      />

      <HelpBox title="You usually don't need to create checks manually">
        When you run a <strong>Recommended</strong> scan, we automatically create checks for things like missing emails,
        negative amounts, and duplicate values. Advanced users can add custom checks below.
      </HelpBox>

      <div className="flex flex-wrap gap-2 my-4">
        <button className="btn-secondary" onClick={exportRules}>Download checks list</button>
        <button className="btn-primary" onClick={() => setShowModal(true)}>+ Add custom check</button>
        {connections[0] && (
          <button
            className="btn-secondary"
            onClick={() => baselineMutation.mutate(connections[0].connection_id)}
            disabled={baselineMutation.isPending}
          >
            {baselineMutation.isPending ? 'Creating...' : 'Auto-create common checks'}
          </button>
        )}
      </div>

      <div className="card mb-4 flex flex-wrap gap-3">
        <select className="input max-w-[180px]" value={filters.connection_id} onChange={(e) => setFilters({ ...filters, connection_id: e.target.value })}>
          <option value="">All databases</option>
          {connections.map((c: { connection_id: number; connection_name: string }) => (
            <option key={c.connection_id} value={c.connection_id}>{c.connection_name}</option>
          ))}
        </select>
        <input className="input max-w-[180px]" placeholder="Filter by table..." value={filters.table_name} onChange={(e) => setFilters({ ...filters, table_name: e.target.value })} />
        <select className="input max-w-[160px]" value={filters.severity} onChange={(e) => setFilters({ ...filters, severity: e.target.value })}>
          <option value="">All priorities</option>
          {['low', 'medium', 'high', 'critical'].map((s) => <option key={s} value={s}>{s}</option>)}
        </select>
      </div>

      <div className="card">
        {isLoading ? <p className="text-slate-500">Loading...</p> : rules.length === 0 ? (
          <p className="text-center text-slate-500 py-12">No checks yet. Run a scan or click &quot;Auto-create common checks&quot; above.</p>
        ) : (
          <div className="table-container">
            <table className="data-table">
              <thead>
                <tr>
                  <th>What we check</th>
                  <th>Table</th>
                  <th>Type</th>
                  <th>Priority</th>
                  <th>On/Off</th>
                </tr>
              </thead>
              <tbody>
                {rules.map((r: { rule_id: number; rule_name: string; table_name: string; dimension: string; severity: string; enabled: boolean }) => (
                  <tr key={r.rule_id}>
                    <td className="font-medium">{r.rule_name}</td>
                    <td>{r.table_name}</td>
                    <td>{dimensionLabels[r.dimension] || r.dimension}</td>
                    <td><StatusBadge status={r.severity} /></td>
                    <td>
                      <button
                        className={`text-sm ${r.enabled ? 'text-success' : 'text-slate-400'}`}
                        onClick={() => toggleMutation.mutate({ id: r.rule_id, enabled: !r.enabled })}
                      >
                        {r.enabled ? 'On' : 'Off'}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {showModal && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 overflow-y-auto py-8 p-4">
          <div className="card w-full max-w-2xl">
            <h2 className="text-lg font-semibold mb-1">Add a custom check</h2>
            <p className="text-sm text-slate-500 mb-4">For advanced users. Describe what bad data looks like using SQL.</p>
            <div className="grid grid-cols-2 gap-3">
              <div className="col-span-2">
                <FieldLabel label="Database" />
                <select className="input" value={form.connection_id} onChange={(e) => setForm({ ...form, connection_id: +e.target.value })}>
                  <option value={0}>Choose...</option>
                  {connections.map((c: { connection_id: number; connection_name: string }) => (
                    <option key={c.connection_id} value={c.connection_id}>{c.connection_name}</option>
                  ))}
                </select>
              </div>
              <input className="input" placeholder="Check name (e.g. Valid email addresses)" value={form.rule_name} onChange={(e) => setForm({ ...form, rule_name: e.target.value })} />
              <input className="input" placeholder="Table name" value={form.table_name} onChange={(e) => setForm({ ...form, table_name: e.target.value })} />
              <input className="input" placeholder="Column name" value={form.column_name} onChange={(e) => setForm({ ...form, column_name: e.target.value })} />
              <select className="input" value={form.severity} onChange={(e) => setForm({ ...form, severity: e.target.value })}>
                <option value="low">Low priority</option>
                <option value="medium">Medium</option>
                <option value="high">High priority</option>
                <option value="critical">Critical</option>
              </select>
              <div className="col-span-2">
                <FieldLabel label="SQL query" hint="Only read-only queries are allowed (SELECT)" />
                <textarea className="input font-mono text-sm h-32" value={form.sql_check} onChange={(e) => setForm({ ...form, sql_check: e.target.value })} placeholder="SELECT COUNT(*) AS failed_count FROM my_table WHERE email IS NULL" />
                <div className="flex items-center gap-2 mt-2">
                  <button className="btn-secondary text-sm" onClick={() => validateMutation.mutate()}>Test this query</button>
                  {validateMsg && <span className={`text-sm ${validateMsg.includes('good') ? 'text-success' : 'text-danger'}`}>{validateMsg}</span>}
                </div>
              </div>
            </div>
            <div className="flex justify-end gap-2 mt-6">
              <button className="btn-secondary" onClick={() => setShowModal(false)}>Cancel</button>
              <button className="btn-primary" onClick={() => createMutation.mutate(form)}>Save check</button>
            </div>
          </div>
        </div>
      )}
    </Layout>
  );
}

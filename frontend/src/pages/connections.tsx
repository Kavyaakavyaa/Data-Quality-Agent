import { useState } from 'react';
import { useRouter } from 'next/router';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import Layout from '@/components/Layout';
import PageHeader from '@/components/PageHeader';
import StepGuide from '@/components/StepGuide';
import HelpBox from '@/components/HelpBox';
import FieldLabel from '@/components/FieldLabel';
import StatusBadge from '@/components/StatusBadge';
import { connectionsApi } from '@/lib/api';

interface Connection {
  connection_id: number;
  connection_name: string;
  host: string;
  port: number;
  database_name: string;
  username: string;
  ssl_enabled: boolean;
  is_active: boolean;
}

const fieldHelp: Record<string, { label: string; hint: string; placeholder?: string }> = {
  connection_name: { label: 'Friendly name', hint: 'A name you\'ll recognize, e.g. "Sales Database"', placeholder: 'My Database' },
  host: { label: 'Server address', hint: 'Use host.docker.internal if your database is on this Mac', placeholder: 'host.docker.internal' },
  database_name: { label: 'Database name', hint: 'The name of the database you want to check', placeholder: 'my_database' },
  username: { label: 'Username', hint: 'Your database login name', placeholder: 'root' },
  password: { label: 'Password', hint: 'Your database password (stored securely)', placeholder: '••••••••' },
};

export default function ConnectionsPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const [showModal, setShowModal] = useState(false);
  const [editing, setEditing] = useState<Connection | null>(null);
  const [testResult, setTestResult] = useState<{ id: number; success: boolean; message: string } | null>(null);
  const [form, setForm] = useState({ connection_name: '', host: 'host.docker.internal', port: 3306, database_name: '', username: 'root', password: '', ssl_enabled: false });

  const { data: connections = [], isLoading } = useQuery({ queryKey: ['connections'], queryFn: connectionsApi.list });

  const createMutation = useMutation({
    mutationFn: (data: Record<string, unknown>) => editing ? connectionsApi.update(editing.connection_id, data) : connectionsApi.create(data),
    onSuccess: () => { queryClient.invalidateQueries({ queryKey: ['connections'] }); setShowModal(false); setEditing(null); },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: number) => connectionsApi.delete(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['connections'] }),
  });

  const testMutation = useMutation({
    mutationFn: (id: number) => connectionsApi.test(id),
    onSuccess: (data, id) => setTestResult({ id, success: data.success, message: data.success ? 'Connected successfully!' : data.message }),
  });

  const openCreate = () => {
    setEditing(null);
    setForm({ connection_name: '', host: 'host.docker.internal', port: 3306, database_name: '', username: 'root', password: '', ssl_enabled: false });
    setShowModal(true);
  };

  const openEdit = (conn: Connection) => {
    setEditing(conn);
    setForm({ connection_name: conn.connection_name, host: conn.host, port: conn.port, database_name: conn.database_name, username: conn.username, password: '', ssl_enabled: conn.ssl_enabled });
    setShowModal(true);
  };

  return (
    <Layout>
      <PageHeader
        title="Database Setup"
        subtitle="Tell us where your data lives so we can check it. This is step 1."
      />
      <StepGuide currentPath={router.pathname} />

      <HelpBox title="Tip for Mac users" variant="info">
        If your database runs on this computer, set the server address to <strong>host.docker.internal</strong> and port to <strong>3306</strong>.
        Always click <strong>Test connection</strong> before moving on.
      </HelpBox>

      <div className="flex justify-end my-4">
        <button className="btn-primary" onClick={openCreate}>+ Add a database</button>
      </div>

      <div className="card">
        {isLoading ? <p className="text-slate-500">Loading...</p> : connections.length === 0 ? (
          <p className="text-center text-slate-500 py-12">No databases connected yet. Click &quot;Add a database&quot; above to get started.</p>
        ) : (
          <div className="table-container">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Server</th>
                  <th>Database</th>
                  <th>Status</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {connections.map((c: Connection) => (
                  <tr key={c.connection_id}>
                    <td className="font-medium">{c.connection_name}</td>
                    <td>{c.host}:{c.port}</td>
                    <td>{c.database_name}</td>
                    <td><StatusBadge status={c.is_active ? 'completed' : 'cancelled'} /></td>
                    <td className="space-x-2">
                      <button className="text-primary-600 text-sm hover:underline" onClick={() => testMutation.mutate(c.connection_id)}>Test connection</button>
                      <button className="text-primary-600 text-sm hover:underline" onClick={() => openEdit(c)}>Edit</button>
                      <button className="text-danger text-sm hover:underline" onClick={() => deleteMutation.mutate(c.connection_id)}>Remove</button>
                      {testResult?.id === c.connection_id && (
                        <span className={`text-xs block mt-1 ${testResult.success ? 'text-success' : 'text-danger'}`}>{testResult.message}</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {showModal && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
          <div className="card w-full max-w-lg max-h-[90vh] overflow-y-auto">
            <h2 className="text-lg font-semibold mb-1">{editing ? 'Edit database connection' : 'Add a database connection'}</h2>
            <p className="text-sm text-slate-500 mb-4">Enter the details your database administrator gave you.</p>
            <div className="space-y-4">
              {(['connection_name', 'host', 'database_name', 'username', 'password'] as const).map((field) => (
                <div key={field}>
                  <FieldLabel label={fieldHelp[field].label} hint={fieldHelp[field].hint} />
                  <input
                    className="input"
                    type={field === 'password' ? 'password' : 'text'}
                    placeholder={fieldHelp[field].placeholder}
                    value={form[field]}
                    onChange={(e) => setForm({ ...form, [field]: e.target.value })}
                  />
                </div>
              ))}
              <div>
                <FieldLabel label="Port" hint="Usually 3306 for MySQL" />
                <input className="input" type="number" value={form.port} onChange={(e) => setForm({ ...form, port: +e.target.value })} />
              </div>
              <label className="flex items-center gap-2 text-sm text-slate-700">
                <input type="checkbox" checked={form.ssl_enabled} onChange={(e) => setForm({ ...form, ssl_enabled: e.target.checked })} />
                Use secure connection (SSL)
              </label>
            </div>
            <div className="flex justify-end gap-2 mt-6">
              <button className="btn-secondary" onClick={() => setShowModal(false)}>Cancel</button>
              <button className="btn-primary" onClick={() => createMutation.mutate(form)}>Save</button>
            </div>
          </div>
        </div>
      )}
    </Layout>
  );
}

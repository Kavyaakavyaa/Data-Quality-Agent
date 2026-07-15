import { useState } from 'react';
import { useRouter } from 'next/router';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import Layout from '@/components/Layout';
import PageHeader from '@/components/PageHeader';
import StepGuide from '@/components/StepGuide';
import HelpBox from '@/components/HelpBox';
import FieldLabel from '@/components/FieldLabel';
import { connectionsApi, metadataApi } from '@/lib/api';

export default function SchemaExplorerPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const [selectedConnection, setSelectedConnection] = useState<number | null>(null);
  const [selectedTable, setSelectedTable] = useState<number | null>(null);
  const [expandedSchemas, setExpandedSchemas] = useState<Record<string, boolean>>({});

  const { data: connections = [] } = useQuery({ queryKey: ['connections'], queryFn: connectionsApi.list });
  const { data: tables = [] } = useQuery({
    queryKey: ['tables', selectedConnection],
    queryFn: () => connectionsApi.tables(selectedConnection!),
    enabled: !!selectedConnection,
  });
  const { data: columns = [] } = useQuery({
    queryKey: ['columns', selectedTable],
    queryFn: () => metadataApi.columns(selectedTable!),
    enabled: !!selectedTable,
  });
  const profileMutation = useMutation({ mutationFn: (tableId: number) => metadataApi.profile(tableId) });
  const discoverMutation = useMutation({
    mutationFn: (id: number) => connectionsApi.discover(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['tables', selectedConnection] }),
  });

  const schemas = tables.reduce((acc: Record<string, typeof tables>, t: { schema_name: string }) => {
    (acc[t.schema_name] = acc[t.schema_name] || []).push(t);
    return acc;
  }, {});

  const selectedTableData = tables.find((t: { table_id: number }) => t.table_id === selectedTable);
  const profile = profileMutation.data?.profile;

  return (
    <Layout>
      <PageHeader
        title="Browse Your Data"
        subtitle="See what tables and columns exist in your database. Do this before running a scan."
      />
      <StepGuide currentPath={router.pathname} />

      <div className="flex flex-wrap items-end gap-4 mb-6">
        <div className="flex-1 min-w-[200px]">
          <FieldLabel label="Select a database" />
          <select className="input max-w-sm" value={selectedConnection || ''} onChange={(e) => { setSelectedConnection(+e.target.value || null); setSelectedTable(null); }}>
            <option value="">Choose a database...</option>
            {connections.map((c: { connection_id: number; connection_name: string }) => (
              <option key={c.connection_id} value={c.connection_id}>{c.connection_name}</option>
            ))}
          </select>
        </div>
        {selectedConnection && (
          <button className="btn-primary" onClick={() => discoverMutation.mutate(selectedConnection)} disabled={discoverMutation.isPending}>
            {discoverMutation.isPending ? 'Searching...' : 'Find my tables'}
          </button>
        )}
      </div>

      {discoverMutation.isSuccess && (
        <HelpBox variant="success" title="Tables found!">
          Found {discoverMutation.data?.tables_discovered} new tables and {discoverMutation.data?.columns_discovered} columns.
          Now go to <strong>Run a Scan</strong> to check them.
        </HelpBox>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 mt-6">
        <div className="card lg:col-span-1 max-h-[70vh] overflow-y-auto">
          <h2 className="font-semibold mb-1">Your tables</h2>
          <p className="text-xs text-slate-500 mb-3">Click a table to see its columns</p>
          {Object.keys(schemas).length === 0 ? (
            <p className="text-sm text-slate-400 py-8 text-center">Click &quot;Find my tables&quot; above to load tables</p>
          ) : (
            Object.entries(schemas).map(([schema, schemaTables]) => (
              <div key={schema} className="mb-2">
                <button
                  className="text-sm font-medium text-slate-700 flex items-center gap-1 w-full text-left py-1"
                  onClick={() => setExpandedSchemas({ ...expandedSchemas, [schema]: !expandedSchemas[schema] })}
                >
                  <span>{expandedSchemas[schema] ? '▼' : '▶'}</span> {schema}
                </button>
                {expandedSchemas[schema] && (schemaTables as { table_id: number; table_name: string; row_count: number }[]).map((t) => (
                  <button
                    key={t.table_id}
                    className={`block w-full text-left pl-6 py-1.5 text-sm rounded ${selectedTable === t.table_id ? 'bg-primary-50 text-primary-700' : 'hover:bg-slate-50'}`}
                    onClick={() => setSelectedTable(t.table_id)}
                  >
                    {t.table_name} <span className="text-slate-400">({t.row_count ?? '?'} rows)</span>
                  </button>
                ))}
              </div>
            ))
          )}
        </div>

        <div className="card lg:col-span-2">
          {selectedTable ? (
            <>
              <div className="flex justify-between items-center mb-4">
                <div>
                  <h2 className="font-semibold">{selectedTableData?.table_name}</h2>
                  <p className="text-xs text-slate-500">Columns in this table</p>
                </div>
                <button className="btn-secondary text-sm" onClick={() => profileMutation.mutate(selectedTable)} disabled={profileMutation.isPending}>
                  {profileMutation.isPending ? 'Analyzing...' : 'Analyze this table'}
                </button>
              </div>

              <div className="table-container mb-6">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Column name</th>
                      <th>Type</th>
                      <th>Can be empty?</th>
                      <th>Special role</th>
                    </tr>
                  </thead>
                  <tbody>
                    {columns.map((c: { column_id: number; column_name: string; data_type: string; is_nullable: boolean; column_key: string }) => (
                      <tr key={c.column_id}>
                        <td className="font-medium">{c.column_name}</td>
                        <td>{c.data_type}</td>
                        <td>{c.is_nullable ? 'Yes' : 'No'}</td>
                        <td>{c.column_key === 'PRI' ? 'Primary key' : c.column_key === 'MUL' ? 'Linked to another table' : c.column_key || '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {profile && (
                <div>
                  <h3 className="font-semibold mb-1">Column statistics</h3>
                  <p className="text-xs text-slate-500 mb-3">A quick look at what kind of data is in each column</p>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                    {Object.entries(profile.columns || {}).map(([colName, stats]) => {
                      const colStats = stats as Record<string, unknown>;
                      return (
                        <div key={colName} className="border rounded p-3 text-sm">
                          <p className="font-medium mb-2">{colName}</p>
                          <div className="space-y-1 text-slate-600">
                            {colStats.null_percentage !== undefined && <p>Empty values: {String(colStats.null_percentage)}%</p>}
                            {colStats.distinct_percentage !== undefined && <p>Unique values: {String(colStats.distinct_percentage)}%</p>}
                            {colStats.min !== undefined && <p>Smallest: {String(colStats.min)}</p>}
                            {colStats.max !== undefined && <p>Largest: {String(colStats.max)}</p>}
                            {colStats.min_date !== undefined && colStats.min_date !== null && (
                              <p>Date range: {String(colStats.min_date)} to {String(colStats.max_date)}</p>
                            )}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}
            </>
          ) : (
            <div className="text-center py-20 text-slate-400">
              <p className="mb-2">Select a table from the list on the left</p>
              <p className="text-sm">You can also click &quot;Analyze this table&quot; to see detailed stats</p>
            </div>
          )}
        </div>
      </div>
    </Layout>
  );
}

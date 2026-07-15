import { useEffect, useRef, useState } from 'react';
import { useRouter } from 'next/router';
import { useMutation, useQuery } from '@tanstack/react-query';
import Layout from '@/components/Layout';
import PageHeader from '@/components/PageHeader';
import HelpBox from '@/components/HelpBox';
import FieldLabel from '@/components/FieldLabel';
import { workflowApi } from '@/lib/api';

const EXAMPLES = [
  'Run all critical quality checks on the Employees table using the Local instance connection. If the quality score is below 70, perform another recursive scan. Show me the final report.',
  'Scan the employees table with all quality rules and repeat until the score reaches 80 or a maximum of 3 scans.',
  'Run another scan.',
  'Perform a deeper analysis.',
];

function StepIcon({ status }: { status: string }) {
  if (status === 'error') return <span className="text-red-500 font-bold">✕</span>;
  if (status === 'alert') return <span className="text-amber-500 font-bold">!</span>;
  if (status === 'running') {
    return (
      <span className="inline-block w-3.5 h-3.5 border-2 border-primary-500 border-t-transparent rounded-full animate-spin" />
    );
  }
  if (status === 'pending') return <span className="text-slate-300">○</span>;
  return <span className="text-green-600 font-bold">✓</span>;
}

export default function AIAgentPage() {
  const router = useRouter();
  const bottomRef = useRef<HTMLDivElement>(null);
  const [prompt, setPrompt] = useState('');
  const [scoreThreshold, setScoreThreshold] = useState(70);
  const [maxScans, setMaxScans] = useState(3);
  const [failureRateThreshold, setFailureRateThreshold] = useState(70);
  const [sessionId, setSessionId] = useState<number | null>(null);
  const [navigated, setNavigated] = useState(false);

  const { data: session } = useQuery({
    queryKey: ['workflow-session', sessionId],
    queryFn: () => workflowApi.getSession(sessionId!),
    enabled: !!sessionId,
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status && ['completed', 'failed'].includes(status) ? false : 1500;
    },
  });

  const startMutation = useMutation({
    mutationFn: () =>
      workflowApi.start({
        prompt,
        score_threshold: scoreThreshold,
        max_scans: maxScans,
        failure_rate_threshold: failureRateThreshold,
      }),
    onSuccess: (data) => {
      setNavigated(false);
      setSessionId(data.session_id);
    },
  });

  const continueMutation = useMutation({
    mutationFn: ({ id, deeper, message }: { id: number; deeper?: boolean; message?: string }) =>
      workflowApi.continue(id, { deeper, message }),
    onSuccess: (data) => {
      setNavigated(false);
      setSessionId(data.session_id);
    },
  });

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [session?.steps?.length, session?.status]);

  useEffect(() => {
    if (
      !navigated &&
      session?.status === 'completed' &&
      session.navigate_to
    ) {
      setNavigated(true);
      const timer = setTimeout(() => {
        router.push(session.navigate_to!);
      }, 1800);
      return () => clearTimeout(timer);
    }
  }, [session, navigated, router]);

  const isBusy =
    startMutation.isPending ||
    continueMutation.isPending ||
    (session && !['completed', 'failed'].includes(session.status));

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!prompt.trim() || isBusy) return;

    const lower = prompt.toLowerCase();
    const isFollowUp =
      sessionId &&
      (lower.includes('run another') ||
        lower.includes('another scan') ||
        lower.includes('deeper') ||
        lower.includes('more thorough'));

    if (isFollowUp && sessionId) {
      const deeper = lower.includes('deeper') || lower.includes('thorough');
      continueMutation.mutate({ id: sessionId, deeper, message: prompt });
    } else {
      startMutation.mutate();
    }
  };

  return (
    <Layout>
      <PageHeader
        title="AI Workflow Agent"
        subtitle="Describe what you want in plain English. The agent will connect, discover tables, run quality scans, decide whether to rescan, and open your results — using the same backend as the manual workflow."
      />

      <HelpBox title="Manual workflow still available">
        Prefer clicking through Database Setup → Browse Data → Run a Scan? Use the sidebar.
        This AI Agent is an extra shortcut that orchestrates those same steps for you.
      </HelpBox>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 mt-6">
        <div className="lg:col-span-1 space-y-4">
          <div className="card space-y-4">
            <h2 className="font-semibold">Settings</h2>
            <div>
              <FieldLabel
                label="Quality score threshold"
                hint="If the score is below this, the agent may run another scan"
              />
              <input
                type="number"
                className="input"
                min={0}
                max={100}
                value={scoreThreshold}
                onChange={(e) => setScoreThreshold(+e.target.value)}
                disabled={!!isBusy}
              />
            </div>
            <div>
              <FieldLabel
                label="Maximum scans"
                hint="Stop after this many attempts even if below threshold"
              />
              <input
                type="number"
                className="input"
                min={1}
                max={5}
                value={maxScans}
                onChange={(e) => setMaxScans(+e.target.value)}
                disabled={!!isBusy}
              />
            </div>
            <div>
              <FieldLabel
                label="Failure rate alert (%)"
                hint="Alert if this percent of rules fail in a single scan"
              />
              <input
                type="number"
                className="input"
                min={0}
                max={100}
                value={failureRateThreshold}
                onChange={(e) => setFailureRateThreshold(+e.target.value)}
                disabled={!!isBusy}
              />
            </div>
          </div>

          <div className="card">
            <h2 className="font-semibold mb-2">Example prompts</h2>
            <ul className="space-y-2">
              {EXAMPLES.map((ex) => (
                <li key={ex}>
                  <button
                    type="button"
                    className="text-left text-sm text-primary-700 hover:underline"
                    disabled={!!isBusy}
                    onClick={() => setPrompt(ex)}
                  >
                    “{ex}”
                  </button>
                </li>
              ))}
            </ul>
          </div>
        </div>

        <div className="lg:col-span-2 flex flex-col gap-4">
          <div className="card flex-1 min-h-[420px] flex flex-col">
            <h2 className="font-semibold mb-1">Agent progress</h2>
            <p className="text-xs text-slate-500 mb-4">Live updates while the workflow runs</p>

            <div className="flex-1 overflow-y-auto max-h-[480px] space-y-3 pr-1">
              {!session && (
                <p className="text-slate-400 text-center py-16 text-sm">
                  Type a request below and click Start. Progress will appear here like a chat.
                </p>
              )}

              {session && (
                <>
                  <div className="bg-slate-100 rounded-lg p-3 text-sm">
                    <p className="text-xs text-slate-500 mb-1">You asked</p>
                    <p className="text-slate-800 whitespace-pre-wrap">{session.prompt}</p>
                  </div>

                  {(session.steps || []).map((step: { message: string; status: string; at?: string }, i: number) => (
                    <div
                      key={i}
                      className={`flex gap-3 p-3 rounded-lg text-sm ${
                        step.status === 'alert'
                          ? 'bg-amber-50 border border-amber-200'
                          : step.status === 'error'
                            ? 'bg-red-50 border border-red-200'
                            : 'bg-white border border-slate-100'
                      }`}
                    >
                      <div className="mt-0.5 shrink-0">
                        <StepIcon status={step.status} />
                      </div>
                      <div className="min-w-0">
                        <p className="text-slate-800 whitespace-pre-wrap">{step.message}</p>
                        {step.at && (
                          <p className="text-[10px] text-slate-400 mt-1">
                            {new Date(step.at).toLocaleTimeString()}
                          </p>
                        )}
                      </div>
                    </div>
                  ))}

                  {(session.alerts || []).length > 0 && session.status === 'completed' && (
                    <div className="bg-red-50 border border-red-200 rounded-lg p-4">
                      <p className="font-semibold text-red-800 mb-1">Alerts</p>
                      {(session.alerts || []).map((a: { title?: string; message?: string }, i: number) => (
                        <div key={i} className="text-sm text-red-700 whitespace-pre-wrap mb-2">
                          <p className="font-medium">{a.title}</p>
                          <p>{a.message}</p>
                        </div>
                      ))}
                    </div>
                  )}

                  {session.status === 'completed' && (
                    <div className="bg-green-50 border border-green-200 rounded-lg p-4 text-sm">
                      <p className="font-semibold text-green-800">Workflow complete</p>
                      <p className="text-green-700 mt-1">
                        Final score:{' '}
                        <strong>
                          {session.final_score != null ? session.final_score.toFixed(1) : 'N/A'}
                        </strong>
                        {session.final_run_id && (
                          <> — opening Results for scan #{session.final_run_id}…</>
                        )}
                      </p>
                    </div>
                  )}

                  {session.status === 'failed' && (
                    <div className="bg-red-50 border border-red-200 rounded-lg p-4 text-sm text-red-800">
                      <p className="font-semibold">Workflow failed</p>
                      <p className="mt-1">{session.error_message || 'Unknown error'}</p>
                    </div>
                  )}
                </>
              )}
              <div ref={bottomRef} />
            </div>
          </div>

          <form onSubmit={handleSubmit} className="card space-y-3">
            <FieldLabel
              label="Your request"
              hint="Name the connection and table if you can — e.g. Employees on Local instance"
            />
            <textarea
              className="input min-h-[100px] resize-y"
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              placeholder="e.g. Run critical checks on Employees. If score &lt; 70, scan again. Then show the report."
              disabled={!!isBusy && !session}
            />
            <div className="flex flex-wrap gap-2">
              <button
                type="submit"
                className="btn-primary"
                disabled={!prompt.trim() || !!isBusy}
              >
                {isBusy ? 'Working…' : 'Start agent'}
              </button>
              {session?.status === 'completed' && sessionId && (
                <>
                  <button
                    type="button"
                    className="btn-secondary"
                    disabled={!!isBusy}
                    onClick={() =>
                      continueMutation.mutate({
                        id: sessionId,
                        message: 'Run another scan.',
                      })
                    }
                  >
                    Run another scan
                  </button>
                  <button
                    type="button"
                    className="btn-secondary"
                    disabled={!!isBusy}
                    onClick={() =>
                      continueMutation.mutate({
                        id: sessionId,
                        deeper: true,
                        message: 'Perform a deeper analysis.',
                      })
                    }
                  >
                    Deeper analysis
                  </button>
                  {session.final_run_id && (
                    <button
                      type="button"
                      className="btn-secondary"
                      onClick={() => router.push(`/results/${session.final_run_id}`)}
                    >
                      Open results now
                    </button>
                  )}
                </>
              )}
            </div>
            {(startMutation.isError || continueMutation.isError) && (
              <p className="text-sm text-danger">
                Could not start the agent. Check that you are logged in and the backend/worker are running.
              </p>
            )}
          </form>
        </div>
      </div>
    </Layout>
  );
}

import Link from 'next/link';

const steps = [
  { step: 1, label: 'Connect your database', href: '/connections', path: '/connections' },
  { step: 2, label: 'Find your tables', href: '/schema-explorer', path: '/schema-explorer' },
  { step: 3, label: 'Run a data scan', href: '/agent-run', path: '/agent-run' },
  { step: 4, label: 'Review results', href: '/', path: '/' },
];

export default function StepGuide({ currentPath }: { currentPath?: string }) {
  return (
    <div className="card mb-6">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
        <h2 className="text-sm font-semibold text-slate-500 uppercase tracking-wide">
          Getting started — manual steps
        </h2>
        <Link href="/ai-agent" className="text-sm text-primary-600 hover:underline font-medium">
          Or use AI Agent → one prompt does it all
        </Link>
      </div>
      <ol className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
        {steps.map((s) => {
          const isActive = currentPath === s.path || currentPath?.startsWith(s.path + '/');
          return (
            <li key={s.step}>
              <Link
                href={s.href}
                className={`block rounded-lg border p-3 transition-colors ${
                  isActive ? 'border-primary-500 bg-primary-50' : 'border-slate-200 hover:border-primary-300 hover:bg-slate-50'
                }`}
              >
                <span className="inline-flex items-center justify-center w-6 h-6 rounded-full bg-primary-600 text-white text-xs font-bold mr-2">
                  {s.step}
                </span>
                <span className="text-sm font-medium text-slate-800">{s.label}</span>
              </Link>
            </li>
          );
        })}
      </ol>
    </div>
  );
}

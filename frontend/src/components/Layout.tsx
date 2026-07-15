import Link from 'next/link';
import { useRouter } from 'next/router';
import { ReactNode } from 'react';
import { auth } from '@/lib/api';

const navItems = [
  { href: '/', label: 'Overview', hint: 'Summary & history' },
  { href: '/ai-agent', label: 'AI Agent', hint: 'Scan from a prompt' },
  { href: '/connections', label: 'Database Setup', hint: 'Connect your data' },
  { href: '/schema-explorer', label: 'Browse Data', hint: 'Tables & columns' },
  { href: '/rules', label: 'Quality Checks', hint: 'What we look for' },
  { href: '/agent-run', label: 'Run a Scan', hint: 'Check your data' },
];

export default function Layout({ children }: { children: ReactNode }) {
  const router = useRouter();

  const handleLogout = () => {
    auth.logout();
    router.push('/login');
  };

  return (
    <div className="min-h-screen flex">
      <aside className="w-64 bg-slate-900 text-white flex flex-col">
        <div className="p-6 border-b border-slate-700">
          <h1 className="text-xl font-bold">Data Quality</h1>
          <p className="text-xs text-slate-400 mt-1">Find & fix data problems</p>
        </div>
        <nav className="flex-1 p-4 space-y-1">
          {navItems.map((item) => {
            const active = router.pathname === item.href || (item.href !== '/' && router.pathname.startsWith(item.href));
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`block px-4 py-2.5 rounded-md transition-colors ${
                  active ? 'bg-primary-600 text-white' : 'text-slate-300 hover:bg-slate-800 hover:text-white'
                }`}
              >
                <span className="text-sm font-medium block">{item.label}</span>
                <span className={`text-xs ${active ? 'text-blue-100' : 'text-slate-500'}`}>{item.hint}</span>
              </Link>
            );
          })}
        </nav>
        <div className="p-4 border-t border-slate-700">
          <button onClick={handleLogout} className="text-sm text-slate-400 hover:text-white w-full text-left px-4 py-2">
            Sign out
          </button>
        </div>
      </aside>
      <main className="flex-1 overflow-auto bg-slate-50">
        <div className="p-8 max-w-7xl mx-auto">{children}</div>
      </main>
    </div>
  );
}

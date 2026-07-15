import { ReactNode, useEffect } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { useRouter } from 'next/router';
import '@/styles/globals.css';
import { auth } from '@/lib/api';

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false } },
});

export default function App({ Component, pageProps }: { Component: React.ComponentType; pageProps: Record<string, unknown> }) {
  const router = useRouter();
  const isLoginPage = router.pathname === '/login';

  useEffect(() => {
    if (!isLoginPage && !auth.isLoggedIn()) {
      router.push('/login');
    }
  }, [isLoginPage, router]);

  if (!isLoginPage && !auth.isLoggedIn()) {
    return null;
  }

  return (
    <QueryClientProvider client={queryClient}>
      <Component {...pageProps} />
    </QueryClientProvider>
  );
}

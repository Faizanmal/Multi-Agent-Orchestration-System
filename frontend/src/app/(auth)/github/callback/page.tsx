"use client";

import { Suspense, useEffect, useRef, useState } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import { Loader2, CheckCircle2, XCircle } from 'lucide-react';
import { useAuth } from '@/contexts/AuthContext';

const API_BASE = process.env.NEXT_PUBLIC_API_URL || 'http://127.0.0.1:8000';

function GitHubCallbackContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { isLoading, isAuthenticated, handleOAuthCallback } = useAuth();
  const exchangeStarted = useRef(false);
  const [error, setError] = useState('');

  useEffect(() => {
    const code = searchParams.get('code');
    const state = searchParams.get('state');
    const denied = searchParams.get('error');
    if (denied) return;
    if (code || state) {
      if (!code || !state || exchangeStarted.current) {
        return;
      }
      if (isLoading) return;
      exchangeStarted.current = true;
      void fetch(`${API_BASE}/api/auth/github/callback/?code=${encodeURIComponent(code)}&state=${encodeURIComponent(state)}`, {
        headers: { Accept: 'application/json', 'X-Auth-Transport': 'cookie' },
        credentials: 'include',
      }).then(async response => {
        const body = await response.json().catch(() => ({}));
        if (!response.ok || typeof body.access_token !== 'string') {
          throw new Error('GitHub sign-in could not be completed.');
        }
        await handleOAuthCallback(body.access_token);
      }).catch(reason => {
        setError(reason instanceof Error ? reason.message : 'GitHub sign-in failed.');
      });
    }
  }, [handleOAuthCallback, isLoading, searchParams]);

  useEffect(() => {
    if (isAuthenticated) {
      const timer = window.setTimeout(() => router.replace('/dashboard'), 500);
      return () => window.clearTimeout(timer);
    }
    if (!isLoading && !exchangeStarted.current && !error) {
      setError('The sign-in session could not be established. Please try again.');
    }
  }, [error, isAuthenticated, isLoading, router]);

  const code = searchParams.get('code');
  const state = searchParams.get('state');
  const displayError = error || (searchParams.get('error') ? 'GitHub sign-in was denied.' : ((code || state) && (!code || !state) ? 'The GitHub sign-in response was incomplete.' : ''));
  return <div className="min-h-screen flex items-center justify-center bg-background"><div className="text-center space-y-4 p-8">
    {displayError ? <><XCircle className="h-12 w-12 text-destructive mx-auto" /><p role="alert" className="text-lg text-destructive">{displayError}</p><button className="underline" onClick={() => router.replace('/login')}>Return to login</button></> : isAuthenticated ? <><CheckCircle2 className="h-12 w-12 text-green-500 mx-auto" /><p>Signed in with GitHub.</p></> : <><Loader2 className="h-12 w-12 animate-spin text-primary mx-auto" /><p>Completing GitHub sign-in…</p></>}
  </div></div>;
}

export default function GitHubCallbackPage() {
  return <Suspense fallback={<div className="min-h-screen flex items-center justify-center"><Loader2 className="h-12 w-12 animate-spin" /></div>}><GitHubCallbackContent /></Suspense>;
}

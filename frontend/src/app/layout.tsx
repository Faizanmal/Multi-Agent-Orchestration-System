import './globals.css';
import type { Metadata } from 'next';
import { Source_Code_Pro, Source_Sans_3 } from 'next/font/google';
import { QueryProvider } from '@/providers/QueryProvider';
import { AuthProvider } from '@/contexts/AuthContext';
import { WorkspaceProvider } from '@/contexts/WorkspaceContext';
import Script from 'next/script';

const sourceSans = Source_Sans_3({
  subsets: ['latin'],
  variable: '--font-sans',
  display: 'swap',
});

const sourceCode = Source_Code_Pro({
  subsets: ['latin'],
  variable: '--font-mono',
  display: 'swap',
});

export const metadata: Metadata = {
  title: {
    template: '%s | Multi-Agent Orchestration',
    default: 'Multi-Agent Orchestration | Build agent workflows',
  },
  description: 'Build AI agents, chat with them, and connect repeatable workflows using the model providers configured for your workspace.',
  keywords: ['AI', 'Agents', 'Orchestration', 'Workflows', 'Automation', 'Multi-Agent System'],
  openGraph: {
    title: 'Multi-Agent Orchestration | Build agent workflows',
    description: 'Build AI agents, chat with them, and connect repeatable workflows.',
    type: 'website',
    siteName: 'Multi-Agent Orchestration',
  },
  twitter: {
    card: 'summary_large_image',
    title: 'Multi-Agent Orchestration | Build AI agents and workflows',
    description: 'Create agents, run conversations, and connect workflows using providers configured in your workspace.',
  },
  robots: {
    index: true,
    follow: true,
  }
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const plausibleDomain = process.env.NEXT_PUBLIC_PLAUSIBLE_DOMAIN;

  return (
    <html lang="en" className={`${sourceSans.variable} ${sourceCode.variable}`}>
      <body className="font-sans antialiased">
        <QueryProvider>
          <AuthProvider>
            <WorkspaceProvider>
              {children}
            </WorkspaceProvider>
          </AuthProvider>
        </QueryProvider>
        {plausibleDomain && (
          <Script 
            defer 
            data-domain={plausibleDomain} 
            src="https://plausible.io/js/script.js" 
            strategy="afterInteractive"
          />
        )}
      </body>
    </html>
  );
}

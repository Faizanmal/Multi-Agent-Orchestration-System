import './globals.css';
import type { Metadata } from 'next';
import { QueryProvider } from '@/providers/QueryProvider';
import { AuthProvider } from '@/contexts/AuthContext';
import { WorkspaceProvider } from '@/contexts/WorkspaceContext';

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
  return (
    <html lang="en">
      <body className="font-sans antialiased">
        <QueryProvider>
          <AuthProvider>
            <WorkspaceProvider>
              {children}
            </WorkspaceProvider>
          </AuthProvider>
        </QueryProvider>
      </body>
    </html>
  );
}

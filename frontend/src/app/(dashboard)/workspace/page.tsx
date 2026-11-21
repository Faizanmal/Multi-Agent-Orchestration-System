"use client";

import { useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { Activity, ArrowRight, BarChart3, Bot, MessageSquare, Plug, RefreshCw, Workflow } from 'lucide-react';
import { AppLayout } from '@/components/layout/AppLayout';
import AgentChatInterface from '@/components/chat/AgentChatInterface';
import { EnhancedAgentPanel } from '@/components/agents/EnhancedAgentPanel';
import ProjectOverview from '@/components/project/ProjectOverview';
import { ApiHealthStatus } from '@/components/status/ApiHealthStatus';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { getAgents, type Agent } from '@/lib/api';

const shortcuts = [
  { title: 'Workflows', description: 'Build and run repeatable agent workflows.', href: '/workflows', icon: Workflow },
  { title: 'Integrations', description: 'Connect the services your agents can use.', href: '/integrations', icon: Plug },
  { title: 'Analytics', description: 'Review usage and execution performance.', href: '/analytics', icon: BarChart3 },
  { title: 'Data pipelines', description: 'Configure data sources and pipeline runs.', href: '/pipelines', icon: Activity },
];

export default function WorkspacePage() {
  const [agents, setAgents] = useState<Agent[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const loadAgents = useCallback(async () => {
    try {
      const response = await getAgents();
      setAgents(response.results || []);
    } catch (error) {
      setLoadError(error instanceof Error ? error.message : 'Could not load your agents.');
    } finally {
      setIsLoading(false);
    }
  }, []);

  const refreshAgents = () => {
    setIsLoading(true);
    setLoadError(null);
    void loadAgents();
  };

  useEffect(() => {
    let cancelled = false;
    getAgents()
      .then((response) => { if (!cancelled) setAgents(response.results || []); })
      .catch((error: unknown) => {
        if (!cancelled) setLoadError(error instanceof Error ? error.message : 'Could not load your agents.');
      })
      .finally(() => { if (!cancelled) setIsLoading(false); });
    return () => { cancelled = true; };
  }, []);

  const activeAgents = agents.filter((agent) => agent.status === 'active').length;
  const processingAgents = agents.filter((agent) => agent.status === 'processing').length;

  return (
    <AppLayout>
      <div className="mx-auto w-full max-w-7xl space-y-6">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <p className="text-sm font-medium text-primary">Workspace</p>
            <h1 className="mt-1 text-3xl font-bold tracking-tight">Your agent workspace</h1>
            <p className="mt-2 max-w-2xl text-muted-foreground">
              Create agents, start conversations, and keep your project work moving.
            </p>
          </div>
          <Button asChild className="w-full gap-2 sm:w-auto">
            <Link href="/agents">
              <Bot className="h-4 w-4" />
              Create an agent
            </Link>
          </Button>
        </div>

        <Tabs defaultValue="overview" className="space-y-6">
          <TabsList aria-label="Workspace sections" className="grid w-full grid-cols-2 sm:w-auto sm:grid-cols-4">
            <TabsTrigger value="overview">Overview</TabsTrigger>
            <TabsTrigger value="chat">Chat</TabsTrigger>
            <TabsTrigger value="agents">Agents</TabsTrigger>
            <TabsTrigger value="project">Project</TabsTrigger>
          </TabsList>

          <TabsContent value="overview" className="space-y-6">
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <Card>
                <CardHeader className="pb-2"><CardDescription>Your agents</CardDescription><CardTitle className="text-3xl">{isLoading || loadError ? '—' : agents.length}</CardTitle></CardHeader>
                <CardContent><p className="text-sm text-muted-foreground">Agents in your workspace</p></CardContent>
              </Card>
              <Card>
                <CardHeader className="pb-2"><CardDescription>Active</CardDescription><CardTitle className="text-3xl">{isLoading || loadError ? '—' : activeAgents}</CardTitle></CardHeader>
                <CardContent><p className="text-sm text-muted-foreground">Ready to receive work</p></CardContent>
              </Card>
              <Card>
                <CardHeader className="pb-2"><CardDescription>Processing</CardDescription><CardTitle className="text-3xl">{isLoading || loadError ? '—' : processingAgents}</CardTitle></CardHeader>
                <CardContent><p className="text-sm text-muted-foreground">Currently handling a task</p></CardContent>
              </Card>
              <ApiHealthStatus />
            </div>

            <div className="grid gap-6 lg:grid-cols-2">
              <Card>
                <CardHeader className="flex flex-row items-center justify-between gap-4">
                  <div>
                    <CardTitle>Agent status</CardTitle>
                    <CardDescription>Live status from your account</CardDescription>
                  </div>
                  <Button variant="ghost" size="icon" onClick={refreshAgents} disabled={isLoading} aria-label="Refresh agents" title="Refresh agents">
                    <RefreshCw className={`h-4 w-4 ${isLoading ? 'animate-spin' : ''}`} />
                  </Button>
                </CardHeader>
                <CardContent>
                  {loadError ? (
                    <div className="rounded-md border border-destructive/30 bg-destructive/5 p-4 text-sm">
                      <p className="text-destructive">{loadError}</p>
                      <Button variant="link" className="mt-2 h-auto p-0" onClick={refreshAgents}>Try again</Button>
                    </div>
                  ) : isLoading ? (
                    <div role="status" className="flex items-center gap-2 py-6 text-sm text-muted-foreground">
                      <RefreshCw className="h-4 w-4 animate-spin" /> Loading your agents…
                    </div>
                  ) : agents.length === 0 ? (
                    <div className="rounded-lg border border-dashed p-6 text-center">
                      <Bot className="mx-auto h-8 w-8 text-muted-foreground" />
                      <p className="mt-3 font-medium">No agents yet</p>
                      <p className="mt-1 text-sm text-muted-foreground">Create an agent to start a conversation.</p>
                      <Button asChild size="sm" className="mt-4"><Link href="/agents">Create your first agent</Link></Button>
                    </div>
                  ) : (
                    <ul className="divide-y">
                      {agents.slice(0, 6).map((agent) => (
                        <li key={agent.id} className="flex items-center justify-between gap-4 py-3 first:pt-0 last:pb-0">
                          <div className="min-w-0">
                            <p className="truncate text-sm font-medium">{agent.name}</p>
                            <p className="text-xs capitalize text-muted-foreground">{agent.type}</p>
                          </div>
                          <Badge variant={agent.status === 'active' ? 'default' : 'outline'} className="shrink-0 capitalize">{agent.status}</Badge>
                        </li>
                      ))}
                    </ul>
                  )}
                  {agents.length > 6 && (
                    <Button asChild variant="link" className="mt-4 h-auto p-0">
                      <Link href="/agents">View all {agents.length} agents <ArrowRight className="ml-1 h-4 w-4" /></Link>
                    </Button>
                  )}
                </CardContent>
              </Card>

              <div className="grid gap-4 sm:grid-cols-2">
                {shortcuts.map(({ title, description, href, icon: Icon }) => (
                  <Card key={href} className="transition-colors hover:border-primary/40">
                    <CardHeader>
                      <div className="mb-2 flex h-9 w-9 items-center justify-center rounded-lg bg-primary/10 text-primary"><Icon className="h-5 w-5" /></div>
                      <CardTitle className="text-base">{title}</CardTitle>
                      <CardDescription>{description}</CardDescription>
                    </CardHeader>
                    <CardContent>
                      <Button asChild variant="link" className="h-auto p-0">
                        <Link href={href}>Open {title.toLowerCase()} <ArrowRight className="ml-1 h-4 w-4" /></Link>
                      </Button>
                    </CardContent>
                  </Card>
                ))}
              </div>
            </div>
          </TabsContent>

          <TabsContent value="chat" className="min-h-[32rem]">
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2"><MessageSquare className="h-5 w-5" />Chat with an agent</CardTitle>
                <CardDescription>Choose one of your agents or use automatic selection.</CardDescription>
              </CardHeader>
              <CardContent><AgentChatInterface /></CardContent>
            </Card>
          </TabsContent>

          <TabsContent value="agents"><EnhancedAgentPanel /></TabsContent>
          <TabsContent value="project"><ProjectOverview /></TabsContent>
        </Tabs>
      </div>
    </AppLayout>
  );
}

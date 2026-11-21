"use client";

/* eslint-disable @typescript-eslint/no-explicit-any */

import React, { useState, useEffect } from 'react';
import { useRouter } from 'next/navigation';
import { motion, type Variants } from 'framer-motion';
import { formatDistanceToNow } from 'date-fns';
import {
  Bot,
  Workflow,
  Activity,
  Zap,
  Clock,
  CheckCircle2,
  MessageSquare,
  Sparkles,
  Play,
  Pause,
  RefreshCw,
  Plus,
  ChevronRight,
  Brain,
  Eye,
  Cpu,
  Database,
} from 'lucide-react';
import apiClient, { type Agent } from '@/lib/api';
import { AppLayout } from '@/components/layout/AppLayout';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { cn } from '@/lib/utils';
import { GettingStartedCard } from '@/components/onboarding/GettingStartedCard';
import { useAuth } from '@/contexts/AuthContext';
import { axiosErrorDetail } from '@/types/api';
import { toast } from 'sonner';

// Animation variants
const containerVariants: Variants = {
  hidden: { opacity: 0 },
  visible: {
    opacity: 1,
    transition: {
      staggerChildren: 0.1,
    },
  },
};

const itemVariants: Variants = {
  hidden: { opacity: 0, y: 20 },
  visible: {
    opacity: 1,
    y: 0,
    transition: {
      duration: 0.5,
      ease: [0.42, 0, 0.58, 1],
    },
  },
};

// Agent types with icons
const agentTypes = [
  { type: 'orchestrator', icon: Brain, color: 'text-purple-500', bg: 'bg-purple-500/10' },
  { type: 'vision', icon: Eye, color: 'text-blue-500', bg: 'bg-blue-500/10' },
  { type: 'reasoning', icon: Cpu, color: 'text-green-500', bg: 'bg-green-500/10' },
  { type: 'action', icon: Zap, color: 'text-orange-500', bg: 'bg-orange-500/10' },
  { type: 'memory', icon: Database, color: 'text-cyan-500', bg: 'bg-cyan-500/10' },
  { type: 'custom', icon: Cpu, color: 'text-gray-500', bg: 'bg-gray-500/10' },
];

// Quick actions
const quickActions = [
  { title: 'Create Agent', icon: Bot, href: '/agents', gradient: 'from-indigo-500 to-purple-500' },
  { title: 'Build Workflow', icon: Workflow, href: '/workflows', gradient: 'from-blue-500 to-cyan-500' },
  { title: 'Start Chat', icon: MessageSquare, href: '/chat', gradient: 'from-green-500 to-emerald-500' },
  { title: 'Connect Apps', icon: Database, href: '/integrations', gradient: 'from-orange-500 to-amber-500' },
];

type DashboardAgent = Agent & { tasks?: number };

function formatActivityTime(value: unknown): string {
  if (typeof value !== 'string' || !value) return 'Time unavailable';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return 'Time unavailable';
  return formatDistanceToNow(date, { addSuffix: true });
}

export default function DashboardPage() {
  const router = useRouter();
  const { user } = useAuth();
  const [agents, setAgents] = useState<DashboardAgent[]>([]);
  const [workflowCount, setWorkflowCount] = useState(0);
  const [dashboardData, setDashboardData] = useState<Record<string, unknown> | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [agentActionId, setAgentActionId] = useState<string | null>(null);
  const [agentsUnavailable, setAgentsUnavailable] = useState(false);

  const loadData = async () => {
    setIsLoading(true);
    try {
      const [agentsResult, dashboardResult, workflowsResult] = await Promise.allSettled([
        apiClient.getAgents(),
        apiClient.getAnalyticsDashboard(),
        apiClient.getWorkflows(),
      ]);
      const failures: string[] = [];
      if (agentsResult.status === 'fulfilled') {
        const agentsRes = agentsResult.value;
        setAgents((agentsRes.results || agentsRes || []) as DashboardAgent[]);
        setAgentsUnavailable(false);
      } else {
        failures.push('agents');
        setAgentsUnavailable(true);
        console.error('Failed to load agents:', agentsResult.reason);
      }
      if (dashboardResult.status === 'fulfilled') {
        const result = dashboardResult.value as unknown as Record<string, unknown>;
        if (typeof result.error === 'string') {
          failures.push('activity');
          console.error('Dashboard analytics returned an error:', result.error);
        } else {
          setDashboardData(result);
        }
      } else {
        failures.push('activity');
        console.error('Failed to load dashboard analytics:', dashboardResult.reason);
      }
      if (workflowsResult.status === 'fulfilled') {
        const payload = workflowsResult.value.data;
        const workflows = Array.isArray(payload) ? payload : payload?.results;
        setWorkflowCount(Array.isArray(workflows) ? workflows.length : 0);
      } else {
        failures.push('workflows');
        console.error('Failed to load workflows:', workflowsResult.reason);
      }
      setLoadError(failures.length ? `Could not load ${failures.join(' and ')}. Your workspace is still available; try refreshing.` : null);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    setTimeout(() => { loadData(); }, 0)
  }, []);

  const toggleAgent = async (agent: DashboardAgent) => {
    if (agentActionId) return;
    setAgentActionId(agent.id);
    try {
      const updatedAgent = agent.is_active
        ? await apiClient.deactivateAgent(agent.id)
        : await apiClient.activateAgent(agent.id);
      setAgents((current) => current.map((item) => item.id === updatedAgent.id ? { ...item, ...updatedAgent } : item));
      toast.success(`${agent.name} ${updatedAgent.is_active ? 'activated' : 'deactivated'}`);
    } catch (error) {
      toast.error(axiosErrorDetail(error) || `Could not update ${agent.name}. Try again.`);
    } finally {
      setAgentActionId(null);
    }
  };

  const stats = dashboardData ? [
    {
      title: 'Active Agents',
      value: String((dashboardData.overview as Record<string, any>)?.agents?.by_status?.active || 0),
      change: `Total ${(dashboardData.overview as Record<string, any>)?.agents?.total || 0}`,
      changeType: 'positive' as const,
      icon: Bot,
      gradient: 'from-indigo-500 to-purple-500',
      description: 'Running workflows',
    },
    {
      title: 'Tasks Completed',
      value: String((dashboardData.overview as Record<string, any>)?.tasks?.by_status?.completed || 0),
      change: `${(((dashboardData.overview as Record<string, any>)?.tasks?.success_rate || 0) * 100).toFixed(1)}%`,
      changeType: 'positive' as const,
      icon: CheckCircle2,
      gradient: 'from-green-500 to-emerald-500',
      description: 'Success rate',
    },
    {
      title: 'Total Tasks',
      value: String((dashboardData.overview as Record<string, any>)?.tasks?.total || 0),
      change: 'Active',
      changeType: 'positive' as const,
      icon: Zap,
      gradient: 'from-orange-500 to-amber-500',
      description: 'All tasks',
    },
    {
      title: 'Total Messages',
      value: String((dashboardData.overview as Record<string, any>)?.messages?.total || 0),
      change: 'Activity',
      changeType: 'positive' as const,
      icon: Activity,
      gradient: 'from-blue-500 to-cyan-500',
      description: 'In sessions',
    },
  ] : [
    { title: 'Active Agents', value: '-', change: '-', changeType: 'positive' as const, icon: Bot, gradient: 'from-indigo-500 to-purple-500', description: 'Loading...' },
    { title: 'Tasks Completed', value: '-', change: '-', changeType: 'positive' as const, icon: CheckCircle2, gradient: 'from-green-500 to-emerald-500', description: 'Loading...' },
    { title: 'Total Tasks', value: '-', change: '-', changeType: 'positive' as const, icon: Zap, gradient: 'from-orange-500 to-amber-500', description: 'Loading...' },
    { title: 'Total Messages', value: '-', change: '-', changeType: 'positive' as const, icon: Activity, gradient: 'from-blue-500 to-cyan-500', description: 'Loading...' },
  ];

  const productMetrics = dashboardData?.product_metrics as Record<string, unknown> | undefined;
  const firstSuccessSeconds = productMetrics?.time_to_first_success_seconds;
  const firstSuccessLabel = typeof firstSuccessSeconds === 'number'
    ? firstSuccessSeconds < 60
      ? `${firstSuccessSeconds}s`
      : firstSuccessSeconds < 3600
        ? `${Math.round(firstSuccessSeconds / 60)}m`
        : `${(firstSuccessSeconds / 3600).toFixed(1)}h`
    : dashboardData
      ? 'No successful run yet'
      : '—';
  const successRate = productMetrics?.success_rate;
  const topFailureReasons = Array.isArray(productMetrics?.top_failure_reasons)
    ? productMetrics.top_failure_reasons as Array<Record<string, unknown>>
    : [];
  const systemHealth = dashboardData?.system_health as Record<string, any> | undefined;
  const databaseHealth = systemHealth?.database_health as Record<string, any> | undefined;
  const agentHealth = systemHealth?.agent_health as Record<string, any> | undefined;

  const getAgentTypeInfo = (type: string) => {
    return agentTypes.find(t => t.type === type) || agentTypes[0];
  };

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'active': return 'bg-green-500';
      case 'processing': return 'bg-blue-500 animate-pulse';
      case 'error': return 'bg-red-500';
      default: return 'bg-slate-400';
    }
  };

  return (
    <AppLayout>
      <motion.div
        variants={containerVariants}
        initial="hidden"
        animate="visible"
        className="space-y-6"
      >
        {loadError && (
          <div role="status" className="flex flex-col gap-3 rounded-lg border border-amber-500/30 bg-amber-500/5 p-4 sm:flex-row sm:items-center sm:justify-between">
            <p className="text-sm text-muted-foreground">{loadError}</p>
            <Button variant="outline" size="sm" className="gap-2" onClick={loadData}>
              <RefreshCw className={`h-4 w-4 ${isLoading ? 'animate-spin' : ''}`} />
              Retry
            </Button>
          </div>
        )}
        {/* Header */}
        <motion.div variants={itemVariants} className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
          <div>
            <h1 className="text-3xl font-bold flex items-center gap-3">
              <Sparkles className="h-8 w-8 text-primary" />
              Welcome back{user?.first_name || user?.display_name || user?.username ? `, ${user.first_name || user.display_name || user.username}` : ''}
            </h1>
            <p className="text-muted-foreground mt-1">
              Here&apos;s what&apos;s happening with your AI agents today.
            </p>
          </div>
          <div className="flex items-center gap-3">
            <Button variant="outline" className="gap-2" onClick={loadData}>
              <RefreshCw className={`h-4 w-4 ${isLoading ? 'animate-spin' : ''}`} />
              Refresh
            </Button>
            <Button 
              className="gap-2 bg-gradient-to-r from-indigo-500 to-purple-500 hover:opacity-90"
              onClick={() => router.push('/agents')}
            >
              <Plus className="h-4 w-4" />
              New Agent
            </Button>
          </div>
        </motion.div>

        {!isLoading && !loadError && (
          <motion.div variants={itemVariants}>
            <GettingStartedCard
              hasAgents={agents.length > 0}
              hasMessages={Number((dashboardData?.overview as Record<string, any>)?.messages?.total || 0) > 0}
              hasWorkflows={workflowCount > 0}
            />
          </motion.div>
        )}

        {/* Stats Grid */}
        <motion.div variants={itemVariants} className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {stats.map((stat, index) => (
            <motion.div
              key={stat.title}
              initial={{ opacity: 0, y: 20 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: index * 0.1 }}
            >
              <Card className="relative overflow-hidden group hover:shadow-lg transition-all duration-300">
                {/* Gradient Background */}
                <div className={cn(
                  "absolute inset-0 opacity-0 group-hover:opacity-5 transition-opacity bg-gradient-to-br",
                  stat.gradient
                )} />
                
                <CardContent className="p-6">
                  <div className="flex items-center justify-between">
                    <div className={cn(
                      "flex h-12 w-12 items-center justify-center rounded-xl bg-gradient-to-br",
                      stat.gradient
                    )}>
                      <stat.icon className="h-6 w-6 text-white" />
                    </div>
                    <Badge variant="secondary">
                      {stat.change}
                    </Badge>
                  </div>
                  <div className="mt-4">
                    <h3 className="text-3xl font-bold">{stat.value}</h3>
                    <p className="text-sm text-muted-foreground">{stat.title}</p>
                    <p className="text-xs text-muted-foreground mt-1">{stat.description}</p>
                  </div>
                </CardContent>
              </Card>
            </motion.div>
          ))}
        </motion.div>

        <motion.div variants={itemVariants}>
          <h2 className="mb-4 text-lg font-semibold">Workspace momentum</h2>
          <div className="grid gap-4 sm:grid-cols-3">
            <Card>
              <CardContent className="p-5">
                <p className="text-sm text-muted-foreground">Time to first successful run</p>
                <p className="mt-2 text-2xl font-semibold">{firstSuccessLabel}</p>
                <p className="mt-1 text-xs text-muted-foreground">Measured from account creation</p>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="p-5">
                <p className="text-sm text-muted-foreground">Run success rate</p>
                <p className="mt-2 text-2xl font-semibold">
                  {typeof successRate === 'number' ? `${(successRate * 100).toFixed(0)}%` : '—'}
                </p>
                <p className="mt-1 text-xs text-muted-foreground">
                  {(Number(productMetrics?.successful_runs) || 0).toLocaleString()} successful · {(Number(productMetrics?.failed_runs) || 0).toLocaleString()} failed
                </p>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="p-5">
                <p className="text-sm text-muted-foreground">Active days · last 30 days</p>
                <p className="mt-2 text-2xl font-semibold">
                  {typeof productMetrics?.active_days_last_30d === 'number' ? productMetrics.active_days_last_30d : '—'}
                </p>
                <p className="mt-1 text-xs text-muted-foreground">Days with a message or task</p>
              </CardContent>
            </Card>
          </div>
          {topFailureReasons.length > 0 && (
            <Card className="mt-4">
              <CardContent className="p-5">
                <p className="text-sm font-medium">Common failure reasons</p>
                <ul className="mt-3 space-y-2">
                  {topFailureReasons.slice(0, 3).map((failure, index) => (
                    <li key={`${String(failure.reason)}-${index}`} className="flex justify-between gap-4 text-sm">
                      <span className="truncate text-muted-foreground">{String(failure.reason)}</span>
                      <span className="shrink-0">{String(failure.count)} runs</span>
                    </li>
                  ))}
                </ul>
              </CardContent>
            </Card>
          )}
        </motion.div>

        {/* Quick Actions */}
        <motion.div variants={itemVariants}>
          <h2 className="text-lg font-semibold mb-4">Quick Actions</h2>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {quickActions.map((action, index) => (
              <motion.a
                key={action.title}
                href={action.href}
                initial={{ opacity: 0, scale: 0.95 }}
                animate={{ opacity: 1, scale: 1 }}
                transition={{ delay: 0.3 + index * 0.1 }}
                whileHover={{ scale: 1.02, y: -2 }}
                whileTap={{ scale: 0.98 }}
                className="group"
              >
                <Card className="relative overflow-hidden cursor-pointer hover:shadow-lg transition-all duration-300 border-dashed">
                  <div className={cn(
                    "absolute inset-0 opacity-0 group-hover:opacity-10 transition-opacity bg-gradient-to-br",
                    action.gradient
                  )} />
                  <CardContent className="flex items-center gap-4 p-4">
                    <div className={cn(
                      "flex h-10 w-10 items-center justify-center rounded-lg bg-gradient-to-br",
                      action.gradient
                    )}>
                      <action.icon className="h-5 w-5 text-white" />
                    </div>
                    <span className="font-medium">{action.title}</span>
                    <ChevronRight className="h-4 w-4 ml-auto text-muted-foreground group-hover:translate-x-1 transition-transform" />
                  </CardContent>
                </Card>
              </motion.a>
            ))}
          </div>
        </motion.div>

        {/* Main Content Grid */}
        <div className="grid gap-6 lg:grid-cols-3">
          {/* Active Agents */}
          <motion.div variants={itemVariants} className="lg:col-span-2">
            <Card className="h-full">
              <CardHeader className="flex flex-row items-center justify-between">
                <div>
                  <CardTitle>Your Agents</CardTitle>
                  <CardDescription>Check status and activate or deactivate your agents</CardDescription>
                </div>
                <Button variant="ghost" size="sm" className="gap-2" onClick={() => router.push('/agents')}>
                  View All
                  <ChevronRight className="h-4 w-4" />
                </Button>
              </CardHeader>
              <CardContent>
                <div className="space-y-4">
                  {agents.length === 0 && !isLoading && !agentsUnavailable && (
                    <div className="rounded-lg border border-dashed p-8 text-center">
                      <Bot className="mx-auto mb-3 h-8 w-8 text-muted-foreground" />
                      <p className="font-medium">No agents yet</p>
                      <p className="mt-1 text-sm text-muted-foreground">Create an agent to start automating work in this workspace.</p>
                      <Button className="mt-4" size="sm" onClick={() => router.push('/agents')}>Create an agent</Button>
                    </div>
                  )}
                  {agentsUnavailable && !isLoading && (
                    <div role="status" className="rounded-lg border border-amber-500/30 bg-amber-500/5 p-4 text-sm text-muted-foreground">
                      Agent data is unavailable. Use Refresh to try again.
                    </div>
                  )}
                  {agents.map((agent, index) => {
                    const typeInfo = getAgentTypeInfo(agent.type);
                    const Icon = typeInfo.icon;
                    
                    return (
                      <motion.div
                        key={agent.id}
                        initial={{ opacity: 0, x: -20 }}
                        animate={{ opacity: 1, x: 0 }}
                        transition={{ delay: 0.4 + index * 0.1 }}
                        className="flex items-center gap-4 p-4 rounded-xl bg-muted/50 hover:bg-muted transition-colors group"
                      >
                        <div className={cn("flex h-10 w-10 items-center justify-center rounded-lg", typeInfo.bg)}>
                          <Icon className={cn("h-5 w-5", typeInfo.color)} />
                        </div>
                        
                        <div className="flex-1 min-w-0">
                          <div className="flex items-center gap-2">
                            <span className="font-medium truncate">{agent.name}</span>
                            <span className={cn("h-2 w-2 rounded-full", getStatusColor(agent.status))} />
                          </div>
                          <div className="flex items-center gap-4 text-sm text-muted-foreground">
                            <span className="capitalize">{agent.type}</span>
                            <span>{agent.capabilities?.length || 0} capabilities</span>
                          </div>
                        </div>

                        <div className="hidden sm:flex items-center gap-4">
                          <div className="text-right">
                            <div className="text-sm font-medium">{agent.is_active ? 'Enabled' : 'Disabled'}</div>
                            <div className="text-xs text-muted-foreground">Availability</div>
                          </div>
                        </div>

                        <div className="flex items-center gap-2">
                          {agent.is_active ? (
                            <Button
                              variant="ghost"
                              size="icon"
                              className="h-8 w-8"
                              aria-label={`Deactivate ${agent.name}`}
                              title={`Deactivate ${agent.name}`}
                              disabled={agentActionId !== null}
                              onClick={() => void toggleAgent(agent)}
                            >
                              <Pause className="h-4 w-4" />
                            </Button>
                          ) : (
                            <Button
                              variant="ghost"
                              size="icon"
                              className="h-8 w-8"
                              aria-label={`Activate ${agent.name}`}
                              title={`Activate ${agent.name}`}
                              disabled={agentActionId !== null}
                              onClick={() => void toggleAgent(agent)}
                            >
                              <Play className="h-4 w-4" />
                            </Button>
                          )}
                        </div>
                      </motion.div>
                    );
                  })}
                </div>
              </CardContent>
            </Card>
          </motion.div>

          {/* Recent Activity */}
          <motion.div variants={itemVariants}>
            <Card className="h-full">
              <CardHeader>
                <CardTitle>Recent Activity</CardTitle>
                <CardDescription>Latest updates from your agents</CardDescription>
              </CardHeader>
              <CardContent>
                <div className="space-y-4">
                  {((dashboardData?.recent_activities as Array<Record<string, unknown>>) || []).map((activity, index: number) => (
                    <motion.div
                      key={String(activity.id ?? index)}
                      initial={{ opacity: 0, x: 20 }}
                      animate={{ opacity: 1, x: 0 }}
                      transition={{ delay: 0.5 + index * 0.1 }}
                      className="flex items-start gap-3"
                    >
                      <div className={cn(
                        "mt-1 h-2 w-2 rounded-full shrink-0",
                        activity.status === 'success' && "bg-green-500",
                        activity.status === 'warning' && "bg-yellow-500",
                        activity.status === 'info' && "bg-blue-500",
                        activity.status === 'error' && "bg-red-500"
                      )} />
                      <div className="flex-1 min-w-0">
                        <p className="text-sm font-medium">{String(activity.action ?? '')}</p>
                        <p className="text-xs text-muted-foreground truncate">{String(activity.agent ?? '')}</p>
                      </div>
                      <div className="flex items-center gap-1 text-xs text-muted-foreground">
                        <Clock className="h-3 w-3" />
                        {formatActivityTime(activity.time)}
                      </div>
                    </motion.div>
                  ))}
                  {(!dashboardData?.recent_activities || (dashboardData.recent_activities as unknown[]).length === 0) && (
                    <div className="text-center text-muted-foreground text-sm py-4">
                      No recent activity.
                    </div>
                  )}
                </div>

                <Button variant="ghost" className="w-full mt-4 text-muted-foreground" onClick={() => router.push('/analytics')}>
                  View All Activity
                  <ChevronRight className="h-4 w-4 ml-2" />
                </Button>
              </CardContent>
            </Card>
          </motion.div>
        </div>

        {/* Workspace health */}
        <motion.div variants={itemVariants}>
          <Card>
            <CardHeader>
              <div className="flex items-center justify-between">
                <div>
                  <CardTitle>Workspace health</CardTitle>
                  <CardDescription>Live checks from your workspace data</CardDescription>
                </div>
                <Badge variant={systemHealth?.overall_status === 'healthy' ? 'secondary' : systemHealth ? 'destructive' : 'outline'}>
                  {systemHealth?.overall_status === 'healthy' ? 'Healthy' : systemHealth ? 'Needs attention' : 'Unavailable'}
                </Badge>
              </div>
            </CardHeader>
            <CardContent>
              <div className="grid gap-4 sm:grid-cols-3">
                <div className="rounded-lg border p-4">
                  <p className="text-sm text-muted-foreground">Database</p>
                  <p className="mt-2 text-xl font-semibold capitalize">{databaseHealth?.status || 'Unavailable'}</p>
                </div>
                <div className="rounded-lg border p-4">
                  <p className="text-sm text-muted-foreground">Healthy agents</p>
                  <p className="mt-2 text-xl font-semibold">
                    {typeof agentHealth?.health_percentage === 'number'
                      ? `${agentHealth.health_percentage.toFixed(0)}%`
                      : 'No agents yet'}
                  </p>
                </div>
                <div className="rounded-lg border p-4">
                  <p className="text-sm text-muted-foreground">Task errors · last 24 hours</p>
                  <p className="mt-2 text-xl font-semibold">{typeof systemHealth?.recent_errors === 'number' ? systemHealth.recent_errors : 'Unavailable'}</p>
                </div>
              </div>
              <div className="mt-4 flex flex-col gap-2 border-t pt-4 text-xs text-muted-foreground sm:flex-row sm:items-center sm:justify-between">
                <span>{systemHealth?.last_updated ? `Updated ${new Date(systemHealth.last_updated).toLocaleString()}` : 'Health data is not available right now.'}</span>
                <Button variant="outline" size="sm" className="self-start" onClick={() => router.push('/analytics')}>
                  Open analytics <ChevronRight className="ml-1 h-4 w-4" />
                </Button>
              </div>
            </CardContent>
          </Card>
        </motion.div>
      </motion.div>
    </AppLayout>
  );
}

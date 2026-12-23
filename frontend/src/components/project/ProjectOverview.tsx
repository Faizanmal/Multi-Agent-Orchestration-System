"use client";

import { useState } from 'react';
import Link from 'next/link';
import { Bot, MessageSquare, Workflow, Plug, BarChart3, ListChecks } from 'lucide-react';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import AdvancedTaskManager from '@/components/tasks/AdvancedTaskManager';
import AnalyticsDashboard from '@/components/analytics/AnalyticsDashboard';
import WorkflowBuilder from '@/components/workflows/WorkflowDraftStudio';

const nextActions = [
  {
    title: 'Create an agent',
    description: 'Give an agent a clear role and capabilities for a specific kind of work.',
    href: '/agents',
    label: 'Create agent',
    icon: Bot,
  },
  {
    title: 'Start a conversation',
    description: 'Try a concrete task with one of your agents and review its response.',
    href: '/chat',
    label: 'Open chat',
    icon: MessageSquare,
  },
  {
    title: 'Build a workflow',
    description: 'Turn a repeatable process into steps you can run again.',
    href: '/workflows',
    label: 'Open workflows',
    icon: Workflow,
  },
  {
    title: 'Connect a service',
    description: 'Add an integration when your workflow needs an external tool.',
    href: '/integrations',
    label: 'Browse integrations',
    icon: Plug,
  },
];

export default function ProjectOverview() {
  const [activeTab, setActiveTab] = useState('overview');

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-semibold">Plan your next step</h2>
        <p className="mt-1 text-muted-foreground">
          Start with the task you want to complete, then add agents and tools as needed.
        </p>
      </div>

      <Tabs value={activeTab} onValueChange={setActiveTab}>
        <TabsList aria-label="Project tools" className="flex max-w-full flex-wrap gap-1">
          <TabsTrigger value="overview" className="gap-2"><ListChecks className="h-4 w-4" />Getting started</TabsTrigger>
          <TabsTrigger value="workflow-builder" className="gap-2"><Workflow className="h-4 w-4" />Workflow builder</TabsTrigger>
          <TabsTrigger value="analytics" className="gap-2"><BarChart3 className="h-4 w-4" />Analytics</TabsTrigger>
          <TabsTrigger value="tasks" className="gap-2"><ListChecks className="h-4 w-4" />Tasks</TabsTrigger>
        </TabsList>

        <TabsContent value="overview" className="mt-6">
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {nextActions.map((action) => (
              <Card key={action.title} className="flex flex-col">
                <CardHeader>
                  <action.icon className="mb-2 h-5 w-5 text-primary" aria-hidden="true" />
                  <CardTitle className="text-base">{action.title}</CardTitle>
                  <CardDescription>{action.description}</CardDescription>
                </CardHeader>
                <CardContent className="mt-auto">
                  <Button asChild variant="outline" className="w-full">
                    <Link href={action.href}>{action.label}</Link>
                  </Button>
                </CardContent>
              </Card>
            ))}
          </div>
        </TabsContent>

        <TabsContent value="workflow-builder" className="mt-6">
          <WorkflowBuilder />
        </TabsContent>
        <TabsContent value="analytics" className="mt-6">
          <AnalyticsDashboard />
        </TabsContent>
        <TabsContent value="tasks" className="mt-6">
          <AdvancedTaskManager />
        </TabsContent>
      </Tabs>
    </div>
  );
}

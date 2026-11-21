"use client";

import Link from 'next/link';
import { ArrowUpRight, BookOpen, Bug, ListChecks, Search } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';

const taskTemplates = [
  {
    id: 'research',
    name: 'Research a topic',
    description: 'Get a clear overview, key points, and open questions.',
    prompt: 'Research this topic and give me a concise overview, key facts, and important open questions: ',
    icon: Search,
  },
  {
    id: 'summarize',
    name: 'Summarize content',
    description: 'Turn long notes or text into a useful summary.',
    prompt: 'Summarize the following content. Start with the main point, then list the key details and any action items: ',
    icon: BookOpen,
  },
  {
    id: 'plan',
    name: 'Create an action plan',
    description: 'Break a goal into ordered, practical steps.',
    prompt: 'Create a practical action plan for this goal. Include ordered steps, dependencies, and a clear definition of done: ',
    icon: ListChecks,
  },
  {
    id: 'debug',
    name: 'Solve a problem',
    description: 'Explain a problem and get a step-by-step diagnosis.',
    prompt: 'Help me diagnose this problem. Ask for any missing details, identify likely causes, and suggest the safest next steps: ',
    icon: Bug,
  },
];

export default function TaskTemplates() {
  return (
    <Card className="p-4 bg-white/50 dark:bg-slate-800/50 border-slate-200/50 dark:border-slate-700/50 backdrop-blur-sm">
      <div className="flex items-center justify-between mb-4">
        <div>
          <h3 className="text-lg font-semibold text-slate-900 dark:text-white">Start a task</h3>
          <p className="text-sm text-muted-foreground">Choose a starting prompt and continue in chat.</p>
        </div>
        <Badge variant="outline" className="text-xs">Templates</Badge>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        {taskTemplates.map((task) => {
          const Icon = task.icon;
          return (
            <Button
              key={task.id}
              asChild
              variant="outline"
              className="h-auto min-h-24 p-3 flex flex-col items-start gap-2 hover:bg-slate-50 dark:hover:bg-slate-700/50"
            >
              <Link href={`/chat?prompt=${encodeURIComponent(task.prompt)}`}>
                <span className="flex items-center justify-between w-full gap-2">
                  <span className="flex items-center gap-2 font-medium"><Icon className="h-4 w-4" />{task.name}</span>
                  <ArrowUpRight className="h-4 w-4 shrink-0" />
                </span>
                <span className="text-xs text-muted-foreground text-left whitespace-normal">{task.description}</span>
              </Link>
            </Button>
          );
        })}
      </div>
    </Card>
  );
}

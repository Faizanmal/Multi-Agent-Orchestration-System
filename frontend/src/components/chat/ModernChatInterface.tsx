/** Clear, read-only example of the chat experience shown on the public landing page. */

'use client';

import { motion } from 'framer-motion';
import { ArrowRight, Bot, User } from 'lucide-react';
import Link from 'next/link';

const exampleMessages = [
  {
    id: 'example-user',
    sender: 'user' as const,
    content: 'Summarize the latest support trends and suggest what our team should address first.',
  },
  {
    id: 'example-agent',
    sender: 'agent' as const,
    content: 'In a live workspace, your agents can review connected sources, summarize the findings, and recommend next steps. This example is a preview; connect your own data after signing in.',
  },
];

export function ModernChatInterface() {
  return (
    <div className="overflow-hidden rounded-2xl border border-gray-200 bg-white/90 shadow-2xl backdrop-blur-xl dark:border-gray-800 dark:bg-gray-900/90">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-gray-200 bg-gradient-to-r from-indigo-500/10 to-purple-500/10 p-4 dark:border-gray-800">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-full bg-gradient-to-br from-indigo-600 to-purple-600">
            <Bot className="h-5 w-5 text-white" aria-hidden="true" />
          </div>
          <div>
            <h3 className="font-semibold text-gray-900 dark:text-white">Agent workspace</h3>
            <p className="text-xs text-gray-500 dark:text-gray-400">Example conversation</p>
          </div>
        </div>
        <span className="rounded-full border border-indigo-500/20 bg-indigo-500/10 px-3 py-1 text-xs font-medium text-indigo-700 dark:text-indigo-300">
          Preview · sample content
        </span>
      </div>

      <div className="space-y-5 p-4 sm:p-6" role="region" aria-label="Sample conversation preview">
        {exampleMessages.map((message, index) => (
          <motion.div
            key={message.id}
            initial={{ opacity: 0, y: 10 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true }}
            transition={{ duration: 0.3, delay: index * 0.08 }}
            className={`flex items-start gap-3 ${message.sender === 'user' ? 'justify-end' : 'justify-start'}`}
          >
            {message.sender === 'agent' && (
              <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-indigo-600 to-purple-600">
                <Bot className="h-4 w-4 text-white" aria-hidden="true" />
              </div>
            )}
            <div className={`max-w-[85%] rounded-2xl p-4 sm:max-w-[75%] ${message.sender === 'user'
              ? 'bg-gradient-to-br from-indigo-600 to-purple-600 text-white'
              : 'border border-gray-200 bg-gray-50 text-gray-800 dark:border-gray-700 dark:bg-gray-800 dark:text-gray-100'}`}>
              <p className="mb-1 text-xs font-medium opacity-70">
                {message.sender === 'user' ? 'You' : 'Example agent response'}
              </p>
              <p className="text-sm leading-relaxed">{message.content}</p>
            </div>
            {message.sender === 'user' && (
              <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-pink-500 to-orange-500">
                <User className="h-4 w-4 text-white" aria-hidden="true" />
              </div>
            )}
          </motion.div>
        ))}
      </div>

      <div className="border-t border-gray-200 bg-gray-50/80 p-4 dark:border-gray-800 dark:bg-gray-950/40 sm:p-5">
        <p className="mb-3 text-sm text-gray-600 dark:text-gray-300">
          Create an account to start a live conversation with your agents.
        </p>
        <Link
          href="/register"
          className="inline-flex min-h-11 items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-indigo-600 to-purple-600 px-5 py-3 text-sm font-semibold text-white shadow-lg shadow-indigo-500/20 transition hover:brightness-110 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 focus-visible:ring-offset-2"
        >
          Create your workspace
          <ArrowRight className="h-4 w-4" aria-hidden="true" />
        </Link>
      </div>
    </div>
  );
}

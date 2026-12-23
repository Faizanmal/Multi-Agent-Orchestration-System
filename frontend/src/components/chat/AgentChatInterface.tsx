"use client";

import React, { useState, useEffect, useRef } from 'react';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { ScrollArea } from '@/components/ui/scroll-area';
import { Separator } from '@/components/ui/separator';
import { 
  Send, 
  Brain, 
  Eye, 
  Cpu, 
  Zap, 
  Database, 
  Bot,
  Settings
} from 'lucide-react';
import { Textarea } from '@/components/ui/textarea';
import { toast } from '@/hooks/use-toast';
import { SafeMarkdown } from '@/components/chat/SafeMarkdown';
import remarkGfm from 'remark-gfm';
import apiClient from '@/lib/api';
import Link from 'next/link';

interface Message {
  id: string;
  content: string;
  sender: 'user' | 'agent';
  agentId?: string;
  agentName?: string;
  agentType?: string;
  timestamp: Date;
  type: 'text' | 'image' | 'file';
  status?: 'sending' | 'sent' | 'processing' | 'completed' | 'error';
}

interface Agent {
  id: string;
  name: string;
  type: 'orchestrator' | 'vision' | 'reasoning' | 'action' | 'memory' | 'custom';
  status: 'idle' | 'active' | 'processing' | 'error' | 'offline';
  capabilities: string[];
}

const agentTypeIcons = {
  orchestrator: Brain,
  vision: Eye,
  reasoning: Cpu,
  action: Zap,
  memory: Database,
  custom: Settings,
};

const agentTypeColors = {
  orchestrator: 'text-blue-600',
  vision: 'text-purple-600',
  reasoning: 'text-green-600',
  action: 'text-orange-600',
  memory: 'text-indigo-600',
  custom: 'text-gray-600',
};

export default function AgentChatInterface() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [inputMessage, setInputMessage] = useState('');
  const [selectedAgent, setSelectedAgent] = useState<string>('auto');
  const [agents, setAgents] = useState<Agent[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [sessionId, setSessionId] = useState<string>('');
  const messagesEndRef = useRef<HTMLDivElement>(null);
  
  // Load agents from API
  useEffect(() => {
    let isCurrent = true;
    const loadAgents = async () => {
      try {
        const data = await apiClient.getAgents();
        
        if (isCurrent) {
          const loadedAgents = (data.results || []).slice(0, 20).map((agent) => ({
            id: agent.id,
            name: agent.name,
            type: agent.type,
            status: agent.status,
            capabilities: agent.capabilities || []
          }));
          setAgents(loadedAgents);
          
          if (loadedAgents.length > 0) {
            setMessages([{
              id: 'welcome',
              content: 'Choose an agent or let the system select one, then send a message to get started.',
              sender: 'agent',
              agentName: 'Workspace',
              timestamp: new Date(),
              type: 'text',
              status: 'completed',
            }]);
          }
        }
      } catch (error) {
        if (isCurrent) toast({
          title: 'Could not load agents',
          description: error instanceof Error ? error.message : 'Check your connection and try again.',
          variant: 'destructive',
        });
      }
    };

    loadAgents();
    return () => { isCurrent = false; };
  }, []);

  // Auto-scroll to bottom
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'auto' });
  }, [messages]);

  // Send message to agent
  const sendMessage = async () => {
    if (!inputMessage.trim() || isLoading || agents.length === 0) return;

    const messageContent = inputMessage; // Save before clearing
    const userMessage: Message = {
      id: Date.now().toString(),
      content: messageContent,
      sender: 'user',
      timestamp: new Date(),
      type: 'text',
      status: 'sending'
    };

    setMessages(prev => [...prev, userMessage]);
    setInputMessage('');
    setIsLoading(true);

    try {
      // Auto-select from agents owned by the current user.
      let targetAgent = selectedAgent;
      if (selectedAgent === 'auto') {
        const tokens = new Set(messageContent.toLowerCase().match(/[a-z0-9]+/g) || []);
        const candidates = agents.filter((agent) => agent.status !== 'error');
        const availableAgents = candidates.length > 0 ? candidates : agents;
        const bestAgent = availableAgents
          .map((agent) => {
            const profile = `${agent.name} ${agent.type} ${agent.capabilities.join(' ')}`.toLowerCase();
            const relevance = [...tokens].filter((token) => token.length > 2 && profile.includes(token)).length;
            return { agent, score: relevance + (agent.status === 'active' ? 1 : 0) };
          })
          .sort((left, right) => right.score - left.score)[0]?.agent;
        targetAgent = bestAgent?.id || agents[0].id;
      }

      let activeSessionId = sessionId;
      if (!activeSessionId) {
        const session = await apiClient.createSession({
          name: `Chat with ${agents.find((agent) => agent.id === targetAgent)?.name || 'Agent'}`,
        });
        activeSessionId = session.id;
        setSessionId(session.id);
      }

      const response = await apiClient.sendMessage(activeSessionId, {
        content: messageContent,
        message_type: 'text',
        metadata: { agent_id: targetAgent, target_agent: targetAgent },
      });
      const responseAgent = agents.find((agent) => agent.id === targetAgent);
      setMessages((previous) => [...previous, {
        id: response.id,
        content: response.content,
        sender: 'agent',
        agentName: responseAgent?.name || 'Agent',
        agentType: responseAgent?.type,
        timestamp: response.created_at ? new Date(response.created_at) : new Date(),
        type: 'text',
        status: 'completed',
      }]);
      setMessages((previous) => previous.map((message) =>
        message.id === userMessage.id ? { ...message, status: 'sent' } : message
      ));

    } catch (error) {
      setInputMessage(messageContent);
      setMessages((previous) => previous.map((message) =>
        message.id === userMessage.id ? { ...message, status: 'error' } : message
      ));
      toast({
        title: 'Message failed',
        description: error instanceof Error ? error.message : 'Please try again.',
        variant: 'destructive',
      });
    } finally {
      setIsLoading(false);
    }
  };

  const handleKeyPress = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-4 gap-6 h-[80vh]">
      {/* Agent Selection Panel */}
      <Card className="lg:col-span-1">
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Bot className="h-5 w-5" />
            Available Agents
          </CardTitle>
          <CardDescription>
            Choose an agent or let the system select automatically
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <Select
            value={selectedAgent}
            onValueChange={(agentId) => {
              setSelectedAgent(agentId);
              setSessionId('');
              setMessages([{
                id: 'welcome',
                content: `Starting a new chat ${agentId === 'auto' ? 'with automatic agent selection' : `with ${agents.find((agent) => agent.id === agentId)?.name || 'your selected agent'}`}.`,
                sender: 'agent',
                agentName: 'Workspace',
                timestamp: new Date(),
                type: 'text',
                status: 'completed',
              }]);
            }}
            disabled={agents.length === 0}
          >
            <SelectTrigger>
              <SelectValue placeholder="Select an agent" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="auto">🤖 Auto-Select Best Agent</SelectItem>
              <Separator />
              {agents.map((agent) => {
                const IconComponent = agentTypeIcons[agent.type];
                return (
                  <SelectItem key={agent.id} value={agent.id}>
                    <div className="flex items-center gap-2">
                      <IconComponent className={`h-4 w-4 ${agentTypeColors[agent.type]}`} />
                      <span>{agent.name}</span>
                      <Badge 
                        variant="outline" 
                        className={agent.status === 'active' ? 'border-green-500 text-green-700' : ''}
                      >
                        {agent.status}
                      </Badge>
                    </div>
                  </SelectItem>
                );
              })}
            </SelectContent>
          </Select>

          {agents.length === 0 && (
            <div className="rounded-lg border p-3 text-sm text-muted-foreground">
              <p className="mb-3">Create an agent before starting a chat.</p>
              <Button asChild size="sm" className="w-full">
                <Link href="/agents">Create an agent</Link>
              </Button>
            </div>
          )}

          {/* Quick Task Templates */}
          <div className="space-y-2">
            <h4 className="text-sm font-medium">Quick Tasks:</h4>
            <div className="space-y-1">
              <Button 
                variant="outline" 
                size="sm" 
                className="w-full justify-start text-left"
                onClick={() => setInputMessage("Summarize the key points in the information below:")}
              >
                📝 Summarize information
              </Button>
              <Button 
                variant="outline" 
                size="sm" 
                className="w-full justify-start text-left"
                onClick={() => setInputMessage("Help me solve this problem logically")}
              >
                🧠 Logical Reasoning
              </Button>
              <Button 
                variant="outline" 
                size="sm" 
                className="w-full justify-start text-left"
                onClick={() => setInputMessage("Turn this goal into clear, actionable steps:")}
              >
                ⚡ Plan action steps
              </Button>
              <Button 
                variant="outline" 
                size="sm" 
                className="w-full justify-start text-left"
                onClick={() => setInputMessage("Remember this information for future use")}
              >
                💾 Store Information
              </Button>
            </div>
          </div>

          {/* Agent Stats */}
          <div className="space-y-2 pt-4 border-t">
            <div className="text-sm">
              <div className="flex justify-between">
                <span>Total Agents:</span>
                <Badge variant="secondary">{agents.length}</Badge>
              </div>
              <div className="flex justify-between mt-1">
                <span>Active:</span>
                <Badge variant="secondary" className="bg-green-100 text-green-800">
                  {agents.filter(a => a.status === 'active').length}
                </Badge>
              </div>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Chat Interface */}
      <Card className="lg:col-span-3 flex flex-col">
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Send className="h-5 w-5" />
            Agent Chat Interface
          </CardTitle>
          <CardDescription>
            Send a task to one of your agents and review its response.
          </CardDescription>
        </CardHeader>
        
        {/* Messages Area */}
        <CardContent className="flex-1 flex flex-col">
          <ScrollArea className="flex-1 mb-4 h-96">
            <div className="space-y-4 pr-4">
              {messages.map((message) => (
                <div
                  key={message.id}
                  className={`flex ${message.sender === 'user' ? 'justify-end' : 'justify-start'}`}
                >
                  <div
                    className={`max-w-[80%] rounded-lg p-3 ${
                      message.sender === 'user'
                        ? 'bg-blue-500 text-white'
                        : 'bg-muted'
                    }`}
                  >
                    {message.sender === 'agent' && message.agentName && (
                      <div className="flex items-center gap-2 mb-1">
                        {message.agentType && agentTypeIcons[message.agentType as keyof typeof agentTypeIcons] && (
                          React.createElement(agentTypeIcons[message.agentType as keyof typeof agentTypeIcons], {
                            className: `h-4 w-4 ${agentTypeColors[message.agentType as keyof typeof agentTypeColors]}`
                          })
                        )}
                        <span className="text-xs font-medium text-muted-foreground">
                          {message.agentName}
                        </span>
                      </div>
                    )}
                    {message.sender === 'agent' ? (
                      <div className="text-sm prose prose-sm max-w-none dark:prose-invert">
                        <SafeMarkdown
                          key={message.id}
                          remarkPlugins={[remarkGfm]}
                        >
                          {message.content}
                        </SafeMarkdown>
                      </div>
                    ) : (
                      <p className="text-sm">{message.content}</p>
                    )}
                    <p className="text-xs mt-1 opacity-70">
                      {message.timestamp.toLocaleTimeString()}
                      {message.status === 'error' && <span className="ml-2 font-medium">Not sent — your draft is back in the composer.</span>}
                    </p>
                  </div>
                </div>
              ))}
              {isLoading && (
                <div className="flex justify-start">
                  <div className="bg-muted rounded-lg p-3 max-w-[80%]">
                    <div className="flex items-center gap-2">
                      <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-blue-500"></div>
                      <span className="text-sm">Agent is thinking...</span>
                    </div>
                  </div>
                </div>
              )}
              <div ref={messagesEndRef} />
            </div>
          </ScrollArea>

          {/* Input Area */}
          <div className="border-t pt-4">
            <div className="flex gap-2">
              <Textarea
                value={inputMessage}
                onChange={(e) => setInputMessage(e.target.value)}
                onKeyPress={handleKeyPress}
                aria-label="Message your agent"
                placeholder="Ask your agent anything… (Enter to send, Shift+Enter for a new line)"
                className="min-h-[60px] resize-none"
                disabled={isLoading || agents.length === 0}
              />
              <Button
                onClick={sendMessage}
                disabled={!inputMessage.trim() || isLoading || agents.length === 0}
                className="px-4"
              >
                <Send className="h-4 w-4" />
              </Button>
            </div>
            
            {/* Input Tools */}
            <div className="flex justify-between items-center mt-2">
              <Link className="text-xs text-primary hover:underline" href="/intelligence">Need image or file analysis? Open Intelligence</Link>
              <div className="text-xs text-muted-foreground">
                {selectedAgent === 'auto' ? 'Auto-selecting best agent' : 
                 `Chatting with ${agents.find(a => a.id === selectedAgent)?.name || 'Selected Agent'}`}
              </div>
            </div>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}

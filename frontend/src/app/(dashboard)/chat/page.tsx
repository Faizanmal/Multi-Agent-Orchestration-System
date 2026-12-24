"use client";

/* eslint-disable @typescript-eslint/no-explicit-any */

import React, { Suspense, useState, useRef, useEffect } from 'react';
import { useSearchParams } from 'next/navigation';
import { motion, AnimatePresence } from 'framer-motion';
import {
  MessageSquare,
  Send,
  User,
  MoreVertical,
  Trash2,
  Copy,
  Check,
  RefreshCw,
  Plus,
  Search,
  Download,
} from 'lucide-react';
import { AppLayout } from '@/components/layout/AppLayout';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Input } from '@/components/ui/input';
import { Textarea } from '@/components/ui/textarea';
import { Avatar, AvatarFallback } from '@/components/ui/avatar';
import { ScrollArea } from '@/components/ui/scroll-area';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu';
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from '@/components/ui/tooltip';
import { SafeMarkdown } from '@/components/chat/SafeMarkdown';
import remarkGfm from 'remark-gfm';
import { CodeHighlighter } from '@/components/chat/CodeHighlighter';
import { cn } from '@/lib/utils';
import { getSessions, getMessages, sendMessage, getAgents, createSession, addAgentToSession, deleteSession } from '@/lib/api';
import { axiosErrorDetail, errorMessage as getErrorMessage, isQuotaLimitError } from '@/types/api';
import { dispatchQuotaLimit } from '@/components/billing/QuotaUpgradeDialog';
import { trackEvent, trackOnce } from '@/lib/analytics';
import Link from 'next/link';
import { useWebSocket } from '@/hooks/useWebSocket';
import { getWebSocketBaseUrl } from '@/lib/websocket-url';
import { AgentThinkingIndicator } from '@/components/chat/AgentThinkingIndicator';
import { toast } from 'sonner';
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog';
const EMPTY_MESSAGES: any[] = [];

function ChatPageContent() {
  const searchParams = useSearchParams();
  const [messages, setMessages] = useState<any[]>([]);
  const [messagesSessionId, setMessagesSessionId] = useState<string | null>(null);
  const [failedMessagesSessionId, setFailedMessagesSessionId] = useState<string | null>(null);
  const [input, setInput] = useState(() => searchParams.get('prompt') || '');
  const [conversationSearch, setConversationSearch] = useState('');
  const [typingSessionId, setTypingSessionId] = useState<string | null>(null);
  const [thinkingStatusValue, setThinkingStatusValue] = useState<string | null>(null);
  const [thinkingStatusSessionId, setThinkingStatusSessionId] = useState<string | null>(null);
  const [apiAgents, setApiAgents] = useState<any[]>([]);
  const [isLoadingAgents, setIsLoadingAgents] = useState(true);
  const [apiConversations, setApiConversations] = useState<any[]>([]);
  const [selectedAgent, setSelectedAgent] = useState<any>(null);
  const [selectedConversation, setSelectedConversation] = useState<any>(null);
  const [copied, setCopied] = useState<string | null>(null);
  const [deleteDialogOpen, setDeleteDialogOpen] = useState(false);
  const [isDeletingConversation, setIsDeletingConversation] = useState(false);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const activeConversationIdRef = useRef<string | null>(null);
  const isTyping = Boolean(selectedConversation?.id && typingSessionId === selectedConversation.id);
  const thinkingStatus = selectedConversation?.id === thinkingStatusSessionId ? thinkingStatusValue : null;
  const updateThinkingStatus = (value: string | null) => {
    setThinkingStatusValue(value);
    if (value) setThinkingStatusSessionId(activeConversationIdRef.current || selectedConversation?.id || null);
  };
  const visibleMessages = selectedConversation?.id === messagesSessionId ? messages : EMPTY_MESSAGES;
  const isLoadingMessages = Boolean(
    selectedConversation?.id &&
    selectedConversation.id !== messagesSessionId &&
    selectedConversation.id !== failedMessagesSessionId
  );

  useEffect(() => {
    activeConversationIdRef.current = selectedConversation?.id || null;
  }, [selectedConversation?.id]);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'auto' });
  };

  useEffect(() => {
    scrollToBottom();
  }, [visibleMessages]);

  // Initial load
  useEffect(() => {
    const loadData = async () => {
      try {
        const [agentsRes, sessionsRes] = await Promise.all([
          getAgents(),
          getSessions()
        ]);
        
        const agents = (agentsRes as any).results || [];
        const sessions = ((sessionsRes as any).results || []).map((s: any) => ({
          ...s,
          title: s.name || 'Conversation',
          agent: s.agents && s.agents.length > 0 ? s.agents[0].name : 'Orchestrator',
          agentId: s.agents && s.agents.length > 0 ? s.agents[0].id : null,
          lastMessage: s.message_count
            ? `${s.message_count} message${s.message_count === 1 ? '' : 's'}`
            : 'No messages yet',
          time: new Date(s.created_at).toLocaleDateString(),
        }));
        
        setApiAgents(agents);
        setApiConversations(sessions);
        
        if (sessions.length > 0) {
          setSelectedConversation(sessions[0]);
          setSelectedAgent(agents.find((agent: any) => agent.id === sessions[0].agentId) || agents[0] || null);
        } else if (agents.length > 0) {
          setSelectedAgent(agents[0]);
        }
      } catch (err) {
        console.error('Failed to load chat data:', err);
      } finally {
        setIsLoadingAgents(false);
      }
    };
    loadData();
  }, []);

  // Load messages when conversation changes
  useEffect(() => {
    let isCurrent = true;
    const loadConversationMessages = async () => {
      if (!selectedConversation?.id) return;
      try {
        const msgsRes = await getMessages(selectedConversation.id);
        if (!isCurrent) return;
        const msgs = (msgsRes as any).results || [];
        setMessages(msgs.map((m: any) => ({
          id: m.id,
          role: m.sender_name ? 'user' : 'assistant',
          content: m.content || m.metadata?.content || 'No content',
          timestamp: new Date(m.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
          agent: m.sender_name ? undefined : (selectedAgent?.name || 'Agent')
        })));
        setMessagesSessionId(selectedConversation.id);
        setFailedMessagesSessionId(null);
      } catch (err) {
        if (isCurrent) {
          console.error('Failed to load messages:', err);
          setFailedMessagesSessionId(selectedConversation.id);
          toast.error('Could not load this conversation. Try selecting it again.');
        }
      }
    };
    loadConversationMessages();
    return () => {
      isCurrent = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- reload when conversation changes
  }, [selectedConversation?.id]);

  const wsUrl = selectedConversation?.id 
    ? `${getWebSocketBaseUrl()}/ws/session/${selectedConversation.id}/`
    : '';

  useWebSocket({
    url: wsUrl,
    onMessage: (msg) => {
      if (msg.type === 'chat_message') {
        const payload = msg.message as any;
        setMessages(prev => {
          if (prev.some(m => m.id === payload.id)) return prev;
          return [...prev, {
            id: payload.id,
            // SessionConsumer emits chat_message for user-authored messages; agent replies use agent_response.
            role: 'user',
            content: payload.content,
            timestamp: payload.timestamp ? new Date(payload.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : new Date().toLocaleTimeString(),
            agent: undefined
          }];
        });
      }
      else if (msg.type === 'agent_response') {
        const payload = msg.response as any;
        setTypingSessionId(null);
        setMessages(prev => {
          // If we already have a streaming message with same ID or a placeholder, update it. For now just append.
          return [...prev, {
            id: msg.original_message_id || Date.now().toString(),
            role: 'assistant',
            content: payload.content,
            timestamp: msg.timestamp ? new Date(msg.timestamp as string).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : new Date().toLocaleTimeString(),
            agent: payload.orchestrator || 'Agent'
          }];
        });
        setApiConversations(prev => prev.map(c => c.id === selectedConversation?.id ? { ...c, lastMessage: payload.content } : c));
      }
      else if (msg.type === 'stream_start') {
        setTypingSessionId(selectedConversation?.id || null);
        updateThinkingStatus(
          typeof msg.message === 'string' ? msg.message : 'Generating response...'
        );
        setMessages(prev => [...prev, {
          id: 'stream-current',
          role: 'assistant',
          content: '',
          timestamp: new Date().toLocaleTimeString(),
          agent: selectedAgent?.name || 'Agent',
          isStreaming: true
        }]);
      }
      else if (msg.type === 'stream_chunk') {
        updateThinkingStatus(null);
        setTypingSessionId(null);
        setMessages(prev => {
          const newMsgs = [...prev];
          const streamIdx = newMsgs.findIndex(m => m.id === 'stream-current' || m.isStreaming);
          if (streamIdx >= 0) {
            newMsgs[streamIdx].content = (msg.full_content as string) || newMsgs[streamIdx].content + (msg.chunk as string);
          }
          return newMsgs;
        });
      }
      else if (msg.type === 'stream_end') {
        setTypingSessionId(null);
        updateThinkingStatus(null);
        setMessages(prev => {
          const newMsgs = [...prev];
          const streamIdx = newMsgs.findIndex(m => m.id === 'stream-current' || m.isStreaming);
          if (streamIdx >= 0) {
            newMsgs[streamIdx].isStreaming = false;
            newMsgs[streamIdx].id = Date.now().toString();
            if (msg.full_content) {
              newMsgs[streamIdx].content = msg.full_content as string;
            }
          }
          return newMsgs;
        });
      }
      else if (msg.type === 'agent_status_update' || msg.type === 'agent_thinking') {
        setTypingSessionId(selectedConversation?.id || null);
        updateThinkingStatus(
          (typeof msg.status === 'string' && msg.status) ||
          (typeof msg.message === 'string' && msg.message) ||
          'Agent working...'
        );
      }
    }
  });

  const handleSend = async () => {
    if (!input.trim() || isTyping) return;
    
    let activeSession = selectedConversation;
    if (!activeSession) {
      try {
        activeSession = await createSession({ name: `Chat with ${selectedAgent?.name || 'Agent'}` });
        
        // If an agent is selected, add it to the session in the backend
        if (selectedAgent && selectedAgent.id) {
          try {
            await addAgentToSession(activeSession.id, selectedAgent.id);
          } catch (e) { console.error('Failed to link agent:', e); }
        }

        activeSession = {
          ...activeSession,
          title: activeSession.name || 'New Conversation',
          agent: selectedAgent?.name || 'Orchestrator',
          agentId: selectedAgent?.id || null,
          lastMessage: 'No messages yet',
          time: new Date().toLocaleTimeString(),
        };
        setMessages([]);
        setMessagesSessionId(activeSession.id);
        setFailedMessagesSessionId(null);
        setApiConversations(prev => [activeSession, ...prev]);
        setSelectedConversation(activeSession);
        
        // Small delay to allow WS to connect to new session
        await new Promise(r => setTimeout(r, 500));
      } catch (err) {
        console.error('Failed to create session:', err);
        return;
      }
    }

    const messageContent = input;
    setInput('');
    
    // Add user message optimistically
    const tempId = Date.now().toString();
    setMessages(prev => [...prev, {
      id: tempId,
      role: 'user',
      content: messageContent,
      timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
    }]);
    
    setTypingSessionId(activeSession.id);

    try {
      // Use the persisted API workflow so the user message, orchestration result,
      // and processing metadata all belong to the same conversation history.
      updateThinkingStatus('Working through your request...');
      const responseMsg = await sendMessage(activeSession.id, {
        content: messageContent,
        message_type: 'text',
        metadata: { agent_id: selectedAgent?.id },
      });

      const aiMessage = {
        id: responseMsg.id || (Date.now() + 1).toString(),
        role: 'assistant',
        content: responseMsg.content || responseMsg.metadata?.content || responseMsg.metadata?.response || 'The request completed without a response.',
        timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
        agent: responseMsg.sender_agent_name || selectedAgent?.name || 'Agent',
      };
      if (activeConversationIdRef.current === activeSession.id) {
        setMessages(prev => [...prev, aiMessage]);
        setTypingSessionId(null);
        updateThinkingStatus(null);
      }
      setApiConversations(prev => prev.map(c => c.id === activeSession.id ? { ...c, lastMessage: aiMessage.content } : c));
      trackEvent('message_sent', { session_id: activeSession.id });
      trackOnce('first_message_sent', { session_id: activeSession.id });
    } catch (err: unknown) {
      console.error('Failed to send message:', err);
      const requestStillVisible = activeConversationIdRef.current === activeSession?.id;
      if (requestStillVisible) {
        setTypingSessionId(null);
        updateThinkingStatus(null);
      }
      if (isQuotaLimitError(err)) {
        const data = (err as { response?: { data?: { message?: string; usage?: { used?: number; limit?: number; tier?: string } } } }).response?.data;
        dispatchQuotaLimit({
          message: data?.message || axiosErrorDetail(err) || 'Monthly message limit reached. Upgrade to continue.',
          used: data?.usage?.used,
          limit: data?.usage?.limit,
          tier: data?.usage?.tier,
        });
      }
      const detail = axiosErrorDetail(err) || getErrorMessage(err);
      const assistantError = {
        id: (Date.now() + 1).toString(),
        role: 'assistant',
        content: isQuotaLimitError(err)
          ? `${detail || 'Monthly message limit reached.'} Open Billing to upgrade your plan.`
          : detail
            ? `Sorry, I encountered an error: ${typeof detail === 'string' ? detail : JSON.stringify(detail)}`
            : 'Sorry, I encountered an error processing your request. The request may have timed out — try again.',
        timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
        agent: 'System',
      };
      if (requestStillVisible) setMessages(prev => [...prev, assistantError]);
    }
  };

  const exportConversation = () => {
    if (!selectedConversation) return;
    const transcript = visibleMessages.map((message) =>
      `[${message.timestamp || ''}] ${message.role === 'user' ? 'You' : message.agent || 'Agent'}:\n${message.content}`
    ).join('\n\n');
    const blob = new Blob([`${selectedConversation.title || 'Conversation'}\n\n${transcript}\n`], {
      type: 'text/plain;charset=utf-8',
    });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `${String(selectedConversation.title || 'conversation').replace(/[^a-z0-9-_]+/gi, '-').toLowerCase()}.txt`;
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1_000);
  };

  const removeConversation = async () => {
    if (!selectedConversation?.id) return;
    setIsDeletingConversation(true);
    try {
      await deleteSession(selectedConversation.id);
      setApiConversations((current) => current.filter((conversation) => conversation.id !== selectedConversation.id));
      setSelectedConversation(null);
      setMessages([]);
      setDeleteDialogOpen(false);
      toast.success('Conversation deleted');
    } catch (error) {
      toast.error(axiosErrorDetail(error) || 'Could not delete this conversation. Try again.');
    } finally {
      setIsDeletingConversation(false);
    }
  };

  const copyToClipboard = (id: string, text: string) => {
    navigator.clipboard.writeText(text);
    setCopied(id);
    setTimeout(() => setCopied(null), 2000);
  };

  const normalizedConversationSearch = conversationSearch.trim().toLowerCase();
  const visibleConversations = apiConversations.filter((conversation) =>
    (!selectedAgent || conversation.agentId === selectedAgent.id || conversation.agent === 'Orchestrator') &&
    `${conversation.title} ${conversation.lastMessage}`.toLowerCase().includes(normalizedConversationSearch)
  );

  return (
    <AppLayout>
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        className="h-[calc(100vh-8rem)] min-h-[32rem] flex flex-col gap-4 lg:flex-row lg:gap-6"
      >
        {/* Sidebar - Conversations */}
        <Card className="h-56 w-full shrink-0 flex flex-col lg:h-auto lg:w-80">
          <CardHeader className="pb-3">
            <div className="flex items-center justify-between">
              <CardTitle className="text-lg flex items-center gap-2">
                <MessageSquare className="h-5 w-5" />
                Chats
              </CardTitle>
              <Button size="icon" variant="ghost" aria-label="Start a new chat" title="Start a new chat" onClick={() => {
                setSelectedConversation(null);
                setMessages([]);
              }}>
                <Plus className="h-4 w-4" />
              </Button>
            </div>
            <div className="relative mt-2">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
              <Input
                placeholder="Search conversations..."
                aria-label="Search conversations"
                className="pl-10"
                value={conversationSearch}
                onChange={(event) => setConversationSearch(event.target.value)}
              />
            </div>
          </CardHeader>
          <CardContent className="flex-1 p-0 overflow-hidden">
            <ScrollArea className="h-full">
              <div className="p-2 space-y-1">
                {visibleConversations.map((conv) => (
                  <motion.button
                    key={conv.id}
                    onClick={() => {
                      setSelectedConversation(conv);
                      const conversationAgent = apiAgents.find((agent) => agent.id === conv.agentId);
                      if (conversationAgent) setSelectedAgent(conversationAgent);
                    }}
                    className={cn(
                      "w-full flex items-start gap-3 p-3 rounded-lg text-left transition-colors",
                      selectedConversation?.id === conv.id
                        ? "bg-primary/10 border border-primary/20"
                        : "hover:bg-muted/50"
                    )}
                    whileHover={{ scale: 1.01 }}
                    whileTap={{ scale: 0.99 }}
                  >
                    <Avatar className="h-10 w-10">
                      <AvatarFallback className="text-lg">
                        {apiAgents.find(a => a.name === conv.agent)?.avatar || '🤖'}
                      </AvatarFallback>
                    </Avatar>
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center justify-between">
                        <span className="font-medium truncate flex items-center gap-1">
                          {conv.title}
                        </span>
                        <span className="text-xs text-muted-foreground">{conv.time}</span>
                      </div>
                      <p className="text-sm text-muted-foreground truncate">{conv.lastMessage}</p>
                    </div>
                  </motion.button>
                ))}
                {visibleConversations.length === 0 && (
                  <p className="px-3 py-6 text-center text-sm text-muted-foreground">
                    {normalizedConversationSearch
                      ? 'No chats match your search.'
                      : apiConversations.length === 0
                        ? 'Your chats will appear here after your first message.'
                        : 'No chats for this agent yet.'}
                  </p>
                )}
              </div>
            </ScrollArea>
          </CardContent>
        </Card>

        {/* Main Chat Area */}
        <Card className="min-h-0 flex-1 flex flex-col overflow-hidden">
          {/* Chat Header */}
          <CardHeader className="border-b shrink-0">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-3">
                <Avatar className="h-10 w-10">
                  <AvatarFallback className="text-lg">{selectedAgent?.avatar || 'A'}</AvatarFallback>
                </Avatar>
                <div>
                  <CardTitle className="text-lg flex items-center gap-2">
                    {selectedAgent?.name || (isLoadingAgents ? 'Loading...' : 'No agent selected')}
                    {selectedAgent && (
                      <Badge
                        variant="outline"
                        className={cn(
                          "text-xs",
                          ['active', 'online'].includes(selectedAgent?.status) && "text-green-600 border-green-600/30",
                          ['processing', 'busy'].includes(selectedAgent?.status) && "text-yellow-600 border-yellow-600/30",
                          selectedAgent?.status === 'error' && "text-destructive border-destructive/30",
                          ['idle', 'offline', undefined].includes(selectedAgent?.status) && "text-muted-foreground"
                        )}
                      >
                        {selectedAgent?.status === 'processing' || selectedAgent?.status === 'busy'
                          ? 'Working'
                          : selectedAgent?.status === 'error'
                            ? 'Needs attention'
                            : selectedAgent?.status === 'active' || selectedAgent?.status === 'online'
                              ? 'Ready'
                              : 'Idle'}
                      </Badge>
                    )}
                  </CardTitle>
                  <CardDescription>
                    {selectedAgent
                      ? `${selectedAgent.type || 'Assistant'} agent`
                      : isLoadingAgents
                        ? 'Loading agents...'
                        : 'Create an agent to start chatting'}
                  </CardDescription>
                </div>
              </div>
              <div className="flex items-center gap-2">
                <Select
                  value={selectedAgent?.id || ''}
                  onValueChange={(id) => {
                    const agent = apiAgents.find(a => a.id === id);
                    if (agent) {
                      setSelectedAgent(agent);
                      setSelectedConversation(null);
                      setMessages([]);
                    }
                  }}
                >
                  <SelectTrigger className="w-40">
                    <SelectValue placeholder="Switch agent" />
                  </SelectTrigger>
                  <SelectContent>
                    {apiAgents.map(agent => (
                      <SelectItem key={agent.id} value={agent.id}>
                        <div className="flex items-center gap-2">
                          <span>{agent.avatar || '🤖'}</span>
                          <span>{agent.name}</span>
                        </div>
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                <DropdownMenu>
                  <DropdownMenuTrigger asChild>
                    <Button variant="ghost" size="icon">
                      <MoreVertical className="h-4 w-4" />
                    </Button>
                  </DropdownMenuTrigger>
                  <DropdownMenuContent align="end">
                    <DropdownMenuItem disabled={!selectedConversation} onSelect={exportConversation}>
                      <Download className="h-4 w-4 mr-2" />
                      Export chat
                    </DropdownMenuItem>
                    <DropdownMenuSeparator />
                    <DropdownMenuItem
                      className="text-destructive"
                      disabled={!selectedConversation || isDeletingConversation}
                      onSelect={() => setDeleteDialogOpen(true)}
                    >
                      <Trash2 className="h-4 w-4 mr-2" />
                      Delete conversation
                    </DropdownMenuItem>
                  </DropdownMenuContent>
                </DropdownMenu>
              </div>
            </div>
          </CardHeader>

          {/* Messages */}
          <CardContent className="flex-1 overflow-hidden p-0">
            <ScrollArea className="h-full p-4">
              <div className="space-y-6">
                {isLoadingMessages && (
                  <p className="py-8 text-center text-sm text-muted-foreground" role="status">Loading conversation…</p>
                )}
                {visibleMessages.length === 0 && !isLoadingMessages && (
                  <div className="flex flex-col items-center justify-center py-16 text-center px-6">
                    <div className="flex h-16 w-16 items-center justify-center rounded-full bg-muted mb-4">
                      <MessageSquare className="h-8 w-8 text-muted-foreground" />
                    </div>
                    {apiAgents.length === 0 ? (
                      <>
                        <h3 className="text-lg font-semibold mb-2">Create an agent first</h3>
                        <p className="text-muted-foreground mb-4 max-w-sm">
                          Chat needs at least one agent. Create one, then come back and send your first message.
                        </p>
                        <Button asChild>
                          <Link href="/agents">Go to Agents</Link>
                        </Button>
                      </>
                    ) : (
                      <>
                        <h3 className="text-lg font-semibold mb-2">Send your first message</h3>
                        <p className="text-muted-foreground mb-2 max-w-sm">
                          Ask {selectedAgent?.name || 'your agent'} something concrete — for example:
                        </p>
                        <p className="text-sm text-muted-foreground italic mb-4">
                          &ldquo;Summarize what you can help me with in this workspace.&rdquo;
                        </p>
                      </>
                    )}
                  </div>
                )}
                <AnimatePresence>
                  {visibleMessages.map((message, index) => (
                    <motion.div
                      key={message.id}
                      initial={{ opacity: 0, y: 20 }}
                      animate={{ opacity: 1, y: 0 }}
                      transition={{ delay: index * 0.05 }}
                      className={cn(
                        "flex gap-3",
                        message.role === 'user' && "flex-row-reverse"
                      )}
                    >
                      <Avatar className="h-8 w-8 shrink-0">
                        {message.role === 'assistant' ? (
                          <AvatarFallback className="text-sm bg-primary/10">
                            {selectedAgent.avatar}
                          </AvatarFallback>
                        ) : (
                          <AvatarFallback className="bg-muted">
                            <User className="h-4 w-4" />
                          </AvatarFallback>
                        )}
                      </Avatar>
                      <div className={cn(
                        "group max-w-[70%] space-y-1",
                        message.role === 'user' && "items-end"
                      )}>
                        <div className={cn(
                          "rounded-2xl px-4 py-2.5",
                          message.role === 'assistant'
                            ? "bg-muted"
                            : "bg-gradient-to-br from-indigo-600 to-purple-600 text-white"
                        )}>
                          {message.role === 'assistant' ? (
                            <div className="prose prose-sm dark:prose-invert max-w-none">
                              <SafeMarkdown
                                remarkPlugins={[remarkGfm]}
                                components={{
                                  code: ({ className, children, ...rest }) => {
                                    const match = /language-(\w+)/.exec(className || '');
                                    const isInline = !match && !String(children).includes('\n');
                                    return !isInline && match ? (
                                      <CodeHighlighter
                                        language={match[1]}
                                        code={String(children).replace(/\n$/, '')}
                                        className="rounded-md text-sm"
                                      />
                                    ) : (
                                      <code className="bg-muted px-1 py-0.5 rounded text-sm font-mono" {...rest}>
                                        {children}
                                      </code>
                                    );
                                  },
                                  h1: ({ children }) => <h1 className="text-lg font-bold mb-2 mt-4 first:mt-0">{children}</h1>,
                                  h2: ({ children }) => <h2 className="text-base font-bold mb-2 mt-3 first:mt-0">{children}</h2>,
                                  h3: ({ children }) => <h3 className="text-sm font-bold mb-1 mt-2 first:mt-0">{children}</h3>,
                                  p: ({ children }) => <p className="mb-2 last:mb-0">{children}</p>,
                                  ul: ({ children }) => <ul className="list-disc list-inside mb-2 space-y-1">{children}</ul>,
                                  ol: ({ children }) => <ol className="list-decimal list-inside mb-2 space-y-1">{children}</ol>,
                                  li: ({ children }) => <li className="ml-4">{children}</li>,
                                  strong: ({ children }) => <strong className="font-semibold">{children}</strong>,
                                  em: ({ children }) => <em className="italic">{children}</em>,
                                  blockquote: ({ children }) => <blockquote className="border-l-4 border-muted-foreground/30 pl-4 italic my-2">{children}</blockquote>
                                }}
                              >
                                {message.content}
                              </SafeMarkdown>
                            </div>
                          ) : (
                            <p className="text-sm whitespace-pre-wrap leading-relaxed">{message.content}</p>
                          )}
                        </div>
                        <div className={cn(
                          "flex items-center gap-2 px-2 opacity-0 group-hover:opacity-100 transition-opacity",
                          message.role === 'user' && "flex-row-reverse"
                        )}>
                          <span className="text-xs text-muted-foreground">{message.timestamp}</span>
                          {message.role === 'assistant' && (
                            <>
                              <TooltipProvider>
                                <Tooltip>
                                  <TooltipTrigger asChild>
                                    <Button
                                      variant="ghost"
                                      size="icon"
                                      className="h-6 w-6"
                                      onClick={() => copyToClipboard(message.id, message.content)}
                                    >
                                      {copied === message.id ? (
                                        <Check className="h-3 w-3 text-green-500" />
                                      ) : (
                                        <Copy className="h-3 w-3" />
                                      )}
                                    </Button>
                                  </TooltipTrigger>
                                  <TooltipContent>Copy</TooltipContent>
                                </Tooltip>
                              </TooltipProvider>
                              <Button
                                variant="ghost"
                                size="icon"
                                className="h-6 w-6"
                                aria-label="Reuse the preceding prompt"
                                title="Reuse the preceding prompt"
                                onClick={() => {
                                  const previousUserMessage = [...visibleMessages.slice(0, index)].reverse().find((item) => item.role === 'user');
                                  if (previousUserMessage) setInput(previousUserMessage.content);
                                  else toast.info('There is no earlier prompt to reuse.');
                                }}
                              >
                                <RefreshCw className="h-3 w-3" />
                              </Button>
                            </>
                          )}
                        </div>
                      </div>
                    </motion.div>
                  ))}
                </AnimatePresence>

                {isTyping && <AgentThinkingIndicator status={thinkingStatus} />}

                <div ref={messagesEndRef} />
              </div>
            </ScrollArea>
          </CardContent>

          {/* Input Area */}
          <div className="border-t p-4 shrink-0">
            <div className="flex items-end gap-3">
              <div className="flex-1 relative">
                <Textarea
                  value={input}
                  onChange={(e) => setInput(e.target.value)}
                  placeholder="Type your message..."
                  className="min-h-[60px] max-h-[200px] resize-none pr-12"
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' && !e.shiftKey) {
                      e.preventDefault();
                      handleSend();
                    }
                  }}
                />
              </div>
              <Button onClick={handleSend} size="lg" className="h-[60px] gap-2" disabled={!input.trim() || isTyping}>
                <Send className="h-5 w-5" />
                {isTyping ? 'Working…' : 'Send'}
              </Button>
            </div>
            <div className="flex items-center gap-2 mt-2">
              <p className="text-xs text-muted-foreground">Messages are saved to this conversation. Press Enter to send; Shift+Enter for a new line.</p>
            </div>
          </div>
        </Card>
      </motion.div>
      <AlertDialog open={deleteDialogOpen} onOpenChange={setDeleteDialogOpen}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Delete this conversation?</AlertDialogTitle>
            <AlertDialogDescription>
              This permanently deletes “{selectedConversation?.title || 'Conversation'}” and its message history.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel disabled={isDeletingConversation}>Keep conversation</AlertDialogCancel>
            <AlertDialogAction
              className="bg-destructive text-destructive-foreground hover:bg-destructive/90"
              disabled={isDeletingConversation}
              onClick={(event) => {
                event.preventDefault();
                void removeConversation();
              }}
            >
              {isDeletingConversation ? 'Deleting…' : 'Delete conversation'}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </AppLayout>
  );
}

export default function ChatPage() {
  return (
    <Suspense fallback={<AppLayout><div className="mx-auto max-w-7xl py-10 text-center text-muted-foreground">Loading conversations…</div></AppLayout>}>
      <ChatPageContent />
    </Suspense>
  );
}

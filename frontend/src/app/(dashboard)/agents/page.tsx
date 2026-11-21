"use client";

import React, { useState, useEffect } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import {
  Bot,
  Plus,
  Search,
  MoreVertical,
  Play,
  Pause,
  Trash2,
  Edit,
  Copy,
  Eye,
  Cpu,
  Brain,
  Zap,
  Database,
  Settings,
  Activity,
  Clock,
  RefreshCw,
  Grid3X3,
  List,
} from 'lucide-react';
import apiClient, { type Agent } from '@/lib/api';
import { AppLayout } from '@/components/layout/AppLayout';
import { Card, CardContent, CardDescription, CardHeader, CardTitle, CardFooter } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Input } from '@/components/ui/input';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from '@/components/ui/dialog';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import { Label } from '@/components/ui/label';
import { Textarea } from '@/components/ui/textarea';
import { Switch } from '@/components/ui/switch';
import { cn } from '@/lib/utils';
import { useToast } from '@/hooks/use-toast';
import Link from 'next/link';

// Agent types configuration
const agentTypes = {
  orchestrator: { icon: Brain, color: 'text-purple-500', bg: 'bg-purple-500/10', gradient: 'from-purple-500 to-pink-500' },
  vision: { icon: Eye, color: 'text-blue-500', bg: 'bg-blue-500/10', gradient: 'from-blue-500 to-cyan-500' },
  reasoning: { icon: Cpu, color: 'text-green-500', bg: 'bg-green-500/10', gradient: 'from-green-500 to-emerald-500' },
  action: { icon: Zap, color: 'text-orange-500', bg: 'bg-orange-500/10', gradient: 'from-orange-500 to-amber-500' },
  memory: { icon: Database, color: 'text-cyan-500', bg: 'bg-cyan-500/10', gradient: 'from-cyan-500 to-teal-500' },
  custom: { icon: Settings, color: 'text-slate-500', bg: 'bg-slate-500/10', gradient: 'from-slate-500 to-gray-500' },
};

const agentTypeGuidance: Record<keyof typeof agentTypes, string> = {
  orchestrator: 'Break a request into steps and coordinate other agents.',
  vision: 'Interpret images and other visual inputs.',
  reasoning: 'Analyze information and produce careful, structured answers.',
  action: 'Carry out supported tasks and use connected tools.',
  memory: 'Retrieve and organize information for later tasks.',
  custom: 'Define a role that fits your own workflow.',
};

type DisplayAgent = Agent & {
  description?: string;
  configuration?: { description?: string };
  tasks?: number;
  metrics?: { tasks: number; successRate: number; avgResponseTime: number };
  lastActive?: string;
  createdAt?: string;
  performance_metrics?: Agent['performance_metrics'] & {
    success_rate?: number;
    avg_response_time?: number;
  };
};

export default function AgentsPage() {
  const [agents, setAgents] = useState<DisplayAgent[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState('');
  const [filterType, setFilterType] = useState('all');
  const [filterStatus, setFilterStatus] = useState('all');
  const [viewMode, setViewMode] = useState<'grid' | 'list'>('grid');
  const [isCreateDialogOpen, setIsCreateDialogOpen] = useState(false);
  const [editingAgent, setEditingAgent] = useState<DisplayAgent | null>(null);
  const [editName, setEditName] = useState('');
  const [editDescription, setEditDescription] = useState('');
  const [isSavingEdit, setIsSavingEdit] = useState(false);
  const [busyAgentIds, setBusyAgentIds] = useState<string[]>([]);

  // Form states
  const [newName, setNewName] = useState('');
  const [newType, setNewType] = useState('custom');
  const [newDescription, setNewDescription] = useState('');
  const [newCapabilities, setNewCapabilities] = useState<string[]>([]);
  const [autoActivate, setAutoActivate] = useState(false);
  const [isCreating, setIsCreating] = useState(false);
  const { toast } = useToast();

  const loadAgents = async () => {
    setIsLoading(true);
    try {
      const response = await apiClient.getAgents();
      setAgents((response.results || response || []) as DisplayAgent[]);
    } catch (error) {
      console.error('Failed to load agents:', error);
      toast({ title: 'Error', description: 'Failed to load agents', variant: 'destructive' });
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    setTimeout(() => { void loadAgents(); }, 0)
    // eslint-disable-next-line react-hooks/exhaustive-deps -- load once on mount
  }, []);

  const handleCreateAgent = async () => {
    const agentName = newName.trim();
    if (!agentName) {
      toast({ title: 'Add an agent name', description: 'A clear name helps you find and choose this agent later.', variant: 'destructive' });
      return;
    }
    
    setIsCreating(true);
    try {
      await apiClient.createAgent({
        name: agentName,
        type: newType as Agent['type'],
        status: autoActivate ? 'active' : 'offline',
        is_active: autoActivate,
        capabilities: newCapabilities,
        configuration: {
          description: newDescription,
          system_prompt: undefined,
          enabled_tools: newCapabilities,
        },
      });
      
      await loadAgents();
      const { trackEvent, trackOnce } = await import('@/lib/analytics');
      trackEvent('agent_created', { type: newType });
      trackOnce('first_agent_created', { type: newType });
      
      setIsCreateDialogOpen(false);
      setNewName('');
      setNewType('custom');
      setNewDescription('');
      setNewCapabilities([]);
      setAutoActivate(false);
      
      toast({ title: 'Agent created', description: `${agentName} is ready to configure and use.` });
    } catch (error) {
      console.error('Create error:', error);
      const detail = error instanceof Error ? error.message : 'Please try again.';
      toast({ title: 'Could not create agent', description: detail, variant: 'destructive' });
    } finally {
      setIsCreating(false);
    }
  };

  const toggleCapability = (cap: string) => {
    setNewCapabilities(prev => 
      prev.includes(cap) ? prev.filter(c => c !== cap) : [...prev, cap]
    );
  };

  const withAgentBusy = async (agentId: string, action: () => Promise<void>) => {
    setBusyAgentIds((ids) => [...ids, agentId]);
    try { await action(); }
    catch (error) {
      const detail = error instanceof Error ? error.message : 'Please try again.';
      toast({ title: 'Agent action failed', description: detail, variant: 'destructive' });
    } finally {
      setBusyAgentIds((ids) => ids.filter((id) => id !== agentId));
    }
  };

  const toggleAgent = (agent: DisplayAgent) => withAgentBusy(agent.id, async () => {
    const updated = agent.is_active
      ? await apiClient.deactivateAgent(agent.id)
      : await apiClient.activateAgent(agent.id);
    setAgents((current) => current.map((item) => item.id === agent.id ? { ...item, ...updated } : item));
    toast({ title: updated.is_active ? 'Agent activated' : 'Agent paused', description: updated.name });
  });

  const openEdit = (agent: DisplayAgent) => {
    setEditingAgent(agent);
    setEditName(agent.name);
    setEditDescription(agent.description || agent.configuration?.description || '');
  };

  const saveEdit = async () => {
    if (!editingAgent || !editName.trim()) return;
    setIsSavingEdit(true);
    try {
      const updated = await apiClient.updateAgent(editingAgent.id, {
        name: editName.trim(),
        configuration: { ...editingAgent.configuration, description: editDescription.trim() },
      });
      setAgents((current) => current.map((item) => item.id === updated.id ? { ...item, ...updated } : item));
      setEditingAgent(null);
      toast({ title: 'Agent updated', description: updated.name });
    } catch (error) {
      toast({ title: 'Could not update agent', description: error instanceof Error ? error.message : 'Please try again.', variant: 'destructive' });
    } finally { setIsSavingEdit(false); }
  };

  const duplicateAgent = (agent: DisplayAgent) => withAgentBusy(agent.id, async () => {
    const copy = await apiClient.createAgent({
      name: `${agent.name} (copy)`, type: agent.type, status: 'offline', is_active: false,
      capabilities: agent.capabilities || [], configuration: agent.configuration || {},
    });
    setAgents((current) => [copy as DisplayAgent, ...current]);
    toast({ title: 'Agent duplicated', description: copy.name });
  });

  const deleteAgent = (agent: DisplayAgent) => {
    if (!window.confirm(`Delete “${agent.name}”? This cannot be undone.`)) return;
    void withAgentBusy(agent.id, async () => {
      await apiClient.deleteAgent(agent.id);
      setAgents((current) => current.filter((item) => item.id !== agent.id));
      toast({ title: 'Agent deleted', description: agent.name });
    });
  };

  const displayMetric = (value: number | undefined, suffix = '') =>
    typeof value === 'number' && Number.isFinite(value) ? `${value}${suffix}` : '—';

  // Filter agents
  const filteredAgents = agents.filter(agent => {
    const description = agent.description || agent.configuration?.description || '';
    const matchesSearch = (agent.name || '').toLowerCase().includes(searchQuery.toLowerCase()) ||
                         description.toLowerCase().includes(searchQuery.toLowerCase());
    const matchesType = filterType === 'all' || agent.type === filterType;
    const matchesStatus = filterStatus === 'all' || agent.status === filterStatus;
    return matchesSearch && matchesType && matchesStatus;
  });

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'active': return 'bg-green-500';
      case 'processing': return 'bg-blue-500 animate-pulse';
      case 'error': return 'bg-red-500';
      default: return 'bg-slate-400';
    }
  };

  const getStatusBadge = (status: string) => {
    switch (status) {
      case 'active': return <Badge className="bg-green-500/10 text-green-500 border-green-500/20">Active</Badge>;
      case 'processing': return <Badge className="bg-blue-500/10 text-blue-500 border-blue-500/20 animate-pulse">Processing</Badge>;
      case 'idle': return <Badge className="bg-slate-500/10 text-slate-500 border-slate-500/20">Idle</Badge>;
      case 'error': return <Badge className="bg-red-500/10 text-red-500 border-red-500/20">Error</Badge>;
      default: return <Badge variant="secondary">{status}</Badge>;
    }
  };

  return (
    <AppLayout>
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        className="space-y-6"
      >
        {/* Header */}
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
          <div>
            <h1 className="text-3xl font-bold flex items-center gap-3">
              <Bot className="h-8 w-8 text-primary" />
              AI Agents
            </h1>
            <p className="text-muted-foreground mt-1">
              Create, manage, and monitor your AI agents
            </p>
          </div>
          <div className="flex items-center gap-3">
            <Button variant="outline" className="gap-2" onClick={loadAgents}>
              <RefreshCw className={`h-4 w-4 ${isLoading ? 'animate-spin' : ''}`} />
              Refresh
            </Button>
            <Button variant="outline" className="gap-2" asChild>
              <Link href="/agents/builder">
                <Settings className="h-4 w-4" />
                Template Builder
              </Link>
            </Button>
            <Dialog open={isCreateDialogOpen} onOpenChange={setIsCreateDialogOpen}>
              <DialogTrigger asChild>
                <Button className="gap-2 bg-gradient-to-r from-indigo-500 to-purple-500 hover:opacity-90">
                  <Plus className="h-4 w-4" />
                  Create Agent
                </Button>
              </DialogTrigger>
              <DialogContent className="sm:max-w-[600px]">
                <DialogHeader>
                  <DialogTitle>Create New Agent</DialogTitle>
                  <DialogDescription>
                    Configure your new AI agent with custom capabilities
                  </DialogDescription>
                </DialogHeader>
                <div className="grid gap-4 py-4">
                  <div className="grid gap-2">
                    <Label htmlFor="name">Agent Name</Label>
                    <Input id="name" required maxLength={200} placeholder="e.g. Research Assistant" value={newName} onChange={(e) => setNewName(e.target.value)} />
                    <p className="text-xs text-muted-foreground">Choose a name that describes the job this agent will do.</p>
                  </div>
                  <div className="grid gap-2">
                    <Label htmlFor="type">Agent Type</Label>
                    <Select value={newType} onValueChange={setNewType}>
                      <SelectTrigger>
                        <SelectValue placeholder="Select type" />
                      </SelectTrigger>
                      <SelectContent>
                        {Object.entries(agentTypes).map(([key, value]) => (
                          <SelectItem key={key} value={key}>
                            <div className="flex items-center gap-2">
                              <value.icon className={cn("h-4 w-4", value.color)} />
                              <span className="capitalize">{key}</span>
                            </div>
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                    <p className="text-xs text-muted-foreground">{agentTypeGuidance[newType as keyof typeof agentTypes]}</p>
                  </div>
                  <div className="grid gap-2">
                    <Label htmlFor="description">Description</Label>
                    <Textarea id="description" placeholder="Describe what this agent does" value={newDescription} onChange={(e) => setNewDescription(e.target.value)} />
                  </div>
                  <div className="grid gap-2">
                    <Label>Capabilities</Label>
                    <div className="flex flex-wrap gap-2" aria-describedby="capabilities-help">
                      {['task_execution', 'api_integration', 'chat', 'analysis'].map((cap) => (
                        <Button
                          key={cap} 
                          type="button"
                          size="sm"
                          variant={newCapabilities.includes(cap) ? "default" : "outline"}
                          aria-pressed={newCapabilities.includes(cap)}
                          onClick={() => toggleCapability(cap)}
                        >
                          {cap}
                        </Button>
                      ))}
                    </div>
                    <p id="capabilities-help" className="text-xs text-muted-foreground">Select the abilities this agent should have. You can change these later.</p>
                  </div>
                  <div className="flex items-center justify-between">
                    <Label htmlFor="auto-activate">Auto-activate on creation</Label>
                    <Switch id="auto-activate" checked={autoActivate} onCheckedChange={setAutoActivate} />
                  </div>
                </div>
                <DialogFooter>
                  <Button variant="outline" onClick={() => setIsCreateDialogOpen(false)}>
                    Cancel
                  </Button>
                  <Button className="bg-gradient-to-r from-indigo-500 to-purple-500" onClick={handleCreateAgent} disabled={isCreating}>
                    {isCreating ? "Creating..." : "Create Agent"}
                  </Button>
                </DialogFooter>
              </DialogContent>
            </Dialog>
          </div>
        </div>

        <Dialog open={Boolean(editingAgent)} onOpenChange={(open) => { if (!open && !isSavingEdit) setEditingAgent(null); }}>
          <DialogContent>
            <DialogHeader>
              <DialogTitle>Edit agent</DialogTitle>
              <DialogDescription>Update the name and description used to identify this agent.</DialogDescription>
            </DialogHeader>
            <div className="grid gap-4 py-2">
              <div className="grid gap-2"><Label htmlFor="edit-agent-name">Name</Label><Input id="edit-agent-name" maxLength={200} value={editName} onChange={(event) => setEditName(event.target.value)} /></div>
              <div className="grid gap-2"><Label htmlFor="edit-agent-description">Description</Label><Textarea id="edit-agent-description" value={editDescription} onChange={(event) => setEditDescription(event.target.value)} /></div>
            </div>
            <DialogFooter>
              <Button variant="outline" onClick={() => setEditingAgent(null)} disabled={isSavingEdit}>Cancel</Button>
              <Button onClick={saveEdit} disabled={isSavingEdit || !editName.trim()}>{isSavingEdit ? 'Saving…' : 'Save changes'}</Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>

        {/* Stats Overview */}
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[
            { label: 'Total Agents', value: agents.length, icon: Bot, color: 'text-indigo-500' },
            { label: 'Active', value: agents.filter(a => a.is_active).length, icon: Activity, color: 'text-green-500' },
            { label: 'Processing', value: agents.filter(a => a.status === 'processing').length, icon: RefreshCw, color: 'text-blue-500' },
            { label: 'Idle', value: agents.filter(a => a.status === 'idle').length, icon: Clock, color: 'text-slate-500' },
          ].map((stat, index) => (
            <motion.div
              key={stat.label}
              initial={{ opacity: 0, y: 20 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: index * 0.1 }}
            >
              <Card className="hover:shadow-md transition-shadow">
                <CardContent className="flex items-center gap-4 p-6">
                  <div className={cn("flex h-12 w-12 items-center justify-center rounded-xl bg-muted", stat.color)}>
                    <stat.icon className="h-6 w-6" />
                  </div>
                  <div>
                    <p className="text-2xl font-bold">{stat.value}</p>
                    <p className="text-sm text-muted-foreground">{stat.label}</p>
                  </div>
                </CardContent>
              </Card>
            </motion.div>
          ))}
        </div>

        {/* Filters & Search */}
        <Card>
          <CardContent className="p-4">
            <div className="flex flex-col sm:flex-row gap-4">
              <div className="relative flex-1">
                <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
                <Input
                  placeholder="Search agents..."
                  className="pl-10"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                />
              </div>
              <div className="flex items-center gap-3">
                <Select value={filterType} onValueChange={setFilterType}>
                  <SelectTrigger className="w-[150px]">
                    <SelectValue placeholder="Type" />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="all">All Types</SelectItem>
                    {Object.keys(agentTypes).map((type) => (
                      <SelectItem key={type} value={type} className="capitalize">{type}</SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                <Select value={filterStatus} onValueChange={setFilterStatus}>
                  <SelectTrigger className="w-[150px]">
                    <SelectValue placeholder="Status" />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="all">All Status</SelectItem>
                    <SelectItem value="active">Active</SelectItem>
                    <SelectItem value="processing">Processing</SelectItem>
                    <SelectItem value="idle">Idle</SelectItem>
                    <SelectItem value="error">Error</SelectItem>
                  </SelectContent>
                </Select>
                <div className="flex items-center border rounded-lg">
                  <Button
                    variant={viewMode === 'grid' ? 'secondary' : 'ghost'}
                    size="icon"
                    className="rounded-r-none"
                    onClick={() => setViewMode('grid')}
                  >
                    <Grid3X3 className="h-4 w-4" />
                  </Button>
                  <Button
                    variant={viewMode === 'list' ? 'secondary' : 'ghost'}
                    size="icon"
                    className="rounded-l-none"
                    onClick={() => setViewMode('list')}
                  >
                    <List className="h-4 w-4" />
                  </Button>
                </div>
              </div>
            </div>
          </CardContent>
        </Card>

        {/* Agents Grid/List */}
        <AnimatePresence mode="wait">
          {viewMode === 'grid' ? (
            <motion.div
              key="grid"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3"
            >
              {filteredAgents.map((agent, index) => {
                const typeConfig = agentTypes[agent.type as keyof typeof agentTypes] || agentTypes.custom;
                const Icon = typeConfig.icon;

                return (
                  <motion.div
                    key={agent.id}
                    initial={{ opacity: 0, y: 20 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ delay: index * 0.05 }}
                  >
                    <Card className="group hover:shadow-lg transition-all duration-300 overflow-hidden">
                      {/* Gradient Header */}
                      <div className={cn("h-2 bg-gradient-to-r", typeConfig.gradient)} />
                      
                      <CardHeader className="pb-2">
                        <div className="flex items-start justify-between">
                          <div className="flex items-center gap-3">
                            <div className={cn("flex h-10 w-10 items-center justify-center rounded-lg", typeConfig.bg)}>
                              <Icon className={cn("h-5 w-5", typeConfig.color)} />
                            </div>
                            <div>
                              <CardTitle className="text-lg flex items-center gap-2">
                                {agent.name}
                                <span className={cn("h-2 w-2 rounded-full", getStatusColor(agent.status))} />
                              </CardTitle>
                              <CardDescription className="capitalize">{agent.type} Agent</CardDescription>
                            </div>
                          </div>
                          <DropdownMenu>
                            <DropdownMenuTrigger asChild>
                              <Button variant="ghost" size="icon" className="h-8 w-8">
                                <MoreVertical className="h-4 w-4" />
                              </Button>
                            </DropdownMenuTrigger>
                            <DropdownMenuContent align="end">
                              <DropdownMenuItem onSelect={() => openEdit(agent)}>
                                <Edit className="h-4 w-4 mr-2" />
                                Edit Agent
                              </DropdownMenuItem>
                              <DropdownMenuItem onSelect={() => void duplicateAgent(agent)}>
                                <Copy className="h-4 w-4 mr-2" />
                                Duplicate
                              </DropdownMenuItem>
                              <DropdownMenuSeparator />
                              <DropdownMenuItem className="text-destructive" onSelect={() => deleteAgent(agent)}>
                                <Trash2 className="h-4 w-4 mr-2" />
                                Delete
                              </DropdownMenuItem>
                            </DropdownMenuContent>
                          </DropdownMenu>
                        </div>
                      </CardHeader>

                      <CardContent className="pb-4">
                        <p className="text-sm text-muted-foreground mb-4 line-clamp-2">
                          {agent.description || agent.configuration?.description || 'No description yet. Edit this agent to add its purpose.'}
                        </p>

                        {/* Capabilities */}
                        <div className="flex flex-wrap gap-1 mb-4">
                          {(agent.capabilities || []).slice(0, 3).map((cap: string) => (
                            <Badge key={cap} variant="secondary" className="text-xs">
                              {cap}
                            </Badge>
                          ))}
                          {(agent.capabilities || []).length > 3 && (
                            <Badge variant="outline" className="text-xs">
                              +{(agent.capabilities || []).length - 3}
                            </Badge>
                          )}
                        </div>

                        {/* Metrics */}
                        <div className="grid grid-cols-3 gap-2 text-center">
                          <div className="rounded-lg bg-muted/50 p-2">
                            <p className="text-lg font-bold">{displayMetric(agent.tasks ?? agent.metrics?.tasks)}</p>
                            <p className="text-xs text-muted-foreground">Tasks</p>
                          </div>
                          <div className="rounded-lg bg-muted/50 p-2">
                            <p className="text-lg font-bold">{displayMetric(agent.performance_metrics?.success_rate ?? agent.metrics?.successRate, '%')}</p>
                            <p className="text-xs text-muted-foreground">Success</p>
                          </div>
                          <div className="rounded-lg bg-muted/50 p-2">
                            <p className="text-lg font-bold">{displayMetric(agent.performance_metrics?.avg_response_time ?? agent.metrics?.avgResponseTime, 'ms')}</p>
                            <p className="text-xs text-muted-foreground">Avg Time</p>
                          </div>
                        </div>
                      </CardContent>

                      <CardFooter className="border-t pt-4 flex items-center justify-between">
                        <div className="flex items-center gap-2 text-xs text-muted-foreground">
                          <Clock className="h-3 w-3" />
                          {agent.lastActive || (agent.updated_at ? `Updated ${new Date(agent.updated_at).toLocaleDateString()}` : 'No activity yet')}
                        </div>
                        <div className="flex items-center gap-2">
                          {agent.is_active ? (
                            <Button variant="ghost" size="sm" className="h-8" onClick={() => void toggleAgent(agent)} disabled={busyAgentIds.includes(agent.id)}>
                              <Pause className="h-4 w-4 mr-1" />
                              Pause
                            </Button>
                          ) : (
                            <Button variant="ghost" size="sm" className="h-8" onClick={() => void toggleAgent(agent)} disabled={busyAgentIds.includes(agent.id)}>
                              <Play className="h-4 w-4 mr-1" />
                              Start
                            </Button>
                          )}
                        </div>
                      </CardFooter>
                    </Card>
                  </motion.div>
                );
              })}
            </motion.div>
          ) : (
            <motion.div
              key="list"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
            >
              <Card>
                <CardContent className="p-0">
                  <div className="divide-y">
                    {filteredAgents.map((agent, index) => {
                      const typeConfig = agentTypes[agent.type as keyof typeof agentTypes] || agentTypes.custom;
                      const Icon = typeConfig.icon;

                      return (
                        <motion.div
                          key={agent.id}
                          initial={{ opacity: 0, x: -20 }}
                          animate={{ opacity: 1, x: 0 }}
                          transition={{ delay: index * 0.05 }}
                          className="flex items-center gap-4 p-4 hover:bg-muted/50 transition-colors"
                        >
                          <div className={cn("flex h-12 w-12 items-center justify-center rounded-xl", typeConfig.bg)}>
                            <Icon className={cn("h-6 w-6", typeConfig.color)} />
                          </div>
                          
                          <div className="flex-1 min-w-0">
                            <div className="flex items-center gap-2">
                              <h3 className="font-semibold truncate">{agent.name}</h3>
                              {getStatusBadge(agent.status)}
                            </div>
                            <p className="text-sm text-muted-foreground truncate">{agent.description || agent.configuration?.description || 'No description yet'}</p>
                          </div>

                          <div className="hidden lg:flex items-center gap-6 text-sm">
                            <div className="text-sm">
                              <p className="font-semibold">{displayMetric(agent.tasks ?? agent.metrics?.tasks)}</p>
                              <p className="text-xs text-muted-foreground">Tasks</p>
                            </div>
                            <div className="text-sm">
                              <p className="font-semibold">{displayMetric(agent.performance_metrics?.success_rate ?? agent.metrics?.successRate, '%')}</p>
                              <p className="text-xs text-muted-foreground">Success</p>
                            </div>
                            <div className="text-sm">
                              <p className="font-semibold">{displayMetric(agent.performance_metrics?.avg_response_time ?? agent.metrics?.avgResponseTime, 'ms')}</p>
                              <p className="text-xs text-muted-foreground">Avg Time</p>
                            </div>
                          </div>

                          <div className="flex items-center gap-2">
                            <Button variant="ghost" size="icon" aria-label={agent.is_active ? 'Pause agent' : 'Start agent'} onClick={() => void toggleAgent(agent)} disabled={busyAgentIds.includes(agent.id)}>
                              {agent.is_active ? (
                                <Pause className="h-4 w-4" />
                              ) : (
                                <Play className="h-4 w-4" />
                              )}
                            </Button>
                            <DropdownMenu>
                              <DropdownMenuTrigger asChild>
                                <Button variant="ghost" size="icon" aria-label={`Actions for ${agent.name}`}>
                                  <MoreVertical className="h-4 w-4" />
                                </Button>
                              </DropdownMenuTrigger>
                              <DropdownMenuContent align="end">
                                <DropdownMenuItem onSelect={() => openEdit(agent)}>Edit Agent</DropdownMenuItem>
                                <DropdownMenuItem onSelect={() => void duplicateAgent(agent)}>Duplicate</DropdownMenuItem>
                                <DropdownMenuSeparator />
                                <DropdownMenuItem className="text-destructive" onSelect={() => deleteAgent(agent)}>Delete</DropdownMenuItem>
                              </DropdownMenuContent>
                            </DropdownMenu>
                          </div>
                        </motion.div>
                      );
                    })}
                  </div>
                </CardContent>
              </Card>
            </motion.div>
          )}
        </AnimatePresence>

        {/* Empty State */}
        {filteredAgents.length === 0 && (
          <motion.div
            initial={{ opacity: 0, scale: 0.95 }}
            animate={{ opacity: 1, scale: 1 }}
            className="flex flex-col items-center justify-center py-16"
          >
            <div className="flex h-20 w-20 items-center justify-center rounded-full bg-muted mb-4">
              <Bot className="h-10 w-10 text-muted-foreground" />
            </div>
            {agents.length === 0 ? (
              <>
                <h3 className="text-lg font-semibold mb-2">Create your first agent</h3>
                <p className="text-muted-foreground text-center mb-4 max-w-md">
                  Agents are the starting point. Create one, then send a message in Chat to reach first value.
                </p>
                <Button
                  className="bg-gradient-to-r from-indigo-500 to-purple-500"
                  onClick={() => setIsCreateDialogOpen(true)}
                >
                  <Plus className="h-4 w-4 mr-2" />
                  Create Agent
                </Button>
              </>
            ) : (
              <>
                <h3 className="text-lg font-semibold mb-2">No agents found</h3>
                <p className="text-muted-foreground text-center mb-4">
                  Try adjusting your search or filters to find what you&apos;re looking for.
                </p>
                <Button onClick={() => { setSearchQuery(''); setFilterType('all'); setFilterStatus('all'); }}>
                  Clear Filters
                </Button>
              </>
            )}
          </motion.div>
        )}
      </motion.div>
    </AppLayout>
  );
}

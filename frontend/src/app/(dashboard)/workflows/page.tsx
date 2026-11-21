"use client";

import React, { useState, useCallback, useEffect, useRef } from 'react';
import { motion } from 'framer-motion';
import ReactFlow, {
  Controls,
  Background,
  MiniMap,
  useNodesState,
  useEdgesState,
  addEdge,
  MarkerType,
  Panel,
  Handle,
  Position,
} from 'reactflow';
import type { Node, Edge, Connection, NodeTypes, ReactFlowInstance } from 'reactflow';
import 'reactflow/dist/style.css';
import {
  Workflow,
  Play,
  Save,
  Download,
  Upload,
  Undo,
  Redo,
  ZoomIn,
  ZoomOut,
  Maximize2,
  Bot,
  GitBranch,
  Timer,
  ArrowRight,
  Trash2,
  Copy,
  Layers,
  ChevronRight,
  Zap,
  Filter,
  Globe,
} from 'lucide-react';
import { AppLayout } from '@/components/layout/AppLayout';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Textarea } from '@/components/ui/textarea';
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from '@/components/ui/sheet';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import {
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
} from '@/components/ui/tabs';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import { ScrollArea } from '@/components/ui/scroll-area';
import apiClient from '@/lib/api';
import { toast } from '@/hooks/use-toast';
import type { IntegrationTool, WorkflowRecord } from '@/types/api';
import { axiosErrorDetail, errorMessage, paginatedItems } from '@/types/api';
import { cn } from '@/lib/utils';

// Node types configuration
const nodeTypesConfig = {
  trigger: { icon: Zap, color: 'bg-green-500', label: 'Trigger' },
  agent: { icon: Bot, color: 'bg-indigo-500', label: 'Agent' },
  condition: { icon: GitBranch, color: 'bg-yellow-500', label: 'Condition' },
  action: { icon: ArrowRight, color: 'bg-blue-500', label: 'Action' },
  transform: { icon: Filter, color: 'bg-purple-500', label: 'Transform' },
  integration: { icon: Globe, color: 'bg-cyan-500', label: 'Integration' },
  delay: { icon: Timer, color: 'bg-orange-500', label: 'Delay' },
  loop: { icon: Layers, color: 'bg-pink-500', label: 'Loop' },
};
const supportedNodeTypes = ['trigger', 'agent', 'condition', 'action', 'integration'] as const;

// Custom Node Component
const CustomNode = ({ data, selected }: { data: { nodeType: string; label: string; description?: string; [key: string]: unknown }; selected: boolean }) => {
  const config = nodeTypesConfig[data.nodeType as keyof typeof nodeTypesConfig] || nodeTypesConfig.action;
  const Icon = config.icon;

  return (
    <div className={cn(
      "relative rounded-xl border-2 bg-background shadow-lg transition-all duration-200 min-w-[200px]",
      selected ? "border-primary ring-4 ring-primary/20" : "border-border hover:border-primary/50"
    )}>
      {/* Input Handle */}
      {data.nodeType !== 'trigger' && (
        <Handle
          type="target"
          position={Position.Top}
          className="!w-3 !h-3 !bg-primary !border-2 !border-background"
        />
      )}

      {/* Node Header */}
      <div className={cn("flex items-center gap-2 p-3 rounded-t-lg", config.color)}>
        <Icon className="h-4 w-4 text-white" />
        <span className="text-sm font-medium text-white">{config.label}</span>
      </div>

      {/* Node Content */}
      <div className="p-3">
        <h4 className="font-medium text-sm mb-1">{data.label}</h4>
        {data.nodeType === 'integration' && !!data.tool_name && (
          <p className="text-xs font-mono text-cyan-600 dark:text-cyan-400">{String(data.tool_name)}</p>
        )}
        {data.description && (
          <p className="text-xs text-muted-foreground">{data.description}</p>
        )}
      </div>

      {/* Output Handle */}
      <Handle
        type="source"
        position={Position.Bottom}
        className="!w-3 !h-3 !bg-primary !border-2 !border-background"
      />

      {/* Multiple outputs for condition nodes */}
      {data.nodeType === 'condition' && (
        <>
          <Handle
            type="source"
            position={Position.Right}
            id="true"
            className="!w-3 !h-3 !bg-green-500 !border-2 !border-background"
            style={{ top: '50%' }}
          />
          <Handle
            type="source"
            position={Position.Left}
            id="false"
            className="!w-3 !h-3 !bg-red-500 !border-2 !border-background"
            style={{ top: '50%' }}
          />
        </>
      )}
    </div>
  );
};

const nodeTypes: NodeTypes = {
  custom: CustomNode,
};

// New workflows start with a single trigger; add agents and actions as needed.
const initialNodes: Node[] = [
  {
    id: 'node-trigger',
    type: 'custom',
    position: { x: 400, y: 150 },
    data: { label: 'Start', nodeType: 'trigger', description: 'Entry point for this workflow' },
  },
];

const initialEdges: Edge[] = [];

type CanvasSnapshot = { nodes: Node[]; edges: Edge[] };
const createCanvasSnapshot = (nodes: Node[], edges: Edge[]): CanvasSnapshot => ({
  nodes: nodes.map((node) => {
    const snapshot = { ...node };
    delete snapshot.selected;
    delete snapshot.dragging;
    return snapshot;
  }),
  edges: edges.map((edge) => {
    const snapshot = { ...edge };
    delete snapshot.selected;
    return snapshot;
  }),
});

export default function WorkflowsPage() {
  const [nodes, setNodes, onNodesChange] = useNodesState(initialNodes);
  const [edges, setEdges, onEdgesChange] = useEdgesState(initialEdges);
  const [selectedNode, setSelectedNode] = useState<Node | null>(null);
  const [isPanelOpen, setIsPanelOpen] = useState(false);
  const [workflowName, setWorkflowName] = useState('New workflow');
  const [workflowDescription, setWorkflowDescription] = useState('');
  const [workflowId, setWorkflowId] = useState<string | null>(null);
  const [savedWorkflows, setSavedWorkflows] = useState<WorkflowRecord[]>([]);
  const [workflowTemplates, setWorkflowTemplates] = useState<WorkflowRecord[]>([]);
  const [integrationTools, setIntegrationTools] = useState<IntegrationTool[]>([]);
  const [isSaving, setIsSaving] = useState(false);
  const [isExecuting, setIsExecuting] = useState(false);
  const [paramsJson, setParamsJson] = useState('{}');
  const reactFlowWrapper = useRef<HTMLDivElement>(null);
  const importInputRef = useRef<HTMLInputElement>(null);
  const [flowInstance, setFlowInstance] = useState<ReactFlowInstance | null>(null);
  const historyRef = useRef({
    current: { nodes: initialNodes, edges: initialEdges } as CanvasSnapshot,
    past: [] as CanvasSnapshot[],
    future: [] as CanvasSnapshot[],
  });
  const historyTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const [canUndo, setCanUndo] = useState(false);
  const [canRedo, setCanRedo] = useState(false);

  const updateHistoryButtons = useCallback(() => {
    setCanUndo(historyRef.current.past.length > 0);
    setCanRedo(historyRef.current.future.length > 0);
  }, []);

  const resetCanvasHistory = (nextNodes: Node[] = nodes, nextEdges: Edge[] = edges) => {
    if (historyTimerRef.current) clearTimeout(historyTimerRef.current);
    historyTimerRef.current = null;
    historyRef.current = { current: createCanvasSnapshot(nextNodes, nextEdges), past: [], future: [] };
    updateHistoryButtons();
  };

  useEffect(() => {
    if (historyTimerRef.current) clearTimeout(historyTimerRef.current);
    historyTimerRef.current = setTimeout(() => {
      const history = historyRef.current;
      const next = createCanvasSnapshot(nodes, edges);
      if (JSON.stringify(next) === JSON.stringify(history.current)) return;
      history.past = [...history.past.slice(-29), history.current];
      history.current = next;
      history.future = [];
      updateHistoryButtons();
    }, 250);
  }, [nodes, edges, updateHistoryButtons]);

  useEffect(() => () => {
    if (historyTimerRef.current) clearTimeout(historyTimerRef.current);
  }, []);

  const undoCanvas = () => {
    if (historyTimerRef.current) clearTimeout(historyTimerRef.current);
    historyTimerRef.current = null;
    const history = historyRef.current;
    const latest = createCanvasSnapshot(nodes, edges);
    if (JSON.stringify(latest) !== JSON.stringify(history.current)) {
      history.past = [...history.past, history.current].slice(-30);
      history.current = latest;
      history.future = [];
    }
    const previous = history.past.pop();
    if (!previous) return;
    history.future = [history.current, ...history.future];
    history.current = previous;
    setNodes(previous.nodes);
    setEdges(previous.edges);
    updateHistoryButtons();
  };

  const redoCanvas = () => {
    if (historyTimerRef.current) clearTimeout(historyTimerRef.current);
    historyTimerRef.current = null;
    const history = historyRef.current;
    const latest = createCanvasSnapshot(nodes, edges);
    if (JSON.stringify(latest) !== JSON.stringify(history.current)) {
      history.past = [...history.past, history.current].slice(-30);
      history.current = latest;
      history.future = [];
    }
    const next = history.future.shift();
    if (!next) return;
    history.past = [...history.past, history.current].slice(-30);
    history.current = next;
    setNodes(next.nodes);
    setEdges(next.edges);
    updateHistoryButtons();
  };

  const loadSavedWorkflows = async () => {
    try {
      const res = await apiClient.getWorkflows();
      setSavedWorkflows(paginatedItems(res.data as WorkflowRecord[] | { results?: WorkflowRecord[] }));
    } catch (e) {
      console.error(e);
    }
  };

  useEffect(() => {
    setTimeout(() => { loadSavedWorkflows(); }, 0)
    apiClient.getWorkflowTemplates().then((res) => {
      const list = paginatedItems(res.data as WorkflowRecord[] | { results?: WorkflowRecord[] });
      if (list.length > 0) setWorkflowTemplates(list);
    }).catch(console.error);
    apiClient.getIntegrationTools().then((res) => {
      setIntegrationTools(paginatedItems(res.data as IntegrationTool[] | { results?: IntegrationTool[] }));
    }).catch(console.error);
  }, []);

  const onConnect = useCallback(
    (params: Connection) => {
      setEdges((eds) => addEdge({ ...params, markerEnd: { type: MarkerType.ArrowClosed } }, eds));
    },
    [setEdges]
  );

  const onNodeClick = useCallback((event: React.MouseEvent, node: Node) => {
    setSelectedNode(node);
    setIsPanelOpen(true);
    if (node.data?.nodeType === 'integration') {
      setParamsJson(JSON.stringify(node.data.params || {}, null, 2));
    }
  }, []);

  const onPaneClick = useCallback(() => {
    setSelectedNode(null);
    setIsPanelOpen(false);
  }, []);

  useEffect(() => {
    if (!selectedNode) {
      return;
    }

    const nextSelectedNode = nodes.find((node) => node.id === selectedNode.id) ?? null;

    if (nextSelectedNode !== selectedNode) {
      setTimeout(() => { setSelectedNode(nextSelectedNode); }, 0)
    }
  }, [nodes, selectedNode]);

  const updateSelectedNodeData = useCallback(
    (field: 'label' | 'description' | 'nodeType' | 'expression', value: string) => {
      if (!selectedNode) {
        return;
      }

      setNodes((currentNodes) =>
        currentNodes.map((node) => {
          if (node.id !== selectedNode.id) {
            return node;
          }

          const updatedNode = {
            ...node,
            data: {
              ...node.data,
              [field]: value,
            },
          };
          return updatedNode;
        })
      );
    },
    [selectedNode, setNodes]
  );

  const addNode = (nodeType: keyof typeof nodeTypesConfig) => {
    const newNode: Node = {
      id: `node-${new Date().getTime()}`,
      type: 'custom',
      position: { x: 400, y: 100 + nodes.length * 50 },
      data: {
        label: `New ${nodeTypesConfig[nodeType].label}`,
        nodeType,
        description: 'Configure this node',
        ...(nodeType === 'action' ? { agent_type: 'action' } : {}),
      },
    };
    setNodes((nds) => [...nds, newNode]);
  };

  const serializeNodes = () => nodes.map((n) => ({
    id: n.id,
    type: n.type,
    position: n.position,
    data: n.data,
  }));

  const loadWorkflow = async (id: string) => {
    try {
      const res = await apiClient.getWorkflow(id);
      const wf = res.data as WorkflowRecord;
      const loadedNodes = wf.nodes?.length ? (wf.nodes as Node[]) : initialNodes;
      const loadedEdges = wf.edges?.length ? (wf.edges as Edge[]) : [];
      setWorkflowId(wf.id);
      setWorkflowName(wf.name);
      setWorkflowDescription(wf.description || '');
      resetCanvasHistory(loadedNodes, loadedEdges);
      setNodes(loadedNodes);
      setEdges(loadedEdges);
      toast({ title: 'Workflow loaded', description: wf.name });
    } catch (e: unknown) {
      toast({ title: 'Failed to load workflow', description: errorMessage(e), variant: 'destructive' });
    }
  };

  const handleNewWorkflow = () => {
    setWorkflowId(null);
    setWorkflowName('New workflow');
    setWorkflowDescription('');
    resetCanvasHistory(initialNodes, initialEdges);
    setNodes(initialNodes);
    setEdges(initialEdges);
    setSelectedNode(null);
    setIsPanelOpen(false);
  };

  const applyTemplate = async (template: WorkflowRecord) => {
    if (template.workflow_definition) {
      const def = template.workflow_definition;
      const templateNodes = Array.isArray(def.nodes) ? def.nodes as Node[] : initialNodes;
      const templateEdges = Array.isArray(def.edges) ? def.edges as Edge[] : [];
      setWorkflowId(null);
      setWorkflowName(template.name);
      setWorkflowDescription(template.description || '');
      resetCanvasHistory(templateNodes, templateEdges);
      setNodes(templateNodes);
      setEdges(templateEdges);
      toast({ title: 'Template applied', description: template.name });
      return;
    }
    try {
      const res = await apiClient.cloneWorkflowTemplate(template.id);
      const wf = (res.data as { workflow?: WorkflowRecord })?.workflow ?? (res.data as WorkflowRecord);
      if (wf?.id) {
        await loadWorkflow(wf.id);
      } else {
        throw new Error('The template could not be copied.');
      }
    } catch (error) {
      toast({ title: 'Could not load template', description: errorMessage(error), variant: 'destructive' });
    }
  };

  const deleteSelectedNode = () => {
    if (!selectedNode) return;
    setNodes((nds) => nds.filter((n) => n.id !== selectedNode.id));
    setEdges((eds) => eds.filter((e) => e.source !== selectedNode.id && e.target !== selectedNode.id));
    setSelectedNode(null);
    setIsPanelOpen(false);
  };

  const handleSave = async () => {
    if (!workflowName.trim()) {
      toast({ title: 'Name your workflow first', description: 'A workflow name is required before saving.', variant: 'destructive' });
      return;
    }
    setIsSaving(true);
    try {
      const payload = {
        name: workflowName,
        description: workflowDescription.trim(),
        nodes: serializeNodes(),
        edges,
        status: 'active',
      };
      if (workflowId) {
        await apiClient.updateWorkflow(workflowId, payload);
      } else {
        const res = await apiClient.createWorkflow(payload);
        setWorkflowId((res.data as WorkflowRecord).id);
      }
      await loadSavedWorkflows();
      toast({ title: 'Workflow saved' });
    } catch (e: unknown) {
      toast({ title: 'Failed to save workflow', description: errorMessage(e), variant: 'destructive' });
    } finally {
      setIsSaving(false);
    }
  };

  const [showHumanInputDialog, setShowHumanInputDialog] = useState(false);
  const [showRunInputDialog, setShowRunInputDialog] = useState(false);
  const [runInputJson, setRunInputJson] = useState('{}');

  const handleExecute = () => {
    if (!workflowName.trim()) {
      toast({ title: 'Name your workflow first', description: 'Add a name before running this workflow.', variant: 'destructive' });
      return;
    }
    const hasTrigger = nodes.some((node) => node.data?.nodeType === 'trigger');
    const disconnectedNodes = nodes.filter((node) =>
      node.data?.nodeType !== 'trigger' && !edges.some((edge) => edge.target === node.id)
    );
    const unconfiguredNodes = nodes.filter((node) =>
      (node.data?.nodeType === 'integration' && !node.data?.tool_name) ||
      (node.data?.nodeType === 'condition' && !String(node.data?.expression || '').trim())
    );
    if (!hasTrigger || edges.length === 0 || disconnectedNodes.length > 0 || unconfiguredNodes.length > 0) {
      toast({
        title: 'Finish the workflow before running it',
        description: !hasTrigger
          ? 'Add a trigger node to start the workflow.'
          : disconnectedNodes.length > 0
            ? `Connect every step to the workflow. Unconnected: ${disconnectedNodes.map((node) => String(node.data.label || node.id)).join(', ')}.`
            : unconfiguredNodes.length > 0
              ? 'Choose an integration tool and configure every condition before running.'
              : 'Add at least one step and connect it to the trigger.',
        variant: 'destructive',
      });
      return;
    }

    setShowRunInputDialog(true);
  };

  const runWorkflow = async () => {
    let inputData: Record<string, unknown>;
    try {
      const parsed: unknown = JSON.parse(runInputJson || '{}');
      if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
        throw new Error('Workflow input must be a JSON object.');
      }
      inputData = parsed as Record<string, unknown>;
    } catch (error) {
      toast({ title: 'Check the workflow input', description: errorMessage(error), variant: 'destructive' });
      return;
    }

    setIsExecuting(true);
    try {
      let id = workflowId;
      if (!id) {
        const res = await apiClient.createWorkflow({
          name: workflowName,
          description: workflowDescription.trim(),
          nodes: serializeNodes(),
          edges,
          status: 'active',
        });
        id = (res.data as WorkflowRecord).id;
        setWorkflowId(id);
      }
      const execRes = await apiClient.executeWorkflow(id!, { input_data: inputData });
      const exec = execRes.data as { status?: string; error_message?: string };
      setShowRunInputDialog(false);
      
      if (exec.status === 'suspended') {
        toast({
          title: 'Workflow Suspended',
          description: 'A node is waiting for human input.',
          variant: 'default',
        });
        setShowHumanInputDialog(true);
      } else {
        toast({
          title: exec.status === 'completed' ? 'Workflow completed' : 'Workflow finished',
          description: exec.error_message || `Status: ${exec.status}`,
          variant: exec.status === 'failed' ? 'destructive' : 'default',
        });
      }
    } catch (e: unknown) {
      toast({ title: 'Workflow execution failed', description: axiosErrorDetail(e) || errorMessage(e), variant: 'destructive' });
    } finally {
      setIsExecuting(false);
    }
  };

  const addIntegrationNode = (tool: IntegrationTool) => {
    const newNode: Node = {
      id: `node-${new Date().getTime()}`,
      type: 'custom',
      position: { x: 400, y: 100 + nodes.length * 50 },
      data: {
        label: tool.name,
        nodeType: 'integration',
        description: tool.description,
        tool_name: tool.name,
        params: {},
      },
    };
    setNodes((nds) => [...nds, newNode]);
  };

  const exportWorkflow = () => {
    const contents = JSON.stringify({
      format: 'multi-agent-workflow',
      version: 1,
      name: workflowName,
      description: workflowDescription,
      nodes: serializeNodes(),
      edges,
    }, null, 2);
    const url = URL.createObjectURL(new Blob([contents], { type: 'application/json' }));
    const link = document.createElement('a');
    link.href = url;
    link.download = `${workflowName.trim().replace(/[^a-z0-9-_]+/gi, '-').toLowerCase() || 'workflow'}.json`;
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1_000);
  };

  const importWorkflow = async (file?: File) => {
    if (!file) return;
    try {
      const imported = JSON.parse(await file.text()) as Record<string, unknown>;
      const candidate = imported.workflow && typeof imported.workflow === 'object'
        ? imported.workflow as Record<string, unknown>
        : imported;
      const importedNodes = candidate.nodes;
      const importedEdges = candidate.edges;
      const validNodes = Array.isArray(importedNodes) && importedNodes.every((node: unknown) => {
        if (!node || typeof node !== 'object') return false;
        const record = node as Record<string, unknown>;
        const position = record.position as Record<string, unknown> | undefined;
        if (!position || typeof position.x !== 'number' || !Number.isFinite(position.x) ||
          typeof position.y !== 'number' || !Number.isFinite(position.y)) return false;
        return typeof record.id === 'string' &&
          Boolean(record.data) && typeof record.data === 'object';
      });
      const validEdges = Array.isArray(importedEdges) && importedEdges.every((edge: unknown) => {
        if (!edge || typeof edge !== 'object') return false;
        const record = edge as Record<string, unknown>;
        return typeof record.id === 'string' && typeof record.source === 'string' && typeof record.target === 'string';
      });
      if (!validNodes || !validEdges) {
        throw new Error('Choose a workflow JSON file containing valid nodes and connections.');
      }

      const nextNodes = importedNodes as Node[];
      const nextEdges = importedEdges as Edge[];
      resetCanvasHistory(nextNodes, nextEdges);
      setNodes(nextNodes);
      setEdges(nextEdges);
      setWorkflowId(null);
      setWorkflowName(typeof candidate.name === 'string' && candidate.name.trim() ? candidate.name.trim() : 'Imported workflow');
      setWorkflowDescription(typeof candidate.description === 'string' ? candidate.description : '');
      toast({ title: 'Workflow imported', description: 'Review the canvas, then save it to your workspace.' });
    } catch (error) {
      toast({ title: 'Could not import workflow', description: errorMessage(error), variant: 'destructive' });
    } finally {
      if (importInputRef.current) importInputRef.current.value = '';
    }
  };

  const toggleCanvasFullscreen = async () => {
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else await reactFlowWrapper.current?.requestFullscreen();
    } catch {
      toast({ title: 'Fullscreen unavailable', description: 'Your browser could not open the canvas in fullscreen mode.' });
    }
  };

  return (
    <AppLayout>
      <div className="h-[calc(100vh-7rem)] flex flex-col">
        <input
          ref={importInputRef}
          type="file"
          accept=".json,application/json"
          className="hidden"
          aria-label="Import workflow JSON"
          onChange={(event) => void importWorkflow(event.target.files?.[0])}
        />
        {/* Header */}
        <motion.div
          initial={{ opacity: 0, y: -20 }}
          animate={{ opacity: 1, y: 0 }}
          className="flex items-center justify-between mb-4"
        >
          <div className="flex items-center gap-4">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 to-purple-500">
              <Workflow className="h-5 w-5 text-white" />
            </div>
            <div>
              <Input
                value={workflowName}
                onChange={(e) => setWorkflowName(e.target.value)}
                className="text-lg font-semibold bg-transparent border-none p-0 h-auto focus-visible:ring-0"
                aria-label="Workflow name"
              />
              <Input
                value={workflowDescription}
                onChange={(event) => setWorkflowDescription(event.target.value)}
                placeholder="Add a short workflow description"
                aria-label="Workflow description"
                className="mt-1 h-7 border-none bg-transparent p-0 text-sm text-muted-foreground shadow-none focus-visible:ring-0"
              />
            </div>
            <Badge variant="secondary">{workflowId ? 'Saved' : 'Draft'}</Badge>
            {savedWorkflows.length > 0 && (
              <Select value={workflowId || ''} onValueChange={(v) => v && loadWorkflow(v)}>
                <SelectTrigger className="w-48 h-8">
                  <SelectValue placeholder="Open workflow..." />
                </SelectTrigger>
                <SelectContent>
                  {savedWorkflows.map((w) => (
                    <SelectItem key={w.id} value={w.id}>{w.name}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            )}
            <Button variant="ghost" size="sm" onClick={handleNewWorkflow}>New</Button>
          </div>
          <div className="flex items-center gap-2">
            <Button variant="outline" size="sm" className="gap-2" onClick={undoCanvas} disabled={!canUndo} aria-label="Undo workflow change" title="Undo">
              <Undo className="h-4 w-4" />
            </Button>
            <Button variant="outline" size="sm" className="gap-2" onClick={redoCanvas} disabled={!canRedo} aria-label="Redo workflow change" title="Redo">
              <Redo className="h-4 w-4" />
            </Button>
            <div className="w-px h-6 bg-border mx-2" />
            <Button variant="outline" size="sm" className="gap-2" onClick={() => importInputRef.current?.click()}>
              <Upload className="h-4 w-4" />
              Import
            </Button>
            <Button variant="outline" size="sm" className="gap-2" onClick={exportWorkflow}>
              <Download className="h-4 w-4" />
              Export
            </Button>
            <Button variant="outline" size="sm" className="gap-2" onClick={handleSave} disabled={isSaving}>
              <Save className="h-4 w-4" />
              {isSaving ? 'Saving...' : 'Save'}
            </Button>
            <Button className="gap-2 bg-gradient-to-r from-green-500 to-emerald-500 hover:opacity-90" onClick={handleExecute} disabled={isExecuting}>
              <Play className="h-4 w-4" />
              {isExecuting ? 'Running...' : 'Execute'}
            </Button>
          </div>
        </motion.div>

        {/* Main Content */}
        <div className="flex-1 flex gap-4 overflow-hidden">
          {/* Node Palette */}
          <motion.div
            initial={{ opacity: 0, x: -20 }}
            animate={{ opacity: 1, x: 0 }}
            className="w-64 shrink-0"
          >
            <Card className="h-full">
              <CardHeader className="pb-2">
                <CardTitle className="text-sm">Node Palette</CardTitle>
                <CardDescription className="text-xs">Drag to add nodes</CardDescription>
              </CardHeader>
              <CardContent className="p-2">
                <Tabs defaultValue="nodes">
                  <TabsList className="w-full grid grid-cols-3">
                    <TabsTrigger value="nodes" className="text-xs">Nodes</TabsTrigger>
                    <TabsTrigger value="integrations" className="text-xs">Integrations</TabsTrigger>
                    <TabsTrigger value="templates" className="text-xs">Templates</TabsTrigger>
                  </TabsList>
                  
                  <TabsContent value="nodes" className="mt-2">
                    <ScrollArea className="h-[calc(100vh-22rem)]">
                      <div className="space-y-2 pr-4">
                        {supportedNodeTypes.map((key) => {
                          const config = nodeTypesConfig[key];
                          const Icon = config.icon;
                          return (
                            <motion.button
                              key={key}
                              whileHover={{ scale: 1.02 }}
                              whileTap={{ scale: 0.98 }}
                              onClick={() => addNode(key as keyof typeof nodeTypesConfig)}
                              className="w-full flex items-center gap-3 p-3 rounded-lg border border-dashed hover:border-primary hover:bg-primary/5 transition-colors text-left"
                            >
                              <div className={cn("flex h-8 w-8 items-center justify-center rounded-lg", config.color)}>
                                <Icon className="h-4 w-4 text-white" />
                              </div>
                              <div>
                                <p className="text-sm font-medium">{config.label}</p>
                                <p className="text-xs text-muted-foreground">Click to add</p>
                              </div>
                            </motion.button>
                          );
                        })}
                      </div>
                    </ScrollArea>
                  </TabsContent>

                  <TabsContent value="integrations" className="mt-2">
                    <ScrollArea className="h-[calc(100vh-22rem)]">
                      <div className="space-y-2 pr-4">
                        {integrationTools.length === 0 ? (
                          <p className="text-xs text-muted-foreground p-2">Connect integrations first, then add tools here.</p>
                        ) : integrationTools.map((tool) => (
                          <motion.button
                            key={`${tool.integration_id}-${tool.name}`}
                            whileHover={{ scale: 1.02 }}
                            onClick={() => addIntegrationNode(tool)}
                            className="w-full flex flex-col gap-1 p-3 rounded-lg border border-dashed hover:border-cyan-500 hover:bg-cyan-500/5 text-left"
                          >
                            <span className="text-sm font-medium">{tool.name}</span>
                            <span className="text-xs text-muted-foreground">{tool.integration_name}</span>
                          </motion.button>
                        ))}
                      </div>
                    </ScrollArea>
                  </TabsContent>

                  <TabsContent value="templates" className="mt-2">
                    <ScrollArea className="h-[calc(100vh-22rem)]">
                      <div className="space-y-2 pr-4">
                        {workflowTemplates.length === 0 && (
                          <div className="rounded-lg border border-dashed p-4 text-center">
                            <p className="text-sm font-medium">No templates available</p>
                            <p className="mt-1 text-xs text-muted-foreground">Start with the trigger on your canvas and add the steps you need.</p>
                            <Button size="sm" variant="outline" className="mt-3" onClick={handleNewWorkflow}>Start from scratch</Button>
                          </div>
                        )}
                        {workflowTemplates.map((template) => (
                          <motion.button
                            key={template.id}
                            whileHover={{ scale: 1.02 }}
                            whileTap={{ scale: 0.98 }}
                            onClick={() => applyTemplate(template)}
                            className="w-full flex items-center justify-between p-3 rounded-lg border hover:border-primary hover:bg-primary/5 transition-colors text-left"
                          >
                            <div>
                              <p className="text-sm font-medium">{template.name}</p>
                              <p className="text-xs text-muted-foreground">
                                {template.category || 'template'}
                                {template.workflow_definition?.nodes?.length
                                  ? ` • ${template.workflow_definition.nodes.length} nodes`
                                  : ''}
                              </p>
                            </div>
                            <ChevronRight className="h-4 w-4 text-muted-foreground" />
                          </motion.button>
                        ))}
                      </div>
                    </ScrollArea>
                  </TabsContent>
                </Tabs>
              </CardContent>
            </Card>
          </motion.div>

          {/* Canvas */}
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            className="flex-1 rounded-xl border bg-muted/30 overflow-hidden"
            ref={reactFlowWrapper}
          >
            <ReactFlow
              nodes={nodes}
              edges={edges}
              onNodesChange={onNodesChange}
              onEdgesChange={onEdgesChange}
              onConnect={onConnect}
              onNodeClick={onNodeClick}
              onPaneClick={onPaneClick}
              onInit={setFlowInstance}
              nodeTypes={nodeTypes}
              fitView
              snapToGrid
              snapGrid={[15, 15]}
              className="bg-dots-pattern"
            >
              <Background gap={20} size={1} color="hsl(var(--muted-foreground) / 0.1)" />
              <Controls className="!bg-background !border !shadow-lg !rounded-xl" />
              <MiniMap
                className="!bg-background !border !shadow-lg !rounded-xl"
                nodeColor={(node) => {
                  const config = nodeTypesConfig[node.data?.nodeType as keyof typeof nodeTypesConfig];
                  return config ? config.color.replace('bg-', '') : '#6366f1';
                }}
              />
              
              <Panel position="top-right" className="flex gap-2">
                <Button variant="outline" size="icon" className="bg-background" aria-label="Zoom in" title="Zoom in" onClick={() => flowInstance?.zoomIn()}>
                  <ZoomIn className="h-4 w-4" />
                </Button>
                <Button variant="outline" size="icon" className="bg-background" aria-label="Zoom out" title="Zoom out" onClick={() => flowInstance?.zoomOut()}>
                  <ZoomOut className="h-4 w-4" />
                </Button>
                <Button variant="outline" size="icon" className="bg-background" aria-label="Toggle canvas fullscreen" title="Toggle fullscreen" onClick={() => void toggleCanvasFullscreen()}>
                  <Maximize2 className="h-4 w-4" />
                </Button>
              </Panel>
            </ReactFlow>
          </motion.div>

          {/* Properties Panel */}
          <Sheet open={isPanelOpen} onOpenChange={setIsPanelOpen}>
            <SheetContent className="w-80">
              <SheetHeader>
                <SheetTitle>Node Properties</SheetTitle>
                <SheetDescription>
                  Configure the selected node
                </SheetDescription>
              </SheetHeader>
              {selectedNode && (
                <div className="space-y-4 mt-4">
                  <div className="space-y-2">
                    <Label>Node Name</Label>
                    <Input
                      value={String(selectedNode.data.label ?? '')}
                      onChange={(event) => updateSelectedNodeData('label', event.target.value)}
                    />
                  </div>
                  <div className="space-y-2">
                    <Label>Description</Label>
                    <Textarea
                      value={String(selectedNode.data.description ?? '')}
                      onChange={(event) => updateSelectedNodeData('description', event.target.value)}
                    />
                  </div>
                  <div className="space-y-2">
                    <Label>Type</Label>
                    <Select
                      value={String(selectedNode.data.nodeType ?? 'action')}
                      onValueChange={(value) => {
                        updateSelectedNodeData('nodeType', value);
                        if (value === 'action') {
                          setNodes((current) => current.map((node) => node.id === selectedNode.id
                            ? { ...node, data: { ...node.data, agent_type: 'action' } }
                            : node));
                        }
                      }}
                    >
                      <SelectTrigger>
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        {supportedNodeTypes.map((key) => {
                          const config = nodeTypesConfig[key];
                          return (
                          <SelectItem key={key} value={key}>
                            <div className="flex items-center gap-2">
                              <config.icon className="h-4 w-4" />
                              {config.label}
                            </div>
                          </SelectItem>
                          );
                        })}
                      </SelectContent>
                    </Select>
                  </div>

                  {(selectedNode.data.nodeType === 'agent' || selectedNode.data.nodeType === 'action') && (
                    <div className="space-y-2">
                      <Label>Agent specialization</Label>
                      <Select
                        value={String(selectedNode.data.agent_type || (selectedNode.data.nodeType === 'action' ? 'action' : 'orchestrator'))}
                        onValueChange={(value) => setNodes((current) => current.map((node) => node.id === selectedNode.id
                          ? { ...node, data: { ...node.data, agent_type: value } }
                          : node))}
                      >
                        <SelectTrigger><SelectValue /></SelectTrigger>
                        <SelectContent>
                          {['orchestrator', 'vision', 'reasoning', 'action', 'memory', 'custom'].map((agentType) => (
                            <SelectItem key={agentType} value={agentType}>{agentType[0].toUpperCase() + agentType.slice(1)}</SelectItem>
                          ))}
                        </SelectContent>
                      </Select>
                      <p className="text-xs text-muted-foreground">The executor will use this specialist type for the step.</p>
                    </div>
                  )}

                  {selectedNode.data.nodeType === 'condition' && (
                    <div className="space-y-2">
                      <Label>Condition expression</Label>
                      <Textarea
                        value={String(selectedNode.data.expression ?? '')}
                        placeholder="input_data.approved == true"
                        onChange={(event) => updateSelectedNodeData('expression', event.target.value)}
                      />
                      <p className="text-xs text-muted-foreground">Use input_data fields and simple comparisons. Connect the true and false branches from the matching handles.</p>
                    </div>
                  )}
                  
                  {selectedNode.data.nodeType === 'integration' && (
                    <>
                      <div className="space-y-2">
                        <Label>Integration Tool</Label>
                        <Select
                          value={String(selectedNode.data.tool_name ?? '')}
                          onValueChange={(value) => {
                            const tool = integrationTools.find((t) => t.name === value);
                            setNodes((current) => current.map((node) => node.id === selectedNode.id
                              ? { ...node, data: { ...node.data, tool_name: value, label: value, description: tool?.description || '' } }
                              : node));
                          }}
                        >
                          <SelectTrigger><SelectValue placeholder="Select tool" /></SelectTrigger>
                          <SelectContent>
                            {integrationTools.map((t) => (
                              <SelectItem key={t.name} value={t.name}>{t.name}</SelectItem>
                            ))}
                          </SelectContent>
                        </Select>
                      </div>
                      <div className="space-y-2">
                        <Label>Tool Parameters (JSON)</Label>
                        <Textarea
                          className="font-mono text-xs"
                          rows={5}
                          value={paramsJson}
                          onChange={(e) => {
                            setParamsJson(e.target.value);
                            try {
                              const parsed = JSON.parse(e.target.value || '{}');
                              setNodes((current) => current.map((node) => node.id === selectedNode.id
                                ? { ...node, data: { ...node.data, params: parsed } }
                                : node));
                            } catch { /* invalid json while typing */ }
                          }}
                        />
                      </div>
                    </>
                  )}

                  <div className="pt-4 border-t flex gap-2">
                    <Button variant="outline" size="sm" className="flex-1 gap-2" onClick={() => {
                      if (!selectedNode) return;
                      const copy: Node = {
                        ...selectedNode,
                        id: `node-${Date.now()}`,
                        position: { x: selectedNode.position.x + 40, y: selectedNode.position.y + 40 },
                      };
                      setNodes((nds) => [...nds, copy]);
                    }}>
                      <Copy className="h-4 w-4" />
                      Duplicate
                    </Button>
                    <Button variant="destructive" size="sm" className="flex-1 gap-2" onClick={deleteSelectedNode}>
                      <Trash2 className="h-4 w-4" />
                      Delete
                    </Button>
                  </div>
                </div>
              )}
            </SheetContent>
          </Sheet>
        </div>
        
        <Dialog open={showRunInputDialog} onOpenChange={setShowRunInputDialog}>
          <DialogContent>
            <DialogHeader>
              <DialogTitle>Run workflow</DialogTitle>
              <DialogDescription>
                Provide the JSON input for this run. Workflow steps can read these values from the input data.
              </DialogDescription>
            </DialogHeader>
            <div className="space-y-2">
              <Label htmlFor="workflow-run-input">Input data</Label>
              <Textarea
                id="workflow-run-input"
                value={runInputJson}
                onChange={(event) => setRunInputJson(event.target.value)}
                className="min-h-40 font-mono text-sm"
                spellCheck={false}
                placeholder={'{\n  "request": "Summarize this report"\n}'}
              />
            </div>
            <DialogFooter>
              <Button variant="outline" onClick={() => setShowRunInputDialog(false)} disabled={isExecuting}>Cancel</Button>
              <Button onClick={() => void runWorkflow()} disabled={isExecuting}>
                {isExecuting ? 'Running…' : 'Run workflow'}
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>

        {/* Human in the loop dialog */}
        <Dialog open={showHumanInputDialog} onOpenChange={setShowHumanInputDialog}>
          <DialogContent>
            <DialogHeader>
              <DialogTitle>Human Input Required</DialogTitle>
              <DialogDescription>
                This execution is suspended. The backend does not support resuming it yet, so no input can be submitted.
              </DialogDescription>
            </DialogHeader>
            <DialogFooter>
              <Button onClick={() => setShowHumanInputDialog(false)}>Close</Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      </div>
    </AppLayout>
  );
}

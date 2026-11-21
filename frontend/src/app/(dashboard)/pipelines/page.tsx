"use client";

import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { motion } from 'framer-motion';
import {
  GitBranch,
  Plus,
  Search,
  Play,
  Pause,
  MoreVertical,
  CheckCircle2,
  XCircle,
  AlertCircle,
  Database,
  ArrowRight,
  RefreshCw,
  Trash2,
  Copy,
  FileJson,
  Cloud,
  Server,
  Zap,
  Activity,
  TrendingUp,
  Layers,
  Eye,
  Edit,
  Calendar,
  Filter,
  type LucideIcon,
} from 'lucide-react';
import apiClient from '@/lib/api';
import { toast } from '@/hooks/use-toast';
import { axiosErrorDetail, errorMessage, paginatedItems } from '@/types/api';
import { AppLayout } from '@/components/layout/AppLayout';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Input } from '@/components/ui/input';
import { Textarea } from '@/components/ui/textarea';
import { Label } from '@/components/ui/label';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { Separator } from '@/components/ui/separator';
import { Progress } from '@/components/ui/progress';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogFooter,
} from '@/components/ui/dialog';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu';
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
import { cn } from '@/lib/utils';

type EndpointUI = { type: string; name: string; id?: string };

type PipelineUI = {
  id: string;
  name: string;
  description: string;
  status: string;
  source: EndpointUI;
  destination: EndpointUI;
  schedule: string;
  lastRun: string;
  nextRun: string;
  recordsProcessed: number;
  avgDuration: string;
  successRate: number | null;
  pipelineConfig: Record<string, unknown>;
  steps: unknown[];
  error?: string;
};

type RunUI = {
  id: string;
  pipeline: string;
  status: string;
  records: number;
  duration: string;
  timestamp: string;
  startedAt: number;
  error?: string;
  errorStep?: string;
  outputData?: unknown;
};

type DataSourceUI = {
  id: string;
  name: string;
  source_type: string;
  status: string;
  description: string;
  database_type?: string;
};

const sourceTypes: Record<string, { icon: LucideIcon; color: string; bg: string }> = {
  api: { icon: Cloud, color: 'text-blue-500', bg: 'bg-blue-500/10' },
  database: { icon: Database, color: 'text-green-500', bg: 'bg-green-500/10' },
  stream: { icon: Activity, color: 'text-purple-500', bg: 'bg-purple-500/10' },
  webhook: { icon: Zap, color: 'text-yellow-500', bg: 'bg-yellow-500/10' },
  file: { icon: FileJson, color: 'text-orange-500', bg: 'bg-orange-500/10' },
  cloud_storage: { icon: Cloud, color: 'text-orange-500', bg: 'bg-orange-500/10' },
  warehouse: { icon: Layers, color: 'text-indigo-500', bg: 'bg-indigo-500/10' },
  search: { icon: Server, color: 'text-red-500', bg: 'bg-red-500/10' },
  internal: { icon: GitBranch, color: 'text-cyan-500', bg: 'bg-cyan-500/10' },
  ftp: { icon: Server, color: 'text-muted-foreground', bg: 'bg-muted' },
  email: { icon: Cloud, color: 'text-blue-500', bg: 'bg-blue-500/10' },
};

const sourceTypeOptions = [
  ['api', 'API'],
  ['database', 'Database'],
  ['file', 'File system'],
  ['cloud_storage', 'Cloud storage'],
  ['stream', 'Data stream'],
  ['webhook', 'Webhook'],
  ['ftp', 'FTP / SFTP'],
  ['email', 'Email'],
] as const;

function connectionConfigExample(type: string, databaseType: string): string {
  if (type === 'database' && databaseType === 'sqlite') return '{\n  "path": "./data.sqlite3"\n}';
  if (type === 'database' && databaseType === 'mongodb') return '{\n  "uri": "mongodb://localhost:27017",\n  "database": "my_database"\n}';
  if (type === 'database' && databaseType === 'redis') return '{\n  "host": "localhost",\n  "port": 6379,\n  "db": 0\n}';
  if (type === 'database') {
    const port = databaseType === 'mysql' ? 3306 : 5432;
    return `{\n  "host": "localhost",\n  "port": ${port},\n  "database": "my_database",\n  "user": "your_user",\n  "password": ""\n}`;
  }
  if (type === 'api') return '{\n  "url": "https://example.com/data",\n  "method": "GET",\n  "headers": {}\n}';
  if (type === 'file') return '{\n  "path": "./data.json"\n}';
  if (type === 'webhook' || type === 'stream') return '{\n  "url": "https://example.com/events"\n}';
  if (type === 'cloud_storage') return '{\n  "bucket": "your-bucket"\n}';
  if (type === 'ftp') return '{\n  "host": "ftp.example.com",\n  "port": 21,\n  "user": "your_user",\n  "password": ""\n}';
  return '{\n  "host": "mail.example.com"\n}';
}

function asRecord(value: unknown): Record<string, unknown> {
  return value && typeof value === 'object' && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : {};
}

function str(value: unknown, fallback = ''): string {
  if (value == null) return fallback;
  return String(value);
}

function num(value: unknown, fallback = 0): number {
  const n = typeof value === 'number' ? value : Number(value);
  return Number.isFinite(n) ? n : fallback;
}

function extractList<T>(data: unknown, keys: string[]): T[] {
  if (Array.isArray(data)) return data as T[];
  if (!data || typeof data !== 'object') return [];
  const obj = data as Record<string, unknown>;
  for (const key of keys) {
    if (Array.isArray(obj[key])) return obj[key] as T[];
  }
  return paginatedItems(data as { results?: T[] });
}

function mapUiStatus(raw: string): string {
  const s = raw.toLowerCase();
  if (['running', 'in_progress'].includes(s)) return 'running';
  if (s === 'active') return 'active';
  if (['completed', 'success', 'succeeded'].includes(s)) return 'completed';
  if (['failed', 'error'].includes(s)) return 'failed';
  if (['idle', 'paused', 'draft', 'pending', 'archived'].includes(s)) return 'idle';
  return s || 'idle';
}

function formatDuration(seconds: unknown): string {
  const s = num(seconds, 0);
  if (s <= 0) return '—';
  if (s < 60) return `${Math.round(s)}s`;
  const m = Math.floor(s / 60);
  const rem = Math.round(s % 60);
  if (m < 60) return `${m}m ${rem}s`;
  return `${Math.floor(m / 60)}h ${m % 60}m`;
}

function formatRelative(value: unknown): string {
  if (!value) return '—';
  const d = new Date(String(value));
  if (Number.isNaN(d.getTime())) return String(value);
  const diff = Date.now() - d.getTime();
  const abs = Math.abs(diff);
  const mins = Math.round(abs / 60000);
  if (mins < 1) return diff >= 0 ? 'Just now' : 'Soon';
  if (mins < 60) return diff >= 0 ? `${mins} min ago` : `In ${mins} min`;
  const hours = Math.round(mins / 60);
  if (hours < 24) return diff >= 0 ? `${hours} hours ago` : `In ${hours} hours`;
  return d.toLocaleString();
}

function resolveEndpoint(
  value: unknown,
  sourcesById: Map<string, DataSourceUI>,
  fallbackType = 'api'
): EndpointUI {
  if (typeof value === 'string') {
    const src = sourcesById.get(value);
    return src
      ? { type: src.source_type || fallbackType, name: src.name, id: src.id }
      : { type: fallbackType, name: value.slice(0, 8), id: value };
  }
  const obj = asRecord(value);
  if (obj.id || obj.name) {
    const id = str(obj.id);
    const src = id ? sourcesById.get(id) : undefined;
    return {
      id: id || undefined,
      type: str(obj.source_type || obj.type || src?.source_type, fallbackType),
      name: str(obj.name || src?.name, 'Unknown'),
    };
  }
  return { type: fallbackType, name: 'Unknown' };
}

function mapPipeline(raw: Record<string, unknown>, sourcesById: Map<string, DataSourceUI>): PipelineUI {
  const total = num(raw.total_executions);
  const success = num(raw.successful_executions);
  const successRate = total > 0
    ? (typeof raw.success_rate === 'number' ? raw.success_rate : (success / total) * 100)
    : null;
  const scheduleConfig = asRecord(raw.schedule_config);
  const schedule =
    str(raw.schedule) ||
    str(scheduleConfig.frequency) ||
    str(raw.trigger_type, 'manual');

  return {
    id: str(raw.id),
    name: str(raw.name, 'Untitled Pipeline'),
    description: str(raw.description, 'No description'),
    status: mapUiStatus(str(raw.status, 'idle')),
    source: resolveEndpoint(raw.source_detail || raw.source, sourcesById, 'api'),
    destination: resolveEndpoint(raw.destination_detail || raw.destination, sourcesById, 'database'),
    schedule,
    lastRun: formatRelative(raw.last_run_at || raw.last_run),
    nextRun: formatRelative(raw.next_run_at || raw.next_run),
    recordsProcessed: num(raw.records_processed || raw.total_records),
    avgDuration: formatDuration(raw.average_duration || raw.avg_duration),
    successRate: successRate === null ? null : Math.round(successRate * 10) / 10,
    pipelineConfig: asRecord(raw.pipeline_config),
    steps: Array.isArray(raw.steps) ? raw.steps : [],
    error: str(raw.error || raw.error_message) || undefined,
  };
}

function mapDataSource(raw: Record<string, unknown>): DataSourceUI {
  return {
    id: str(raw.id),
    name: str(raw.name, 'Unnamed Source'),
    source_type: str(raw.source_type || raw.type, 'api').toLowerCase(),
    status: str(raw.status, 'inactive'),
    description: str(raw.description),
    database_type: str(raw.database_type) || undefined,
  };
}

export default function PipelinesPage() {
  const [searchQuery, setSearchQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [showCreateDialog, setShowCreateDialog] = useState(false);
  const [showSourceDialog, setShowSourceDialog] = useState(false);
  const [editingSource, setEditingSource] = useState<DataSourceUI | null>(null);
  const [isCreatingSource, setIsCreatingSource] = useState(false);
  const [sourceTestId, setSourceTestId] = useState<string | null>(null);
  const [sourceName, setSourceName] = useState('');
  const [sourceDescription, setSourceDescription] = useState('');
  const [sourceType, setSourceType] = useState('api');
  const [databaseType, setDatabaseType] = useState('postgresql');
  const [sourceConfigJson, setSourceConfigJson] = useState(connectionConfigExample('api', 'postgresql'));
  const [editingPipelineId, setEditingPipelineId] = useState<string | null>(null);
  const [selectedPipeline, setSelectedPipeline] = useState<PipelineUI | null>(null);
  const [pipelineToDelete, setPipelineToDelete] = useState<PipelineUI | null>(null);
  const [selectedRun, setSelectedRun] = useState<RunUI | null>(null);
  const [pipelines, setPipelines] = useState<PipelineUI[]>([]);
  const [dataSources, setDataSources] = useState<DataSourceUI[]>([]);
  const [runHistory, setRunHistory] = useState<RunUI[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [isCreating, setIsCreating] = useState(false);
  const [actionId, setActionId] = useState<string | null>(null);

  const [newName, setNewName] = useState('');
  const [newDescription, setNewDescription] = useState('');
  const [newSourceId, setNewSourceId] = useState('');
  const [newDestId, setNewDestId] = useState('');
  const [newSchedule, setNewSchedule] = useState('manual');

  const startNewPipeline = () => {
    setEditingPipelineId(null);
    setNewName('');
    setNewDescription('');
    setNewSourceId('');
    setNewDestId('');
    setNewSchedule('manual');
    setShowCreateDialog(true);
  };

  const startNewSource = () => {
    setEditingSource(null);
    setSourceName('');
    setSourceDescription('');
    setSourceType('api');
    setDatabaseType('postgresql');
    setSourceConfigJson(connectionConfigExample('api', 'postgresql'));
    setShowSourceDialog(true);
  };

  const startEditSource = (source: DataSourceUI) => {
    setEditingSource(source);
    setSourceName(source.name);
    setSourceDescription(source.description);
    setSourceType(source.source_type);
    setDatabaseType(source.database_type || 'postgresql');
    // Stored connection_config is write-only and can contain secrets. Require a full replacement.
    setSourceConfigJson('');
    setShowSourceDialog(true);
  };

  const load = useCallback(async () => {
    setIsLoading(true);
    try {
      const [pipelinesRes, sourcesRes] = await Promise.all([
        apiClient.getDataPipelines(),
        apiClient.getDataSources().catch((error) => {
          toast({
            title: 'Could not load data sources',
            description: axiosErrorDetail(error) || errorMessage(error),
            variant: 'destructive',
          });
          return { sources: [] };
        }),
      ]);

      const sourceRows = extractList<Record<string, unknown>>(sourcesRes, ['sources', 'results']);
      const mappedSources = sourceRows.map(mapDataSource);
      setDataSources(mappedSources);
      const sourcesById = new Map(mappedSources.map((s) => [s.id, s]));

      const pipelineRows = extractList<Record<string, unknown>>(pipelinesRes, ['pipelines', 'results']);
      const mappedPipelines = pipelineRows.map((row) => mapPipeline(row, sourcesById));
      setPipelines(mappedPipelines);

      const executions = await apiClient.getRecentPipelineExecutions();
      const pipelineNames = new Map(mappedPipelines.map((pipeline) => [pipeline.id, pipeline.name]));
      const runs: RunUI[] = executions.map((execution) => ({
        id: str(execution.id),
        pipeline: pipelineNames.get(str(execution.pipeline)) || 'Pipeline',
        status: mapUiStatus(str(execution.status)) === 'completed'
          ? 'success'
          : mapUiStatus(str(execution.status)),
        records: num(execution.records_processed, 0),
        duration: formatDuration(execution.duration),
        timestamp: execution.started_at ? new Date(String(execution.started_at)).toLocaleString() : '—',
        startedAt: execution.started_at ? Date.parse(String(execution.started_at)) || 0 : 0,
        error: str(execution.error_message) || undefined,
        errorStep: str(execution.error_step) || undefined,
        outputData: execution.output_data,
      }));
      setRunHistory(runs.sort((left, right) => right.startedAt - left.startedAt));
    } catch (e: unknown) {
      toast({
        title: 'Failed to load pipelines',
        description: axiosErrorDetail(e) || errorMessage(e),
        variant: 'destructive',
      });
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    setTimeout(() => { load(); }, 0)
  }, [load]);

  const filteredPipelines = useMemo(() => {
    return pipelines.filter((pipeline) => {
      const q = searchQuery.toLowerCase();
      const matchesSearch =
        !q ||
        pipeline.name.toLowerCase().includes(q) ||
        pipeline.description.toLowerCase().includes(q);
      const matchesStatus = statusFilter === 'all' || pipeline.status === statusFilter;
      return matchesSearch && matchesStatus;
    });
  }, [pipelines, searchQuery, statusFilter]);

  const totalRecords = runHistory.reduce((sum, run) => sum + run.records, 0);
  const measuredSuccessRates = pipelines.flatMap((pipeline) =>
    pipeline.successRate === null ? [] : [pipeline.successRate]
  );
  const avgSuccess = measuredSuccessRates.length > 0
    ? `${(measuredSuccessRates.reduce((sum, value) => sum + value, 0) / measuredSuccessRates.length).toFixed(1)}%`
    : '—';

  const stats = [
    { label: 'Total Pipelines', value: pipelines.length, icon: GitBranch, color: 'text-primary' },
    {
      label: 'Running',
      value: pipelines.filter((p) => p.status === 'running').length,
      icon: Activity,
      color: 'text-green-500',
    },
    {
      label: 'Recent Records',
      value: totalRecords >= 1_000_000
        ? `${(totalRecords / 1_000_000).toFixed(1)}M`
        : totalRecords.toLocaleString(),
      icon: Database,
      color: 'text-blue-500',
    },
    {
      label: 'Avg Success Rate',
      value: avgSuccess,
      icon: TrendingUp,
      color: 'text-purple-500',
    },
  ];

  const getStatusBadge = (status: string) => {
    switch (status) {
      case 'running':
        return <Badge className="bg-green-500/10 text-green-500 border-green-500/20">Running</Badge>;
      case 'active':
        return <Badge className="bg-blue-500/10 text-blue-500 border-blue-500/20">Enabled</Badge>;
      case 'completed':
        return <Badge className="bg-blue-500/10 text-blue-500 border-blue-500/20">Completed</Badge>;
      case 'failed':
        return <Badge className="bg-red-500/10 text-red-500 border-red-500/20">Failed</Badge>;
      case 'idle':
        return <Badge variant="secondary">Idle</Badge>;
      default:
        return <Badge variant="outline">{status}</Badge>;
    }
  };

  const typeMeta = (type: string) =>
    sourceTypes[type] || { icon: Database, color: 'text-muted-foreground', bg: 'bg-muted' };

  const handleCreate = async () => {
    if (!newName.trim()) {
      toast({ title: 'Enter a pipeline name', variant: 'destructive' });
      return;
    }
    if (!newSourceId || !newDestId) {
      toast({ title: 'Select source and destination', variant: 'destructive' });
      return;
    }
    setIsCreating(true);
    try {
      const pipelineData = {
        name: newName.trim(),
        description: newDescription.trim(),
        source: newSourceId,
        destination: newDestId,
        trigger_type: newSchedule === 'realtime' ? 'stream' : newSchedule === 'manual' ? 'manual' : 'scheduled',
        schedule_config: { frequency: newSchedule },
      };
      const wasEditing = Boolean(editingPipelineId);
      if (editingPipelineId) {
        await apiClient.updateDataPipeline(editingPipelineId, pipelineData);
      } else {
        await apiClient.createDataPipeline({
          ...pipelineData,
          status: 'draft',
          pipeline_config: {},
          steps: [],
        });
      }
      setEditingPipelineId(null);
      setShowCreateDialog(false);
      setNewName('');
      setNewDescription('');
      setNewSourceId('');
      setNewDestId('');
      await load();
      toast({ title: wasEditing ? 'Pipeline updated' : 'Pipeline created' });
    } catch (e: unknown) {
      toast({
        title: 'Failed to create pipeline',
        description: axiosErrorDetail(e) || errorMessage(e),
        variant: 'destructive',
      });
    } finally {
      setIsCreating(false);
    }
  };

  const handleDelete = async (id: string) => {
    setActionId(id);
    try {
      await apiClient.deleteDataPipeline(id);
      setSelectedPipeline(null);
      setPipelineToDelete(null);
      await load();
      toast({ title: 'Pipeline deleted' });
    } catch (e: unknown) {
      toast({
        title: 'Delete failed',
        description: axiosErrorDetail(e) || errorMessage(e),
        variant: 'destructive',
      });
    } finally {
      setActionId(null);
    }
  };

  const handleCreateSource = async () => {
    if (!sourceName.trim()) {
      toast({ title: 'Enter a data source name', variant: 'destructive' });
      return;
    }

    if (editingSource && !sourceConfigJson.trim()) {
      toast({ title: 'Enter replacement connection details', description: 'For security, saved credentials are never shown. Enter the complete new connection configuration.', variant: 'destructive' });
      return;
    }

    let connectionConfig: Record<string, unknown>;
    try {
      const parsed: unknown = JSON.parse(sourceConfigJson || '{}');
      if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
        throw new Error('Connection details must be a JSON object.');
      }
      connectionConfig = parsed as Record<string, unknown>;
    } catch (error) {
      toast({ title: 'Check the connection details', description: errorMessage(error), variant: 'destructive' });
      return;
    }

    setIsCreatingSource(true);
    const wasEditing = Boolean(editingSource);
    try {
      const sourceData = {
        name: sourceName.trim(),
        description: sourceDescription.trim(),
        source_type: sourceType,
        database_type: sourceType === 'database' ? databaseType : '',
        connection_config: connectionConfig,
      };
      if (editingSource) {
        await apiClient.updateDataSource(editingSource.id, sourceData);
      } else {
        await apiClient.createDataSource(sourceData);
      }
      setShowSourceDialog(false);
      setEditingSource(null);
      await load();
      toast({ title: wasEditing ? 'Data source updated' : 'Data source created', description: 'Test the connection before using it in a pipeline.' });
    } catch (error) {
      toast({ title: wasEditing ? 'Could not update data source' : 'Could not create data source', description: axiosErrorDetail(error) || errorMessage(error), variant: 'destructive' });
    } finally {
      setIsCreatingSource(false);
    }
  };

  const testSource = async (source: DataSourceUI) => {
    setSourceTestId(source.id);
    try {
      const result = await apiClient.testDataSource(source.id);
      await load();
      toast({
        title: 'Connection successful',
        description: `${source.name} responded in ${result.connection_time} ms.`,
      });
    } catch (error) {
      await load();
      toast({ title: `Connection failed: ${source.name}`, description: axiosErrorDetail(error) || errorMessage(error), variant: 'destructive' });
    } finally {
      setSourceTestId(null);
    }
  };

  return (
    <AppLayout>
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        className="space-y-6"
      >
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <h1 className="text-3xl font-bold flex items-center gap-3">
              <GitBranch className="h-8 w-8 text-primary" />
              Data Pipelines
            </h1>
            <p className="text-muted-foreground mt-1">
              Manage and monitor your data pipelines
            </p>
          </div>
          <div className="flex items-center gap-2">
            <Button variant="outline" size="icon" onClick={load} disabled={isLoading}>
              <RefreshCw className={cn('h-4 w-4', isLoading && 'animate-spin')} />
            </Button>
            <Button variant="outline" onClick={startNewSource} className="gap-2">
              <Database className="h-4 w-4" />
              Add Source
            </Button>
            <Button onClick={startNewPipeline} className="gap-2">
              <Plus className="h-4 w-4" />
              Create Pipeline
            </Button>
          </div>
        </div>

        <div role="status" className="rounded-lg border border-amber-500/30 bg-amber-500/5 px-4 py-3 text-sm text-muted-foreground">
          Pipeline execution and scheduling are not available yet. You can configure sources and pipelines; runs will be enabled when an execution worker is added.
        </div>

        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {stats.map((stat, index) => (
            <motion.div
              key={stat.label}
              initial={{ opacity: 0, y: 20 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: index * 0.1 }}
            >
              <Card>
                <CardContent className="p-4">
                  <div className="flex items-center justify-between">
                    <div>
                      <p className="text-sm text-muted-foreground">{stat.label}</p>
                      <p className="text-2xl font-bold">{isLoading ? '—' : stat.value}</p>
                    </div>
                    <div className={cn('p-2 rounded-lg bg-muted/50', stat.color)}>
                      <stat.icon className="h-5 w-5" />
                    </div>
                  </div>
                </CardContent>
              </Card>
            </motion.div>
          ))}
        </div>

        <Tabs defaultValue="pipelines" className="space-y-6">
          <TabsList>
            <TabsTrigger value="pipelines">Pipelines</TabsTrigger>
            <TabsTrigger value="runs">Run History</TabsTrigger>
            <TabsTrigger value="sources">Data Sources</TabsTrigger>
          </TabsList>

          <TabsContent value="pipelines" className="space-y-4">
            <div className="flex items-center gap-4">
              <div className="relative flex-1 max-w-md">
                <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
                <Input
                  placeholder="Search pipelines..."
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  className="pl-10"
                />
              </div>
              <Select value={statusFilter} onValueChange={setStatusFilter}>
                <SelectTrigger className="w-40">
                  <Filter className="h-4 w-4 mr-2" />
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All Status</SelectItem>
                  <SelectItem value="active">Enabled</SelectItem>
                  <SelectItem value="running">Running</SelectItem>
                  <SelectItem value="completed">Completed</SelectItem>
                  <SelectItem value="failed">Failed</SelectItem>
                  <SelectItem value="idle">Idle</SelectItem>
                </SelectContent>
              </Select>
            </div>

            {isLoading ? (
              <div className="flex items-center justify-center py-16 text-muted-foreground gap-2">
                <RefreshCw className="h-5 w-5 animate-spin" />
                Loading pipelines…
              </div>
            ) : filteredPipelines.length === 0 ? (
              <Card>
                <CardContent className="flex flex-col items-center justify-center py-16 text-center">
                  <GitBranch className="h-12 w-12 text-muted-foreground mb-4" />
                  <h3 className="font-semibold">No pipelines yet</h3>
                  <p className="text-sm text-muted-foreground mb-4">
                    Create a pipeline to sync data between sources
                  </p>
                  <Button onClick={startNewPipeline} className="gap-2">
                    <Plus className="h-4 w-4" />
                    Create Pipeline
                  </Button>
                </CardContent>
              </Card>
            ) : (
              <div className="grid gap-4">
                {filteredPipelines.map((pipeline, index) => {
                  const sourceType = typeMeta(pipeline.source.type);
                  const destType = typeMeta(pipeline.destination.type);
                  const SourceIcon = sourceType.icon;
                  const DestIcon = destType.icon;

                  return (
                    <motion.div
                      key={pipeline.id}
                      initial={{ opacity: 0, x: -20 }}
                      animate={{ opacity: 1, x: 0 }}
                      transition={{ delay: index * 0.05 }}
                    >
                      <Card
                        className={cn(
                          'hover:shadow-md transition-shadow',
                          pipeline.status === 'failed' && 'border-red-500/30'
                        )}
                      >
                        <CardContent className="p-4">
                          <div className="flex items-start gap-4">
                            <div
                              className={cn(
                                'flex h-12 w-12 items-center justify-center rounded-xl shrink-0',
                                pipeline.status === 'running' && 'bg-green-500/10',
                                pipeline.status === 'active' && 'bg-blue-500/10',
                                pipeline.status === 'completed' && 'bg-blue-500/10',
                                pipeline.status === 'failed' && 'bg-red-500/10',
                                pipeline.status === 'idle' && 'bg-muted'
                              )}
                            >
                              <GitBranch
                                className={cn(
                                  'h-6 w-6',
                                  pipeline.status === 'running' && 'text-green-500',
                                  pipeline.status === 'active' && 'text-blue-500',
                                  pipeline.status === 'completed' && 'text-blue-500',
                                  pipeline.status === 'failed' && 'text-red-500',
                                  pipeline.status === 'idle' && 'text-muted-foreground'
                                )}
                              />
                            </div>

                            <div className="flex-1 min-w-0">
                              <div className="flex items-center gap-2 mb-1">
                                <h3 className="font-semibold">{pipeline.name}</h3>
                                {getStatusBadge(pipeline.status)}
                                {(pipeline.status === 'running' || actionId === pipeline.id) && (
                                  <RefreshCw className="h-3 w-3 text-green-500 animate-spin" />
                                )}
                              </div>
                              <p className="text-sm text-muted-foreground mb-3">{pipeline.description}</p>

                              <div className="flex items-center gap-3 p-3 rounded-lg bg-muted/50">
                                <div className="flex items-center gap-2">
                                  <div className={cn('p-1.5 rounded', sourceType.bg)}>
                                    <SourceIcon className={cn('h-4 w-4', sourceType.color)} />
                                  </div>
                                  <span className="text-sm font-medium">{pipeline.source.name}</span>
                                </div>
                                <ArrowRight className="h-4 w-4 text-muted-foreground" />
                                <div className="flex items-center gap-2">
                                  <div className={cn('p-1.5 rounded', destType.bg)}>
                                    <DestIcon className={cn('h-4 w-4', destType.color)} />
                                  </div>
                                  <span className="text-sm font-medium">{pipeline.destination.name}</span>
                                </div>
                              </div>

                              {pipeline.error && (
                                <div className="flex items-center gap-2 mt-2 text-sm text-red-500">
                                  <AlertCircle className="h-4 w-4" />
                                  {pipeline.error}
                                </div>
                              )}
                            </div>

                            <div className="hidden lg:flex flex-col items-end gap-2 text-sm min-w-[200px]">
                              <div className="grid grid-cols-2 gap-x-6 gap-y-1 text-right">
                                <span className="text-muted-foreground">Schedule:</span>
                                <span>{pipeline.schedule}</span>
                                <span className="text-muted-foreground">Last Run:</span>
                                <span>{pipeline.lastRun}</span>
                                <span className="text-muted-foreground">Records:</span>
                                <span>{pipeline.recordsProcessed.toLocaleString()}</span>
                                <span className="text-muted-foreground">Success:</span>
                                <span
                                  className={cn(
                                    pipeline.successRate === null
                                      ? 'text-muted-foreground'
                                      : pipeline.successRate >= 98 ? 'text-green-500' : 'text-yellow-500'
                                  )}
                                >
                                  {pipeline.successRate === null ? '—' : `${pipeline.successRate}%`}
                                </span>
                              </div>
                            </div>

                            <div className="flex items-center gap-2">
                              {pipeline.status === 'running' ? (
                                <Button
                                  variant="outline"
                                  size="icon"
                                  disabled
                                  title="Pipeline execution is not available yet"
                                  aria-label="Stop pipeline (execution unavailable)"
                                >
                                  <Pause className="h-4 w-4" />
                                </Button>
                              ) : (
                                <Button
                                  variant="outline"
                                  size="icon"
                                  disabled
                                  title="Pipeline execution is not available yet"
                                  aria-label="Run pipeline (execution unavailable)"
                                >
                                  <Play className="h-4 w-4" />
                                </Button>
                              )}
                              <DropdownMenu>
                                <DropdownMenuTrigger asChild>
                                  <Button variant="ghost" size="icon">
                                    <MoreVertical className="h-4 w-4" />
                                  </Button>
                                </DropdownMenuTrigger>
                                <DropdownMenuContent align="end">
                                  <DropdownMenuItem onClick={() => setSelectedPipeline(pipeline)}>
                                    <Eye className="h-4 w-4 mr-2" />
                                    View Details
                                  </DropdownMenuItem>
                                  <DropdownMenuItem disabled>
                                    <Play className="h-4 w-4 mr-2" />
                                    Run Now (unavailable)
                                  </DropdownMenuItem>
                                  <DropdownMenuItem onClick={() => {
                                    setEditingPipelineId(pipeline.id);
                                    setNewName(pipeline.name);
                                    setNewDescription(pipeline.description);
                                    setNewSourceId(pipeline.source.id || '');
                                    setNewDestId(pipeline.destination.id || '');
                                    setNewSchedule(pipeline.schedule || 'manual');
                                    setShowCreateDialog(true);
                                  }}>
                                    <Edit className="h-4 w-4 mr-2" />
                                    Edit Pipeline
                                  </DropdownMenuItem>
                                  <DropdownMenuItem onClick={async () => {
                                    setActionId(pipeline.id);
                                    try {
                                      await apiClient.createDataPipeline({
                                        name: `${pipeline.name} (copy)`,
                                        description: pipeline.description,
                                        source: pipeline.source.id,
                                        destination: pipeline.destination.id,
                                        trigger_type: pipeline.schedule === 'realtime' ? 'stream' : pipeline.schedule === 'manual' ? 'manual' : 'scheduled',
                                        schedule_config: { frequency: pipeline.schedule },
                                        status: 'draft',
                                        pipeline_config: pipeline.pipelineConfig,
                                        steps: pipeline.steps,
                                      });
                                      await load();
                                      toast({ title: 'Pipeline duplicated' });
                                    } catch (e: unknown) {
                                      toast({ title: 'Could not duplicate pipeline', description: axiosErrorDetail(e) || errorMessage(e), variant: 'destructive' });
                                    } finally {
                                      setActionId(null);
                                    }
                                  }}>
                                    <Copy className="h-4 w-4 mr-2" />
                                    Duplicate
                                  </DropdownMenuItem>
                                  <DropdownMenuItem onClick={() => setSelectedPipeline(pipeline)}>
                                    <Calendar className="h-4 w-4 mr-2" />
                                    View Schedule & Details
                                  </DropdownMenuItem>
                                  <DropdownMenuSeparator />
                                  <DropdownMenuItem
                                    className="text-destructive"
                                    onClick={() => setPipelineToDelete(pipeline)}
                                  >
                                    <Trash2 className="h-4 w-4 mr-2" />
                                    Delete
                                  </DropdownMenuItem>
                                </DropdownMenuContent>
                              </DropdownMenu>
                            </div>
                          </div>
                        </CardContent>
                      </Card>
                    </motion.div>
                  );
                })}
              </div>
            )}
          </TabsContent>

          <TabsContent value="runs" className="space-y-4">
            <Card>
              <CardHeader>
                <CardTitle>Recent Runs</CardTitle>
                <CardDescription>Pipeline execution history</CardDescription>
              </CardHeader>
              <CardContent>
                {isLoading ? (
                  <div className="flex items-center justify-center py-12 text-muted-foreground gap-2">
                    <RefreshCw className="h-5 w-5 animate-spin" />
                    Loading runs…
                  </div>
                ) : runHistory.length === 0 ? (
                  <div className="flex flex-col items-center justify-center py-12 text-center">
                    <Activity className="h-12 w-12 text-muted-foreground mb-4" />
                    <h3 className="font-semibold">No runs yet</h3>
                    <p className="text-sm text-muted-foreground">No execution records have been stored yet. Pipeline execution will be available when an execution engine is configured.</p>
                  </div>
                ) : (
                  <div className="space-y-4">
                    {runHistory.map((run, index) => (
                      <motion.div
                        key={run.id}
                        initial={{ opacity: 0, x: -20 }}
                        animate={{ opacity: 1, x: 0 }}
                        transition={{ delay: index * 0.05 }}
                        className="flex items-center gap-4 p-3 rounded-lg bg-muted/50"
                      >
                        {run.status === 'success' && <CheckCircle2 className="h-5 w-5 text-green-500" />}
                        {run.status === 'failed' && <XCircle className="h-5 w-5 text-red-500" />}
                        {run.status === 'running' && (
                          <RefreshCw className="h-5 w-5 text-blue-500 animate-spin" />
                        )}

                        <div className="flex-1">
                          <p className="font-medium">{run.pipeline}</p>
                          <p className="text-sm text-muted-foreground">
                            {run.records.toLocaleString()} records • {run.duration}
                          </p>
                        </div>
                        <div className="text-sm text-muted-foreground">{run.timestamp}</div>
                        <Button variant="ghost" size="sm" aria-label={`View details for ${run.pipeline}`} onClick={() => setSelectedRun(run)}>
                          <Eye className="h-4 w-4" />
                        </Button>
                      </motion.div>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>
          </TabsContent>

          <TabsContent value="sources" className="space-y-6">
            {isLoading ? (
              <div className="flex items-center justify-center py-16 text-muted-foreground gap-2">
                <RefreshCw className="h-5 w-5 animate-spin" />
                Loading sources…
              </div>
            ) : dataSources.length === 0 ? (
              <Card>
                <CardContent className="flex flex-col items-center justify-center py-16 text-center">
                  <Database className="h-12 w-12 text-muted-foreground mb-4" />
                  <h3 className="font-semibold">No data sources</h3>
                  <p className="text-sm text-muted-foreground">
                    Add an API, database, file, or service, then test its connection before using it in a pipeline.
                  </p>
                  <Button onClick={startNewSource} className="mt-4 gap-2"><Plus className="h-4 w-4" />Add data source</Button>
                </CardContent>
              </Card>
            ) : (
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                {dataSources.map((source) => {
                  const meta = typeMeta(source.source_type);
                  const Icon = meta.icon;
                  return (
                    <Card key={source.id} className="hover:shadow-md transition-shadow">
                      <CardContent className="p-4 flex items-center gap-4">
                        <div className={cn('p-3 rounded-xl', meta.bg)}>
                          <Icon className={cn('h-6 w-6', meta.color)} />
                        </div>
                        <div className="min-w-0">
                          <p className="font-medium truncate">{source.name}</p>
                          <p className="text-sm text-muted-foreground capitalize">
                            {source.source_type} • {source.status}
                          </p>
                        </div>
                        <Button
                          className="ml-auto shrink-0"
                          variant="outline"
                          size="sm"
                          disabled={sourceTestId !== null}
                          onClick={() => void testSource(source)}
                        >
                          {sourceTestId === source.id ? <RefreshCw className="mr-2 h-4 w-4 animate-spin" /> : null}
                          {sourceTestId === source.id ? 'Testing…' : 'Test connection'}
                        </Button>
                        <Button variant="ghost" size="icon" aria-label={`Edit ${source.name}`} onClick={() => startEditSource(source)}>
                          <Edit className="h-4 w-4" />
                        </Button>
                      </CardContent>
                    </Card>
                  );
                })}
              </div>
            )}
          </TabsContent>
        </Tabs>

        <Dialog open={showSourceDialog} onOpenChange={(open) => {
          setShowSourceDialog(open);
          if (!open && !isCreatingSource) setEditingSource(null);
        }}>
          <DialogContent className="max-w-xl">
            <DialogHeader>
              <DialogTitle>{editingSource ? 'Edit data source' : 'Add a data source'}</DialogTitle>
              <DialogDescription>
                {editingSource ? 'Update the connection details, then test them before using this source.' : 'Configure the connection, save it, then test it before selecting it in a pipeline.'}
              </DialogDescription>
            </DialogHeader>
            <div className="space-y-4">
              <div className="space-y-2">
                <Label htmlFor="source-name">Name</Label>
                <Input id="source-name" value={sourceName} onChange={(event) => setSourceName(event.target.value)} placeholder="Production API" />
              </div>
              <div className="space-y-2">
                <Label htmlFor="source-description">Description</Label>
                <Input id="source-description" value={sourceDescription} onChange={(event) => setSourceDescription(event.target.value)} placeholder="What data does this connection provide?" />
              </div>
              <div className="grid gap-4 sm:grid-cols-2">
                <div className="space-y-2">
                  <Label>Source type</Label>
                  <Select value={sourceType} onValueChange={(value) => {
                    setSourceType(value);
                    setSourceConfigJson(connectionConfigExample(value, databaseType));
                  }}>
                    <SelectTrigger><SelectValue /></SelectTrigger>
                    <SelectContent>
                      {sourceTypeOptions.map(([value, label]) => <SelectItem key={value} value={value}>{label}</SelectItem>)}
                    </SelectContent>
                  </Select>
                </div>
                {sourceType === 'database' && (
                  <div className="space-y-2">
                    <Label>Database type</Label>
                    <Select value={databaseType} onValueChange={(value) => {
                      setDatabaseType(value);
                      setSourceConfigJson(connectionConfigExample(sourceType, value));
                    }}>
                      <SelectTrigger><SelectValue /></SelectTrigger>
                      <SelectContent>
                        {['postgresql', 'mysql', 'mongodb', 'redis', 'sqlite'].map((value) => (
                          <SelectItem key={value} value={value}>{value.toUpperCase()}</SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  </div>
                )}
              </div>
              <div className="space-y-2">
                <Label htmlFor="source-connection-config">Connection details (JSON)</Label>
                <Textarea
                  id="source-connection-config"
                  value={sourceConfigJson}
                  onChange={(event) => setSourceConfigJson(event.target.value)}
                  className="min-h-40 font-mono text-sm"
                  spellCheck={false}
                />
                <p className="text-xs text-muted-foreground">{editingSource ? 'Saved credentials are hidden. Enter the complete replacement configuration; it is sent only when you save.' : 'Use the example fields as a guide. Credentials are sent to the server only when you save the source.'}</p>
              </div>
            </div>
            <DialogFooter>
              <Button variant="outline" onClick={() => setShowSourceDialog(false)} disabled={isCreatingSource}>Cancel</Button>
              <Button onClick={() => void handleCreateSource()} disabled={isCreatingSource}>
                {isCreatingSource ? 'Saving…' : editingSource ? 'Update data source' : 'Save data source'}
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>

        <Dialog open={!!selectedRun} onOpenChange={() => setSelectedRun(null)}>
          <DialogContent className="max-w-2xl">
            {selectedRun && (
              <>
                <DialogHeader>
                  <DialogTitle>{selectedRun.pipeline} · Run details</DialogTitle>
                  <DialogDescription>{selectedRun.timestamp}</DialogDescription>
                </DialogHeader>
                <div className="grid grid-cols-3 gap-3 text-sm">
                  <div className="rounded-lg border p-3"><p className="text-muted-foreground">Status</p><p className="mt-1 font-medium capitalize">{selectedRun.status}</p></div>
                  <div className="rounded-lg border p-3"><p className="text-muted-foreground">Records</p><p className="mt-1 font-medium">{selectedRun.records.toLocaleString()}</p></div>
                  <div className="rounded-lg border p-3"><p className="text-muted-foreground">Duration</p><p className="mt-1 font-medium">{selectedRun.duration}</p></div>
                </div>
                {(selectedRun.error || selectedRun.errorStep) && (
                  <div className="rounded-lg border border-destructive/30 bg-destructive/5 p-3 text-sm">
                    <p className="font-medium text-destructive">{selectedRun.errorStep || 'Run error'}</p>
                    {selectedRun.error && <p className="mt-1 text-muted-foreground">{selectedRun.error}</p>}
                  </div>
                )}
                <div className="space-y-2">
                  <Label>Output data</Label>
                  <pre className="max-h-72 overflow-auto rounded-lg bg-muted p-3 text-xs">{JSON.stringify(selectedRun.outputData ?? {}, null, 2)}</pre>
                </div>
              </>
            )}
          </DialogContent>
        </Dialog>

        <Dialog open={showCreateDialog} onOpenChange={(open) => {
          setShowCreateDialog(open);
          if (!open) setEditingPipelineId(null);
        }}>
          <DialogContent className="max-w-xl">
            <DialogHeader>
              <DialogTitle>{editingPipelineId ? 'Edit Data Pipeline' : 'Create Data Pipeline'}</DialogTitle>
              <DialogDescription>
                {editingPipelineId ? 'Update the pipeline name, sources, and schedule.' : 'Configure a data pipeline to sync your data.'}
              </DialogDescription>
            </DialogHeader>
            <div className="space-y-4">
              <div className="space-y-2">
                <Label htmlFor="name">Pipeline Name</Label>
                <Input
                  id="name"
                  placeholder="My Data Pipeline"
                  value={newName}
                  onChange={(e) => setNewName(e.target.value)}
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="description">Description</Label>
                <Input
                  id="description"
                  placeholder="Sync data from source to destination"
                  value={newDescription}
                  onChange={(e) => setNewDescription(e.target.value)}
                />
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div className="space-y-2">
                  <Label>Source</Label>
                  <Select value={newSourceId || undefined} onValueChange={setNewSourceId}>
                    <SelectTrigger>
                      <SelectValue placeholder="Select source" />
                    </SelectTrigger>
                    <SelectContent>
                      {dataSources.map((s) => (
                        <SelectItem key={s.id} value={s.id}>
                          {s.name}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
                <div className="space-y-2">
                  <Label>Destination</Label>
                  <Select value={newDestId || undefined} onValueChange={setNewDestId}>
                    <SelectTrigger>
                      <SelectValue placeholder="Select destination" />
                    </SelectTrigger>
                    <SelectContent>
                      {dataSources.map((s) => (
                        <SelectItem key={s.id} value={s.id}>
                          {s.name}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
              </div>
              {dataSources.length === 0 && (
                <div className="flex items-center justify-between rounded-lg border border-dashed p-3">
                  <p className="text-sm text-muted-foreground">Add a source before wiring this pipeline.</p>
                  <Button variant="outline" size="sm" onClick={() => {
                    setShowCreateDialog(false);
                    startNewSource();
                  }}>Add source</Button>
                </div>
              )}
              <div className="space-y-2">
                <Label>Schedule</Label>
                <Select value={newSchedule} onValueChange={setNewSchedule}>
                  <SelectTrigger>
                    <SelectValue placeholder="Select schedule" />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="manual">Manual</SelectItem>
                    <SelectItem value="realtime" disabled>Real-time (unavailable)</SelectItem>
                    <SelectItem value="5min" disabled>Every 5 minutes (unavailable)</SelectItem>
                    <SelectItem value="15min" disabled>Every 15 minutes (unavailable)</SelectItem>
                    <SelectItem value="hourly" disabled>Hourly (unavailable)</SelectItem>
                    <SelectItem value="daily" disabled>Daily (unavailable)</SelectItem>
                  </SelectContent>
                </Select>
                <p className="text-xs text-muted-foreground">Automatic scheduling is unavailable until a pipeline worker is configured.</p>
              </div>
            </div>
            <DialogFooter>
              <Button variant="outline" onClick={() => {
                setShowCreateDialog(false);
                setEditingPipelineId(null);
              }}>
                Cancel
              </Button>
              <Button onClick={handleCreate} disabled={isCreating}>
                {isCreating ? <RefreshCw className="h-4 w-4 animate-spin mr-2" /> : null}
                {editingPipelineId ? 'Save Changes' : 'Create Pipeline'}
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>

        <AlertDialog open={!!pipelineToDelete} onOpenChange={(open) => {
          if (!open && actionId === null) setPipelineToDelete(null);
        }}>
          <AlertDialogContent>
            <AlertDialogHeader>
              <AlertDialogTitle>Delete this pipeline?</AlertDialogTitle>
              <AlertDialogDescription>
                “{pipelineToDelete?.name || 'Pipeline'}” and its configuration will be permanently deleted.
              </AlertDialogDescription>
            </AlertDialogHeader>
            <AlertDialogFooter>
              <AlertDialogCancel disabled={actionId !== null}>Keep pipeline</AlertDialogCancel>
              <AlertDialogAction
                className="bg-destructive text-destructive-foreground hover:bg-destructive/90"
                disabled={actionId !== null}
                onClick={(event) => {
                  event.preventDefault();
                  if (pipelineToDelete) void handleDelete(pipelineToDelete.id);
                }}
              >
                {actionId === pipelineToDelete?.id ? 'Deleting…' : 'Delete pipeline'}
              </AlertDialogAction>
            </AlertDialogFooter>
          </AlertDialogContent>
        </AlertDialog>

        <Dialog open={!!selectedPipeline} onOpenChange={() => setSelectedPipeline(null)}>
          <DialogContent className="max-w-2xl">
            {selectedPipeline && (
              <>
                <DialogHeader>
                  <DialogTitle className="flex items-center gap-2">
                    {selectedPipeline.name}
                    {getStatusBadge(selectedPipeline.status)}
                  </DialogTitle>
                  <DialogDescription>{selectedPipeline.description}</DialogDescription>
                </DialogHeader>
                <div className="space-y-6">
                  <div className="grid grid-cols-2 gap-4">
                    <Card>
                      <CardContent className="p-4">
                        <p className="text-sm text-muted-foreground mb-1">Records Processed</p>
                        <p className="text-2xl font-bold">
                          {selectedPipeline.recordsProcessed.toLocaleString()}
                        </p>
                      </CardContent>
                    </Card>
                    <Card>
                      <CardContent className="p-4">
                        <p className="text-sm text-muted-foreground mb-1">Success Rate</p>
                        <p className="text-2xl font-bold">{selectedPipeline.successRate === null ? '—' : `${selectedPipeline.successRate}%`}</p>
                      </CardContent>
                    </Card>
                  </div>
                  <div>
                    <p className="text-sm font-medium mb-2">Pipeline Health</p>
                    <Progress value={selectedPipeline.successRate ?? 0} className="h-2" />
                  </div>
                  <Separator />
                  <div className="grid grid-cols-2 gap-4 text-sm">
                    <div>
                      <p className="text-muted-foreground">Schedule</p>
                      <p className="font-medium">{selectedPipeline.schedule}</p>
                    </div>
                    <div>
                      <p className="text-muted-foreground">Avg Duration</p>
                      <p className="font-medium">{selectedPipeline.avgDuration}</p>
                    </div>
                    <div>
                      <p className="text-muted-foreground">Last Run</p>
                      <p className="font-medium">{selectedPipeline.lastRun}</p>
                    </div>
                    <div>
                      <p className="text-muted-foreground">Next Run</p>
                      <p className="font-medium">{selectedPipeline.nextRun}</p>
                    </div>
                  </div>
                </div>
                <DialogFooter>
                  <Button variant="outline" onClick={() => setSelectedPipeline(null)}>
                    Close
                  </Button>
                  <Button disabled title="Pipeline execution is not available yet">
                    <Play className="h-4 w-4 mr-2" />
                    Run unavailable
                  </Button>
                </DialogFooter>
              </>
            )}
          </DialogContent>
        </Dialog>
      </motion.div>
    </AppLayout>
  );
}

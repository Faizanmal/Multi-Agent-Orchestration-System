'use client'

import React, { useState, useCallback, useEffect } from 'react'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { Badge } from '@/components/ui/badge'
import { Progress } from '@/components/ui/progress'

import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import {
  CheckSquare,
  Clock,
  User,
  Calendar,
  AlertCircle,
  Plus,
  Search,
  Edit,
  Star,
  Target,
  TrendingUp,
  Zap,
  Loader2,
  Trash2,
} from 'lucide-react'
import {
  getTasks,
  getAgents,
  createTask,
  updateTask,
  deleteTask,
  executeTask,
  cancelTask,
  type Agent as ApiAgent,
  type Task as ApiTask,
} from '@/lib/api'
import { axiosErrorDetail } from '@/types/api'

type UiStatus = 'todo' | 'in-progress' | 'completed' | 'failed' | 'cancelled'
type UiPriority = 'low' | 'medium' | 'high' | 'urgent'
type UiCategory = 'feature' | 'bug' | 'improvement' | 'research' | 'documentation'

interface SubTask {
  id: string
  title: string
  completed: boolean
}

interface Task {
  id: string
  title: string
  description: string
  status: UiStatus
  errorMessage?: string
  effectReconciliationRequired: boolean
  priority: UiPriority
  category: UiCategory
  assignee?: string
  assignedAgentId?: string
  dueDate?: string
  createdAt: string
  updatedAt: string
  tags: string[]
  subtasks: SubTask[]
  estimatedHours: number
  actualHours?: number
  dependencies: string[]
}

interface TaskStats {
  total: number
  completed: number
  inProgress: number
  todo: number
  needsAttention: number
  completionRate: number
  avgCompletionTime: number
}

function mapApiStatusToUi(status: string): UiStatus {
  switch (status) {
    case 'pending':
      return 'todo'
    case 'in_progress':
      return 'in-progress'
    case 'completed':
      return 'completed'
    case 'failed':
      return 'failed'
    case 'cancelled':
      return 'cancelled'
    case 'todo':
    case 'in-progress':
      return status
    default:
      return 'todo'
  }
}

function mapApiPriorityToUi(priority: unknown): UiPriority {
  if (typeof priority === 'number') {
    if (priority >= 4) return 'urgent'
    if (priority >= 3) return 'high'
    if (priority >= 2) return 'medium'
    return 'low'
  }
  const p = String(priority || 'normal').toLowerCase()
  if (p === 'urgent') return 'urgent'
  if (p === 'high') return 'high'
  if (p === 'low') return 'low'
  if (p === 'medium' || p === 'normal') return 'medium'
  return 'medium'
}

function mapUiPriorityToApi(priority: UiPriority): ApiTask['priority'] {
  switch (priority) {
    case 'medium':
      return 'normal'
    default:
      return priority
  }
}

function mapApiTaskToUi(raw: ApiTask & Record<string, unknown>): Task {
  const agent = raw.assigned_agent as unknown
  let assignee: string | undefined
  if (typeof agent === 'string') assignee = agent
  else if (agent && typeof agent === 'object' && 'name' in agent) {
    assignee = String((agent as { name: string }).name)
  }
  const assignedAgentId = agent && typeof agent === 'object' && 'id' in agent
    ? String((agent as { id: string }).id)
    : typeof raw.assigned_agent_id === 'string' ? raw.assigned_agent_id : undefined

  const subtasksRaw = Array.isArray(raw.subtasks) ? raw.subtasks : []
  const subtasks: SubTask[] = subtasksRaw.map((st: Record<string, unknown>, i: number) => ({
    id: String(st.id ?? `${raw.id}-${i}`),
    title: String(st.title ?? 'Subtask'),
    completed: st.status === 'completed' || st.completed === true,
  }))

  const estimatedSec = typeof raw.estimated_duration === 'number' ? raw.estimated_duration : undefined
  const outputData = raw.output_data && typeof raw.output_data === 'object'
    ? raw.output_data as Record<string, unknown>
    : {}
  const actualSec =
    typeof raw.actual_duration === 'number'
      ? raw.actual_duration
      : typeof raw.duration === 'number' ? raw.duration : undefined

  const categoryRaw = String(raw.task_type || raw.category || 'feature').toLowerCase()
  const category = (
    ['feature', 'bug', 'improvement', 'research', 'documentation'].includes(categoryRaw)
      ? categoryRaw
      : 'feature'
  ) as UiCategory

  const tags =
    Array.isArray(raw.tags)
      ? (raw.tags as string[])
      : Array.isArray((raw.requirements as { tags?: string[] })?.tags)
        ? ((raw.requirements as { tags: string[] }).tags)
        : []

  return {
    id: String(raw.id),
    title: raw.title || 'Untitled',
    description: raw.description || '',
    status: mapApiStatusToUi(String(raw.status)),
    errorMessage: typeof outputData.error === 'string' ? outputData.error : undefined,
    effectReconciliationRequired: raw.effect_reconciliation_required === true,
    priority: mapApiPriorityToUi(raw.priority),
    category,
    assignee,
    assignedAgentId,
    dueDate: undefined,
    createdAt: String(raw.created_at || new Date().toISOString()),
    updatedAt: String(raw.updated_at || raw.created_at || new Date().toISOString()),
    tags,
    subtasks,
    estimatedHours: estimatedSec ? Math.max(1, Math.round(estimatedSec / 3600)) : 8,
    actualHours: actualSec ? Math.round((actualSec / 3600) * 10) / 10 : undefined,
    dependencies: [],
  }
}

const AdvancedTaskManager: React.FC = () => {
  const [tasks, setTasks] = useState<Task[]>([])
  const [availableAgents, setAvailableAgents] = useState<ApiAgent[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [activeTaskActionId, setActiveTaskActionId] = useState<string | null>(null)
  const [searchQuery, setSearchQuery] = useState('')
  const [statusFilter, setStatusFilter] = useState<string>('all')
  const [priorityFilter, setPriorityFilter] = useState<string>('all')
  const [assigneeFilter, setAssigneeFilter] = useState<string>('all')
  const [showCreateDialog, setShowCreateDialog] = useState(false)
  const [editingTaskId, setEditingTaskId] = useState<string | null>(null)
  const [newTask, setNewTask] = useState<Partial<Task>>({
    title: '',
    description: '',
    priority: 'medium',
    category: 'feature',
    estimatedHours: 8,
    tags: []
  })

  const loadTasks = useCallback(async () => {
    try {
      const res = await getTasks()
      const results = (res.results || []) as Array<ApiTask & Record<string, unknown>>
      setTasks(results.map(mapApiTaskToUi))
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load tasks')
    } finally {
      setLoading(false)
    }
  }, [])

  const hasInProgressTasks = tasks.some((task) => task.status === 'in-progress')

  useEffect(() => {
    if (!hasInProgressTasks) return
    const interval = window.setInterval(() => { void loadTasks() }, 2500)
    return () => window.clearInterval(interval)
  }, [hasInProgressTasks, loadTasks])

  useEffect(() => {
    let cancelled = false
    getTasks()
      .then((res) => {
        const results = (res.results || []) as Array<ApiTask & Record<string, unknown>>
        if (!cancelled) setTasks(results.map(mapApiTaskToUi))
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : 'Failed to load tasks')
          setTasks([])
        }
      })
      .finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true }
  }, [])

  useEffect(() => {
    let cancelled = false
    getAgents().then((response) => {
      if (!cancelled) setAvailableAgents((response.results || []).filter((agent) => agent.is_active))
    }).catch(() => {
      if (!cancelled) setAvailableAgents([])
    })
    return () => { cancelled = true }
  }, [])

  const filteredTasks = tasks.filter(task => {
    const matchesSearch = task.title.toLowerCase().includes(searchQuery.toLowerCase()) ||
                         task.description.toLowerCase().includes(searchQuery.toLowerCase()) ||
                         task.tags.some(tag => tag.toLowerCase().includes(searchQuery.toLowerCase()))
    
    const matchesStatus = statusFilter === 'all' || task.status === statusFilter
    const matchesPriority = priorityFilter === 'all' || task.priority === priorityFilter
    const matchesAssignee = assigneeFilter === 'all' || task.assignee === assigneeFilter
    
    return matchesSearch && matchesStatus && matchesPriority && matchesAssignee
  })

  const assignees = Array.from(new Set(tasks.map(t => t.assignee).filter(Boolean))) as string[]

  const taskStats: TaskStats = {
    total: tasks.length,
    completed: tasks.filter(t => t.status === 'completed').length,
    inProgress: tasks.filter(t => t.status === 'in-progress').length,
    todo: tasks.filter(t => t.status === 'todo').length,
    needsAttention: tasks.filter(t => t.status === 'failed' || t.status === 'cancelled').length,
    completionRate: tasks.length
      ? (tasks.filter(t => t.status === 'completed').length / tasks.length) * 100
      : 0,
    avgCompletionTime: (() => {
      const withHours = tasks.filter(t => t.actualHours)
      if (!withHours.length) return 0
      return withHours.reduce((acc, t) => acc + (t.actualHours || 0), 0) / withHours.length
    })()
  }

  const getPriorityColor = (priority: string) => {
    switch (priority) {
      case 'urgent': return 'bg-red-100 text-red-800 border-red-200'
      case 'high': return 'bg-orange-100 text-orange-800 border-orange-200'
      case 'medium': return 'bg-yellow-100 text-yellow-800 border-yellow-200'
      case 'low': return 'bg-green-100 text-green-800 border-green-200'
      default: return 'bg-gray-100 text-gray-800 border-gray-200'
    }
  }

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'completed': return 'bg-green-100 text-green-800'
      case 'in-progress': return 'bg-blue-100 text-blue-800'
      case 'failed': return 'bg-red-100 text-red-800'
      case 'cancelled': return 'bg-gray-100 text-gray-700'
      case 'todo': return 'bg-gray-100 text-gray-800'
      default: return 'bg-gray-100 text-gray-800'
    }
  }

  const getCategoryIcon = (category: string) => {
    switch (category) {
      case 'feature': return <Star className="w-4 h-4" />
      case 'bug': return <AlertCircle className="w-4 h-4" />
      case 'improvement': return <TrendingUp className="w-4 h-4" />
      case 'research': return <Target className="w-4 h-4" />
      case 'documentation': return <CheckSquare className="w-4 h-4" />
      default: return <CheckSquare className="w-4 h-4" />
    }
  }

  const handleCreateTask = useCallback(async () => {
    const title = newTask.title?.trim()
    if (!title) {
      setError('A task title is required.')
      return
    }

    const payload: Partial<ApiTask> = {
      title,
      description: newTask.description?.trim() || '',
      task_type: newTask.category || 'feature',
      priority: mapUiPriorityToApi(newTask.priority || 'medium'),
      estimated_duration: Math.max(1, Math.round((newTask.estimatedHours || 8) * 3600)),
      assigned_agent_id: newTask.assignedAgentId || null,
    }

    try {
      setSaving(true)
      setError(null)
      if (editingTaskId) {
        const updated = await updateTask(editingTaskId, payload)
        const mapped = mapApiTaskToUi(updated as ApiTask & Record<string, unknown>)
        setTasks(prev => prev.map(task => task.id === editingTaskId ? mapped : task))
      } else {
        const created = await createTask({ ...payload, status: 'pending' })
        setTasks(prev => [...prev, mapApiTaskToUi(created as ApiTask & Record<string, unknown>)])
      }
      setNewTask({
        title: '',
        description: '',
        priority: 'medium',
        category: 'feature',
        estimatedHours: 8,
        tags: []
      })
      setEditingTaskId(null)
      setShowCreateDialog(false)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save task')
    } finally {
      setSaving(false)
    }
  }, [newTask, editingTaskId])

  const openCreateTask = () => {
    setEditingTaskId(null)
    setError(null)
    setNewTask({ title: '', description: '', priority: 'medium', category: 'feature', estimatedHours: 8, tags: [] })
    setShowCreateDialog(true)
  }

  const openEditTask = (task: Task) => {
    setEditingTaskId(task.id)
    setError(null)
    setNewTask({
      title: task.title,
      description: task.description,
      priority: task.priority,
      category: task.category,
      assignedAgentId: task.assignedAgentId,
      estimatedHours: task.estimatedHours,
      tags: task.tags,
    })
    setShowCreateDialog(true)
  }

  const handleTaskAction = useCallback(async (task: Task) => {
    if (activeTaskActionId) return
    setActiveTaskActionId(task.id)
    setError(null)
    try {
      if (task.status === 'in-progress') {
        await cancelTask(task.id)
        setTasks((current) => current.map((item) => item.id === task.id
          ? { ...item, status: 'cancelled', updatedAt: new Date().toISOString() }
          : item))
        return
      }
      if (!task.assignedAgentId) {
        setError(`Assign an active agent to “${task.title}” before starting it.`)
        return
      }
      if (task.status === 'failed' || task.status === 'cancelled') {
        if (task.effectReconciliationRequired) {
          setError('An operator must reconcile recorded effects before this task can be retried.')
          return
        }
        await updateTask(task.id, { status: 'pending' })
      }
      const result = await executeTask(task.id)
      const mapped = mapApiTaskToUi(result as ApiTask & Record<string, unknown>)
      setTasks((current) => current.map((item) => item.id === task.id ? mapped : item))
      if (mapped.status === 'failed') {
        const output = result.output_data as Record<string, unknown> | undefined
        setError(String(output?.error || `Task “${task.title}” failed. Review the agent and task details before retrying.`))
      }
    } catch (err) {
      setError(axiosErrorDetail(err) || (err instanceof Error ? err.message : 'Could not run this task.'))
      await loadTasks()
    } finally {
      setActiveTaskActionId(null)
    }
  }, [activeTaskActionId, loadTasks])

  const handleDeleteTask = useCallback(async (taskId: string) => {
    const previous = tasks
    setTasks(prev => prev.filter(t => t.id !== taskId))
    try {
      await deleteTask(taskId)
    } catch (err) {
      setTasks(previous)
      setError(err instanceof Error ? err.message : 'Failed to delete task')
    }
  }, [tasks])

  const TaskCard: React.FC<{ task: Task }> = ({ task }) => {
    const completedSubtasks = task.subtasks.filter(st => st.completed).length
    const totalSubtasks = task.subtasks.length
    const progress = totalSubtasks > 0 ? (completedSubtasks / totalSubtasks) * 100 : 0

    return (
      <Card className="hover:shadow-md transition-shadow">
        <CardHeader className="pb-2">
          <div className="flex items-start justify-between">
            <div className="flex items-center space-x-2">
              {getCategoryIcon(task.category)}
              <CardTitle className="text-base">{task.title}</CardTitle>
            </div>
            
            <div className="flex items-center space-x-2">
              <Badge className={getPriorityColor(task.priority)}>
                {task.priority}
              </Badge>
              <Badge className={getStatusColor(task.status)}>
                {task.status.replace('-', ' ')}
              </Badge>
            </div>
          </div>
        </CardHeader>
        
        <CardContent className="space-y-3">
          <p className="text-sm text-muted-foreground line-clamp-2">
            {task.description}
          </p>

          {task.status === 'failed' && task.errorMessage && (
            <p role="alert" className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
              {task.errorMessage}
            </p>
          )}
          
          {totalSubtasks > 0 && (
            <div className="space-y-1">
              <div className="flex justify-between text-sm">
                <span>Progress</span>
                <span>{completedSubtasks}/{totalSubtasks}</span>
              </div>
              <Progress value={progress} className="h-2" />
            </div>
          )}
          
          <div className="flex items-center justify-between text-sm text-muted-foreground">
            <div className="flex items-center space-x-3">
              {task.assignee && (
                <div className="flex items-center space-x-1">
                  <User className="w-3 h-3" />
                  <span>{task.assignee}</span>
                </div>
              )}
              {task.dueDate && (
                <div className="flex items-center space-x-1">
                  <Calendar className="w-3 h-3" />
                  <span>{new Date(task.dueDate).toLocaleDateString()}</span>
                </div>
              )}
              <div className="flex items-center space-x-1">
                <Clock className="w-3 h-3" />
                <span>{task.estimatedHours}h</span>
              </div>
            </div>
            
          </div>
          
          {task.tags.length > 0 && (
            <div className="flex flex-wrap gap-1">
              {task.tags.slice(0, 3).map(tag => (
                <Badge key={tag} variant="secondary" className="text-xs">
                  {tag}
                </Badge>
              ))}
              {task.tags.length > 3 && (
                <Badge variant="secondary" className="text-xs">
                  +{task.tags.length - 3}
                </Badge>
              )}
            </div>
          )}

          {task.effectReconciliationRequired && (
            <p role="alert" className="text-sm font-medium text-amber-800">
              Worker stopped during execution. Check the effect ledger before retrying; this task may have produced an external effect.
            </p>
          )}
          
          <div className="flex space-x-2">
            {task.status !== 'completed' && (
              <Button 
                size="sm" 
                variant="outline"
                disabled={activeTaskActionId !== null || (task.status !== 'in-progress' && !task.assignedAgentId) || (task.effectReconciliationRequired && task.status !== 'in-progress')}
                onClick={() => void handleTaskAction(task)}
              >
                {activeTaskActionId === task.id ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : null}
                {task.status === 'in-progress' ? 'Cancel' : task.status === 'todo' ? 'Run task' : 'Retry task'}
              </Button>
            )}
            <Button size="sm" variant="ghost" aria-label={`Edit ${task.title}`} onClick={() => openEditTask(task)}>
              <Edit className="w-4 h-4" />
            </Button>
            <Button
              size="sm"
              variant="ghost"
              className="text-destructive"
              onClick={() => handleDeleteTask(task.id)}
            >
              <Trash2 className="w-4 h-4" />
            </Button>
          </div>
        </CardContent>
      </Card>
    )
  }

  return (
    <div className="space-y-6 p-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold">Task Management</h1>
          <p className="text-muted-foreground">
            Organize and track your development tasks
          </p>
        </div>
        
        <Button onClick={openCreateTask}>
          <Plus className="w-4 h-4 mr-2" />
          New Task
        </Button>
      </div>

      {error && (
        <Card className="border-destructive/50 bg-destructive/5">
          <CardContent className="flex items-center gap-3 p-4 text-sm text-destructive">
            <AlertCircle className="w-4 h-4 shrink-0" />
            <span>{error}</span>
            <Button variant="outline" size="sm" className="ml-auto" onClick={() => { setError(null); void loadTasks() }}>
              Retry
            </Button>
          </CardContent>
        </Card>
      )}

      <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-6 gap-4">
        <Card>
          <CardContent className="p-4">
            <div className="flex items-center space-x-2">
              <CheckSquare className="w-4 h-4 text-blue-500" />
              <div>
                <p className="text-sm text-muted-foreground">Total</p>
                <p className="text-2xl font-bold">{taskStats.total}</p>
              </div>
            </div>
          </CardContent>
        </Card>
        
        <Card>
          <CardContent className="p-4">
            <div className="flex items-center space-x-2">
              <Target className="w-4 h-4 text-gray-500" />
              <div>
                <p className="text-sm text-muted-foreground">Todo</p>
                <p className="text-2xl font-bold">{taskStats.todo}</p>
              </div>
            </div>
          </CardContent>
        </Card>
        
        <Card>
          <CardContent className="p-4">
            <div className="flex items-center space-x-2">
              <Zap className="w-4 h-4 text-blue-500" />
              <div>
                <p className="text-sm text-muted-foreground">In Progress</p>
                <p className="text-2xl font-bold">{taskStats.inProgress}</p>
              </div>
            </div>
          </CardContent>
        </Card>
        
        <Card>
          <CardContent className="p-4">
            <div className="flex items-center space-x-2">
              <CheckSquare className="w-4 h-4 text-green-500" />
              <div>
                <p className="text-sm text-muted-foreground">Completed</p>
                <p className="text-2xl font-bold">{taskStats.completed}</p>
              </div>
            </div>
          </CardContent>
        </Card>
        
        <Card>
          <CardContent className="p-4">
            <div className="flex items-center space-x-2">
              <AlertCircle className="w-4 h-4 text-red-500" />
              <div>
                <p className="text-sm text-muted-foreground">Needs Attention</p>
                <p className="text-2xl font-bold">{taskStats.needsAttention}</p>
              </div>
            </div>
          </CardContent>
        </Card>
        
        <Card>
          <CardContent className="p-4">
            <div className="flex items-center space-x-2">
              <TrendingUp className="w-4 h-4 text-green-500" />
              <div>
                <p className="text-sm text-muted-foreground">Completion</p>
                <p className="text-2xl font-bold">{taskStats.completionRate.toFixed(1)}%</p>
              </div>
            </div>
          </CardContent>
        </Card>
      </div>

      <div className="flex flex-wrap items-center gap-4">
        <div className="flex items-center space-x-2">
          <Search className="w-4 h-4 text-muted-foreground" />
          <Input
            placeholder="Search tasks..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-64"
          />
        </div>
        
        <Select value={statusFilter} onValueChange={setStatusFilter}>
          <SelectTrigger className="w-[140px]">
            <SelectValue placeholder="Status" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All Status</SelectItem>
            <SelectItem value="todo">Todo</SelectItem>
            <SelectItem value="in-progress">In Progress</SelectItem>
            <SelectItem value="completed">Completed</SelectItem>
            <SelectItem value="failed">Failed</SelectItem>
            <SelectItem value="cancelled">Cancelled</SelectItem>
          </SelectContent>
        </Select>
        
        <Select value={priorityFilter} onValueChange={setPriorityFilter}>
          <SelectTrigger className="w-[140px]">
            <SelectValue placeholder="Priority" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All Priority</SelectItem>
            <SelectItem value="urgent">Urgent</SelectItem>
            <SelectItem value="high">High</SelectItem>
            <SelectItem value="medium">Medium</SelectItem>
            <SelectItem value="low">Low</SelectItem>
          </SelectContent>
        </Select>
        
        <Select value={assigneeFilter} onValueChange={setAssigneeFilter}>
          <SelectTrigger className="w-[140px]">
            <SelectValue placeholder="Assignee" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All Assignees</SelectItem>
            {assignees.map(name => (
              <SelectItem key={name} value={name}>{name}</SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>

      {loading ? (
        <div className="flex items-center justify-center py-16 text-muted-foreground">
          <Loader2 className="w-8 h-8 animate-spin mr-3" />
          Loading tasks...
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {filteredTasks.map(task => (
            <TaskCard key={task.id} task={task} />
          ))}
          
          {filteredTasks.length === 0 && (
            <div className="col-span-full text-center py-12 text-muted-foreground">
              <CheckSquare className="w-12 h-12 mx-auto mb-4 opacity-50" />
              <p className="text-lg">No tasks found</p>
              <p className="text-sm">Try adjusting your filters or create a new task</p>
            </div>
          )}
        </div>
      )}

      <Dialog open={showCreateDialog} onOpenChange={(open) => {
        setShowCreateDialog(open)
        if (!open && !saving) setEditingTaskId(null)
      }}>
        <DialogContent className="max-w-2xl">
          <DialogHeader>
            <DialogTitle>{editingTaskId ? 'Edit Task' : 'Create New Task'}</DialogTitle>
            <DialogDescription>
              {editingTaskId ? 'Update this task in your workflow' : 'Add a task to your workflow'}
            </DialogDescription>
          </DialogHeader>

          {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
          
          <div className="space-y-4">
            <div>
                <label htmlFor="task-title" className="text-sm font-medium">Task Title</label>
              <Input
                  id="task-title"
                placeholder="Enter task title..."
                value={newTask.title}
                onChange={(e) => setNewTask({ ...newTask, title: e.target.value })}
              />
            </div>
            
            <div>
                <label htmlFor="task-description" className="text-sm font-medium">Description</label>
              <Textarea
                  id="task-description"
                placeholder="Describe the task..."
                rows={3}
                value={newTask.description}
                onChange={(e) => setNewTask({ ...newTask, description: e.target.value })}
              />
            </div>

            <div>
              <label htmlFor="task-agent" className="text-sm font-medium">Assigned agent</label>
              <Select
                value={newTask.assignedAgentId || 'unassigned'}
                onValueChange={(value) => setNewTask({ ...newTask, assignedAgentId: value === 'unassigned' ? undefined : value })}
              >
                <SelectTrigger id="task-agent"><SelectValue placeholder="Choose an active agent" /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="unassigned">Unassigned</SelectItem>
                  {availableAgents.map((agent) => <SelectItem key={agent.id} value={agent.id}>{agent.name}</SelectItem>)}
                </SelectContent>
              </Select>
              {availableAgents.length === 0 && <p className="mt-1 text-xs text-muted-foreground">Create and activate an agent before running tasks.</p>}
            </div>
            
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label htmlFor="task-priority" className="text-sm font-medium">Priority</label>
                <Select 
                  value={newTask.priority} 
                  onValueChange={(value: Task['priority']) => setNewTask({ ...newTask, priority: value })}
                >
                  <SelectTrigger id="task-priority">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="low">Low</SelectItem>
                    <SelectItem value="medium">Medium</SelectItem>
                    <SelectItem value="high">High</SelectItem>
                    <SelectItem value="urgent">Urgent</SelectItem>
                  </SelectContent>
                </Select>
              </div>
              
              <div>
                <label htmlFor="task-category" className="text-sm font-medium">Category</label>
                <Select 
                  value={newTask.category} 
                  onValueChange={(value: Task['category']) => setNewTask({ ...newTask, category: value })}
                >
                  <SelectTrigger id="task-category">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="feature">Feature</SelectItem>
                    <SelectItem value="bug">Bug Fix</SelectItem>
                    <SelectItem value="improvement">Improvement</SelectItem>
                    <SelectItem value="research">Research</SelectItem>
                    <SelectItem value="documentation">Documentation</SelectItem>
                  </SelectContent>
                </Select>
              </div>
            </div>
            
            <div>
              <label htmlFor="task-estimated-hours" className="text-sm font-medium">Estimated Hours</label>
              <Input
                id="task-estimated-hours"
                type="number"
                min={1}
                max={10000}
                placeholder="8"
                value={newTask.estimatedHours}
                onChange={(e) => setNewTask({ ...newTask, estimatedHours: parseInt(e.target.value) || 8 })}
              />
            </div>
          </div>
          
          <DialogFooter>
            <Button variant="outline" onClick={() => { setShowCreateDialog(false); setEditingTaskId(null) }} disabled={saving}>
              Cancel
            </Button>
            <Button onClick={handleCreateTask} disabled={saving || !(newTask.title || '').trim()}>
              {saving ? (
                <>
                  <Loader2 className="w-4 h-4 mr-2 animate-spin" />
                  Creating...
                </>
              ) : (
                editingTaskId ? 'Save Changes' : 'Create Task'
              )}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  )
}

export default AdvancedTaskManager

'use client'

import React, { useState, useEffect } from 'react'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { Avatar, AvatarFallback, AvatarImage } from '@/components/ui/avatar'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { ScrollArea } from '@/components/ui/scroll-area'
import { Separator } from '@/components/ui/separator'
import {
  Users,
  UserPlus,
  Send,
  History,
  Activity
} from 'lucide-react'
import { useToast } from '@/hooks/use-toast'
import apiClient from '@/lib/api'
import Link from 'next/link'

interface TeamMember {
  id: string
  name: string
  email: string
  avatar?: string
  role: 'owner' | 'editor' | 'viewer' | 'commenter'
  status: 'online' | 'offline' | 'away' | 'busy'
  lastActive: string
  permissions: string[]
}

interface Comment {
  id: string
  authorId: string
  authorName: string
  content: string
  timestamp: string
  replies?: Comment[]
  resolved: boolean
  nodeId?: string
}

interface WorkflowActivity {
  id: string
  userId: string
  userName: string
  action: string
  description: string
  timestamp: string
  type: 'edit' | 'comment' | 'share' | 'execute'
}

export interface CollaborationUpdate {
  event: string
  payload?: unknown
}

interface CollaborativeWorkflowSystemProps {
  currentUserId: string
  workflowId?: string
  onCollaborationUpdate?: (data: CollaborationUpdate) => void
}

const CollaborativeWorkflowSystem: React.FC<CollaborativeWorkflowSystemProps> = ({
  currentUserId,
  workflowId,
  onCollaborationUpdate
}) => {
  const [teamMembers, setTeamMembers] = useState<TeamMember[]>([])
  const [comments, setComments] = useState<Comment[]>([])
  const [activities, setActivities] = useState<WorkflowActivity[]>([])
  const [collaborationSessionId, setCollaborationSessionId] = useState('')
  const [isWorkspaceOwner, setIsWorkspaceOwner] = useState(false)
  const [loading, setLoading] = useState(true)

  const [newComment, setNewComment] = useState('')
  const [newMemberEmail, setNewMemberEmail] = useState('')
  const [selectedRole, setSelectedRole] = useState<string>('viewer')
  const [realTimeEnabled, setRealTimeEnabled] = useState(true)

  const { toast } = useToast()

  useEffect(() => {
    let cancelled = false

    const loadCollaboration = async () => {
      setLoading(true)
      try {
        const { sessions } = await apiClient.getCollaborationSessions()
        if (cancelled) return
        const workspace = sessions[0]
        if (!workspace) {
          if (!cancelled) {
            setCollaborationSessionId('')
            setIsWorkspaceOwner(false)
            setTeamMembers([])
            setComments([])
            setActivities([])
          }
          return
        }
        setCollaborationSessionId(workspace.session_id)
        setIsWorkspaceOwner(workspace.is_owner)
        const [membersRes, commentsRes, activityRes] = await Promise.allSettled([
          apiClient.getCollaborationTeamMembers(workspace.session_id),
          apiClient.getCollaborationComments(workspace.session_id, workflowId),
          apiClient.getCollaborationActivity(workspace.session_id, 25),
        ])

        if (!cancelled && membersRes.status === 'fulfilled') {
          const list = membersRes.value.members ?? []
          setTeamMembers(list.map((m, i: number) => ({
            id: String(m.id ?? `member-${i}`),
            name: [m.user.first_name, m.user.last_name].filter(Boolean).join(' ') || m.user.username || m.user.email || 'Member',
            email: m.user.email || '',
            role: m.role,
            status: m.status,
            lastActive: m.last_active ? new Date(m.last_active).toLocaleString() : 'Never',
            permissions: m.permissions || [],
          })))
        }

        if (!cancelled && commentsRes.status === 'fulfilled') {
          setComments(commentsRes.value.comments.map((c) => ({
            id: c.id,
            authorId: String(c.author.id || ''),
            authorName: [c.author.first_name, c.author.last_name].filter(Boolean).join(' ') || c.author.username || 'User',
            content: c.content,
            timestamp: new Date(c.created_at).toLocaleString(),
            resolved: c.resolved,
            nodeId: c.node_id || undefined,
          })))
        }

        if (!cancelled && activityRes.status === 'fulfilled') {
          setActivities(activityRes.value.activities.map((activity) => ({
            id: activity.id,
            userId: String(activity.user.id || ''),
            userName: activity.user.username || 'System',
            action: activity.action.replaceAll('_', ' '),
            description: Object.entries(activity.details || {}).map(([key, value]) => `${key}: ${String(value)}`).join(' · '),
            timestamp: new Date(activity.timestamp).toLocaleString(),
            type: activity.action.includes('comment') ? 'comment' : activity.action.includes('member') ? 'share' : 'edit',
          })))
        }
      } catch (err) {
        console.error('Failed to load collaboration data', err)
        if (!cancelled) {
          setTeamMembers([])
          setComments([])
          setActivities([])
        }
      } finally {
        if (!cancelled) setLoading(false)
      }
    }

    loadCollaboration()
    return () => { cancelled = true }
  }, [workflowId])

  // Poll the selected workspace while live updates are enabled.
  useEffect(() => {
    if (!realTimeEnabled || !collaborationSessionId) return
    const interval = setInterval(async () => {
      try {
        const [membersRes, commentsRes] = await Promise.allSettled([
          apiClient.getCollaborationTeamMembers(collaborationSessionId),
          apiClient.getCollaborationComments(collaborationSessionId, workflowId),
        ])
        if (membersRes.status === 'fulfilled') {
          setTeamMembers(membersRes.value.members.map((m) => ({
            id: m.id,
            name: [m.user.first_name, m.user.last_name].filter(Boolean).join(' ') || m.user.username || m.user.email || 'Member',
            email: m.user.email || '',
            role: m.role,
            status: m.status,
            lastActive: m.last_active ? new Date(m.last_active).toLocaleString() : 'Never',
            permissions: m.permissions || [],
          })))
        }
        if (commentsRes.status === 'fulfilled') {
          setComments(commentsRes.value.comments.map((c) => ({
            id: c.id,
            authorId: String(c.author.id || ''),
            authorName: [c.author.first_name, c.author.last_name].filter(Boolean).join(' ') || c.author.username || 'User',
            content: c.content,
            timestamp: new Date(c.created_at).toLocaleString(),
            resolved: c.resolved,
            nodeId: c.node_id || undefined,
          })))
        }
      } catch {
        // ignore polling errors
      }
    }, 15000)
    return () => clearInterval(interval)
  }, [realTimeEnabled, collaborationSessionId, workflowId])

  const addComment = async () => {
    if (!newComment.trim()) return
    if (!collaborationSessionId) {
      toast({ title: 'Create a team workspace first', description: 'Set one up in Settings → Team to share workflow comments.', variant: 'destructive' })
      return
    }
    const content = newComment.trim()

    try {
      const saved = await apiClient.addCollaborationComment(collaborationSessionId, content, workflowId)
      const comment: Comment = {
        id: saved.comment_id,
        authorId: String(saved.author.id || currentUserId),
        authorName: [saved.author.first_name, saved.author.last_name].filter(Boolean).join(' ') || saved.author.username || 'You',
        content: saved.content,
        timestamp: new Date(saved.created_at).toLocaleString(),
        resolved: Boolean(saved.resolved),
        nodeId: saved.node_id || undefined,
      }
      setComments(prev => [comment, ...prev])
      setNewComment('')
      toast({
        title: 'Comment Added',
        description: 'Your comment has been posted successfully',
      })
      onCollaborationUpdate?.({ event: 'comment_added', payload: comment })
    } catch (err) {
      console.error(err)
      toast({
        title: 'Failed to add comment',
        description: 'Could not reach the collaboration API',
        variant: 'destructive',
      })
    }
  }

  const inviteMember = async () => {
    if (!newMemberEmail.trim()) return
    if (!collaborationSessionId || !isWorkspaceOwner) {
      toast({ title: 'Workspace owner access required', description: 'Create a team workspace or ask its owner to invite members.', variant: 'destructive' })
      return
    }
    const email = newMemberEmail.trim()

    try {
      const saved = await apiClient.inviteCollaborator(collaborationSessionId, email, selectedRole)
      const newMember: TeamMember = {
        id: saved.member_id,
        name: saved.user.username || email.split('@')[0],
        email: saved.user.email || email,
        role: saved.role as TeamMember['role'],
        status: saved.status as TeamMember['status'],
        lastActive: 'Never',
        permissions: saved.permissions,
      }
      setTeamMembers(prev => [...prev, newMember])
      setNewMemberEmail('')
      toast({
        title: 'Invitation Sent',
        description: `Invitation sent to ${email}`,
      })
      onCollaborationUpdate?.({ event: 'member_invited', payload: newMember })
    } catch (err) {
      console.error(err)
      toast({
        title: 'Invite failed',
        description: 'Could not invite team member',
        variant: 'destructive',
      })
    }
  }

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'online': return 'bg-green-500'
      case 'away': return 'bg-yellow-500'
      case 'offline': return 'bg-gray-400'
      default: return 'bg-gray-400'
    }
  }

  const getRoleColor = (role: string) => {
    switch (role) {
      case 'owner': return 'bg-purple-100 text-purple-800 dark:bg-purple-900 dark:text-purple-200'
      case 'editor': return 'bg-blue-100 text-blue-800 dark:bg-blue-900 dark:text-blue-200'
      case 'viewer': return 'bg-gray-100 text-gray-800 dark:bg-gray-900 dark:text-gray-200'
      default: return 'bg-gray-100 text-gray-800 dark:bg-gray-900 dark:text-gray-200'
    }
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex justify-between items-center">
        <div>
          <h2 className="text-2xl font-bold flex items-center gap-2">
            <Users className="w-6 h-6" />
            Collaborative Workspace
          </h2>
          <p className="text-muted-foreground">
            Shared team members, workflow comments, and activity
          </p>
        </div>
        
        <div className="flex items-center gap-2">
          {workflowId && (
            <div className="text-xs text-muted-foreground mr-3">Workflow: <span className="font-medium">{workflowId}</span></div>
          )}
          {!collaborationSessionId && <Button size="sm" variant="outline" asChild><Link href="/settings/team">Set up team workspace</Link></Button>}
        </div>
      </div>

      <Tabs defaultValue="team" className="w-full">
        <TabsList className="grid grid-cols-4 w-full">
          <TabsTrigger value="team">Team Members</TabsTrigger>
          <TabsTrigger value="comments">Comments</TabsTrigger>
          <TabsTrigger value="activity">Activity</TabsTrigger>
          <TabsTrigger value="settings">Settings</TabsTrigger>
        </TabsList>

        <TabsContent value="team" className="space-y-4">
          {/* Team Overview */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <Card>
              <CardContent className="pt-6">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-2xl font-bold">{teamMembers.length}</p>
                    <p className="text-xs text-muted-foreground">Team Members</p>
                  </div>
                  <Users className="h-4 w-4 text-muted-foreground" />
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardContent className="pt-6">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-2xl font-bold">
                      {teamMembers.filter(m => m.status === 'online').length}
                    </p>
                    <p className="text-xs text-muted-foreground">Online Now</p>
                  </div>
                  <div className="w-2 h-2 bg-green-500 rounded-full" />
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardContent className="pt-6">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-2xl font-bold">{activities.length}</p>
                    <p className="text-xs text-muted-foreground">Recent Activities</p>
                  </div>
                  <Activity className="h-4 w-4 text-muted-foreground" />
                </div>
              </CardContent>
            </Card>
          </div>

          {/* Add Member Form */}
          <Card>
            <CardHeader>
              <CardTitle className="text-lg flex items-center gap-2">
                <UserPlus className="w-5 h-5" />
                Invite Team Member
              </CardTitle>
            </CardHeader>
            <CardContent>
              <div className="flex gap-4">
                <div className="flex-1">
                  <Input
                    placeholder="Enter email address"
                    value={newMemberEmail}
                    onChange={(e) => setNewMemberEmail(e.target.value)}
                    type="email"
                    disabled={!isWorkspaceOwner}
                  />
                </div>
                <Select value={selectedRole} onValueChange={setSelectedRole} disabled={!isWorkspaceOwner}>
                  <SelectTrigger className="w-32">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="viewer">Viewer</SelectItem>
                    <SelectItem value="editor">Editor</SelectItem>
                    <SelectItem value="commenter">Commenter</SelectItem>
                  </SelectContent>
                </Select>
                <Button onClick={() => void inviteMember()} disabled={!isWorkspaceOwner || !newMemberEmail.trim()}>Invite</Button>
              </div>
              {!isWorkspaceOwner && <p className="mt-3 text-sm text-muted-foreground">Only a workspace owner can invite members. {collaborationSessionId ? 'Ask the owner to add your teammate.' : <Link className="underline" href="/settings/team">Create a team workspace</Link>}</p>}
            </CardContent>
          </Card>

          {/* Team Members List */}
          <div className="space-y-3">
            {loading ? (
              <Card>
                <CardContent className="py-8 text-center text-muted-foreground">
                  Loading team…
                </CardContent>
              </Card>
            ) : teamMembers.length === 0 ? (
              <Card>
                <CardContent className="py-8 text-center text-muted-foreground">
                  No team members yet. Invite someone to collaborate.
                </CardContent>
              </Card>
            ) : null}
            {teamMembers.map((member) => (
              <Card key={member.id}>
                <CardContent className="pt-6">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center space-x-4">
                      <div className="relative">
                        <Avatar>
                          <AvatarImage src={member.avatar} alt={member.name} />
                          <AvatarFallback>
                            {member.name.split(' ').map(n => n[0]).join('')}
                          </AvatarFallback>
                        </Avatar>
                        <div className={`absolute -bottom-1 -right-1 w-3 h-3 rounded-full ${getStatusColor(member.status)} border-2 border-white`} />
                      </div>
                      
                      <div>
                        <h4 className="font-semibold">{member.name}</h4>
                        <p className="text-sm text-muted-foreground">{member.email}</p>
                        <div className="flex items-center gap-2 mt-1">
                          <Badge className={getRoleColor(member.role)}>
                            {member.role}
                          </Badge>
                          <span className="text-xs text-muted-foreground">
                            {member.lastActive}
                          </span>
                        </div>
                      </div>
                    </div>

                    <Badge variant="outline" className="capitalize">{member.role}</Badge>
                  </div>
                </CardContent>
              </Card>
            ))}
          </div>
        </TabsContent>

        <TabsContent value="comments" className="space-y-4">
          {/* New Comment Form */}
          <Card>
            <CardHeader>
              <CardTitle className="text-lg">Add Comment</CardTitle>
            </CardHeader>
            <CardContent>
              <div className="space-y-4">
                <Textarea
                  placeholder="Share your thoughts about this workflow..."
                  value={newComment}
                  onChange={(e) => setNewComment(e.target.value)}
                  rows={3}
                />
                <div className="flex justify-between items-center">
                  <div />
                  <Button onClick={() => void addComment()} disabled={!newComment.trim() || !collaborationSessionId}>
                    <Send className="w-4 h-4 mr-2" />
                    Post Comment
                  </Button>
                </div>
              </div>
            </CardContent>
          </Card>

          {/* Comments List */}
          <div className="space-y-3">
            {comments.map((comment) => (
              <Card key={comment.id} className={comment.resolved ? 'opacity-60' : ''}>
                <CardContent className="pt-6">
                  <div className="space-y-3">
                    <div className="flex items-start justify-between">
                      <div className="flex items-start space-x-3">
                        <Avatar className="w-8 h-8">
                          <AvatarFallback>
                            {comment.authorName.split(' ').map(n => n[0]).join('')}
                          </AvatarFallback>
                        </Avatar>
                        
                        <div className="flex-1">
                          <div className="flex items-center gap-2">
                            <h5 className="font-medium text-sm">{comment.authorName}</h5>
                            <span className="text-xs text-muted-foreground">
                              {comment.timestamp}
                            </span>
                            {comment.nodeId && (
                              <Badge variant="outline" className="text-xs">
                                Node: {comment.nodeId}
                              </Badge>
                            )}
                          </div>
                          <p className="text-sm mt-1">{comment.content}</p>
                        </div>
                      </div>

                      <div className="flex items-center space-x-2">
                        <Badge variant={comment.resolved ? 'secondary' : 'outline'}>{comment.resolved ? 'Resolved' : 'Open'}</Badge>
                      </div>
                    </div>
                  </div>
                </CardContent>
              </Card>
            ))}
          </div>
        </TabsContent>

        <TabsContent value="activity" className="space-y-4">
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <History className="w-5 h-5" />
                Recent Activity
              </CardTitle>
              <CardDescription>
                Track all team activities and workflow changes
              </CardDescription>
            </CardHeader>
            <CardContent>
              <ScrollArea className="h-96">
                <div className="space-y-3">
                  {activities.length === 0 && (
                    <p className="text-sm text-muted-foreground text-center py-8">
                      No activity yet
                    </p>
                  )}
                  {activities.map((activity, index) => (
                    <div key={activity.id}>
                      <div className="flex items-start space-x-3">
                        <Avatar className="w-8 h-8">
                          <AvatarFallback>
                            {activity.userName.split(' ').map(n => n[0]).join('')}
                          </AvatarFallback>
                        </Avatar>
                        
                        <div className="flex-1">
                          <p className="text-sm">
                            <span className="font-medium">{activity.userName}</span>
                            {' '}
                            <span className="text-muted-foreground">{activity.action}</span>
                            {' '}
                            <span>{activity.description}</span>
                          </p>
                          <p className="text-xs text-muted-foreground mt-1">
                            {activity.timestamp}
                          </p>
                        </div>
                        
                        <Badge variant="outline" className="text-xs">
                          {activity.type}
                        </Badge>
                      </div>
                      
                      {index < activities.length - 1 && (
                        <Separator className="my-3" />
                      )}
                    </div>
                  ))}
                </div>
              </ScrollArea>
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="settings" className="space-y-4">
          <Card>
            <CardHeader>
              <CardTitle>Collaboration Settings</CardTitle>
              <CardDescription>
                Control how often this panel refreshes shared workspace data.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-6">
              <div className="space-y-4">
                <div className="flex items-center justify-between">
                  <div>
                    <Label>Real-time Updates</Label>
                    <p className="text-sm text-muted-foreground">Refresh members and comments while this panel is open.</p>
                  </div>
                  <Button
                    variant={realTimeEnabled ? "default" : "outline"}
                    onClick={() => setRealTimeEnabled(!realTimeEnabled)}
                  >
                    {realTimeEnabled ? 'Enabled' : 'Disabled'}
                  </Button>
                </div>

                <Separator />

                <div className="space-y-1">
                  <Label>Refresh interval</Label>
                  <p className="text-sm text-muted-foreground">When enabled, member and comment updates refresh every 15 seconds.</p>
                </div>
              </div>
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>
    </div>
  )
}

export default CollaborativeWorkflowSystem

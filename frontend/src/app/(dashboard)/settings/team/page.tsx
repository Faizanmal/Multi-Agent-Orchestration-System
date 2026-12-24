"use client";

import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { CheckCircle2, Loader2, Mail, Plus, RefreshCw, Shield, UserPlus, Users } from 'lucide-react';
import apiClient, { type CollaborationSessionMember, type CollaborationWorkspace } from '@/lib/api';
import { useAuth } from '@/contexts/AuthContext';
import { useToast } from '@/hooks/use-toast';
import { RequireRole } from '@/components/auth/RequireRole';
import { AppLayout } from '@/components/layout/AppLayout';
import { Avatar, AvatarFallback } from '@/components/ui/avatar';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';

const roleLabels: Record<CollaborationSessionMember['role'], string> = {
  owner: 'Owner',
  editor: 'Editor',
  viewer: 'Viewer',
  commenter: 'Commenter',
};

function TeamSettingsPage() {
  const { user } = useAuth();
  const { toast } = useToast();
  const [workspaces, setWorkspaces] = useState<CollaborationWorkspace[]>([]);
  const [selectedWorkspaceId, setSelectedWorkspaceId] = useState('');
  const [members, setMembers] = useState<CollaborationSessionMember[]>([]);
  const [membersWorkspaceId, setMembersWorkspaceId] = useState('');
  const [isLoading, setIsLoading] = useState(true);
  const [isCreating, setIsCreating] = useState(false);
  const [isInviting, setIsInviting] = useState(false);
  const [isInviteOpen, setIsInviteOpen] = useState(false);
  const [inviteEmail, setInviteEmail] = useState('');
  const [inviteRole, setInviteRole] = useState<'editor' | 'viewer' | 'commenter'>('viewer');

  const selectedWorkspace = useMemo(
    () => workspaces.find((workspace) => workspace.session_id === selectedWorkspaceId) ?? null,
    [workspaces, selectedWorkspaceId],
  );
  const displayName = user?.display_name || [user?.first_name, user?.last_name].filter(Boolean).join(' ') || user?.username || 'You';

  const loadWorkspaces = useCallback(async () => {
    try {
      const response = await apiClient.getCollaborationSessions();
      setWorkspaces(response.sessions);
      setSelectedWorkspaceId((current) =>
        response.sessions.some((workspace) => workspace.session_id === current)
          ? current
          : response.sessions[0]?.session_id || '',
      );
    } catch (error) {
      toast({ title: 'Could not load team workspaces', description: error instanceof Error ? error.message : 'Please try again.', variant: 'destructive' });
    } finally {
      setIsLoading(false);
    }
  }, [toast]);

  useEffect(() => {
    let cancelled = false;
    apiClient.getCollaborationSessions()
      .then(({ sessions: loadedWorkspaces }) => {
        if (cancelled) return;
        setWorkspaces(loadedWorkspaces);
        setSelectedWorkspaceId((current) =>
          loadedWorkspaces.some((workspace) => workspace.session_id === current)
            ? current
            : loadedWorkspaces[0]?.session_id || '',
        );
      })
      .catch((error: unknown) => {
        if (!cancelled) toast({ title: 'Could not load team workspaces', description: error instanceof Error ? error.message : 'Please try again.', variant: 'destructive' });
      })
      .finally(() => { if (!cancelled) setIsLoading(false); });
    return () => { cancelled = true; };
  }, [toast]);

  useEffect(() => {
    if (!selectedWorkspaceId) {
      return;
    }
    let cancelled = false;
    apiClient.getCollaborationTeamMembers(selectedWorkspaceId)
      .then(({ members: loadedMembers }) => {
        if (!cancelled) {
          setMembers(loadedMembers);
          setMembersWorkspaceId(selectedWorkspaceId);
        }
      })
      .catch((error: unknown) => {
        if (!cancelled) toast({ title: 'Could not load workspace members', description: error instanceof Error ? error.message : 'Please try again.', variant: 'destructive' });
      });
    return () => { cancelled = true; };
  }, [selectedWorkspaceId, toast]);

  const createWorkspace = async () => {
    setIsCreating(true);
    try {
      const workspaceName = `${displayName}'s Workspace`;
      const created = await apiClient.createCollaborationSession(workspaceName, 'Shared workspace for team collaboration.');
      await loadWorkspaces();
      setSelectedWorkspaceId(created.session_id);
      toast({ title: 'Team workspace created', description: 'You can now invite teammates who already have an account.' });
    } catch (error) {
      toast({ title: 'Could not create workspace', description: error instanceof Error ? error.message : 'Please try again.', variant: 'destructive' });
    } finally { setIsCreating(false); }
  };

  const inviteMember = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!selectedWorkspace || !inviteEmail.trim()) return;
    setIsInviting(true);
    try {
      await apiClient.inviteCollaborator(selectedWorkspace.session_id, inviteEmail.trim(), inviteRole);
      const response = await apiClient.getCollaborationTeamMembers(selectedWorkspace.session_id);
      setMembers(response.members);
      setMembersWorkspaceId(selectedWorkspace.session_id);
      setInviteEmail('');
      setInviteRole('viewer');
      setIsInviteOpen(false);
      await loadWorkspaces();
      toast({ title: 'Member added', description: `${inviteEmail.trim()} now has access to ${selectedWorkspace.name}.` });
    } catch (error) {
      toast({ title: 'Could not invite member', description: error instanceof Error ? error.message : 'Check the email and try again.', variant: 'destructive' });
    } finally { setIsInviting(false); }
  };

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">Team Management</h1>
          <p className="mt-1 text-muted-foreground">View workspace members and invite teammates with role-based access.</p>
        </div>
        <div className="flex gap-2">
          <Button variant="outline" onClick={() => { setIsLoading(true); void loadWorkspaces(); }} disabled={isLoading}>
            <RefreshCw className={`mr-2 h-4 w-4 ${isLoading ? 'animate-spin' : ''}`} />Refresh
          </Button>
          {selectedWorkspace?.is_owner && (
            <Button onClick={() => setIsInviteOpen(true)}>
              <UserPlus className="mr-2 h-4 w-4" />Invite member
            </Button>
          )}
        </div>
      </div>

      {workspaces.length > 1 && (
        <div className="max-w-sm space-y-2">
          <Label htmlFor="team-workspace">Workspace</Label>
          <Select value={selectedWorkspaceId} onValueChange={setSelectedWorkspaceId}>
            <SelectTrigger id="team-workspace"><SelectValue placeholder="Choose a workspace" /></SelectTrigger>
            <SelectContent>
              {workspaces.map((workspace) => <SelectItem key={workspace.session_id} value={workspace.session_id}>{workspace.name}</SelectItem>)}
            </SelectContent>
          </Select>
        </div>
      )}

      {isLoading ? (
        <Card><CardContent className="flex items-center justify-center gap-2 py-14 text-muted-foreground"><Loader2 className="h-5 w-5 animate-spin" />Loading your team workspaces…</CardContent></Card>
      ) : !selectedWorkspace ? (
        <Card className="border-dashed">
          <CardContent className="flex flex-col items-center py-12 text-center">
            <div className="mb-4 flex h-14 w-14 items-center justify-center rounded-full bg-primary/10"><Users className="h-7 w-7 text-primary" /></div>
            <h2 className="text-xl font-semibold">Create a shared workspace</h2>
            <p className="mt-2 max-w-md text-sm text-muted-foreground">Invite teammates who have accounts to collaborate. You’ll be the workspace owner and can grant editor, commenter, or viewer access.</p>
            <Button className="mt-5" onClick={() => void createWorkspace()} disabled={isCreating}>
              {isCreating ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : <Plus className="mr-2 h-4 w-4" />}
              {isCreating ? 'Creating workspace…' : 'Create team workspace'}
            </Button>
          </CardContent>
        </Card>
      ) : (
        <>
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2"><Users className="h-5 w-5" />{selectedWorkspace.name}</CardTitle>
              <CardDescription>{selectedWorkspace.description || 'Shared team workspace'} · {selectedWorkspace.member_count} {selectedWorkspace.member_count === 1 ? 'member' : 'members'}</CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              {membersWorkspaceId !== selectedWorkspace.session_id ? (
                <div className="flex justify-center py-8 text-muted-foreground"><Loader2 className="h-5 w-5 animate-spin" /></div>
              ) : members.map((member) => {
                const name = [member.user.first_name, member.user.last_name].filter(Boolean).join(' ') || member.user.username;
                const memberInitial = name.trim().charAt(0).toUpperCase() || 'U';
                return (
                  <div key={member.id} className="flex flex-wrap items-center justify-between gap-3 rounded-lg border p-4">
                    <div className="flex min-w-0 items-center gap-3">
                      <Avatar><AvatarFallback className="bg-primary/10 text-primary">{memberInitial}</AvatarFallback></Avatar>
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-2"><p className="truncate font-medium">{name}</p>{String(member.user.id) === user?.id && <Badge variant="outline">You</Badge>}{member.status === 'online' && <CheckCircle2 className="h-4 w-4 text-green-500" aria-label="Online" />}</div>
                        <p className="mt-0.5 flex items-center gap-1 truncate text-sm text-muted-foreground"><Mail className="h-3 w-3 shrink-0" />{member.user.email}</p>
                      </div>
                    </div>
                    <Badge variant={member.role === 'owner' ? 'default' : 'secondary'} className="gap-1"><Shield className="h-3 w-3" />{roleLabels[member.role]}</Badge>
                  </div>
                );
              })}
              {membersWorkspaceId === selectedWorkspace.session_id && members.length === 0 && <p className="py-8 text-center text-sm text-muted-foreground">This workspace has no members yet.</p>}
            </CardContent>
          </Card>
          {!selectedWorkspace.is_owner && <p className="text-sm text-muted-foreground">Only the workspace owner can invite additional members.</p>}
        </>
      )}

      <Dialog open={isInviteOpen} onOpenChange={(open) => { if (!isInviting) setIsInviteOpen(open); }}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Invite a teammate</DialogTitle>
            <DialogDescription>They must already have an account. Enter the email address associated with it.</DialogDescription>
          </DialogHeader>
          <form onSubmit={inviteMember} className="space-y-4">
            <div className="space-y-2"><Label htmlFor="invite-email">Email address</Label><Input id="invite-email" type="email" autoComplete="email" required value={inviteEmail} onChange={(event) => setInviteEmail(event.target.value)} placeholder="teammate@company.com" /></div>
            <div className="space-y-2"><Label htmlFor="invite-role">Role</Label><Select value={inviteRole} onValueChange={(value: 'editor' | 'viewer' | 'commenter') => setInviteRole(value)}><SelectTrigger id="invite-role"><SelectValue /></SelectTrigger><SelectContent><SelectItem value="editor">Editor — can make changes</SelectItem><SelectItem value="commenter">Commenter — can leave feedback</SelectItem><SelectItem value="viewer">Viewer — read only</SelectItem></SelectContent></Select></div>
            <DialogFooter><Button type="button" variant="outline" onClick={() => setIsInviteOpen(false)} disabled={isInviting}>Cancel</Button><Button type="submit" disabled={isInviting || !inviteEmail.trim()}>{isInviting && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}Send invite</Button></DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}

/** Frontend gate only — backend admin-gate remains authoritative. */
export default function TeamSettingsPageGuarded() {
  return (
    <AppLayout>
      <RequireRole role="admin" fallbackHref="/settings">
        <TeamSettingsPage />
      </RequireRole>
    </AppLayout>
  );
}

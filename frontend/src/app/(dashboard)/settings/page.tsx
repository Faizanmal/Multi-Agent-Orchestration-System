"use client";

import React, { useCallback, useEffect, useState } from 'react';
import { motion } from 'framer-motion';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import { jwtDecode } from 'jwt-decode';
import {
  Settings,
  User,
  Shield,
  Bell,
  Palette,
  Key,
  Globe,
  CreditCard,
  Building2,
  Save,
  Plus,
  Moon,
  Sun,
  Monitor,
  Zap,
} from 'lucide-react';
import { AppLayout } from '@/components/layout/AppLayout';
import { Card, CardContent, CardDescription, CardHeader, CardTitle, CardFooter } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Switch } from '@/components/ui/switch';
import { Avatar, AvatarFallback, AvatarImage } from '@/components/ui/avatar';
import { Separator } from '@/components/ui/separator';
import { cn } from '@/lib/utils';
import { Session, useAuth } from '@/contexts/AuthContext';
import apiClient from '@/lib/api';

type BillingStatus = {
  plan: string;
  subscription_status?: string | null;
  current_period_end?: string | null;
  usage: {
    used_tokens: number;
    total_tokens: number | null;
    percentage: number;
  };
};

function formatDate(value?: string | null): string {
  if (!value) return 'Never';
  try {
    return new Date(value).toLocaleDateString();
  } catch {
    return value;
  }
}

export default function SettingsPage() {
  const { user, updateProfile, accessToken, changePassword, getSessions, revokeSession } = useAuth();
  const router = useRouter();
  const [activeTab, setActiveTab] = useState('profile');
  const [theme, setTheme] = useState('system');
  const [firstName, setFirstName] = useState('');
  const [lastName, setLastName] = useState('');
  const [email, setEmail] = useState('');
  const [preferences, setPreferences] = useState<Record<string, boolean>>({});
  const [notificationPrefs, setNotificationPrefs] = useState<Record<string, boolean>>({});
  const [notificationPrefsLoading, setNotificationPrefsLoading] = useState(false);
  const [notificationPrefsError, setNotificationPrefsError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [saveMessage, setSaveMessage] = useState<string | null>(null);
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [passwordMessage, setPasswordMessage] = useState<string | null>(null);
  const [passwordSaving, setPasswordSaving] = useState(false);
  const [sessions, setSessions] = useState<Session[]>([]);
  const [sessionsLoading, setSessionsLoading] = useState(false);
  const [sessionMessage, setSessionMessage] = useState<string | null>(null);


  const [billing, setBilling] = useState<BillingStatus | null>(null);
  const [billingLoading, setBillingLoading] = useState(false);

  useEffect(() => {
    if (!user) return;
    setTimeout(() => { setFirstName(user.first_name || ''); }, 0)
    setTimeout(() => {
        setLastName(user.last_name || '');
      }, 0)
    setTimeout(() => setEmail(user.email || ''), 0);
  }, [user]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      const savedTheme = localStorage.getItem('theme');
      if (savedTheme === 'light' || savedTheme === 'dark' || savedTheme === 'system') setTheme(savedTheme);
      const stored = localStorage.getItem('app_settings_preferences');
      if (stored) {
        try {
          const savedPreferences = JSON.parse(stored) as Record<string, boolean>;
          setPreferences(savedPreferences);
          document.documentElement.dataset.reduceMotion = String(!!savedPreferences.reduceMotion);
          document.documentElement.dataset.compactMode = String(!!savedPreferences.compactMode);
        } catch { setPreferences({}); }
      }
    }, 0);
    return () => window.clearTimeout(timer);
  }, []);

  const setPreference = (key: string, enabled: boolean) => {
    if (key === 'reduceMotion') document.documentElement.dataset.reduceMotion = String(enabled);
    if (key === 'compactMode') document.documentElement.dataset.compactMode = String(enabled);
    setPreferences((previous) => {
      const next = { ...previous, [key]: enabled };
      localStorage.setItem('app_settings_preferences', JSON.stringify(next));
      return next;
    });
  };

  const loadBilling = useCallback(async () => {
      setBillingLoading(true);
      try {
        const base = process.env.NEXT_PUBLIC_API_URL || 'http://127.0.0.1:8000';
        const token = accessToken;
        const res = await fetch(`${base}/api/billing/status/`, {
          headers: {
            ...(token ? { Authorization: `Bearer ${token}` } : {}),
            'Content-Type': 'application/json',
          },
          credentials: 'include',
        });
        if (!res.ok) throw new Error('Failed');
        const data = await res.json();
        setBilling({
          plan: data.plan || user?.subscription_tier || 'free',
          subscription_status: data.subscription_status ?? null,
          current_period_end: data.current_period_end ?? null,
          usage: {
            used_tokens: data.usage?.used_tokens ?? 0,
            total_tokens: data.usage?.total_tokens ?? null,
            percentage: data.usage?.percentage ?? 0,
          },
        });
      } catch {
        setBilling({
          plan: user?.subscription_tier || 'free',
          usage: { used_tokens: 0, total_tokens: null, percentage: 0 },
        });
      } finally {
        setBillingLoading(false);
      }
    }, [accessToken, user]);

  useEffect(() => {
    if (activeTab === 'billing') {
      setTimeout(() => {
          loadBilling();
        }, 0)
    }
    if (activeTab === 'notifications') {
      let cancelled = false;
      const timer = window.setTimeout(() => {
        setNotificationPrefsLoading(true);
        setNotificationPrefsError(null);
        apiClient.getNotificationPreferences().then((data) => {
          if (cancelled) return;
          setNotificationPrefs(Object.fromEntries(Object.entries(data).filter(([, value]) => typeof value === 'boolean')) as Record<string, boolean>);
        }).catch(() => {
          if (!cancelled) setNotificationPrefsError('Could not load notification preferences.');
        }).finally(() => {
          if (!cancelled) setNotificationPrefsLoading(false);
        });
      }, 0);
      return () => { cancelled = true; window.clearTimeout(timer); };
    }
  }, [activeTab, loadBilling]);

  useEffect(() => {
    if (activeTab !== 'security') return;
    let cancelled = false;
    getSessions().then((items) => {
      if (!cancelled) setSessions(items);
    }).finally(() => {
      if (!cancelled) setSessionsLoading(false);
    });
    return () => { cancelled = true; };
  }, [activeTab, getSessions]);

  const currentSessionId = accessToken
    ? (() => { try { return jwtDecode<{ sessionId?: string }>(accessToken).sessionId; } catch { return undefined; } })()
    : undefined;

  const handleChangePassword = async () => {
    setPasswordMessage(null);
    if (!currentPassword || !newPassword) { setPasswordMessage('Enter your current and new password.'); return; }
    if (newPassword !== confirmPassword) { setPasswordMessage('New passwords do not match.'); return; }
    if (newPassword.length < 8) { setPasswordMessage('Use at least 8 characters for your new password.'); return; }
    setPasswordSaving(true);
    try {
      const ok = await changePassword(currentPassword, newPassword);
      setPasswordMessage(ok ? 'Password updated.' : 'Could not update password. Check your current password.');
      if (ok) { setCurrentPassword(''); setNewPassword(''); setConfirmPassword(''); }
    } catch { setPasswordMessage('Could not update password. Please try again.'); }
    finally { setPasswordSaving(false); }
  };

  const handleRevokeSession = async (session: Session) => {
    setSessionMessage(null);
    const ok = await revokeSession(session.id);
    if (ok) setSessions((items) => items.filter((item) => item.id !== session.id));
    else setSessionMessage('Could not revoke that session. Please try again.');
  };

  const handleNotificationPreferenceChange = async (key: string, enabled: boolean) => {
    const previous = notificationPrefs[key] ?? false;
    setNotificationPrefs((current) => ({ ...current, [key]: enabled }));
    setNotificationPrefsError(null);
    try {
      const saved = await apiClient.updateNotificationPreferences({ [key]: enabled });
      setNotificationPrefs(Object.fromEntries(Object.entries(saved).filter(([, value]) => typeof value === 'boolean')) as Record<string, boolean>);
    } catch {
      setNotificationPrefs((current) => ({ ...current, [key]: previous }));
      setNotificationPrefsError('Could not save this preference. Please try again.');
    }
  };

  const displayName =
    user?.display_name ||
    [firstName, lastName].filter(Boolean).join(' ') ||
    user?.username ||
    'User';
  const initials = displayName
    .split(/\s+/)
    .map((part) => part[0])
    .join('')
    .slice(0, 2)
    .toUpperCase() || 'U';

  const handleSaveProfile = async () => {
    setSaving(true);
    setSaveMessage(null);
    try {
      const ok = await updateProfile({
        first_name: firstName,
        last_name: lastName,
      } as Parameters<typeof updateProfile>[0]);
      setSaveMessage(ok ? 'Profile updated.' : 'Could not update profile.');
    } catch {
      setSaveMessage('Could not update profile.');
    } finally {
      setSaving(false);
    }
  };

  const planLabel = (billing?.plan || user?.subscription_tier || 'free').replace(/^\w/, (c) => c.toUpperCase());
  const usedTokens = billing?.usage.used_tokens ?? 0;
  const totalTokens = billing?.usage.total_tokens;
  const usagePct =
    totalTokens && totalTokens > 0
      ? Math.min(100, (usedTokens / totalTokens) * 100)
      : billing?.usage.percentage ?? 0;

  return (
    <AppLayout>
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        className="space-y-6"
      >
        {/* Header */}
        <div>
          <h1 className="text-3xl font-bold flex items-center gap-3">
            <Settings className="h-8 w-8 text-primary" />
            Settings
          </h1>
          <p className="text-muted-foreground mt-1">
            Manage your account settings and preferences
          </p>
        </div>

        <div className="flex flex-col lg:flex-row gap-6">
          {/* Sidebar Navigation */}
          <Card className="lg:w-64 shrink-0">
            <CardContent className="p-2">
              <nav className="space-y-1">
                {[
                  { id: 'profile', icon: User, label: 'Profile' },
                  { id: 'security', icon: Shield, label: 'Security' },
                  { id: 'notifications', icon: Bell, label: 'Notifications' },
                  { id: 'appearance', icon: Palette, label: 'Appearance' },
                  { id: 'api-keys', icon: Key, label: 'API Keys' },
                  { id: 'billing', icon: CreditCard, label: 'Billing' },
                  { id: 'team', icon: Building2, label: 'Team' },
                ].map((item) => (
                  <button
                    key={item.id}
                    onClick={() => setActiveTab(item.id)}
                    className={cn(
                      "w-full flex items-center gap-3 px-3 py-2 rounded-lg text-sm font-medium transition-colors",
                      activeTab === item.id
                        ? "bg-primary text-primary-foreground"
                        : "text-muted-foreground hover:text-foreground hover:bg-muted"
                    )}
                  >
                    <item.icon className="h-4 w-4" />
                    {item.label}
                  </button>
                ))}
              </nav>
            </CardContent>
          </Card>

          {/* Main Content */}
          <div className="flex-1 space-y-6">
            {/* Profile Settings */}
            {activeTab === 'profile' && (
              <motion.div
                initial={{ opacity: 0, x: 20 }}
                animate={{ opacity: 1, x: 0 }}
                className="space-y-6"
              >
                <Card>
                  <CardHeader>
                    <CardTitle>Profile Information</CardTitle>
                    <CardDescription>Update your personal information</CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-6">
                    <div className="flex items-center gap-6">
                      <Avatar className="h-20 w-20">
                        <AvatarImage src={user?.avatar || undefined} />
                        <AvatarFallback className="text-2xl">{initials}</AvatarFallback>
                      </Avatar>
                      <div className="space-y-2">
                        <p className="text-sm font-medium">Account avatar</p>
                        <p className="text-xs text-muted-foreground">Your connected account profile image is shown here.</p>
                      </div>
                    </div>

                    <Separator />

                    {/* Form */}
                    <div className="grid gap-4 sm:grid-cols-2">
                      <div className="space-y-2">
                        <Label htmlFor="firstName">First Name</Label>
                        <Input
                          id="firstName"
                          value={firstName}
                          onChange={(e) => setFirstName(e.target.value)}
                        />
                      </div>
                      <div className="space-y-2">
                        <Label htmlFor="lastName">Last Name</Label>
                        <Input
                          id="lastName"
                          value={lastName}
                          onChange={(e) => setLastName(e.target.value)}
                        />
                      </div>
                      <div className="space-y-2 sm:col-span-2">
                        <Label htmlFor="email">Email</Label>
                        <Input id="email" type="email" value={email} disabled />
                      </div>
                    </div>
                  </CardContent>
                  <CardFooter className="border-t pt-6 flex justify-end gap-3">
                    {saveMessage && (
                      <p className="mr-auto text-sm text-muted-foreground self-center">{saveMessage}</p>
                    )}
                    <Button variant="outline" type="button" onClick={() => {
                      setFirstName(user?.first_name || '');
                      setLastName(user?.last_name || '');
                      setSaveMessage(null);
                    }}>
                      Cancel
                    </Button>
                    <Button className="gap-2" onClick={handleSaveProfile} disabled={saving}>
                      <Save className="h-4 w-4" />
                      {saving ? 'Saving...' : 'Save Changes'}
                    </Button>
                  </CardFooter>
                </Card>
              </motion.div>
            )}

            {/* Security Settings */}
            {activeTab === 'security' && (
              <motion.div
                initial={{ opacity: 0, x: 20 }}
                animate={{ opacity: 1, x: 0 }}
                className="space-y-6"
              >
                <Card>
                  <CardHeader>
                    <CardTitle>Password</CardTitle>
                    <CardDescription>Change your password</CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    <div className="space-y-2">
                      <Label htmlFor="currentPassword">Current Password</Label>
                      <Input id="currentPassword" autoComplete="current-password" type="password" value={currentPassword} onChange={(e) => setCurrentPassword(e.target.value)} />
                    </div>
                    <div className="space-y-2">
                      <Label htmlFor="newPassword">New Password</Label>
                      <Input id="newPassword" autoComplete="new-password" type="password" value={newPassword} onChange={(e) => setNewPassword(e.target.value)} />
                    </div>
                    <div className="space-y-2">
                      <Label htmlFor="confirmPassword">Confirm New Password</Label>
                      <Input id="confirmPassword" autoComplete="new-password" type="password" value={confirmPassword} onChange={(e) => setConfirmPassword(e.target.value)} />
                    </div>
                  </CardContent>
                  <CardFooter className="border-t pt-6">
                    {passwordMessage && <p role="status" className="mr-auto text-sm text-muted-foreground">{passwordMessage}</p>}
                    <Button onClick={handleChangePassword} disabled={passwordSaving}>{passwordSaving ? 'Updating...' : 'Update Password'}</Button>
                  </CardFooter>
                </Card>

                <Card>
                  <CardHeader>
                    <CardTitle>Two-Factor Authentication</CardTitle>
                    <CardDescription>Multi-factor authentication is not available yet.</CardDescription>
                  </CardHeader>
                  <CardContent className="flex items-center justify-between">
                    <div className="flex items-center gap-4">
                      <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-green-500/10">
                        <Shield className="h-5 w-5 text-green-500" />
                      </div>
                      <div>
                        <p className="font-medium">Not configured</p>
                        <p className="text-sm text-muted-foreground">This account does not currently have a second factor.</p>
                      </div>
                    </div>
                  </CardContent>
                </Card>

                <Card>
                  <CardHeader>
                    <CardTitle>Active Sessions</CardTitle>
                    <CardDescription>Manage your active sessions</CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    {sessionMessage && <p role="status" className="text-sm text-destructive">{sessionMessage}</p>}
                    {sessionsLoading ? <p className="text-sm text-muted-foreground">Loading sessions...</p> : sessions.length === 0 ? <p className="text-sm text-muted-foreground">No active sessions found.</p> : sessions.map((session) => {
                      const current = !!currentSessionId && session.session_id === currentSessionId;
                      return <div key={session.id} className="flex items-center justify-between p-3 rounded-lg bg-muted/50">
                        <div className="flex items-center gap-3">
                          <Globe className="h-5 w-5 text-muted-foreground" />
                          <div>
                            <p className="font-medium flex items-center gap-2">
                              {[session.browser, session.os].filter(Boolean).join(' on ') || session.device_name || 'Unknown device'}
                              {current && <Badge variant="secondary" className="text-xs">Current</Badge>}
                            </p>
                            <p className="text-sm text-muted-foreground">{session.ip_address || session.device_type || 'Location unavailable'} · Last active {formatDate(session.last_used_at)}</p>
                          </div>
                        </div>
                        {!current && (
                          <Button variant="ghost" size="sm" className="text-destructive" onClick={() => handleRevokeSession(session)}>
                            Revoke
                          </Button>
                        )}
                      </div>
                    })}
                  </CardContent>
                </Card>
              </motion.div>
            )}

            {/* Appearance Settings */}
            {activeTab === 'appearance' && (
              <motion.div
                initial={{ opacity: 0, x: 20 }}
                animate={{ opacity: 1, x: 0 }}
                className="space-y-6"
              >
                <Card>
                  <CardHeader>
                    <CardTitle>Theme</CardTitle>
                    <CardDescription>Choose your preferred theme</CardDescription>
                  </CardHeader>
                  <CardContent>
                    <div className="grid grid-cols-3 gap-4">
                      {[
                        { id: 'light', icon: Sun, label: 'Light' },
                        { id: 'dark', icon: Moon, label: 'Dark' },
                        { id: 'system', icon: Monitor, label: 'System' },
                      ].map((option) => (
                        <button
                          key={option.id}
                          onClick={() => {
                            setTheme(option.id);
                            localStorage.setItem('theme', option.id);
                            document.documentElement.classList.toggle('dark', option.id === 'dark' || (option.id === 'system' && window.matchMedia('(prefers-color-scheme: dark)').matches));
                          }}
                          className={cn(
                            "flex flex-col items-center gap-3 p-4 rounded-xl border-2 transition-all",
                            theme === option.id
                              ? "border-primary bg-primary/5"
                              : "border-border hover:border-primary/50"
                          )}
                        >
                          <option.icon className={cn(
                            "h-6 w-6",
                            theme === option.id ? "text-primary" : "text-muted-foreground"
                          )} />
                          <span className="font-medium">{option.label}</span>
                        </button>
                      ))}
                    </div>
                  </CardContent>
                </Card>

                <Card>
                  <CardHeader>
                    <CardTitle>Preferences</CardTitle>
                    <CardDescription>Customize your experience</CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-6">
                    <div className="flex items-center justify-between">
                      <div>
                        <p className="font-medium">Reduce Motion</p>
                        <p className="text-sm text-muted-foreground">Minimize animations</p>
                      </div>
                      <Switch checked={!!preferences.reduceMotion} onCheckedChange={(checked) => setPreference('reduceMotion', checked)} />
                    </div>
                    <Separator />
                    <div className="flex items-center justify-between">
                      <div>
                        <p className="font-medium">Compact Mode</p>
                        <p className="text-sm text-muted-foreground">Show more content on screen</p>
                      </div>
                      <Switch checked={!!preferences.compactMode} onCheckedChange={(checked) => setPreference('compactMode', checked)} />
                    </div>
                  </CardContent>
                </Card>
              </motion.div>
            )}

            {/* API Keys Settings */}
            {activeTab === 'api-keys' && (
              <motion.div
                initial={{ opacity: 0, x: 20 }}
                animate={{ opacity: 1, x: 0 }}
                className="space-y-6"
              >
                <Card>
                  <CardHeader>
                    <CardTitle>Workspace developer keys</CardTitle>
                    <CardDescription>API credentials are scoped to a workspace, capabilities, and an explicit workflow allowlist.</CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-3">
                    <p className="text-sm text-muted-foreground">The legacy account-wide key screen has been retired because it exposed reusable raw credentials. Create, rotate, or revoke scoped keys from the workspace developer-key API. A newly created key is shown only once.</p>
                    <Button asChild variant="outline">
                      <Link href="/documentation#api-webhooks">Open API quickstart</Link>
                    </Button>
                  </CardContent>
                </Card>
              </motion.div>
            )}

            {/* Notifications Settings */}
            {activeTab === 'notifications' && (
              <motion.div
                initial={{ opacity: 0, x: 20 }}
                animate={{ opacity: 1, x: 0 }}
                className="space-y-6"
              >
                <Card>
                  <CardHeader>
                    <CardTitle>Notification Preferences</CardTitle>
                    <CardDescription>Choose which notification channels are enabled for your account.</CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-6">
                    {notificationPrefsError && <p role="status" className="text-sm text-destructive">{notificationPrefsError}</p>}
                    {notificationPrefsLoading && <p className="text-sm text-muted-foreground">Loading preferences...</p>}
                    {[
                      { title: 'Email notifications', description: 'Allow account notifications to be sent by email.', key: 'email_enabled', fallback: true },
                      { title: 'Push notifications', description: 'Allow notifications through configured push subscriptions.', key: 'push_enabled', fallback: true },
                      { title: 'In-app notifications', description: 'Show notifications in your workspace.', key: 'in_app_enabled', fallback: true },
                      { title: 'In-app notification sound', description: 'Play a sound for in-app notifications.', key: 'in_app_sound', fallback: true },
                      { title: 'Product updates by email', description: 'Receive optional marketing and product announcements.', key: 'email_marketing', fallback: false },
                    ].map((item, index) => (
                      <React.Fragment key={item.title}>
                        <div className="flex items-center justify-between">
                          <div>
                            <p className="font-medium">{item.title}</p>
                            <p className="text-sm text-muted-foreground">{item.description}</p>
                          </div>
                          <Switch disabled={notificationPrefsLoading} checked={notificationPrefs[item.key] ?? item.fallback} onCheckedChange={(checked) => void handleNotificationPreferenceChange(item.key, checked)} />
                        </div>
                        {index < 4 && <Separator />}
                      </React.Fragment>
                    ))}
                  </CardContent>
                </Card>
              </motion.div>
            )}

            {/* Billing Settings */}
            {activeTab === 'billing' && (
              <motion.div
                initial={{ opacity: 0, x: 20 }}
                animate={{ opacity: 1, x: 0 }}
                className="space-y-6"
              >
                <Card>
                  <CardHeader>
                    <CardTitle>Current Plan</CardTitle>
                    <CardDescription>Manage your subscription</CardDescription>
                  </CardHeader>
                  <CardContent>
                    <div className="flex items-center justify-between p-4 rounded-xl bg-gradient-to-br from-indigo-500/10 to-purple-500/10 border border-primary/20">
                      <div className="flex items-center gap-4">
                        <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 to-purple-500">
                          <Zap className="h-6 w-6 text-white" />
                        </div>
                        <div>
                          <p className="text-lg font-bold">
                            {billingLoading ? 'Loading...' : `${planLabel} Plan`}
                          </p>
                          <p className="text-sm text-muted-foreground">
                            {billing?.subscription_status
                              ? `Status: ${billing.subscription_status}`
                              : 'No active Stripe subscription'}
                            {billing?.current_period_end
                              ? ` • Renews ${formatDate(billing.current_period_end)}`
                              : ''}
                          </p>
                        </div>
                      </div>
                      <Button variant="outline" onClick={() => router.push('/settings/billing')}>Manage Plan</Button>
                    </div>
                  </CardContent>
                </Card>

                <Card>
                  <CardHeader>
                    <CardTitle>Usage</CardTitle>
                    <CardDescription>Current billing period usage</CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    {billingLoading ? (
                      <p className="text-sm text-muted-foreground">Loading usage...</p>
                    ) : (
                      <div>
                        <div className="flex justify-between text-sm mb-2">
                          <span>Messages</span>
                          <span className="text-muted-foreground">
                            {usedTokens.toLocaleString()}
                            {totalTokens != null ? ` / ${totalTokens.toLocaleString()}` : ' / —'}
                          </span>
                        </div>
                        <div className="h-2 rounded-full bg-muted overflow-hidden">
                          <div
                            className="h-full bg-primary rounded-full transition-all"
                            style={{ width: `${usagePct}%` }}
                          />
                        </div>
                      </div>
                    )}
                  </CardContent>
                </Card>
              </motion.div>
            )}

            {/* Team Settings */}
            {activeTab === 'team' && (
              <motion.div
                initial={{ opacity: 0, x: 20 }}
                animate={{ opacity: 1, x: 0 }}
                className="space-y-6"
              >
                <Card>
                  <CardHeader className="flex flex-row items-center justify-between">
                    <div>
                      <CardTitle>Team Members</CardTitle>
                      <CardDescription>Manage your team and permissions</CardDescription>
                    </div>
                    <Button className="gap-2" onClick={() => router.push('/settings/team')}>
                      <Plus className="h-4 w-4" />
                      Invite Member
                    </Button>
                  </CardHeader>
                  <CardContent>
                    <p className="text-sm text-muted-foreground">Manage workspaces, members, and invitations in Team Settings.</p>
                    <Button variant="outline" onClick={() => router.push('/settings/team')}>Open Team Settings</Button>
                  </CardContent>
                </Card>
              </motion.div>
            )}
          </div>
        </div>
      </motion.div>
    </AppLayout>
  );
}

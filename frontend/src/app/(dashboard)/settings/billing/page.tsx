"use client";

import React, { useEffect, useState } from 'react';
import { getAccessToken } from '@/lib/access-token';
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Progress } from '@/components/ui/progress';
import { Badge } from '@/components/ui/badge';
import { CheckCircle2, Zap, CreditCard, ArrowUpRight } from 'lucide-react';
import { toast } from '@/hooks/use-toast';
import { AppLayout } from '@/components/layout/AppLayout';

const API_BASE = process.env.NEXT_PUBLIC_API_URL || 'http://127.0.0.1:8000';
const PRO_PRICE_ID = process.env.NEXT_PUBLIC_STRIPE_PRICE_PRO || '';
const PREMIUM_PRICE_ID = process.env.NEXT_PUBLIC_STRIPE_PRICE_PREMIUM || '';
type UsageMetric = { used?: number; limit?: number; measured?: boolean; coverage?: string };
type Invoice = { stripe_invoice_id?: string; status?: string; created_at: string; currency?: string; amount_paid?: number; amount_due?: number };
const selectedWorkspaceHeader = (): Record<string, string> => {
  const workspaceId = typeof window === 'undefined' ? null : localStorage.getItem('ia_workspace_hint_v1');
  if (!workspaceId) return {};
  return { 'X-Workspace-ID': workspaceId };
};

export default function BillingSettingsPage() {
  const [isUpgrading, setIsUpgrading] = useState(false);
  const [plan, setPlan] = useState('free');
  const [usagePercentage, setUsagePercentage] = useState(0);
  const [usedMessages, setUsedMessages] = useState('0');
  const [totalMessages, setTotalMessages] = useState('100');
  const [stripeConfigured, setStripeConfigured] = useState(false);
  const [billingLoaded, setBillingLoaded] = useState(false);
  const [usageDetails, setUsageDetails] = useState<Record<string, UsageMetric>>({});
  const [invoices, setInvoices] = useState<Invoice[]>([]);
  const [paymentStatus, setPaymentStatus] = useState<string | null>(null);
  const [periodEnd, setPeriodEnd] = useState<string | null>(null);
  const [billingError, setBillingError] = useState(false);

  useEffect(() => {
    const load = async () => {
      try {
        const token = getAccessToken();
        const res = await fetch(`${API_BASE}/api/billing/status/`, {
          headers: { ...(token ? { Authorization: `Bearer ${token}` } : {}), ...selectedWorkspaceHeader() },
        });
        if (!res.ok) {
          setBillingError(true);
          return;
        }
        const data = await res.json();
        if (!data.usage || data.usage.measured !== true) {
          setBillingError(true);
          return;
        }
        setBillingError(false);
        setPlan(data.plan || 'free');
        setPaymentStatus(data.subscription_status || null);
        setPeriodEnd(data.current_period_end || null);
        setUsageDetails(data.usage || {});
        setInvoices(Array.isArray(data.invoices) ? data.invoices : []);
        setUsagePercentage(data.usage?.percentage ?? 0);
        // Backend meters messages; fields are still named *_tokens for API compat
        setUsedMessages(Number(data.usage?.used_tokens ?? data.usage?.used ?? 0).toLocaleString());
        setTotalMessages(Number(data.usage?.total_tokens ?? data.usage?.limit ?? 100).toLocaleString());
        setStripeConfigured(!!data.stripe_configured);
      } catch {
        setBillingError(true);
      } finally {
        setBillingLoaded(true);
      }
    };
    load();
  }, []);

  const handleUpgrade = async (priceId: string) => {
    if (!stripeConfigured || !priceId) {
      toast({ title: 'Checkout unavailable', description: 'Paid plan checkout is not configured yet.', variant: 'destructive' });
      return;
    }
    setIsUpgrading(true);
    try {
      const { trackEvent } = await import('@/lib/analytics');
      trackEvent('upgrade_clicked', { source: 'billing_page', priceId });
      const token = getAccessToken();
      const response = await fetch(`${API_BASE}/api/billing/create-checkout-session/`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
          ...selectedWorkspaceHeader(),
        },
        body: JSON.stringify({ priceId }),
      });
      const data = await response.json();
      if (data.url && typeof data.url === 'string' && data.url.startsWith('http')) {
        window.location.href = data.url;
        return;
      }
      toast({
        title: stripeConfigured ? 'Checkout unavailable' : 'Stripe not configured',
        description: data.error || 'Set STRIPE_SECRET_KEY on the backend to enable paid plans.',
        variant: 'destructive',
      });
    } catch (error) {
      console.error('Error creating checkout session:', error);
      toast({ title: 'Billing error', description: 'Could not start checkout.', variant: 'destructive' });
    } finally {
      setIsUpgrading(false);
    }
  };

  const handleManageBilling = async () => {
    setIsUpgrading(true);
    try {
      const token = getAccessToken();
      const response = await fetch(`${API_BASE}/api/billing/customer-portal/`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
          ...selectedWorkspaceHeader(),
        },
        body: JSON.stringify({}),
      });
      const data = await response.json();
      if (!response.ok || typeof data.url !== 'string' || !data.url.startsWith('https://')) {
        throw new Error(data.error || 'Billing portal is unavailable.');
      }
      window.location.assign(data.url);
    } catch (error) {
      toast({
        title: 'Could not open billing portal',
        description: error instanceof Error ? error.message : 'Please try again later.',
        variant: 'destructive',
      });
    } finally {
      setIsUpgrading(false);
    }
  };

  const currentPlan = plan.charAt(0).toUpperCase() + plan.slice(1);

  return (
    <AppLayout>
      <div className="container mx-auto max-w-5xl py-10">
        <div className="mb-8">
          <h1 className="text-3xl font-bold tracking-tight">Billing & Usage</h1>
          <p className="text-muted-foreground mt-1">
            Manage your workspace subscription and monitor monthly message usage.
          </p>
        </div>

        <div className="grid md:grid-cols-3 gap-8 mb-12">
          <Card className="md:col-span-2 shadow-sm border-slate-200 dark:border-slate-800">
            <CardHeader>
              <div className="flex items-center justify-between">
                <div>
                  <CardTitle className="text-xl">Current Billing Cycle Usage</CardTitle>
                  <CardDescription>Resets on the 1st of each month</CardDescription>
                </div>
                <Badge variant="outline" className="bg-blue-50 text-blue-700 dark:bg-blue-900/30 dark:text-blue-400 border-blue-200 dark:border-blue-800">
                  {!billingLoaded ? 'Loading…' : billingError ? 'Unavailable' : `${currentPlan} Plan`}
                </Badge>
              </div>
            </CardHeader>
            <CardContent>
              <div className="mb-2 flex items-center justify-between text-sm">
                <span className="font-medium text-slate-700 dark:text-slate-300">Messages this month</span>
                <span className="font-semibold text-slate-900 dark:text-white">
                  {!billingLoaded ? 'Loading…' : billingError ? 'Unavailable' : <>{usedMessages} <span className="text-muted-foreground font-normal">/ {totalMessages}</span></>}
                </span>
              </div>
              {!billingError && <Progress value={billingLoaded ? usagePercentage : 0} className={`h-3 ${usagePercentage > 80 ? 'bg-red-100 dark:bg-red-950/50 [&>div]:bg-red-500' : ''}`} />}
              {billingLoaded && !billingError && <div className="mt-4 grid gap-2 border-t pt-4 text-sm sm:grid-cols-2">
                <p>Workflow runs: <b>{Number(usageDetails.runs?.used ?? 0).toLocaleString()}</b> / {Number(usageDetails.runs?.limit ?? 0).toLocaleString()} measured</p>
                <p>Tool invocations: <b>{Number(usageDetails.tool_invocations?.used ?? 0).toLocaleString()}</b> / {Number(usageDetails.tool_invocations?.limit ?? 0).toLocaleString()} measured</p>
                <p>AI tokens: {usageDetails.ai_tokens?.measured ? `${Number(usageDetails.ai_tokens.used).toLocaleString()} / ${Number(usageDetails.ai_tokens.limit).toLocaleString()} · ${usageDetails.ai_tokens.coverage}` : 'Not measured for all providers'}</p>
                <p>Storage: {usageDetails.storage_bytes?.measured ? `${Number(usageDetails.storage_bytes.used).toLocaleString()} bytes measured` : 'Usage measurement unavailable'}</p>
              </div>}
              {billingError ? <p className="mt-3 text-sm text-muted-foreground">Verified usage is unavailable. No totals are shown.</p> : <p className="mt-3 text-xs text-muted-foreground">Provider usage is measured platform consumption; it is not an estimate of or equivalent to your Stripe invoice total.</p>}

              {usagePercentage > 80 && (
                <div className="mt-4 p-3 bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800/30 rounded-md flex items-start gap-3">
                  <Zap className="h-5 w-5 text-red-600 mt-0.5 shrink-0" />
                  <div>
                    <h4 className="text-sm font-semibold text-red-800 dark:text-red-400">Approaching Limit</h4>
                    <p className="text-xs text-red-600/80 dark:text-red-400/80 mt-1">
                      You have used {usagePercentage}% of your monthly quota. Upgrade to Pro for higher limits.
                    </p>
                  </div>
                </div>
              )}
            </CardContent>
          </Card>

          <Card className="shadow-sm border-slate-200 dark:border-slate-800">
            <CardHeader>
              <CardTitle className="text-xl">Payment Method</CardTitle>
              <CardDescription>Update payment methods and subscriptions through Stripe.</CardDescription>
            </CardHeader>
            <CardContent className="flex flex-col items-center justify-center py-6 text-center">
              <div className="h-12 w-12 rounded-full bg-slate-100 dark:bg-slate-800 flex items-center justify-center mb-3">
                <CreditCard className="h-6 w-6 text-slate-400" />
              </div>
              <p className="text-sm text-muted-foreground mb-4">
              {!billingLoaded
                  ? 'Loading billing status…'
                  : !stripeConfigured
                  ? 'Paid billing is unavailable right now.'
                  : plan === 'free'
                    ? 'A payment method is collected when you start a paid plan.'
                    : `Payment status: ${paymentStatus || 'unknown'}${periodEnd ? ` · period ends ${new Date(periodEnd).toLocaleDateString()}` : ''}`}
              </p>
              <Button variant="outline" className="w-full" disabled={!billingLoaded || !stripeConfigured || plan === 'free' || isUpgrading} onClick={handleManageBilling}>
                {isUpgrading ? 'Opening…' : 'Manage billing'}
              </Button>
            </CardContent>
          </Card>
        </div>

        <Card className="mb-10">
          <CardHeader><CardTitle>Recent invoices</CardTitle><CardDescription>Amounts below come from Stripe invoice records.</CardDescription></CardHeader>
          <CardContent>
            {billingError ? <p className="text-sm text-muted-foreground">Invoice data is unavailable.</p> : invoices.length ? <ul className="divide-y">{invoices.map((invoice) => <li key={invoice.stripe_invoice_id} className="flex items-center justify-between gap-4 py-3 text-sm"><span>{String(invoice.status).replaceAll('_', ' ')} · {new Date(invoice.created_at).toLocaleDateString()}</span><span className="font-medium">{String(invoice.currency || 'usd').toUpperCase()} {Number(invoice.amount_paid).toFixed(2)} paid / {Number(invoice.amount_due).toFixed(2)} due</span></li>)}</ul> : <p className="text-sm text-muted-foreground">No invoice records are available.</p>}
          </CardContent>
        </Card>
        <p className="mb-8 text-sm text-muted-foreground">After a downgrade or cancellation, existing runs remain available to view and export. New runs and tool actions are checked against the active workspace plan and limits.</p>

        <div className="mb-6">
          <h2 className="text-2xl font-bold tracking-tight">Upgrade Your Plan</h2>
          <p className="text-muted-foreground mt-1">
            {!billingLoaded
              ? 'Loading billing availability…'
              : stripeConfigured && (PRO_PRICE_ID || PREMIUM_PRICE_ID)
              ? 'Subscription pricing and terms are shown before you confirm checkout.'
              : 'Paid checkout is unavailable right now. You can continue using your current plan.'}
          </p>
        </div>

        <div className="grid md:grid-cols-3 gap-6">
          <Card className="border-slate-200 dark:border-slate-800 opacity-80">
            <CardHeader>
              <CardTitle>Free</CardTitle>
              <div className="text-3xl font-bold mt-2">$0<span className="text-sm text-muted-foreground font-normal">/month</span></div>
              <CardDescription className="pt-2">For individuals trying out the platform.</CardDescription>
            </CardHeader>
            <CardContent>
              <ul className="space-y-3 text-sm">
                <li className="flex items-center gap-2"><CheckCircle2 className="h-4 w-4 text-slate-400" /> 100 messages / month</li>
              </ul>
            </CardContent>
            <CardFooter>
              <Button variant="outline" className="w-full" disabled>
                {plan === 'free' ? 'Current Plan' : 'Free'}
              </Button>
            </CardFooter>
          </Card>

          <Card className="border-blue-500 shadow-md relative">
            <div className="absolute top-0 right-0 transform translate-x-2 -translate-y-2">
              <Badge className="bg-gradient-to-r from-blue-600 to-purple-600 border-0">Recommended</Badge>
            </div>
            <CardHeader>
              <CardTitle>Pro</CardTitle>
              <div className="text-2xl font-bold mt-2">Price shown at checkout</div>
              <CardDescription className="pt-2">For startups building production workflows.</CardDescription>
            </CardHeader>
            <CardContent>
              <ul className="space-y-3 text-sm">
                <li className="flex items-center gap-2"><CheckCircle2 className="h-4 w-4 text-blue-500" /> 10,000 messages / month</li>
                <li className="flex items-center gap-2"><CheckCircle2 className="h-4 w-4 text-blue-500" /> Monthly usage metering</li>
              </ul>
            </CardContent>
            <CardFooter>
              <Button
                className="w-full bg-gradient-to-r from-blue-600 to-purple-600 hover:from-blue-700 hover:to-purple-700 text-white"
                onClick={() => handleUpgrade(PRO_PRICE_ID)}
                disabled={!billingLoaded || isUpgrading || plan === 'pro' || !stripeConfigured || !PRO_PRICE_ID}
              >
                {plan === 'pro' ? 'Current Plan' : !billingLoaded ? 'Loading billing…' : isUpgrading ? 'Loading...' : stripeConfigured && PRO_PRICE_ID ? 'Upgrade to Pro' : 'Checkout unavailable'}
              </Button>
            </CardFooter>
          </Card>

          <Card className="border-slate-200 dark:border-slate-800">
            <CardHeader>
              <CardTitle>Premium</CardTitle>
              <div className="text-2xl font-bold mt-2">Price shown at checkout</div>
              <CardDescription className="pt-2">Higher monthly message allowance.</CardDescription>
            </CardHeader>
            <CardContent>
              <ul className="space-y-3 text-sm">
                <li className="flex items-center gap-2"><CheckCircle2 className="h-4 w-4 text-slate-400" /> 1,000,000 messages / month</li>
              </ul>
            </CardContent>
            <CardFooter>
              <Button
                variant="outline"
                className="w-full gap-2"
                onClick={() => handleUpgrade(PREMIUM_PRICE_ID)}
                disabled={!billingLoaded || isUpgrading || plan === 'premium' || !stripeConfigured || !PREMIUM_PRICE_ID}
              >
                {plan === 'premium' ? 'Current Plan' : !billingLoaded ? 'Loading billing…' : isUpgrading ? 'Loading...' : stripeConfigured && PREMIUM_PRICE_ID ? 'Upgrade to Premium' : 'Checkout unavailable'}
                <ArrowUpRight className="h-4 w-4" />
              </Button>
            </CardFooter>
          </Card>
        </div>
      </div>
    </AppLayout>
  );
}

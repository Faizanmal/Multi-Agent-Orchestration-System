/**
 * Beta terms draft. Legal review has not been represented as complete.
 */

import Link from 'next/link';

export const metadata = {
  title: 'Terms of Service | MultiAgent AI',
  description: 'Terms governing use of the MultiAgent AI public beta.',
};

export default function TermsPage() {
  return (
    <main className="min-h-screen bg-background text-foreground">
      <div className="mx-auto max-w-3xl px-6 py-16">
        <p className="text-sm text-muted-foreground mb-2">
          <Link href="/" className="hover:underline">Home</Link>
          {' / '}
          Terms of Service
        </p>
        <h1 className="text-3xl font-bold tracking-tight mb-2">Terms of Service</h1>
        <p className="text-sm text-muted-foreground mb-10">Draft for legal review · Last updated: November 26, 2026</p>

        <div className="space-y-6 text-sm leading-relaxed">
          <p>
            By creating an account or using MultiAgent AI, you agree to these terms.
            The product is offered as a <strong>public beta</strong>. These terms are a product draft and require review by qualified counsel before public commercial launch.
          </p>

          <h2 className="text-xl font-semibold pt-4">1. The service</h2>
          <p>
            The service lets you create and run workflows, inspect run evidence, review proposed effects, and use configured integrations. Features may be incomplete, rate-limited, or temporarily unavailable during beta. A proposed effect, replay result, model output, or mock receipt is not proof that a third-party system was changed.
          </p>

          <h2 className="text-xl font-semibold pt-4">2. Accounts</h2>
          <ul className="list-disc pl-5 space-y-2">
            <li>You must provide accurate registration information.</li>
            <li>You are responsible for activity under your account and for keeping credentials secure.</li>
            <li>One person per free account unless we approve otherwise.</li>
          </ul>

          <h2 className="text-xl font-semibold pt-4">3. Acceptable use</h2>
          <ul className="list-disc pl-5 space-y-2">
            <li>Do not use the service for illegal activity, abuse, spam, or malware.</li>
            <li>Do not attempt to bypass quotas, auth, or security controls.</li>
            <li>Do not upload content you do not have rights to process.</li>
          </ul>

          <h2 className="text-xl font-semibold pt-4">4. Plans &amp; billing</h2>
          <p>
            Current workspace quotas are documented at <Link href="/documentation#usage-and-billing" className="underline">Usage and billing</Link>. Paid checkout is available only when Stripe and plan price configuration are enabled. The amount, currency, renewal and cancellation terms shown by Stripe at checkout govern the transaction. Do not rely on internal pricing research as an offer. Quotas may change during beta with notice. Exact treatment of outstanding balances, tax and refunds needs legal and finance review before launch.
          </p>

          <h2 className="text-xl font-semibold pt-4">5. AI outputs</h2>
          <p>
            Agent outputs can be wrong, biased, or incomplete. You are responsible for reviewing results
            before acting on them. We do not guarantee fitness for a particular purpose.
          </p>

          <h2 className="text-xl font-semibold pt-4">6. External actions and user responsibility</h2>
          <p>Do not enable a live connector until you have checked its target, permissions, tool policy and approval requirements. You are responsible for reviewing workflow outputs and authorizing actions. Replay and comparison are designed to run without external writes; live workflows may cause effects when configured and authorized.</p>

          <h2 className="text-xl font-semibold pt-4">7. Availability &amp; liability</h2>
          <p>
            The beta is provided &quot;as is&quot; without warranties. To the maximum extent allowed by law,
            our liability is limited to the fees you paid us in the 3 months before a claim (or $0 on the free plan).
          </p>

          <h2 className="text-xl font-semibold pt-4">8. Termination</h2>
          <p>
            You may stop using the service at any time. We may suspend accounts that violate these terms
            or threaten the stability/security of the platform.
          </p>

          <h2 className="text-xl font-semibold pt-4">9. Contact</h2>
          <p>
            For terms questions, use the support contact configured for your deployment.
          </p>
        </div>

        <p className="mt-8 rounded-lg border border-amber-300 bg-amber-50 p-4 text-sm text-amber-950">Review required: governing law, privacy roles, liability language, service levels, termination and deletion, billing/taxes/refunds, and security commitments have not been approved by counsel.</p>

        <div className="mt-12 flex gap-4 text-sm">
          <Link href="/privacy" className="underline">Privacy Policy</Link>
          <Link href="/register" className="underline">Create account</Link>
        </div>
      </div>
    </main>
  );
}

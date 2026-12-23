/**
 * Beta privacy disclosure draft. Legal review has not been represented as complete.
 */

import Link from 'next/link';

export const metadata = {
  title: 'Privacy Policy | MultiAgent AI',
  description: 'How MultiAgent AI collects, uses, and protects your data.',
};

export default function PrivacyPage() {
  return (
    <main className="min-h-screen bg-background text-foreground">
      <div className="mx-auto max-w-3xl px-6 py-16">
        <p className="text-sm text-muted-foreground mb-2">
          <Link href="/" className="hover:underline">Home</Link>
          {' / '}
          Privacy Policy
        </p>
        <h1 className="text-3xl font-bold tracking-tight mb-2">Privacy Policy</h1>
        <p className="text-sm text-muted-foreground mb-10">Draft for privacy/legal review · Last updated: November 26, 2026</p>

        <div className="prose prose-neutral dark:prose-invert max-w-none space-y-6 text-sm leading-relaxed">
          <p>
            MultiAgent AI (&quot;we&quot;, &quot;us&quot;) operates a multi-agent orchestration platform.
            This disclosure describes current product behavior at a high level. It is not a completed legal review. Deployment-specific providers, retention schedules, data-controller roles, and contact details must be verified before public commercial launch.
          </p>

          <h2 className="text-xl font-semibold pt-4">1. Information we collect</h2>
          <ul className="list-disc pl-5 space-y-2">
            <li>Account details: email, name, and authentication provider data (Google/GitHub/email).</li>
            <li>Workspace content you submit, including workflow definitions, run inputs, artifacts, approvals, and integration configuration.</li>
            <li>Account/workspace events, metered usage, billing status and records, security/audit events, and technical request data needed to operate the service.</li>
            <li>The public synthetic demo accepts only its bundled fixture and does not save an anonymous workspace or case. Optional demo funnel events are session-scoped and sent only after explicit consent; the payload contains event name and timestamp, not document text, credentials, or a stable user ID.</li>
          </ul>

          <h2 className="text-xl font-semibold pt-4">2. How we use information</h2>
          <ul className="list-disc pl-5 space-y-2">
            <li>To provide and improve the product (agents, chat, automations, billing).</li>
            <li>To enforce plan quotas and prevent abuse.</li>
            <li>To communicate about account security, product changes, and support.</li>
          </ul>

          <h2 className="text-xl font-semibold pt-4">3. AI provider processing</h2>
          <p>
            Depending on the workflow and deployment configuration, prompts or task data may be sent to model or integration providers selected by you or your administrator. Review those providers&apos; terms, retention and processing settings before sending customer information. The public synthetic invoice demo uses the local deterministic parser and does not call a model provider.
          </p>

          <h2 className="text-xl font-semibold pt-4">4. Retention &amp; deletion</h2>
          <p>
            Public demo fixture data is response-only. Persisted document workflow cases default to a 30-day retention deadline and are eligible for removal by a separate cleanup command; scheduling is deployment-specific and must be verified by the operator. A deployment can override the configured period. Audit retention is configured separately (currently 30–3650 days); legally necessary audit records may be retained and are not automatically deleted by changing the policy. Backups can retain deleted content until their configured lifecycle expires. The backup retention duration, regional location and deletion lag are deployment-specific and must be confirmed with the operator. Account deletion requests use the support contact configured for the deployment and may not erase legally required billing/audit records or copies in backups immediately.
          </p>

          <h2 className="text-xl font-semibold pt-4">5. Security</h2>
          <p>
            The product includes authenticated workspace access, role checks, encrypted document payload storage, secret redaction, and audit logging. The actual deployed controls, key management, transport configuration, backups, and incident response must be reviewed for each deployment. No certification or compliance attestation is claimed. No method of transmission or storage is risk-free.
          </p>

          <h2 className="text-xl font-semibold pt-4">6. Contact</h2>
          <p>
            Questions or requests: use the privacy contact published for your deployment. The contact and legal entity fields must be configured before launch.
          </p>
        </div>

        <p className="mt-8 rounded-lg border border-amber-300 bg-amber-50 p-4 text-sm text-amber-950">Review required before launch: legal entity/controller identity, lawful basis, subprocessors and data locations, data subject request process, cross-border transfers, precise backup/operational log retention, and applicable jurisdiction-specific disclosures.</p>

        <div className="mt-12 flex gap-4 text-sm">
          <Link href="/terms" className="underline">Terms of Service</Link>
          <Link href="/register" className="underline">Create account</Link>
        </div>
      </div>
    </main>
  );
}

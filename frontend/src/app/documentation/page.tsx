import type { Metadata } from "next";
import type { ReactNode } from "react";
import Link from "next/link";

export const metadata: Metadata = {
  title: "Product documentation",
  description: "First workflow, run recovery, approvals, safe replay, effect evidence, billing and security limits.",
};

const Section = ({ id, title, children }: { id: string; title: string; children: ReactNode }) => (
  <section id={id} className="scroll-mt-8 border-t border-slate-200 py-8">
    <h2 className="text-2xl font-semibold tracking-tight">{title}</h2>
    <div className="mt-4 space-y-3 text-sm leading-7 text-slate-700">{children}</div>
  </section>
);

export default function DocumentationPage() {
  return (
    <main className="min-h-screen bg-white text-slate-950">
      <div className="mx-auto max-w-4xl px-4 py-12 sm:px-6 lg:py-16">
        <Link href="/" className="text-sm text-indigo-700 underline">← Product overview</Link>
        <p className="mt-8 text-sm font-semibold uppercase tracking-wide text-indigo-700">Product documentation</p>
        <h1 className="mt-2 text-4xl font-semibold tracking-tight">Inspect, recover, and safely update workflows</h1>
        <p className="mt-4 text-lg leading-8 text-slate-600">Start with the synthetic invoice, then use the run inspector, approvals, replay and effect evidence to understand the system’s limits.</p>
        <nav aria-label="Documentation sections" className="mt-6 rounded-xl bg-slate-50 p-5">
          <ul className="grid gap-2 text-sm sm:grid-cols-2">
            {[["first-workflow", "First workflow"], ["runs-recovery", "Runs and recovery"], ["approvals", "Approvals and policies"], ["replay", "Safe replay vs live"], ["effect-evidence", "Impact diff evidence"], ["integrations", "Integrations"], ["roles", "Workspace roles"], ["usage-and-billing", "Usage and billing"], ["security-privacy", "Security, retention and privacy"], ["api-webhooks", "API and webhooks"]].map(([id, label]) => <li key={id}><a className="text-indigo-800 underline" href={`#${id}`}>{label}</a></li>)}
          </ul>
        </nav>

        <Section id="first-workflow" title="First workflow">
          <ol className="list-decimal space-y-2 pl-5">
            <li><Link className="text-indigo-800 underline" href="/demo">Run the public synthetic invoice demo</Link>. It accepts only the bundled fixture, is stateless, and does not create a workspace, approval, persisted run, or external effect.</li>
            <li>Create an account and select a workspace. Open <Link className="text-indigo-800 underline" href="/documents">Document intake</Link>, choose “Use sample invoice,” and wait for the server response.</li>
            <li>Inspect the source, parsed fields, validation issues, evidence labels, elapsed time, and run status. Values are proposals for review, not guaranteed truth.</li>
            <li>Approve reviewed fields in the application, then create the mock export receipt. The mock receipt is read-only and does not call a third-party connector.</li>
            <li>Open the run timeline or comparison view. Use the source links and manifests to trace a finding back to its run step and artifact.</li>
          </ol>
          <p>Authenticated document inputs support PDF, DOCX, TXT, PNG, and JPEG up to 20 MiB per file. The product’s general upload setting may be larger; this document workflow endpoint enforces 20 MiB.</p>
        </Section>

        <Section id="runs-recovery" title="Runs and recovery">
          <p>A run is associated with a workflow version and workspace. The persisted run record and timeline are authoritative; websocket messages are notifications. On reconnect, reload the run inspector so it can fetch the current snapshot and missed events.</p>
          <p>For a failed step, inspect the error summary, artifacts, correlation ID, and whether an effect intent exists. Retry or resume only after you understand whether an external action may already have happened. A worker interruption can leave a run in progress and may require operator reconciliation; do not blindly resubmit a non-idempotent action.</p>
          <p>Run status, elapsed time, and event freshness describe recorded system state. They do not guarantee that a remote provider has completed work unless a provider receipt confirms it.</p>
        </Section>

        <Section id="approvals" title="Approvals and policies">
          <p>Tool policy determines which provider, target, operation, and data are eligible. An effect intent records a proposed action. An approval is bound to the workspace, requester, effect digest, integration, operation, run, expiry, and single-use state.</p>
          <p>Review the target and redacted field changes before approving. Deny or let an approval expire when evidence is incomplete. A model response or inferred action is never sufficient proof that a tool ran. Role and tool policies are enforced by the backend; a visible approval control alone does not grant permission.</p>
        </Section>

        <Section id="replay" title="Safe replay versus live execution">
          <p>Replay evaluates a candidate version against a captured run and explicit fixtures. The replay service sets writes off and stores an immutable manifest. Replay can still consume model, compute, and quota resources; it does not promise the same output from a nondeterministic provider.</p>
          <p>Live execution is a separate workflow run. It may contact a configured integration only when the tool policy permits it and any required approval is valid. Do not treat replay completion as an approval or an external action.</p>
        </Section>

        <Section id="effect-evidence" title="Impact diff evidence semantics">
          <p>Diff statuses are added, removed, modified, unchanged, or unknown after backend normalization. A “candidate proposes 3 updates” count describes recorded or compared effect intents. It does not claim that three records changed in a provider.</p>
          <ul className="list-disc space-y-1 pl-5"><li><b>Confirmed from recorded effect intents:</b> the diff is supported by persisted, scoped intent evidence.</li><li><b>Inferred from text:</b> the system found language that resembles an action; it is not authoritative effect evidence.</li><li><b>Unverifiable:</b> fixture, schema, provider, field or identity evidence is missing or ambiguous.</li></ul>
          <p>Missing values, masked personal data, unsupported tools, and ambiguous target matches must remain unknown. The separate “executed” status requires a recorded effect result/receipt; a proposal count is never presented as an execution count.</p>
        </Section>

        <Section id="integrations" title="Integrations">
          <p>Use a workspace-scoped connection and grant only the provider scopes required for the workflow. Inspect the requested target and operation, test with synthetic resources, and keep writes denied until the policy and approval flow are verified.</p>
          <p>Connector availability and maturity vary. Treat any integration without an explicitly verified capability and tested non-production flow as experimental. Never paste production secrets into prompts, workflow fixtures, or support tickets. The public demo has no connector credentials.</p>
        </Section>

        <Section id="roles" title="Workspace roles">
          <p>Workspace membership separates data and permissions. Current role labels are Admin, Member, and Viewer. Admin manages membership and workspace settings; Member can perform permitted workflow work and review assigned effects; Viewer is intended for read-only access. Exact endpoint permissions are enforced server-side and can vary by feature.</p>
          <p>Use a dedicated least-privilege workspace for each customer or environment. Verify the selected workspace before uploading, approving, publishing, or opening billing.</p>
        </Section>

        <Section id="usage-and-billing" title="Usage and billing limits">
          <p>The backend enforces monthly workspace quotas. The current configured limits are:</p>
          <div className="overflow-x-auto"><table className="w-full border-collapse text-left text-sm"><thead><tr>{["Plan", "Messages/mo", "Runs/mo", "Tool calls/mo", "AI tokens/mo", "Stored bytes cap", "Seats", "Replays/mo", "Comparisons/mo"].map((x) => <th key={x} className="border-b p-2">{x}</th>)}</tr></thead><tbody>{[["Free", "100", "100", "500", "100,000", "1 GiB", "2", "10", "5"], ["Pro", "10,000", "10,000", "50,000", "10,000,000", "100 GiB", "25", "1,000", "500"], ["Premium", "1,000,000", "1,000,000", "1,000,000", "1,000,000,000", "1 TiB", "500", "100,000", "50,000"]].map((row) => <tr key={row[0]}>{row.map((cell, index) => <td key={`${row[0]}-${index}`} className="border-b p-2">{cell}</td>)}</tr>)}</tbody></table></div>
          <p>Limits above are current backend configuration, not a promise of availability or a paid price quote. Message, run, tool, token, replay, and comparison counters are monthly. Concurrent runs are a separate active-run limit; seats are a workspace membership count; storage is current encrypted stored payload bytes, not necessarily original upload bytes. Billing page currently shows messages as its primary meter; measured usage detail and coverage are available only when the API reports them. Provider token usage is measured only where provider usage metadata is returned. Actual Stripe price and checkout terms, if configured, are shown before confirmation. Prices in internal pricing research are hypotheses, not current offers.</p>
          <p>On quota exhaustion, a new operation may be rejected. Existing run records remain subject to retention and workspace access rules. No marginal provider cost or margin figure is published because verified rate cards, reconciliation, and representative use are not available yet.</p>
        </Section>

        <Section id="security-privacy" title="Security, retention, backup, and privacy">
          <p>Workspace authorization, approved effect policy, encrypted document payload storage, audit records, and replay write-denial are implemented in the service. This is a product description, not a certification or assurance report. No HIPAA, SOC 2, or other compliance certification is claimed.</p>
          <p>Document workflow cases default to a 30-day retention deadline and become eligible for removal by a separately scheduled cleanup command. Whether that command runs is deployment-specific and must be verified. Deployment backup/PITR retention depends on the operator’s configured storage provider; no universally verified duration is available. Audit retention is a separately configurable policy (30–3650 days in the current control); changing it records policy and does not delete legally necessary audit evidence. Deleted customer content may remain in backups until the configured backup lifecycle expires.</p>
          <p>Do not upload regulated or highly sensitive data until your administrator has reviewed provider processing, encryption-key management, retention, backup, deletion, and incident-response arrangements for your deployment. See <Link className="text-indigo-800 underline" href="/privacy">Privacy</Link>, <Link className="text-indigo-800 underline" href="/terms">Terms</Link>, and the deployment-specific security review.</p>
        </Section>

        <Section id="api-webhooks" title="API and webhooks">
          <p>Authenticated API requests use the configured API origin and bearer access token. Workspace operations use the <code>X-Workspace-ID</code> header. Idempotent creates use an <code>Idempotency-Key</code>. Never include access tokens or secrets in query parameters or logs.</p>
          <ul className="list-disc space-y-1 pl-5"><li><code>POST /api/auth/v2/register/</code> and <code>POST /api/auth/v2/login/</code> create sessions.</li><li><code>GET /api/auth/workspaces/</code> lists memberships visible to the authenticated user.</li><li><code>GET|POST /workflow-builder/api/documents/</code> lists or creates a workspace document case; sample creation uses <code>{'{"sample":true}'}</code> plus an idempotency header.</li><li><code>GET /workflow-builder/api/documents/&lt;case-id&gt;/</code> reads case details in the selected authorized workspace.</li><li><code>GET /api/billing/status/</code> returns plan, verified usage summary, and checkout availability.</li><li><code>POST /api/billing/create-checkout-session/</code> and <code>POST /api/billing/customer-portal/</code> require authenticated workspace context and configured Stripe.</li></ul>
          <p>Stripe sends signed events to <code>POST /api/billing/webhook/</code>. The service verifies the signature and de-duplicates event IDs; clients must not call the webhook endpoint directly. Integration webhook endpoint behavior depends on the configured provider and workspace policy; test signatures and callbacks only with an owned staging receiver. See the API schema/deployment runbook for deployment-specific origins and credentials.</p>
        </Section>

        <div className="mt-8 flex flex-wrap gap-3"><Link href="/demo" className="rounded-lg bg-indigo-700 px-4 py-3 text-sm font-semibold text-white">Try the synthetic demo</Link><Link href="/register" className="rounded-lg border border-slate-300 px-4 py-3 text-sm font-semibold">Create a workspace</Link></div>
      </div>
    </main>
  );
}

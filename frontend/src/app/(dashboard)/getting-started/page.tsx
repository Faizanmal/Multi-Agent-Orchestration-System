import Link from "next/link";
import { AppLayout } from "@/components/layout/AppLayout";
import { PageHeader } from "@/components/primitives";
import { FirstRunWizard } from "@/components/onboarding/FirstRunWizard";

export default function GettingStartedPage() {
  return (
    <AppLayout>
      <main className="mx-auto max-w-6xl p-4 md:p-8">
        <PageHeader
          title="Your first workflow"
          description="Beta preview: a guided path from workspace setup to an evidence-backed document result and effect comparison."
          crumbs={[{ label: "Home", href: "/dashboard" }, { label: "Getting started" }]}
        />
        <p className="mb-5 rounded-lg border border-amber-300 bg-amber-50 p-4 text-sm text-amber-950">This product is in limited beta. Recovery and connector support vary by deployment and have not been validated as a production-critical execution path. Review every result and proposed action.</p>
        <FirstRunWizard />
        <p className="mt-6 text-sm text-muted-foreground">Prefer to preview first? <Link href="/demo" className="underline">Run the public synthetic invoice demo</Link>. It uses no workspace connector and saves no demo record.</p>
      </main>
    </AppLayout>
  );
}

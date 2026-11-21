"use client";

import Link from "next/link";
import { AppLayout } from "@/components/layout/AppLayout";
import { EmptyState, PageHeader } from "@/components/primitives";
import { Button } from "@/components/ui/button";

export default function ArtifactsPage() {
  return (
    <AppLayout>
      <PageHeader
        title="Artifacts"
        description="Run outputs and exports appear here when a completed run produces them."
        crumbs={[
          { label: "Home", href: "/dashboard" },
          { label: "Artifacts" },
        ]}
      />
      <EmptyState
        title="No artifacts yet."
        description="Open a completed run and export outputs, or start a workflow that produces files."
        actionLabel="Browse runs"
        onAction={() => {
          window.location.href = "/runs";
        }}
      />
      <div className="mt-4">
        <Button asChild variant="outline" size="sm">
          <Link href="/workflows">Or create a workflow</Link>
        </Button>
      </div>
    </AppLayout>
  );
}

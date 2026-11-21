"use client";

import Link from "next/link";
import { AppLayout } from "@/components/layout/AppLayout";
import { EmptyState, PageHeader } from "@/components/primitives";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

export default function ComparisonsPage() {
  return (
    <AppLayout>
      <PageHeader
        title="Comparisons / Evaluations"
        description="Diff workflow revisions and effect outcomes. Evaluation scoring remains experimental."
        crumbs={[
          { label: "Home", href: "/dashboard" },
          { label: "Comparisons" },
        ]}
        actions={
          <Badge variant="outline" className="text-xs">
            Experimental
          </Badge>
        }
      />
      <EmptyState
        title="No comparisons available."
        description="Select two run revisions or workflow versions once they exist. This surface does not invent evaluation scores."
        actionLabel="Inspect runs"
        onAction={() => {
          window.location.href = "/runs";
        }}
      />
      <div className="mt-4">
        <Button asChild variant="outline" size="sm">
          <Link href="/workflows">Open workflows</Link>
        </Button>
      </div>
    </AppLayout>
  );
}

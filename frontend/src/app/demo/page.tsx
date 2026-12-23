import type { Metadata } from "next";
import { PublicDocumentDemo } from "@/components/demo/PublicDocumentDemo";

export const metadata: Metadata = {
  title: "Synthetic invoice workflow demo",
  description: "Run a write-denied synthetic document workflow and inspect its real parser result.",
};

export default function DemoPage() {
  return <PublicDocumentDemo />;
}

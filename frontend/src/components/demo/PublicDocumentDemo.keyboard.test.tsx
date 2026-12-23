import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { PublicDocumentDemo } from "./PublicDocumentDemo";

const completedResult = {
  available: true,
  demo: true,
  fixture: { filename: "sample-invoice.txt", synthetic: true, sha256: "fixture-digest" },
  run: {
    status: "completed" as const,
    result_status: "needs_review",
    duration_ms: 12,
    schema: "invoice.v1",
    fields: {
      vendor: { value: "Cedar Peak Supplies", state: "proposed", confidence: "source_text_match" },
      invoice_number: { value: "CPS-2026-0718", state: "proposed", confidence: "source_text_match" },
      invoice_date: { value: "2026-11-20", state: "proposed", confidence: "source_text_match" },
      total: { value: "$70.50", state: "proposed", confidence: "source_text_match" },
      line_items: { value: [], state: "proposed", confidence: "source_text_match" },
    },
    issues: [],
    measurement: {},
  },
  steps: [],
  action_impact: { proposed_external_effects: 0, executed_external_effects: 0, write_denied: true },
  retention: "response_only_no_server_persistence",
};

afterEach(() => vi.unstubAllGlobals());

describe("PublicDocumentDemo keyboard and failure states", () => {
  it("runs the sample from the keyboard and exposes source-backed results", async () => {
    const user = userEvent.setup();
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, json: async () => completedResult }));
    render(<PublicDocumentDemo />);

    await user.tab(); // brand link
    await user.tab(); // primary sample action
    expect(screen.getByRole("button", { name: "Run synthetic invoice" })).toHaveFocus();
    await user.keyboard("{Enter}");

    expect(await screen.findByText(/Actual parser result/)).toBeInTheDocument();
    expect(screen.getByText("Cedar Peak Supplies")).toBeInTheDocument();
    expect(screen.getByText(/proposes 0 external effects and executes 0/i)).toBeInTheDocument();
    expect(fetch).toHaveBeenCalledWith(expect.stringContaining("/workflow-builder/public-demo/invoice/"), expect.objectContaining({ credentials: "omit" }));
  });

  it("shows an accessible unavailable state instead of a fabricated success", async () => {
    const user = userEvent.setup();
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false, json: async () => ({ available: false, message: "Demo unavailable" }) }));
    render(<PublicDocumentDemo />);
    await user.click(screen.getByRole("button", { name: "Run synthetic invoice" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/Demo unavailable/);
    await waitFor(() => expect(screen.queryByText(/Actual parser result/)).not.toBeInTheDocument());
  });
});

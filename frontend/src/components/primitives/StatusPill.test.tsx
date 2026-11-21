import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { StatusPill } from "./StatusPill";
import { CostLabel } from "./CostLabel";

describe("StatusPill", () => {
  it("renders distinct effect states", () => {
    render(<StatusPill state="proposed" />);
    expect(screen.getByText("Proposed")).toBeInTheDocument();
    expect(screen.getByText("Proposed")).toHaveAttribute("data-state", "proposed");
  });
});

describe("CostLabel", () => {
  it("marks estimate vs recorded provenance", () => {
    const { rerender } = render(
      <CostLabel amount={1.5} provenance="estimate" />
    );
    expect(screen.getByTitle(/Estimate/i)).toHaveAttribute(
      "data-provenance",
      "estimate"
    );
    rerender(<CostLabel amount={1.5} provenance="recorded" />);
    expect(screen.getByTitle(/Recorded/i)).toHaveAttribute(
      "data-provenance",
      "recorded"
    );
  });
});

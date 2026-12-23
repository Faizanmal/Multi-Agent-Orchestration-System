import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { FirstRunWizard } from "./FirstRunWizard";

describe("FirstRunWizard keyboard flow", () => {
  it("advances from the first step with Enter and announces reviewed progress", async () => {
    const user = userEvent.setup();
    render(<FirstRunWizard />);

    expect(screen.getByRole("heading", { name: "Set up your workspace" })).toBeInTheDocument();
    const finish = screen.getByRole("button", { name: "I finished this step" });
    finish.focus();
    await user.keyboard("{Enter}");

    expect(screen.getByRole("heading", { name: "Choose a workflow" })).toBeInTheDocument();
    expect(screen.getByText("Reviewed")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Choose a sample" })).toHaveAttribute("href", "/workflows");
  });

  it("keeps the first step selected when Back is disabled", () => {
    render(<FirstRunWizard />);
    expect(screen.getByRole("button", { name: "Back" })).toBeDisabled();
    expect(screen.getByRole("button", { name: /Set up your workspace/ })).toHaveAttribute("aria-current", "step");
  });
});

import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { SideDrawer } from "./SideDrawer";
import { DataTable } from "./DataTable";

describe("SideDrawer keyboard", () => {
  it("closes on Escape", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    render(
      <SideDrawer
        open
        onOpenChange={onOpenChange}
        title="Inspector"
        description="Keyboard test"
      >
        <button type="button">Inside</button>
      </SideDrawer>
    );
    expect(screen.getByText("Inspector")).toBeInTheDocument();
    await user.keyboard("{Escape}");
    expect(onOpenChange).toHaveBeenCalledWith(false);
  });
});

describe("DataTable", () => {
  it("shows empty state when there are no rows", () => {
    render(
      <DataTable<{ id: string }>
        columns={[{ id: "n", header: "Name", cell: (r) => r.id }]}
        rows={[]}
        emptyTitle="No rows"
      />
    );
    expect(screen.getByText("No rows")).toBeInTheDocument();
  });
});

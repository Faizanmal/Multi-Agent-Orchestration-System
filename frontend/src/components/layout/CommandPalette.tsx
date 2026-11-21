"use client";

import * as React from "react";
import { useRouter } from "next/navigation";
import {
  Settings,
  LayoutDashboard,
  Workflow,
  CreditCard as BillingIcon,
  Bot,
  Plug,
  BarChart3,
  Clock,
  Bell,
  Globe,
  Layers,
  Cpu,
  Database,
  Webhook,
  FileText,
  Brain,
  Activity,
  CheckSquare,
  Package,
  GitCompare,
  Rocket,
  MessageSquare,
  Users,
  type LucideIcon,
} from "lucide-react";

import {
  CommandDialog,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
  CommandSeparator,
} from "@/components/ui/command";
import {
  PRIMARY_NAV,
  SECONDARY_NAV,
  SETTINGS_TOOLS_NAV,
  UTILITY_NAV,
  type NavItemConfig,
} from "@/lib/navigation";
import { getRecentPaths } from "@/lib/recent-items";

const ICON_BY_HREF: Record<string, LucideIcon> = {
  "/workflows": Workflow,
  "/runs": Activity,
  "/approvals": CheckSquare,
  "/artifacts": Package,
  "/comparisons": GitCompare,
  "/getting-started": Rocket,
  "/dashboard": LayoutDashboard,
  "/settings": Settings,
  "/settings/agents": Bot,
  "/settings/agents/builder": Bot,
  "/settings/integrations": Plug,
  "/settings/mcp": Cpu,
  "/settings/plugins": Globe,
  "/settings/webhooks": Webhook,
  "/settings/pipelines": Database,
  "/settings/coordination": Layers,
  "/settings/intelligence": Brain,
  "/settings/automations": Clock,
  "/settings/chat": MessageSquare,
  "/settings/analytics": BarChart3,
  "/settings/reports": FileText,
  "/settings/notifications": Bell,
  "/settings/team": Users,
  "/settings/billing": BillingIcon,
  "/settings/design-system": Layers,
};

function NavCommandItems({
  items,
  runCommand,
  router,
}: {
  items: NavItemConfig[];
  runCommand: (command: () => void) => void;
  router: ReturnType<typeof useRouter>;
}) {
  return (
    <>
      {items.map((item) => {
        const Icon = ICON_BY_HREF[item.href] || Settings;
        return (
          <CommandItem
            key={item.href}
            onSelect={() => runCommand(() => router.push(item.href))}
          >
            <Icon className="mr-2 h-4 w-4" />
            <span>{item.title}</span>
            {item.badge ? (
              <span className="ml-auto text-[10px] uppercase text-muted-foreground">
                {item.badge}
              </span>
            ) : null}
          </CommandItem>
        );
      })}
    </>
  );
}

export function CommandPalette({
  open,
  setOpen,
}: {
  open: boolean;
  setOpen: React.Dispatch<React.SetStateAction<boolean>>;
}) {
  const router = useRouter();
  const recent = open ? getRecentPaths() : [];

  React.useEffect(() => {
    const down = (e: KeyboardEvent) => {
      if (e.key === "k" && (e.metaKey || e.ctrlKey)) {
        e.preventDefault();
        setOpen((prev) => !prev);
      }
    };
    document.addEventListener("keydown", down);
    return () => document.removeEventListener("keydown", down);
  }, [setOpen]);

  const runCommand = React.useCallback(
    (command: () => void) => {
      setOpen(false);
      command();
    },
    [setOpen]
  );

  return (
    <CommandDialog open={open} onOpenChange={setOpen}>
      <CommandInput placeholder="Search workflows, runs, settings…" />
      <CommandList>
        <CommandEmpty>No results found.</CommandEmpty>
        <CommandGroup heading="Primary tasks">
          <NavCommandItems
            items={PRIMARY_NAV}
            runCommand={runCommand}
            router={router}
          />
        </CommandGroup>
        <CommandSeparator />
        <CommandGroup heading="Context">
          <NavCommandItems
            items={SECONDARY_NAV}
            runCommand={runCommand}
            router={router}
          />
        </CommandGroup>
        <CommandSeparator />
        <CommandGroup heading="Getting around">
          <NavCommandItems
            items={UTILITY_NAV}
            runCommand={runCommand}
            router={router}
          />
        </CommandGroup>
        {recent.length > 0 ? (
          <>
            <CommandSeparator />
            <CommandGroup heading="Recent">
              {recent.map((path) => (
                <CommandItem
                  key={path}
                  onSelect={() => runCommand(() => router.push(path))}
                >
                  <Clock className="mr-2 h-4 w-4" />
                  <span className="font-mono text-xs">{path}</span>
                </CommandItem>
              ))}
            </CommandGroup>
          </>
        ) : null}
        <CommandSeparator />
        <CommandGroup heading="Settings & tools">
          <NavCommandItems
            items={SETTINGS_TOOLS_NAV}
            runCommand={runCommand}
            router={router}
          />
        </CommandGroup>
      </CommandList>
    </CommandDialog>
  );
}

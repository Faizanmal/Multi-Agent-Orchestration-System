"use client";

import React, { useRef, useState, useEffect } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { CommandPalette } from "./CommandPalette";
import { motion, AnimatePresence } from "framer-motion";
import {
  LayoutDashboard,
  Bot,
  Workflow,
  BarChart3,
  Plug,
  Bell,
  Settings,
  Users,
  Database,
  Webhook,
  MessageSquare,
  Brain,
  Cpu,
  FileText,
  Globe,
  ChevronLeft,
  ChevronRight,
  Sparkles,
  Clock,
  CreditCard,
  LogOut,
  Search,
  Command,
  Layers,
  Activity,
  CheckSquare,
  Package,
  GitCompare,
  Rocket,
  Shield,
  type LucideIcon,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Badge } from "@/components/ui/badge";
import { useAuth } from "@/contexts/AuthContext";
import { useWorkspace } from "@/contexts/WorkspaceContext";
import {
  PRIMARY_NAV,
  SECONDARY_NAV,
  SETTINGS_TOOLS_NAV,
  UTILITY_NAV,
  type NavItemConfig,
} from "@/lib/navigation";

const ICON_BY_HREF: Record<string, LucideIcon> = {
  "/documents": FileText,
  "/workflows": Workflow,
  "/runs": Activity,
  "/approvals": CheckSquare,
  "/artifacts": Package,
  "/comparisons": GitCompare,
  "/getting-started": Rocket,
  "/dashboard": LayoutDashboard,
  "/settings": Settings,
  "/settings/agents": Bot,
  "/settings/agents/builder": Sparkles,
  "/settings/integrations": Globe,
  "/settings/mcp": Cpu,
  "/settings/plugins": Plug,
  "/settings/webhooks": Webhook,
  "/settings/pipelines": Database,
  "/settings/coordination": Users,
  "/settings/intelligence": Brain,
  "/settings/automations": Clock,
  "/settings/chat": MessageSquare,
  "/settings/analytics": BarChart3,
  "/settings/reports": FileText,
  "/settings/notifications": Bell,
  "/settings/team": Users,
  "/settings/audit": Shield,
  "/settings/operations": Activity,
  "/settings/billing": CreditCard,
  "/settings/design-system": Layers,
};

type RenderItem = NavItemConfig & { icon: LucideIcon };

function toRenderItems(items: NavItemConfig[]): RenderItem[] {
  return items.map((item) => ({
    ...item,
    icon: ICON_BY_HREF[item.href] || Settings,
  }));
}

const NavItemComponent: React.FC<{
  item: RenderItem;
  isCollapsed: boolean;
  isActive: boolean;
}> = ({ item, isCollapsed, isActive }) => {
  const Icon = item.icon;

  const content = (
    <Link href={item.href} title={item.description}>
      <motion.div
        className={cn(
          "group relative flex items-center gap-3 rounded-xl px-3 py-2.5 font-medium transition-all duration-200",
          isActive
            ? "bg-[hsl(var(--status-approved)/0.12)] text-foreground"
            : "text-muted-foreground hover:bg-muted hover:text-foreground"
        )}
        whileHover={{ x: 2 }}
        whileTap={{ scale: 0.98 }}
      >
        {isActive && (
          <motion.div
            layoutId="activeIndicator"
            className="absolute left-0 top-1/2 h-7 w-1 -translate-y-1/2 rounded-r-full bg-[hsl(var(--status-approved))]"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ duration: 0.2 }}
          />
        )}

        <Icon
          className={cn(
            "h-5 w-5 shrink-0 transition-colors",
            isActive
              ? "text-primary"
              : "text-muted-foreground group-hover:text-foreground"
          )}
        />

        {!isCollapsed && (
          <motion.span
            initial={{ opacity: 0, x: -10 }}
            animate={{ opacity: 1, x: 0 }}
            exit={{ opacity: 0, x: -10 }}
            className="flex-1 truncate"
          >
            {item.title}
          </motion.span>
        )}

        {!isCollapsed && item.badge && (
          <Badge variant="outline" className="ml-auto h-5 px-1.5 text-xs">
            {item.badge}
          </Badge>
        )}
      </motion.div>
    </Link>
  );

  if (isCollapsed) {
    return (
      <TooltipProvider delayDuration={0}>
        <Tooltip>
          <TooltipTrigger asChild>{content}</TooltipTrigger>
          <TooltipContent side="right" className="flex items-center gap-2">
            {item.title}
            {item.badge && (
              <Badge variant="outline" className="h-5 px-1.5 text-xs">
                {item.badge}
              </Badge>
            )}
          </TooltipContent>
        </Tooltip>
      </TooltipProvider>
    );
  }

  return content;
};

interface SidebarProps {
  isCollapsed: boolean;
  onCollapsedChange: (collapsed: boolean) => void;
  mobileOpen: boolean;
  onMobileClose: () => void;
}

function roleAllows(item: NavItemConfig, role: string | undefined): boolean {
  if (!item.requireRole) return true;
  if (item.requireRole === "admin") {
    return role === "admin";
  }
  return true;
}

export function Sidebar({
  isCollapsed,
  onCollapsedChange,
  mobileOpen,
  onMobileClose,
}: SidebarProps) {
  const displayCollapsed = isCollapsed && !mobileOpen;
  const pathname = usePathname();
  const router = useRouter();
  const { user, logout } = useAuth();
  const { activeWorkspace } = useWorkspace();
  const [openCommand, setOpenCommand] = useState(false);
  const [isMobileViewport, setIsMobileViewport] = useState(false);
  const asideRef = useRef<HTMLElement>(null);

  const displayName =
    user?.display_name || user?.username || user?.email || "User";
  const initials = displayName
    .split(/\s+/)
    .map((p) => p[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();
  const tierLabel = user?.subscription_tier
    ? `${user.subscription_tier.charAt(0).toUpperCase()}${user.subscription_tier.slice(1)} Plan`
    : "Free Plan";

  const effectiveRole = activeWorkspace?.role || user?.role;

  const primary = toRenderItems(PRIMARY_NAV);
  const secondary = toRenderItems(SECONDARY_NAV);
  const utility = toRenderItems(
    UTILITY_NAV.filter((i) => i.href !== "/settings")
  );
  const settingsTools = toRenderItems(
    SETTINGS_TOOLS_NAV.filter((i) => roleAllows(i, effectiveRole))
  );
  const bottomItems = toRenderItems([
    { title: "Settings", href: "/settings" },
    { title: "Billing", href: "/settings/billing" },
  ]);

  const handleLogout = async () => {
    await logout();
    router.replace("/login");
  };

  useEffect(() => {
    const media = window.matchMedia("(max-width: 1023px)");
    const updateViewport = () => setIsMobileViewport(media.matches);
    updateViewport();
    media.addEventListener("change", updateViewport);
    return () => media.removeEventListener("change", updateViewport);
  }, []);

  useEffect(() => {
    onMobileClose();
  }, [pathname, onMobileClose]);

  useEffect(() => {
    if (!mobileOpen) return;
    const returnFocus = document.querySelector<HTMLElement>(
      '[aria-label="Open navigation menu"]'
    );
    const focusable = () =>
      Array.from(
        asideRef.current?.querySelectorAll<HTMLElement>(
          "a[href], button:not([disabled])"
        ) || []
      ).filter((element) => element.offsetParent !== null);
    focusable()[0]?.focus();

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        onMobileClose();
        returnFocus?.focus();
      }
      if (event.key !== "Tab") return;
      const items = focusable();
      if (items.length === 0) return;
      const first = items[0];
      const last = items[items.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };
    document.addEventListener("keydown", handleKeyDown);
    return () => document.removeEventListener("keydown", handleKeyDown);
  }, [mobileOpen, onMobileClose]);

  useEffect(() => {
    const handleOpenSearch = () => setOpenCommand(true);
    window.addEventListener("open-command-palette", handleOpenSearch);
    return () =>
      window.removeEventListener("open-command-palette", handleOpenSearch);
  }, []);

  const toggleCollapsed = () => {
    onCollapsedChange(!isCollapsed);
  };

  const isActive = (href: string) =>
    pathname === href || Boolean(pathname?.startsWith(`${href}/`));

  return (
    <>
      {mobileOpen && (
        <button
          type="button"
          aria-label="Close navigation menu"
          tabIndex={-1}
          aria-hidden="true"
          className="fixed inset-0 z-40 bg-black/40 lg:hidden"
          onClick={onMobileClose}
        />
      )}
      <motion.aside
        ref={asideRef}
        id="main-navigation"
        initial={false}
        animate={{ width: displayCollapsed ? 72 : 260 }}
        transition={{ duration: 0.3, ease: [0.4, 0, 0.2, 1] }}
        aria-label="Main navigation"
        role={mobileOpen ? "dialog" : "navigation"}
        aria-modal={mobileOpen || undefined}
        aria-hidden={isMobileViewport && !mobileOpen ? true : undefined}
        inert={isMobileViewport && !mobileOpen}
        className={cn(
          "app-sidebar fixed left-0 top-0 z-50 flex h-screen flex-col border-r border-border/50 transition-transform lg:translate-x-0",
          mobileOpen ? "translate-x-0" : "-translate-x-full",
          "bg-gradient-to-b from-background via-background to-muted/20",
          "backdrop-blur-xl"
        )}
      >
        <div
          className={cn(
            "flex h-16 items-center border-b border-border/50 px-4",
            displayCollapsed ? "justify-center" : "justify-between"
          )}
        >
          <Link href="/getting-started" className="flex items-center gap-3">
            <div className="relative flex h-9 w-9 items-center justify-center">
              <div className="absolute inset-0 rounded-xl bg-[hsl(var(--status-approved))] opacity-80" />
              <div className="absolute inset-0.5 rounded-[10px] bg-background" />
              <Sparkles className="relative h-5 w-5 text-primary" />
            </div>
            <AnimatePresence mode="wait">
              {!displayCollapsed && (
                <motion.div
                  initial={{ opacity: 0, x: -10 }}
                  animate={{ opacity: 1, x: 0 }}
                  exit={{ opacity: 0, x: -10 }}
                  transition={{ duration: 0.2 }}
                >
                  <span className="text-lg font-bold gradient-text">
                    MultiAgent
                  </span>
                  <span className="block -mt-0.5 text-xs text-muted-foreground">
                    AI Platform
                  </span>
                </motion.div>
              )}
            </AnimatePresence>
          </Link>
        </div>

        <div className={cn("px-3 py-3", displayCollapsed && "px-2")}>
          <Button
            variant="outline"
            className={cn(
              "w-full justify-start gap-2 rounded-xl border-dashed text-muted-foreground",
              displayCollapsed && "justify-center px-0"
            )}
            aria-label="Search and navigate"
            onClick={() => setOpenCommand(true)}
          >
            <Search className="h-4 w-4" />
            {!displayCollapsed && (
              <>
                <span className="flex-1 text-left">Search...</span>
                <kbd className="pointer-events-none inline-flex h-5 select-none items-center gap-1 rounded border bg-muted px-1.5 font-mono text-[10px] font-medium text-muted-foreground">
                  <Command className="h-3 w-3" />K
                </kbd>
              </>
            )}
          </Button>
        </div>

        <ScrollArea className="flex-1 px-3">
          <nav className="flex flex-col gap-4 py-2" aria-label="Product">
            {(
              [
                { label: "Primary", items: primary },
                { label: "Context", items: secondary },
                { label: "Start", items: utility },
                { label: "Settings tools", items: settingsTools },
              ] as const
            ).map((section) => (
              <div key={section.label} className="flex flex-col gap-1">
                {!displayCollapsed ? (
                  <p className="px-3 pb-1 text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
                    {section.label}
                  </p>
                ) : null}
                {section.items.map((item) => (
                  <NavItemComponent
                    key={item.href}
                    item={item}
                    isCollapsed={displayCollapsed}
                    isActive={isActive(item.href)}
                  />
                ))}
              </div>
            ))}
          </nav>
        </ScrollArea>

        <div className="mt-auto border-t border-border/50 p-3">
          <nav className="flex flex-col gap-1" aria-label="Account">
            {bottomItems.map((item) => (
              <NavItemComponent
                key={item.href}
                item={item}
                isCollapsed={displayCollapsed}
                isActive={pathname === item.href}
              />
            ))}
          </nav>

          <div
            className={cn(
              "mt-3 flex items-center gap-3 rounded-xl bg-muted/50 p-2",
              displayCollapsed && "justify-center"
            )}
          >
            <div className="relative h-8 w-8 shrink-0">
              <div className="absolute inset-0 rounded-full bg-[hsl(var(--status-approved))]" />
              <div className="absolute inset-0.5 flex items-center justify-center rounded-full bg-background">
                <span className="text-xs font-semibold">{initials}</span>
              </div>
            </div>
            <AnimatePresence mode="wait">
              {!displayCollapsed && (
                <motion.div
                  initial={{ opacity: 0, x: -10 }}
                  animate={{ opacity: 1, x: 0 }}
                  exit={{ opacity: 0, x: -10 }}
                  className="min-w-0 flex-1"
                >
                  <p className="truncate text-sm font-medium">{displayName}</p>
                  <p className="truncate text-xs text-muted-foreground">
                    {tierLabel}
                  </p>
                </motion.div>
              )}
            </AnimatePresence>
            {!displayCollapsed && (
              <Button
                variant="ghost"
                size="icon"
                className="h-8 w-8 shrink-0"
                onClick={handleLogout}
                title="Sign out"
              >
                <LogOut className="h-4 w-4" />
              </Button>
            )}
          </div>
        </div>

        <button
          type="button"
          aria-label={isCollapsed ? "Expand sidebar" : "Collapse sidebar"}
          aria-expanded={!isCollapsed}
          onClick={toggleCollapsed}
          className={cn(
            "absolute -right-3 top-20 z-50 hidden h-6 w-6 items-center justify-center lg:flex",
            "rounded-full border bg-background shadow-md",
            "transition-transform hover:scale-110 focus:outline-none focus:ring-2 focus:ring-primary"
          )}
        >
          {isCollapsed ? (
            <ChevronRight className="h-3 w-3" />
          ) : (
            <ChevronLeft className="h-3 w-3" />
          )}
        </button>
      </motion.aside>
      <CommandPalette open={openCommand} setOpen={setOpenCommand} />
    </>
  );
}

export default Sidebar;

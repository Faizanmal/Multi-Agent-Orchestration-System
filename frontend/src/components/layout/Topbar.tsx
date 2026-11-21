"use client";

import React from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { motion, AnimatePresence } from "framer-motion";
import { useTheme } from "@/contexts/ThemeContext";
import { useAuth } from "@/contexts/AuthContext";
import {
  Bell,
  Search,
  Settings,
  Moon,
  Sun,
  Menu,
  User,
  LogOut,
  HelpCircle,
  ChevronDown,
  ChevronRight,
  MessageSquareWarning,
  Clock,
} from "lucide-react";
import { openReportIssueDialog } from "@/components/support/ReportIssueDialog";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { WorkspaceSwitcher } from "@/components/workspace/WorkspaceSwitcher";
import { getRecentPaths } from "@/lib/recent-items";
import {
  PRIMARY_NAV,
  SECONDARY_NAV,
  SETTINGS_TOOLS_NAV,
  UTILITY_NAV,
} from "@/lib/navigation";

interface TopbarProps {
  sidebarCollapsed?: boolean;
  onMenuClick?: () => void;
  mobileNavOpen?: boolean;
}

function titleForSegment(segment: string): string {
  const all = [
    ...PRIMARY_NAV,
    ...SECONDARY_NAV,
    ...SETTINGS_TOOLS_NAV,
    ...UTILITY_NAV,
  ];
  const match = all.find(
    (item) => item.href.endsWith(`/${segment}`) || item.href === `/${segment}`
  );
  if (match) return match.title;
  return segment
    .split("-")
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(" ");
}

export function Topbar({
  sidebarCollapsed = false,
  onMenuClick,
  mobileNavOpen = false,
}: TopbarProps) {
  const pathname = usePathname();
  const router = useRouter();
  const { isDark, toggleTheme } = useTheme();
  const { user, logout } = useAuth();
  const openSearch = () =>
    window.dispatchEvent(new Event("open-command-palette"));

  const displayName =
    user?.display_name ||
    [user?.first_name, user?.last_name].filter(Boolean).join(" ") ||
    user?.username ||
    user?.email ||
    "User";
  const initials =
    displayName
      .split(/\s+/)
      .map((part) => part[0])
      .join("")
      .slice(0, 2)
      .toUpperCase() || "U";
  const roleLabel = user?.role
    ? user.role.charAt(0).toUpperCase() + user.role.slice(1)
    : "User";

  const segments = pathname?.split("/").filter(Boolean) || [];
  // Re-read when pathname changes (hook re-render); recent is session UX only, not authz.
  const recent = pathname ? getRecentPaths() : [];

  const handleLogout = async () => {
    await logout();
    router.replace("/login");
  };

  return (
    <header
      role="banner"
      aria-label="Application header"
      className={cn(
        "fixed top-0 right-0 z-30 flex h-16 items-center justify-between border-b border-border/50",
        "bg-background/80 backdrop-blur-xl transition-all duration-300",
        sidebarCollapsed ? "left-0 lg:left-[72px]" : "left-0 lg:left-[260px]"
      )}
    >
      <div className="flex min-w-0 items-center gap-3 px-4 sm:px-6">
        <Button
          variant="ghost"
          size="icon"
          className="lg:hidden"
          aria-label="Open navigation menu"
          aria-controls="main-navigation"
          aria-expanded={mobileNavOpen}
          onClick={onMenuClick}
        >
          <Menu className="h-5 w-5" />
        </Button>

        <WorkspaceSwitcher className="hidden max-w-[200px] md:flex" />

        <nav aria-label="Breadcrumb" className="min-w-0">
          <ol className="flex items-center gap-1 text-sm text-muted-foreground">
            <li>
              <Link href="/dashboard" className="hover:text-foreground">
                Home
              </Link>
            </li>
            {segments.map((segment, index) => {
              const href = `/${segments.slice(0, index + 1).join("/")}`;
              const isLast = index === segments.length - 1;
              return (
                <li key={href} className="flex items-center gap-1">
                  <ChevronRight className="h-3.5 w-3.5 shrink-0" aria-hidden />
                  {isLast ? (
                    <motion.span
                      key={pathname}
                      initial={{ opacity: 0, y: -6 }}
                      animate={{ opacity: 1, y: 0 }}
                      className="truncate font-semibold text-foreground"
                      aria-current="page"
                    >
                      {titleForSegment(segment)}
                    </motion.span>
                  ) : (
                    <Link href={href} className="truncate hover:text-foreground">
                      {titleForSegment(segment)}
                    </Link>
                  )}
                </li>
              );
            })}
          </ol>
        </nav>
      </div>

      <div className="flex items-center gap-2 px-4 sm:px-6">
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button
              variant="ghost"
              size="icon"
              aria-label="Recent destinations"
              className="hidden sm:inline-flex"
            >
              <Clock className="h-5 w-5" />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-64">
            <DropdownMenuLabel>Recent</DropdownMenuLabel>
            <DropdownMenuSeparator />
            {recent.length === 0 ? (
              <div className="px-2 py-3 text-sm text-muted-foreground">
                No recent destinations yet.
              </div>
            ) : (
              recent.map((path) => (
                <DropdownMenuItem key={path} asChild>
                  <Link href={path} className="font-mono text-xs">
                    {path}
                  </Link>
                </DropdownMenuItem>
              ))
            )}
          </DropdownMenuContent>
        </DropdownMenu>

        <Button
          variant="outline"
          className="hidden items-center gap-2 rounded-xl border-dashed text-muted-foreground sm:flex"
          onClick={openSearch}
          aria-label="Global search"
        >
          <Search className="h-4 w-4" />
          <span className="text-sm">Search...</span>
          <kbd className="pointer-events-none inline-flex h-5 select-none items-center gap-1 rounded border bg-muted px-1.5 font-mono text-[10px] font-medium text-muted-foreground">
            ⌘ / Ctrl K
          </kbd>
        </Button>

        <Button
          variant="ghost"
          size="icon"
          className="sm:hidden"
          onClick={openSearch}
          aria-label="Search"
        >
          <Search className="h-5 w-5" />
        </Button>

        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button
              variant="ghost"
              size="icon"
              className="relative"
              aria-label="Open notifications"
            >
              <Bell className="h-5 w-5" />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-80">
            <DropdownMenuLabel>Notifications</DropdownMenuLabel>
            <DropdownMenuSeparator />
            <DropdownMenuItem asChild className="justify-center text-primary">
              <Link href="/settings/notifications">Open notification center</Link>
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>

        <TooltipProvider>
          <Tooltip>
            <TooltipTrigger asChild>
              <Button
                variant="ghost"
                size="icon"
                aria-label={
                  isDark ? "Switch to light theme" : "Switch to dark theme"
                }
                onClick={toggleTheme}
              >
                <AnimatePresence mode="wait">
                  <motion.div
                    key={isDark ? "dark" : "light"}
                    initial={{ opacity: 0, rotate: -90, scale: 0 }}
                    animate={{ opacity: 1, rotate: 0, scale: 1 }}
                    exit={{ opacity: 0, rotate: 90, scale: 0 }}
                    transition={{ duration: 0.2 }}
                  >
                    {isDark ? (
                      <Sun className="h-5 w-5" />
                    ) : (
                      <Moon className="h-5 w-5" />
                    )}
                  </motion.div>
                </AnimatePresence>
              </Button>
            </TooltipTrigger>
            <TooltipContent>
              <p>{isDark ? "Light mode" : "Dark mode"}</p>
            </TooltipContent>
          </Tooltip>
        </TooltipProvider>

        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button
              variant="ghost"
              className="flex items-center gap-2 rounded-xl pl-2 pr-3"
            >
              <div className="relative h-8 w-8">
                {user?.avatar ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img
                    src={user.avatar}
                    alt={displayName}
                    className="h-8 w-8 rounded-full object-cover"
                  />
                ) : (
                  <>
                    <div className="absolute inset-0 rounded-full bg-gradient-to-br from-indigo-500 to-purple-500" />
                    <div className="absolute inset-0.5 flex items-center justify-center rounded-full bg-background">
                      <span className="text-xs font-semibold">{initials}</span>
                    </div>
                  </>
                )}
              </div>
              <div className="hidden flex-col items-start md:flex">
                <span className="text-sm font-medium">{displayName}</span>
                <span className="text-xs text-muted-foreground">{roleLabel}</span>
              </div>
              <ChevronDown className="hidden h-4 w-4 text-muted-foreground md:block" />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-56">
            <DropdownMenuLabel className="font-normal">
              <div className="flex flex-col space-y-1">
                <p className="text-sm font-medium">{displayName}</p>
                <p className="text-xs text-muted-foreground">
                  {user?.email || "No email"}
                </p>
              </div>
            </DropdownMenuLabel>
            <DropdownMenuSeparator />
            <DropdownMenuItem asChild>
              <Link href="/settings" className="flex items-center gap-2">
                <User className="h-4 w-4" />
                Profile
              </Link>
            </DropdownMenuItem>
            <DropdownMenuItem asChild>
              <Link href="/settings" className="flex items-center gap-2">
                <Settings className="h-4 w-4" />
                Settings
              </Link>
            </DropdownMenuItem>
            <DropdownMenuItem asChild>
              <Link href="/settings/billing" className="flex items-center gap-2">
                <HelpCircle className="h-4 w-4" />
                Plans & usage
              </Link>
            </DropdownMenuItem>
            <DropdownMenuItem
              className="cursor-pointer"
              onClick={() => openReportIssueDialog()}
            >
              <MessageSquareWarning className="mr-2 h-4 w-4" />
              Report an issue
            </DropdownMenuItem>
            <DropdownMenuSeparator />
            <DropdownMenuItem
              className="cursor-pointer text-destructive focus:text-destructive"
              onClick={handleLogout}
            >
              <LogOut className="mr-2 h-4 w-4" />
              Log out
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </header>
  );
}

export default Topbar;

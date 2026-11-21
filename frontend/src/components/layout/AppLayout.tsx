"use client";

import React, { useState, useEffect, useCallback } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { Sidebar } from "./Sidebar";
import { Topbar } from "./Topbar";
import { cn } from "@/lib/utils";
import { ThemeProvider } from "@/contexts/ThemeContext";
import { LegacyRedirectTracker } from "@/components/navigation/LegacyRedirect";
import { ReportIssueDialog } from "@/components/support/ReportIssueDialog";
import { Toaster } from "@/components/ui/sooner";

interface AppLayoutProps {
  children: React.ReactNode;
}

export function AppLayout({ children }: AppLayoutProps) {
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);

  const closeMobileNav = useCallback(() => setMobileNavOpen(false), []);
  const setSidebarPreference = useCallback((collapsed: boolean) => {
    setSidebarCollapsed(collapsed);
    try {
      localStorage.setItem("sidebar-collapsed", JSON.stringify(collapsed));
    } catch {
      // Keep the current in-memory preference when storage is unavailable.
    }
  }, []);

  useEffect(() => {
    const readSavedState = () => {
      try {
        const saved = localStorage.getItem("sidebar-collapsed");
        if (saved !== null) setSidebarCollapsed(JSON.parse(saved) === true);
      } catch {
        setSidebarCollapsed(false);
      }
    };
    readSavedState();

    const handleStorageChange = () => {
      readSavedState();
    };

    window.addEventListener("storage", handleStorageChange);

    return () => {
      window.removeEventListener("storage", handleStorageChange);
    };
  }, []);

  return (
    <ThemeProvider>
      <LegacyRedirectTracker />
      <div className="min-h-screen bg-background">
        <div
          className="pointer-events-none fixed inset-0 -z-10 overflow-hidden"
          aria-hidden
        >
          <div className="absolute inset-0 bg-[hsl(var(--background))]" />
          <div className="absolute inset-0 bg-gradient-to-b from-[hsl(var(--surface-muted)/0.65)] to-transparent dark:from-[hsl(var(--surface)/0.8)]" />
        </div>

        <a
          href="#main-content"
          className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-[100] focus:rounded-md focus:bg-background focus:px-3 focus:py-2 focus:shadow"
        >
          Skip to main content
        </a>

        <Sidebar
          isCollapsed={sidebarCollapsed}
          onCollapsedChange={setSidebarPreference}
          mobileOpen={mobileNavOpen}
          onMobileClose={closeMobileNav}
        />

        <div
          className={cn(
            "min-h-screen transition-all duration-300",
            sidebarCollapsed ? "pl-0 lg:pl-[72px]" : "pl-0 lg:pl-[260px]"
          )}
        >
          <Topbar
            sidebarCollapsed={sidebarCollapsed}
            mobileNavOpen={mobileNavOpen}
            onMenuClick={() => setMobileNavOpen(true)}
          />

          <main
            id="main-content"
            role="main"
            className="pt-16"
            inert={mobileNavOpen}
            aria-hidden={mobileNavOpen || undefined}
          >
            <AnimatePresence mode="wait">
              <motion.div
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0 }}
                transition={{ duration: 0.2, ease: [0.4, 0, 0.2, 1] }}
                className="mx-auto max-w-7xl p-4 sm:p-6"
              >
                {children}
              </motion.div>
            </AnimatePresence>
          </main>
        </div>

        <ReportIssueDialog />
        <Toaster />
      </div>
    </ThemeProvider>
  );
}

export default AppLayout;

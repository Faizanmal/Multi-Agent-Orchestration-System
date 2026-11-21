"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/contexts/AuthContext";
import { useWorkspace } from "@/contexts/WorkspaceContext";
import { ErrorPanel } from "@/components/primitives";

/**
 * Frontend gate only — never a substitute for backend role checks.
 */
export function RequireRole({
  role = "admin",
  children,
  fallbackHref = "/settings",
}: {
  role?: "admin" | "user" | "viewer";
  children: React.ReactNode;
  fallbackHref?: string;
}) {
  const { user, accessToken, isAuthenticated, isLoading: authLoading } =
    useAuth();
  const { activeWorkspace, isLoading: wsLoading } = useWorkspace();
  const router = useRouter();
  const [allowed, setAllowed] = useState<boolean | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  useEffect(() => {
    if (authLoading || wsLoading) return;
    if (!isAuthenticated) {
      router.replace("/login");
      return;
    }

    let cancelled = false;
    void (async () => {
      // Prefer server admin-gate when workspace is known.
      if (accessToken && activeWorkspace?.id && role === "admin") {
        const res = await fetch(
          `${process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000"}/api/auth/workspaces/admin-gate/?workspace_id=${activeWorkspace.id}`,
          { headers: { Authorization: `Bearer ${accessToken}` } }
        );
        if (cancelled) return;
        if (res.status === 403) {
          setAllowed(false);
          setMessage("Admin role required for this page.");
          return;
        }
        if (res.ok) {
          setAllowed(true);
          return;
        }
      }

      // Fallback: workspace membership role or global user.role
      const wsRole = activeWorkspace?.role;
      const ok =
        role === "admin"
          ? wsRole === "admin" || user?.role === "admin"
          : true;
      if (cancelled) return;
      setAllowed(ok);
      if (!ok) setMessage("You do not have permission to view this page.");
    })();

    return () => {
      cancelled = true;
    };
  }, [
    authLoading,
    wsLoading,
    isAuthenticated,
    accessToken,
    activeWorkspace,
    role,
    user?.role,
    router,
  ]);

  if (authLoading || wsLoading || allowed === null) {
    return (
      <div className="flex min-h-[40vh] items-center justify-center" aria-busy>
        <div className="h-8 w-8 animate-spin rounded-full border-2 border-primary/30 border-t-primary" />
      </div>
    );
  }

  if (!allowed) {
    return (
      <div className="space-y-3">
        <ErrorPanel
          title="Access denied"
          message={
            message ||
            "Unauthorized. This UI gate does not replace backend role checks."
          }
        />
        <button
          type="button"
          className="text-sm underline"
          onClick={() => router.replace(fallbackHref)}
        >
          Return to settings
        </button>
      </div>
    );
  }

  return <>{children}</>;
}

"use client";

import { useEffect } from "react";
import { usePathname, useRouter } from "next/navigation";
import { resolveLegacyPath } from "@/lib/navigation";
import { pushRecentPath } from "@/lib/recent-items";

/** Client-side alias recovery when middleware/config redirect is unavailable. */
export function LegacyRedirectTracker() {
  const pathname = usePathname();
  const router = useRouter();

  useEffect(() => {
    if (!pathname) return;
    pushRecentPath(pathname);
    const target = resolveLegacyPath(pathname);
    if (target && target !== pathname) {
      router.replace(target);
    }
  }, [pathname, router]);

  return null;
}

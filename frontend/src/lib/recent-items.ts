/** Recent destinations — local UX only; never used as authz for workspace. */

const KEY = "ia_recent_paths_v1";
const MAX = 8;

export function pushRecentPath(pathname: string): void {
  if (typeof window === "undefined") return;
  if (!pathname || pathname.startsWith("/login")) return;
  try {
    const raw = sessionStorage.getItem(KEY);
    const list: string[] = raw ? (JSON.parse(raw) as string[]) : [];
    const next = [pathname, ...list.filter((p) => p !== pathname)].slice(0, MAX);
    sessionStorage.setItem(KEY, JSON.stringify(next));
  } catch {
    // ignore quota / private mode
  }
}

export function getRecentPaths(): string[] {
  if (typeof window === "undefined") return [];
  try {
    const raw = sessionStorage.getItem(KEY);
    return raw ? (JSON.parse(raw) as string[]) : [];
  } catch {
    return [];
  }
}

"use client";

import { Building2, Check, ChevronsUpDown, Loader2 } from "lucide-react";
import { useWorkspace } from "@/contexts/WorkspaceContext";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { cn } from "@/lib/utils";

export function WorkspaceSwitcher({ className }: { className?: string }) {
  const {
    workspaces,
    activeWorkspace,
    isLoading,
    error,
    selectWorkspace,
  } = useWorkspace();

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button
          type="button"
          variant="outline"
          className={cn(
            "flex h-10 w-full max-w-[240px] items-center justify-between gap-2 px-3",
            className
          )}
          aria-label="Switch workspace"
          disabled={isLoading || workspaces.length === 0}
        >
          <span className="flex min-w-0 items-center gap-2">
            {isLoading ? (
              <Loader2 className="h-4 w-4 shrink-0 animate-spin" aria-hidden />
            ) : (
              <Building2 className="h-4 w-4 shrink-0" aria-hidden />
            )}
            <span className="truncate text-sm font-medium">
              {activeWorkspace?.name || (error ? "Workspace unavailable" : "Select workspace")}
            </span>
          </span>
          <ChevronsUpDown className="h-4 w-4 shrink-0 opacity-60" aria-hidden />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent className="w-[240px]" align="start">
        <DropdownMenuLabel className="text-xs uppercase tracking-wide text-muted-foreground">
          Authorized workspaces
        </DropdownMenuLabel>
        <DropdownMenuSeparator />
        {workspaces.map((ws) => (
          <DropdownMenuItem
            key={ws.id}
            className="cursor-pointer gap-2"
            onSelect={() => {
              void selectWorkspace(ws.id);
            }}
          >
            <Check
              className={cn(
                "h-4 w-4",
                activeWorkspace?.id === ws.id ? "opacity-100" : "opacity-0"
              )}
              aria-hidden
            />
            <span className="min-w-0 flex-1 truncate">{ws.name}</span>
            <span className="text-[10px] uppercase text-muted-foreground">
              {ws.role}
            </span>
          </DropdownMenuItem>
        ))}
        {workspaces.length === 0 ? (
          <div className="px-2 py-3 text-sm text-muted-foreground">
            No workspace memberships returned by the API.
          </div>
        ) : null}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

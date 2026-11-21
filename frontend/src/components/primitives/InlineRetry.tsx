"use client";

import { RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export function InlineRetry({
  label = "Retry",
  onRetry,
  disabled,
  className,
}: {
  label?: string;
  onRetry: () => void;
  disabled?: boolean;
  className?: string;
}) {
  return (
    <Button
      type="button"
      variant="ghost"
      size="sm"
      disabled={disabled}
      onClick={onRetry}
      className={cn("gap-1.5 text-muted-foreground", className)}
    >
      <RefreshCw className="h-3.5 w-3.5" aria-hidden />
      {label}
    </Button>
  );
}

import React from "react";
import { cn } from "@/utils/format";

export function Card({
  className,
  children,
  ...props
}: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={cn(
        "rounded-xl border border-slate-200 bg-white shadow-xs",
        className
      )}
      {...props}
    >
      {children}
    </div>
  );
}

export function CardHeader({
  className,
  children,
}: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div className={cn("border-b border-slate-100 px-5 py-4", className)}>
      {children}
    </div>
  );
}

export function CardContent({
  className,
  children,
}: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("p-5", className)}>{children}</div>;
}

type BadgeVariant = "default" | "indigo" | "emerald" | "amber" | "rose" | "slate";

const BADGE_STYLES: Record<BadgeVariant, string> = {
  default: "bg-slate-100 text-slate-700 border-slate-200",
  indigo: "bg-indigo-50 text-indigo-700 border-indigo-200",
  emerald: "bg-emerald-50 text-emerald-700 border-emerald-200",
  amber: "bg-amber-50 text-amber-700 border-amber-200",
  rose: "bg-rose-50 text-rose-700 border-rose-200",
  slate: "bg-slate-50 text-slate-600 border-slate-200",
};

export function Badge({
  variant = "default",
  className,
  children,
}: {
  variant?: BadgeVariant;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium",
        BADGE_STYLES[variant],
        className
      )}
    >
      {children}
    </span>
  );
}

export function ConfidenceBadge({ level }: { level?: string | null }) {
  const norm = (level || "LOW").toUpperCase();
  const variant: BadgeVariant =
    norm === "HIGH" ? "emerald" : norm === "MEDIUM" ? "amber" : "rose";
  return <Badge variant={variant}>{norm} Confidence</Badge>;
}

export function OutlookBadge({ outlook }: { outlook?: string | null }) {
  if (!outlook) return <Badge variant="slate">—</Badge>;
  const variant: BadgeVariant =
    outlook === "Favourable"
      ? "emerald"
      : outlook === "Competitive"
        ? "amber"
        : "rose";
  return <Badge variant={variant}>{outlook}</Badge>;
}

export function StatusBadge({ status }: { status: string }) {
  const map: Record<string, { label: string; variant: BadgeVariant }> = {
    completed: { label: "Completed", variant: "emerald" },
    running: { label: "Running", variant: "indigo" },
    waiting_for_clarification: { label: "Needs Input", variant: "amber" },
    waiting_for_approval: { label: "Plan Review", variant: "amber" },
    failed: { label: "Failed", variant: "rose" },
  };
  const cfg = map[status] || { label: status, variant: "slate" as BadgeVariant };
  return <Badge variant={cfg.variant}>{cfg.label}</Badge>;
}

export function Button({
  variant = "primary",
  size = "md",
  className,
  children,
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "outline" | "ghost" | "danger";
  size?: "sm" | "md" | "lg";
}) {
  const variants = {
    primary:
      "bg-indigo-600 text-white hover:bg-indigo-700 shadow-xs disabled:opacity-50",
    secondary:
      "bg-slate-900 text-white hover:bg-slate-800 shadow-xs disabled:opacity-50",
    outline:
      "border border-slate-200 bg-white text-slate-700 hover:bg-slate-50 disabled:opacity-50",
    ghost: "text-slate-600 hover:bg-slate-100 hover:text-slate-900",
    danger: "bg-rose-600 text-white hover:bg-rose-700 disabled:opacity-50",
  };
  const sizes = {
    sm: "h-8 px-3 text-xs",
    md: "h-9 px-4 text-sm",
    lg: "h-11 px-5 text-sm font-semibold",
  };
  return (
    <button
      className={cn(
        "inline-flex items-center justify-center gap-2 rounded-lg font-medium transition-colors cursor-pointer disabled:cursor-not-allowed",
        variants[variant],
        sizes[size],
        className
      )}
      {...props}
    >
      {children}
    </button>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return (
    <div
      className={cn("animate-pulse rounded-md bg-slate-200/70", className)}
    />
  );
}

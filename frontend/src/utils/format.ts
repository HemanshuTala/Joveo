import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatSalary(amount?: number | null, currency = "INR"): string {
  if (amount === null || amount === undefined || Number.isNaN(amount)) {
    return "Not disclosed";
  }
  if (currency.toUpperCase() === "INR") {
    if (amount >= 100000) {
      return `INR ${(amount / 100000).toFixed(2)}L`;
    }
    return `INR ${amount.toLocaleString("en-IN")}`;
  }
  return `${currency.toUpperCase()} ${amount.toLocaleString("en-US", {
    maximumFractionDigits: 0,
  })}`;
}

export function formatDateShort(iso?: string | null): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
}

export function formatDateTime(iso?: string | null): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

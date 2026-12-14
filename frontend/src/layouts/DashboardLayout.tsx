import React, { useState } from "react";
import { Link, NavLink, useLocation, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  BookmarkCheck,
  ChevronLeft,
  ChevronRight,
  Compass,
  History,
  LayoutDashboard,
  Plus,
  Search,
  Settings,
  User,
} from "lucide-react";

import { fetchHealth } from "@/services/api";
import { Badge, Button } from "@/components/ui";
import { cn } from "@/utils/format";

interface DashboardLayoutProps {
  children: React.ReactNode;
  currentTitle?: string;
}

const NAV_ITEMS = [
  { to: "/", label: "Overview", icon: LayoutDashboard },
  { to: "/analysis/new", label: "New Market Analysis", icon: Search },
  { to: "/history", label: "Analysis History", icon: History },
  { to: "/saved", label: "Saved Reports", icon: BookmarkCheck },
  { to: "/status", label: "API Status", icon: Activity },
  { to: "/settings", label: "Settings", icon: Settings },
];

export function DashboardLayout({ children, currentTitle }: DashboardLayoutProps) {
  const [collapsed, setCollapsed] = useState(false);
  const location = useLocation();
  const navigate = useNavigate();

  const { data: health, isError: healthError } = useQuery({
    queryKey: ["health"],
    queryFn: fetchHealth,
    refetchInterval: 30000,
    retry: 1,
  });

  const breadcrumbLabel = (() => {
    if (location.pathname === "/") return "Overview";
    if (location.pathname.startsWith("/analysis/new")) return "New Market Analysis";
    if (location.pathname.startsWith("/analysis/run")) return "Live Agent Execution";
    if (location.pathname.startsWith("/analysis/result")) return "Market Brief";
    if (location.pathname.startsWith("/history")) return "Analysis History";
    if (location.pathname.startsWith("/saved")) return "Saved Reports";
    if (location.pathname.startsWith("/status")) return "API Status";
    if (location.pathname.startsWith("/settings")) return "Settings";
    return "Workspace";
  })();

  const apiConnected = Boolean(health && !healthError && health.database_connected);

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900">
      {/* Sidebar */}
      <aside
        className={cn(
          "sticky top-0 flex h-screen flex-col border-r border-slate-200 bg-white transition-all duration-200",
          collapsed ? "w-[72px]" : "w-64"
        )}
      >
        {/* Brand Header */}
        <div className="flex h-16 items-center justify-between border-b border-slate-100 px-4">
          <Link to="/" className="flex items-center gap-2.5 overflow-hidden">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-indigo-600 text-white shadow-xs">
              <Compass className="h-5 w-5" />
            </div>
            {!collapsed && (
              <div className="min-w-0">
                <p className="truncate text-sm font-semibold tracking-tight text-slate-900">
                  Talent Market Scout
                </p>
                <p className="truncate text-[11px] font-medium text-indigo-600">
                  Joveo Intelligence
                </p>
              </div>
            )}
          </Link>
          <button
            type="button"
            onClick={() => setCollapsed((c) => !c)}
            className="rounded-md p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700 cursor-pointer"
            title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {collapsed ? (
              <ChevronRight className="h-4 w-4" />
            ) : (
              <ChevronLeft className="h-4 w-4" />
            )}
          </button>
        </div>

        {/* Navigation Links */}
        <nav className="flex-1 space-y-1 p-3">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.to === "/"}
                className={({ isActive }) =>
                  cn(
                    "flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors",
                    isActive
                      ? "bg-indigo-50 text-indigo-700"
                      : "text-slate-600 hover:bg-slate-100 hover:text-slate-900",
                    collapsed && "justify-center px-2"
                  )
                }
                title={collapsed ? item.label : undefined}
              >
                <Icon className="h-4 w-4 shrink-0" />
                {!collapsed && <span className="truncate">{item.label}</span>}
              </NavLink>
            );
          })}
        </nav>

        {/* Bottom Profile Section */}
        <div className="border-t border-slate-100 p-3">
          <div
            className={cn(
              "flex items-center gap-3 rounded-lg bg-slate-50 px-2.5 py-2",
              collapsed && "justify-center px-0"
            )}
          >
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-indigo-100 text-indigo-700">
              <User className="h-4 w-4" />
            </div>
            {!collapsed && (
              <div className="min-w-0 flex-1">
                <p className="truncate text-xs font-semibold text-slate-900">
                  Recruiting Partner
                </p>
                <p className="truncate text-[11px] text-slate-500">
                  Joveo Enablement Workspace
                </p>
              </div>
            )}
          </div>
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Top Bar */}
        <header className="sticky top-0 z-20 flex h-16 items-center justify-between border-b border-slate-200 bg-white/95 px-6 backdrop-blur-xs">
          <div className="flex min-w-0 items-center gap-2 text-sm">
            <Link to="/" className="text-slate-500 hover:text-slate-900">
              Talent Market Scout
            </Link>
            <span className="text-slate-300">/</span>
            <span className="font-medium text-slate-700">{breadcrumbLabel}</span>
            {currentTitle && (
              <>
                <span className="text-slate-300">/</span>
                <span className="max-w-xs truncate font-semibold text-slate-900">
                  {currentTitle}
                </span>
              </>
            )}
          </div>

          <div className="flex items-center gap-3">
            <Link to="/status" className="hidden sm:inline-flex">
              <Badge variant={apiConnected ? "emerald" : "rose"}>
                <span
                  className={cn(
                    "h-1.5 w-1.5 rounded-full",
                    apiConnected ? "bg-emerald-500" : "bg-rose-500"
                  )}
                />
                {apiConnected
                  ? health?.adzuna_configured
                    ? "API & Adzuna Live"
                    : health?.jooble_configured
                      ? "API & Jooble Live"
                      : health?.jobs_configured
                        ? "API & Free Jobs Live"
                        : "Backend Ready"
                  : "Backend Disconnected"}
              </Badge>
            </Link>

            <Button
              size="sm"
              onClick={() => navigate("/analysis/new")}
            >
              <Plus className="h-4 w-4" />
              New Analysis
            </Button>

            <div
              className="flex h-8 w-8 items-center justify-center rounded-full border border-slate-200 bg-slate-100 text-xs font-semibold text-slate-700"
              title="Workspace User"
            >
              RP
            </div>
          </div>
        </header>

        {/* Page Body */}
        <main className="mx-auto w-full max-w-7xl flex-1 p-6">{children}</main>
      </div>
    </div>
  );
}

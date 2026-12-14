import { useQuery } from "@tanstack/react-query";
import { Activity, CheckCircle2, Cpu, Database, Globe, RefreshCw, XCircle } from "lucide-react";

import { DashboardLayout } from "@/layouts/DashboardLayout";
import { Badge, Button, Card, CardContent, CardHeader, Skeleton } from "@/components/ui";
import { fetchHealth } from "@/services/api";

export function ApiStatusPage() {
  const { data, isLoading, isError, refetch, isFetching } = useQuery({
    queryKey: ["health"],
    queryFn: fetchHealth,
  });

  const rows = data
    ? [
        {
          name: "FastAPI & Database",
          ok: data.database_connected,
          detail: `Environment: ${data.environment} · Checkpointer: ${data.checkpointer_backend}`,
          icon: Database,
        },
        {
          name: "LLM Provider",
          ok: data.llm_configured,
          detail: `${data.llm_provider} (${data.llm_model})`,
          icon: Cpu,
        },
        {
          name: "Jobs Data Provider",
          ok: Boolean(data.jobs_configured ?? data.adzuna_configured),
          detail: data.adzuna_configured
            ? "Adzuna Jobs API credentials configured"
            : data.jooble_configured
              ? "Jooble REST API key configured (global + local city search)"
              : `Active: ${data.jobs_provider || "Free Public APIs (Jobicy + Remotive + Arbeitnow)"} — zero API key required`,
          icon: Globe,
        },
        {
          name: "Cache Backend",
          ok: true,
          detail: `Active backend: ${data.cache_backend}`,
          icon: Activity,
        },
      ]
    : [];

  return (
    <DashboardLayout>
      <div className="mx-auto max-w-4xl space-y-6">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-slate-900">
              API & Integration Status
            </h1>
            <p className="mt-1 text-sm text-slate-600">
              Live diagnostics for FastAPI, SQLAlchemy database, LangGraph checkpointer, LLM provider, and Adzuna Jobs API.
            </p>
          </div>
          <Button
            variant="outline"
            size="sm"
            onClick={() => refetch()}
            disabled={isFetching}
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </Button>
        </div>

        <Card>
          <CardHeader>
            <h2 className="text-sm font-semibold text-slate-900">
              Service Readiness
            </h2>
          </CardHeader>
          <CardContent className="divide-y divide-slate-100 p-0">
            {isLoading ? (
              <div className="space-y-3 p-5">
                <Skeleton className="h-12 w-full" />
                <Skeleton className="h-12 w-full" />
              </div>
            ) : isError || !data ? (
              <div className="p-6 text-sm text-rose-600">
                Cannot connect to backend API at <code className="font-mono">/api/health</code>. Start FastAPI with{" "}
                <code className="font-mono">uvicorn app.main:app --reload</code>.
              </div>
            ) : (
              rows.map((r) => {
                const Icon = r.icon;
                return (
                  <div
                    key={r.name}
                    className="flex items-center justify-between gap-4 px-5 py-4"
                  >
                    <div className="flex items-center gap-3">
                      <div className="rounded-lg bg-slate-100 p-2 text-slate-600">
                        <Icon className="h-4 w-4" />
                      </div>
                      <div>
                        <p className="text-sm font-semibold text-slate-900">
                          {r.name}
                        </p>
                        <p className="text-xs text-slate-500">{r.detail}</p>
                      </div>
                    </div>
                    <Badge variant={r.ok ? "emerald" : "rose"}>
                      {r.ok ? (
                        <CheckCircle2 className="h-3.5 w-3.5" />
                      ) : (
                        <XCircle className="h-3.5 w-3.5" />
                      )}
                      {r.ok ? "Ready" : "Action Needed"}
                    </Badge>
                  </div>
                );
              })
            )}
          </CardContent>
        </Card>
      </div>
    </DashboardLayout>
  );
}

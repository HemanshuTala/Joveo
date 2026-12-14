import { useQuery } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router-dom";
import {
  ArrowRight,
  BarChart3,
  Briefcase,
  CheckCircle2,
  Coins,
  FileSearch,
  FileText,
  Layers,
  Plus,
  Sparkles,
} from "lucide-react";

import { DashboardLayout } from "@/layouts/DashboardLayout";
import {
  Button,
  Card,
  CardContent,
  CardHeader,
  OutlookBadge,
  Skeleton,
  StatusBadge,
} from "@/components/ui";
import { fetchOverview } from "@/services/api";
import { formatDateShort, formatSalary } from "@/utils/format";

export function OverviewPage() {
  const navigate = useNavigate();
  const { data, isLoading, isError } = useQuery({
    queryKey: ["overview"],
    queryFn: fetchOverview,
  });

  const kpis = [
    {
      label: "Total Analyses",
      value: data ? String(data.total_analyses) : "—",
      sub: data ? `${data.completed_analyses} completed` : "From completed runs",
      icon: BarChart3,
    },
    {
      label: "Job Postings Analysed",
      value: data ? data.job_postings_analysed.toLocaleString() : "—",
      sub: "Deduplicated unique postings",
      icon: FileSearch,
    },
    {
      label: "Average Salary",
      value:
        data && data.average_salary != null
          ? formatSalary(data.average_salary, data.average_salary_currency || "INR")
          : "No salary data yet",
      sub: "Across completed benchmarks",
      icon: Coins,
    },
    {
      label: "Roles Analysed",
      value: data ? String(data.roles_analysed) : "—",
      sub: "Distinct target job profiles",
      icon: Briefcase,
    },
  ];

  return (
    <DashboardLayout>
      <div className="space-y-6">
        {/* Welcome Banner */}
        <Card className="border-indigo-100 bg-white">
          <CardContent className="flex flex-col justify-between gap-6 p-6 md:flex-row md:items-center">
            <div className="max-w-2xl space-y-2">
              <div className="inline-flex items-center gap-1.5 rounded-full bg-indigo-50 px-3 py-1 text-xs font-medium text-indigo-700">
                <Sparkles className="h-3.5 w-3.5" />
                Evidence-Backed Hiring Intelligence
              </div>
              <h1 className="text-2xl font-bold tracking-tight text-slate-900">
                Talent Market Intelligence
              </h1>
              <p className="text-sm leading-relaxed text-slate-600">
                Understand hiring demand, salary benchmarks, and talent availability before launching your next recruitment campaign.
              </p>
            </div>
            <div className="shrink-0">
              <Button size="lg" onClick={() => navigate("/analysis/new")}>
                <Plus className="h-4 w-4" />
                Create Market Analysis
              </Button>
            </div>
          </CardContent>
        </Card>

        {/* Quick Statistics */}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {kpis.map((kpi) => {
            const Icon = kpi.icon;
            return (
              <Card key={kpi.label}>
                <CardContent className="p-5">
                  <div className="flex items-center justify-between">
                    <p className="text-xs font-medium uppercase tracking-wider text-slate-500">
                      {kpi.label}
                    </p>
                    <div className="rounded-lg bg-indigo-50 p-2 text-indigo-600">
                      <Icon className="h-4 w-4" />
                    </div>
                  </div>
                  {isLoading ? (
                    <Skeleton className="mt-3 h-7 w-24" />
                  ) : (
                    <p className="mt-2 text-2xl font-bold tracking-tight text-slate-900">
                      {kpi.value}
                    </p>
                  )}
                  <p className="mt-1 text-xs text-slate-500">{kpi.sub}</p>
                </CardContent>
              </Card>
            );
          })}
        </div>

        {/* Recent Analyses Table */}
        <Card>
          <CardHeader className="flex items-center justify-between">
            <div>
              <h2 className="text-base font-semibold text-slate-900">
                Recent Analyses
              </h2>
              <p className="text-xs text-slate-500">
                Inspect completed market briefs or resume paused agent workflows
              </p>
            </div>
            <Link
              to="/history"
              className="inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:text-indigo-700"
            >
              View all history
              <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </CardHeader>

          <CardContent className="p-0">
            {isLoading ? (
              <div className="space-y-3 p-5">
                <Skeleton className="h-10 w-full" />
                <Skeleton className="h-10 w-full" />
                <Skeleton className="h-10 w-full" />
              </div>
            ) : isError ? (
              <div className="p-6 text-center text-sm text-rose-600">
                Unable to load recent analyses. Ensure the FastAPI backend is running on port 8000.
              </div>
            ) : !data || data.recent_analyses.length === 0 ? (
              <div className="flex flex-col items-center justify-center px-6 py-12 text-center">
                <div className="rounded-full bg-slate-100 p-3 text-slate-400">
                  <FileText className="h-6 w-6" />
                </div>
                <h3 className="mt-3 text-sm font-semibold text-slate-900">
                  No market analyses yet
                </h3>
                <p className="mt-1 max-w-sm text-xs text-slate-500">
                  Run your first talent market research request to populate real demand, salary, and skills intelligence here.
                </p>
                <Button
                  className="mt-4"
                  size="sm"
                  onClick={() => navigate("/analysis/new")}
                >
                  Create Market Analysis
                </Button>
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead>
                    <tr className="border-b border-slate-100 bg-slate-50/70 text-xs font-medium uppercase tracking-wider text-slate-500">
                      <th className="px-5 py-3">Job Role</th>
                      <th className="px-5 py-3">Location</th>
                      <th className="px-5 py-3">Postings</th>
                      <th className="px-5 py-3">Hiring Outlook</th>
                      <th className="px-5 py-3">Date</th>
                      <th className="px-5 py-3">Status</th>
                      <th className="px-5 py-3 text-right">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {data.recent_analyses.map((item) => (
                      <tr key={item.thread_id} className="hover:bg-slate-50/70">
                        <td className="px-5 py-3.5 font-medium text-slate-900">
                          {item.role}
                        </td>
                        <td className="px-5 py-3.5 text-slate-600">
                          {item.location || "Unspecified"}
                        </td>
                        <td className="px-5 py-3.5 font-mono text-xs text-slate-700">
                          {item.postings_count}
                        </td>
                        <td className="px-5 py-3.5">
                          <OutlookBadge outlook={item.hiring_outlook} />
                        </td>
                        <td className="px-5 py-3.5 text-xs text-slate-500">
                          {formatDateShort(item.created_at)}
                        </td>
                        <td className="px-5 py-3.5">
                          <StatusBadge status={item.status} />
                        </td>
                        <td className="px-5 py-3.5 text-right">
                          {item.status === "completed" ? (
                            <Button
                              variant="outline"
                              size="sm"
                              onClick={() =>
                                navigate(`/analysis/result/${item.thread_id}`)
                              }
                            >
                              View Report
                            </Button>
                          ) : (
                            <Button
                              variant="outline"
                              size="sm"
                              onClick={() =>
                                navigate(`/analysis/run/${item.thread_id}`)
                              }
                            >
                              Open Run
                            </Button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>

        {/* Getting Started 3-Step Guide */}
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          {[
            {
              step: "1",
              title: "Describe your hiring requirements",
              desc: "Enter a job title, location, experience range, or free-text request. If details are missing, the agent asks targeted clarifying questions.",
              icon: Layers,
            },
            {
              step: "2",
              title: "Let the AI scout the talent market",
              desc: "Our LangGraph agent plans search queries, fetches live Adzuna postings, removes duplicates, and broadens up to 2 times if supply is thin.",
              icon: FileSearch,
            },
            {
              step: "3",
              title: "Review your evidence-backed market brief",
              desc: "Explore normalized compensation bands, skill frequencies, hiring outlook, confidence scores, and export JSON, Markdown, or PDF reports.",
              icon: CheckCircle2,
            },
          ].map((card) => {
            const Icon = card.icon;
            return (
              <Card key={card.step}>
                <CardContent className="p-5">
                  <div className="flex items-center gap-3">
                    <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-50 text-xs font-bold text-indigo-700">
                      {card.step}
                    </div>
                    <Icon className="h-4 w-4 text-slate-400" />
                  </div>
                  <h3 className="mt-3 text-sm font-semibold text-slate-900">
                    {card.title}
                  </h3>
                  <p className="mt-1 text-xs leading-relaxed text-slate-600">
                    {card.desc}
                  </p>
                </CardContent>
              </Card>
            );
          })}
        </div>
      </div>
    </DashboardLayout>
  );
}

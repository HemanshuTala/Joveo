import { useMemo, useState } from "react";
import { useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  AreaChart,
  Area,
} from "recharts";
import {
  AlertTriangle,
  Bookmark,
  Briefcase,
  Building2,
  Calendar,
  Check,
  CheckCircle2,
  Coins,
  Copy,
  Database,
  Download,
  ExternalLink,
  FileCode2,
  FileText,
  Lightbulb,
  MapPin,
  Percent,
  Search,
  ShieldCheck,
} from "lucide-react";

import { DashboardLayout } from "@/layouts/DashboardLayout";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  ConfidenceBadge,
  OutlookBadge,
  Skeleton,
} from "@/components/ui";
import {
  fetchAnalysisResult,
  fetchHistory,
  getExportUrl,
  toggleSaveReport,
} from "@/services/api";
import { cn, formatDateShort, formatDateTime, formatSalary } from "@/utils/format";

export function AnalysisResultPage() {
  const { threadId = "" } = useParams<{ threadId: string }>();
  const queryClient = useQueryClient();
  const [evidenceFilter, setEvidenceFilter] = useState("");
  const [copiedMd, setCopiedMd] = useState(false);
  const [activeTab, setActiveTab] = useState<"overview" | "evidence" | "run_notes" | "markdown">("overview");

  const { data, isLoading, isError } = useQuery({
    queryKey: ["analysis-result", threadId],
    queryFn: () => fetchAnalysisResult(threadId),
    enabled: Boolean(threadId),
  });

  const { data: historyList } = useQuery({
    queryKey: ["history", false],
    queryFn: () => fetchHistory(false),
  });

  const isSaved = useMemo(
    () => historyList?.find((h) => h.thread_id === threadId)?.is_saved ?? false,
    [historyList, threadId]
  );

  const saveMutation = useMutation({
    mutationFn: (nextSaved: boolean) => toggleSaveReport(threadId, nextSaved),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["history"] });
    },
  });

  const brief = data?.market_brief;

  const filteredEvidence = useMemo(() => {
    if (!brief) return [];
    const q = evidenceFilter.trim().toLowerCase();
    if (!q) return brief.evidence;
    return brief.evidence.filter(
      (p) =>
        p.title.toLowerCase().includes(q) ||
        p.company.toLowerCase().includes(q) ||
        p.location.toLowerCase().includes(q) ||
        p.extracted_skills.some((s) => s.toLowerCase().includes(q))
    );
  }, [brief, evidenceFilter]);

  if (isLoading) {
    return (
      <DashboardLayout>
        <div className="space-y-4">
          <Skeleton className="h-24 w-full" />
          <div className="grid grid-cols-1 gap-4 md:grid-cols-4">
            <Skeleton className="h-28" />
            <Skeleton className="h-28" />
            <Skeleton className="h-28" />
            <Skeleton className="h-28" />
          </div>
          <Skeleton className="h-72 w-full" />
        </div>
      </DashboardLayout>
    );
  }

  if (isError || !brief) {
    return (
      <DashboardLayout>
        <Card>
          <CardContent className="p-8 text-center">
            <AlertTriangle className="mx-auto h-8 w-8 text-rose-500" />
            <h2 className="mt-3 text-base font-semibold text-slate-900">
              Market Brief Not Available
            </h2>
            <p className="mt-1 text-sm text-slate-500">
              This analysis may still be running or could not be found.
            </p>
          </CardContent>
        </Card>
      </DashboardLayout>
    );
  }

  const outlookStyles: Record<string, string> = {
    Favourable: "border-emerald-200 bg-emerald-50/50",
    Competitive: "border-amber-200 bg-amber-50/50",
    "Hard to fill": "border-rose-200 bg-rose-50/50",
  };

  return (
    <DashboardLayout currentTitle={`${brief.role} · ${brief.location}`}>
      <div className="space-y-6">
        {/* Header Card */}
        <Card>
          <CardContent className="flex flex-col justify-between gap-5 p-6 lg:flex-row lg:items-center">
            <div className="space-y-2">
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="text-2xl font-bold tracking-tight text-slate-900">
                  {brief.role}
                </h1>
                <ConfidenceBadge level={brief.confidence} />
              </div>
              <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-600">
                <span className="inline-flex items-center gap-1">
                  <MapPin className="h-3.5 w-3.5 text-slate-400" />
                  {brief.location}
                </span>
                <span className="inline-flex items-center gap-1">
                  <Briefcase className="h-3.5 w-3.5 text-slate-400" />
                  {brief.experience_summary}
                  {brief.work_mode ? ` · ${brief.work_mode}` : ""}
                </span>
                <span className="inline-flex items-center gap-1">
                  <Calendar className="h-3.5 w-3.5 text-slate-400" />
                  {formatDateTime(brief.generated_at)}
                </span>
                <span className="inline-flex items-center gap-1">
                  <Database className="h-3.5 w-3.5 text-slate-400" />
                  {brief.demand.total_postings} postings · {brief.data_source}
                </span>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <Button
                variant={isSaved ? "secondary" : "outline"}
                size="sm"
                onClick={() => saveMutation.mutate(!isSaved)}
              >
                <Bookmark className="h-3.5 w-3.5" />
                {isSaved ? "Saved" : "Save Report"}
              </Button>
              <a
                href={getExportUrl(threadId, "json")}
                className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                <FileCode2 className="h-3.5 w-3.5" />
                JSON
              </a>
              <a
                href={getExportUrl(threadId, "markdown")}
                className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                <FileText className="h-3.5 w-3.5" />
                Markdown
              </a>
              <a
                href={getExportUrl(threadId, "pdf")}
                className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-indigo-600 px-3 text-xs font-medium text-white hover:bg-indigo-700"
              >
                <Download className="h-3.5 w-3.5" />
                Export PDF
              </a>
            </div>
          </CardContent>
        </Card>

        {/* Sub-navigation Tabs */}
        <div className="flex items-center gap-2 border-b border-slate-200">
          {[
            { id: "overview", label: "Market Brief & Analytics" },
            { id: "evidence", label: `Evidence Postings (${brief.evidence_count})` },
            { id: "run_notes", label: "Methodology & Run Notes" },
            { id: "markdown", label: "Markdown Brief" },
          ].map((tab) => (
            <button
              key={tab.id}
              type="button"
              onClick={() => setActiveTab(tab.id as typeof activeTab)}
              className={cn(
                "border-b-2 px-4 py-2.5 text-sm font-medium cursor-pointer transition-colors",
                activeTab === tab.id
                  ? "border-indigo-600 text-indigo-700"
                  : "border-transparent text-slate-500 hover:text-slate-800"
              )}
            >
              {tab.label}
            </button>
          ))}
        </div>

        {activeTab === "overview" && (
          <div className="space-y-6">
            {/* Executive Summary + Hiring Outlook */}
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
              <Card className="lg:col-span-2">
                <CardHeader>
                  <h2 className="text-sm font-semibold text-slate-900">
                    Executive Summary
                  </h2>
                </CardHeader>
                <CardContent className="space-y-3">
                  <p className="text-sm leading-relaxed text-slate-700">
                    {brief.summary}
                  </p>
                  {brief.limitations.length > 0 && (
                    <div className="rounded-lg border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-xs text-slate-600">
                      <span className="font-semibold text-slate-800">
                        Key Caveats:{" "}
                      </span>
                      {brief.limitations[0]}
                    </div>
                  )}
                </CardContent>
              </Card>

              <Card className={outlookStyles[brief.hiring_outlook] || ""}>
                <CardHeader className="border-slate-200/70">
                  <div className="flex items-center justify-between">
                    <h2 className="text-sm font-semibold text-slate-900">
                      Hiring Outlook
                    </h2>
                    <ConfidenceBadge level={brief.hiring_outlook_confidence} />
                  </div>
                </CardHeader>
                <CardContent className="space-y-3">
                  <div>
                    <OutlookBadge outlook={brief.hiring_outlook} />
                  </div>
                  <p className="text-xs leading-relaxed text-slate-700">
                    {brief.hiring_outlook_explanation}
                  </p>
                </CardContent>
              </Card>
            </div>

            {/* 4 KPI Cards */}
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <Card>
                <CardContent className="p-5">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-medium uppercase tracking-wider text-slate-500">
                      Relevant Postings
                    </span>
                    <Briefcase className="h-4 w-4 text-indigo-600" />
                  </div>
                  <p className="mt-2 text-2xl font-bold text-slate-900">
                    {brief.demand.total_postings}
                  </p>
                  <p className="mt-1 text-xs text-slate-500">
                    {brief.demand.recent_7d_count} posted in last 7 days
                  </p>
                </CardContent>
              </Card>

              <Card>
                <CardContent className="p-5">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-medium uppercase tracking-wider text-slate-500">
                      Salary Disclosure
                    </span>
                    <Percent className="h-4 w-4 text-indigo-600" />
                  </div>
                  <p className="mt-2 text-2xl font-bold text-slate-900">
                    {brief.compensation.salary_disclosure_percentage}%
                  </p>
                  <p className="mt-1 text-xs text-slate-500">
                    {brief.compensation.sample_size} of{" "}
                    {brief.demand.total_postings} postings
                  </p>
                </CardContent>
              </Card>

              <Card>
                <CardContent className="p-5">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-medium uppercase tracking-wider text-slate-500">
                      Median Salary
                    </span>
                    <Coins className="h-4 w-4 text-indigo-600" />
                  </div>
                  <p className="mt-2 text-2xl font-bold text-slate-900">
                    {formatSalary(
                      brief.compensation.median_salary,
                      brief.compensation.currency
                    )}
                  </p>
                  <p className="mt-1 text-xs text-slate-500">
                    Normalized {brief.compensation.period}
                  </p>
                </CardContent>
              </Card>

              <Card>
                <CardContent className="p-5">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-medium uppercase tracking-wider text-slate-500">
                      Hiring Employers
                    </span>
                    <Building2 className="h-4 w-4 text-indigo-600" />
                  </div>
                  <p className="mt-2 text-2xl font-bold text-slate-900">
                    {brief.demand.unique_employers_count}
                  </p>
                  <p className="mt-1 text-xs text-slate-500">
                    Unique companies hiring
                  </p>
                </CardContent>
              </Card>
            </div>

            {/* Compensation & Skills Grid */}
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              {/* Compensation */}
              <Card>
                <CardHeader className="flex items-center justify-between">
                  <div>
                    <h2 className="text-base font-semibold text-slate-900">
                      Compensation Benchmarks
                    </h2>
                    <p className="text-xs text-slate-500">
                      {brief.compensation.currency} ({brief.compensation.period})
                    </p>
                  </div>
                  <ConfidenceBadge level={brief.compensation.confidence} />
                </CardHeader>
                <CardContent className="space-y-4">
                  <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                    {[
                      { label: "Minimum", val: brief.compensation.minimum_salary },
                      { label: "25th Percentile", val: brief.compensation.percentile_25 },
                      { label: "Median (50th)", val: brief.compensation.median_salary },
                      { label: "75th Percentile", val: brief.compensation.percentile_75 },
                      { label: "Maximum", val: brief.compensation.maximum_salary },
                    ].map((tile) => (
                      <div
                        key={tile.label}
                        className="rounded-lg border border-slate-100 bg-slate-50 p-3"
                      >
                        <p className="text-[11px] font-medium text-slate-500">
                          {tile.label}
                        </p>
                        <p className="mt-1 text-sm font-bold text-slate-900">
                          {formatSalary(tile.val, brief.compensation.currency)}
                        </p>
                      </div>
                    ))}
                    <div className="rounded-lg border border-indigo-100 bg-indigo-50/50 p-3">
                      <p className="text-[11px] font-medium text-indigo-700">
                        Middle 50% Band
                      </p>
                      <p className="mt-1 text-xs font-semibold text-indigo-900">
                        {brief.compensation.middle_50_range || "Insufficient data"}
                      </p>
                    </div>
                  </div>

                  {brief.compensation.salary_distribution.length > 0 ? (
                    <div className="h-52 w-full">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart
                          data={brief.compensation.salary_distribution}
                          margin={{ top: 8, right: 12, left: 0, bottom: 8 }}
                        >
                          <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                          <XAxis
                            dataKey="range"
                            tick={{ fontSize: 10, fill: "#64748B" }}
                            interval={0}
                            angle={-10}
                            textAnchor="end"
                            height={42}
                          />
                          <YAxis
                            allowDecimals={false}
                            tick={{ fontSize: 11, fill: "#64748B" }}
                          />
                          <Tooltip />
                          <Bar
                            dataKey="count"
                            name="Postings"
                            fill="#4F46E5"
                            radius={[6, 6, 0, 0]}
                          />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  ) : (
                    <div className="rounded-lg border border-dashed border-slate-200 p-6 text-center text-xs text-slate-500">
                      Not enough disclosed salary records to render a distribution histogram.
                    </div>
                  )}

                  {brief.compensation.assumptions.length > 0 && (
                    <div className="space-y-1 border-t border-slate-100 pt-3 text-xs text-slate-500">
                      <p className="font-semibold text-slate-700">
                        Normalization Assumptions:
                      </p>
                      {brief.compensation.assumptions.map((a, i) => (
                        <p key={i}>• {a}</p>
                      ))}
                    </div>
                  )}
                </CardContent>
              </Card>

              {/* Skills Intelligence */}
              <Card>
                <CardHeader className="flex items-center justify-between">
                  <div>
                    <h2 className="text-base font-semibold text-slate-900">
                      Skills Intelligence
                    </h2>
                    <p className="text-xs text-slate-500">
                      Extracted once per unique posting ({brief.skills.unique_skills_detected} distinct skills)
                    </p>
                  </div>
                  <ConfidenceBadge level={brief.skills.confidence} />
                </CardHeader>
                <CardContent className="space-y-4">
                  {brief.skills.top_skills.length > 0 ? (
                    <>
                      <div className="h-64 w-full">
                        <ResponsiveContainer width="100%" height="100%">
                          <BarChart
                            data={brief.skills.top_skills.slice(0, 8)}
                            layout="vertical"
                            margin={{ top: 4, right: 20, left: 20, bottom: 4 }}
                          >
                            <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                            <XAxis
                              type="number"
                              domain={[0, 100]}
                              tickFormatter={(v) => `${v}%`}
                              tick={{ fontSize: 11, fill: "#64748B" }}
                            />
                            <YAxis
                              type="category"
                              dataKey="skill"
                              width={95}
                              tick={{ fontSize: 11, fill: "#1E293B" }}
                            />
                            <Tooltip
                              formatter={(value: number) => [`${value}%`, "Postings"]}
                            />
                            <Bar
                              dataKey="percentage"
                              fill="#6D28D9"
                              radius={[0, 6, 6, 0]}
                            />
                          </BarChart>
                        </ResponsiveContainer>
                      </div>

                      <div className="max-h-48 overflow-y-auto border-t border-slate-100 pt-3">
                        <table className="w-full text-left text-xs">
                          <thead>
                            <tr className="text-slate-500">
                              <th className="pb-2 font-medium">Skill</th>
                              <th className="pb-2 font-medium">Postings</th>
                              <th className="pb-2 font-medium">Share</th>
                              <th className="pb-2 font-medium">Classification</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-slate-100">
                            {brief.skills.top_skills.map((sk) => (
                              <tr key={sk.skill}>
                                <td className="py-1.5 font-medium text-slate-800">
                                  {sk.skill}
                                </td>
                                <td className="py-1.5 font-mono text-slate-600">
                                  {sk.posting_count}
                                </td>
                                <td className="py-1.5 font-mono text-slate-600">
                                  {sk.percentage}%
                                </td>
                                <td className="py-1.5">
                                  <Badge
                                    variant={
                                      sk.classification === "Required"
                                        ? "indigo"
                                        : sk.classification === "Preferred"
                                          ? "emerald"
                                          : "slate"
                                    }
                                  >
                                    {sk.classification}
                                  </Badge>
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </>
                  ) : (
                    <div className="rounded-lg border border-dashed border-slate-200 p-8 text-center text-xs text-slate-500">
                      No standardized technical skills were extracted from the available posting descriptions.
                    </div>
                  )}
                </CardContent>
              </Card>
            </div>

            {/* Demand: Top Employers & Posting Trend */}
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <Card>
                <CardHeader className="flex items-center justify-between">
                  <div>
                    <h2 className="text-base font-semibold text-slate-900">
                      Top Hiring Employers
                    </h2>
                    <p className="text-xs text-slate-500">
                      Distribution across {brief.demand.unique_employers_count} companies
                    </p>
                  </div>
                  <ConfidenceBadge level={brief.demand.confidence} />
                </CardHeader>
                <CardContent>
                  {brief.demand.top_companies.length > 0 ? (
                    <div className="space-y-3">
                      {brief.demand.top_companies.slice(0, 8).map((c) => (
                        <div key={c.company} className="space-y-1">
                          <div className="flex items-center justify-between text-xs">
                            <span className="font-medium text-slate-800">
                              {c.company}
                            </span>
                            <span className="font-mono text-slate-600">
                              {c.count} ({c.share_pct}%)
                            </span>
                          </div>
                          <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100">
                            <div
                              className="h-full rounded-full bg-indigo-600"
                              style={{ width: `${Math.min(100, c.share_pct * 2)}%` }}
                            />
                          </div>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <p className="text-xs text-slate-500">
                      No employer distribution available.
                    </p>
                  )}
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <h2 className="text-base font-semibold text-slate-900">
                    Posting Volume Over Time
                  </h2>
                  <p className="text-xs text-slate-500">
                    {brief.demand.dated_postings_count} of{" "}
                    {brief.demand.total_postings} postings included creation dates
                  </p>
                </CardHeader>
                <CardContent>
                  {brief.demand.posting_trend.length >= 2 ? (
                    <div className="h-64 w-full">
                      <ResponsiveContainer width="100%" height="100%">
                        <AreaChart data={brief.demand.posting_trend}>
                          <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                          <XAxis
                            dataKey="date"
                            tick={{ fontSize: 10, fill: "#64748B" }}
                          />
                          <YAxis
                            allowDecimals={false}
                            tick={{ fontSize: 11, fill: "#64748B" }}
                          />
                          <Tooltip />
                          <Area
                            type="monotone"
                            dataKey="count"
                            stroke="#4F46E5"
                            fill="#EEF2FF"
                            strokeWidth={2}
                          />
                        </AreaChart>
                      </ResponsiveContainer>
                    </div>
                  ) : (
                    <div className="rounded-lg border border-dashed border-slate-200 p-8 text-center text-xs text-slate-500">
                      Insufficient multi-day timestamp spread to chart a posting trend.
                    </div>
                  )}
                </CardContent>
              </Card>
            </div>

            {/* Insights & Confidence Breakdown */}
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
              <div className="space-y-4 lg:col-span-2">
                <h2 className="text-base font-semibold text-slate-900">
                  Evidence-Backed Market Insights
                </h2>
                {brief.insights.map((ins, i) => (
                  <Card key={i}>
                    <CardContent className="space-y-2 p-5">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <h3 className="text-sm font-semibold text-slate-900">
                          {ins.title}
                        </h3>
                        <ConfidenceBadge level={ins.confidence} />
                      </div>
                      <p className="text-xs leading-relaxed text-slate-700">
                        {ins.description}
                      </p>
                      {ins.supporting_evidence.length > 0 && (
                        <div className="flex flex-wrap gap-1.5 pt-1">
                          {ins.supporting_evidence.map((ev, idx) => (
                            <Badge key={idx} variant="slate">
                              {ev}
                            </Badge>
                          ))}
                        </div>
                      )}
                      {ins.caveat && (
                        <p className="text-[11px] italic text-amber-700">
                          Caveat: {ins.caveat}
                        </p>
                      )}
                    </CardContent>
                  </Card>
                ))}
              </div>

              {/* Confidence Scoring Rubric */}
              <div className="space-y-4">
                <h2 className="text-base font-semibold text-slate-900">
                  Confidence Scoring
                </h2>
                <Card>
                  <CardContent className="space-y-3 p-5">
                    <div className="flex items-center justify-between">
                      <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-700">
                        <ShieldCheck className="h-4 w-4 text-indigo-600" />
                        Deterministic Score
                      </span>
                      <span className="font-mono text-sm font-bold text-indigo-700">
                        {brief.confidence_breakdown.numeric_score} /{" "}
                        {brief.confidence_breakdown.max_score}
                      </span>
                    </div>
                    <div className="space-y-2 border-t border-slate-100 pt-3 text-xs">
                      {Object.entries(
                        brief.confidence_breakdown.factors || {}
                      ).map(([k, v]) => (
                        <div
                          key={k}
                          className="flex items-center justify-between gap-2"
                        >
                          <span className="capitalize text-slate-500">
                            {k.replace(/_/g, " ").replace(" points", "")}
                          </span>
                          <span className="font-mono text-[11px] text-slate-800">
                            {v}
                          </span>
                        </div>
                      ))}
                    </div>
                  </CardContent>
                </Card>

                {/* Recommendations Card */}
                <Card className="border-indigo-100">
                  <CardHeader className="bg-indigo-50/40">
                    <div className="flex items-center gap-2">
                      <Lightbulb className="h-4 w-4 text-indigo-600" />
                      <h3 className="text-sm font-semibold text-slate-900">
                        Recruiting Recommendations
                      </h3>
                    </div>
                  </CardHeader>
                  <CardContent className="space-y-3 text-xs">
                    <div>
                      <p className="font-semibold text-slate-700">
                        Suggested Title
                      </p>
                      <p className="mt-0.5 text-slate-900">
                        {brief.recommendations.suggested_job_title}
                      </p>
                    </div>
                    <div>
                      <p className="font-semibold text-slate-700">
                        Target Salary Band
                      </p>
                      <p className="mt-0.5 text-slate-900">
                        {brief.recommendations.salary_band}
                      </p>
                    </div>
                    {brief.recommendations.priority_skills.length > 0 && (
                      <div>
                        <p className="font-semibold text-slate-700">
                          Priority Skills
                        </p>
                        <div className="mt-1 flex flex-wrap gap-1">
                          {brief.recommendations.priority_skills.map((s) => (
                            <Badge key={s} variant="indigo">
                              {s}
                            </Badge>
                          ))}
                        </div>
                      </div>
                    )}
                    <div>
                      <p className="font-semibold text-slate-700">
                        JD Suggestions
                      </p>
                      <ul className="mt-1 space-y-1 text-slate-600">
                        {brief.recommendations.job_description_suggestions.map(
                          (item, idx) => (
                            <li key={idx}>• {item}</li>
                          )
                        )}
                      </ul>
                    </div>
                  </CardContent>
                </Card>
              </div>
            </div>
          </div>
        )}

        {activeTab === "evidence" && (
          <Card>
            <CardHeader className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
              <div>
                <h2 className="text-base font-semibold text-slate-900">
                  Evidence Job Postings ({filteredEvidence.length})
                </h2>
                <p className="text-xs text-slate-500">
                  Every metric in this brief is computed directly from these deduplicated postings
                </p>
              </div>
              <div className="relative w-full sm:w-72">
                <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
                <input
                  type="text"
                  value={evidenceFilter}
                  onChange={(e) => setEvidenceFilter(e.target.value)}
                  placeholder="Filter by title, company, or skill..."
                  className="w-full rounded-lg border border-slate-200 py-1.5 pl-9 pr-3 text-xs focus:border-indigo-500 focus:outline-none"
                />
              </div>
            </CardHeader>
            <CardContent className="p-0">
              {filteredEvidence.length === 0 ? (
                <div className="p-8 text-center text-xs text-slate-500">
                  No evidence postings match the current filter.
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-slate-100 bg-slate-50/70 font-medium uppercase tracking-wider text-slate-500">
                        <th className="px-4 py-3">Job Title</th>
                        <th className="px-4 py-3">Company</th>
                        <th className="px-4 py-3">Location</th>
                        <th className="px-4 py-3">Salary</th>
                        <th className="px-4 py-3">Posted</th>
                        <th className="px-4 py-3">Source</th>
                        <th className="px-4 py-3 text-right">Link</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {filteredEvidence.map((p) => (
                        <tr key={p.posting_id} className="hover:bg-slate-50/60">
                          <td className="px-4 py-3 font-medium text-slate-900">
                            <div>{p.title}</div>
                            {p.extracted_skills.length > 0 && (
                              <div className="mt-1 flex flex-wrap gap-1">
                                {p.extracted_skills.slice(0, 4).map((sk) => (
                                  <span
                                    key={sk}
                                    className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] text-slate-600"
                                  >
                                    {sk}
                                  </span>
                                ))}
                              </div>
                            )}
                          </td>
                          <td className="px-4 py-3 text-slate-700">{p.company}</td>
                          <td className="px-4 py-3 text-slate-600">{p.location}</td>
                          <td className="px-4 py-3 font-mono text-slate-700">
                            {p.normalized_salary_mid
                              ? formatSalary(
                                  p.normalized_salary_mid,
                                  brief.compensation.currency
                                )
                              : "Not disclosed"}
                          </td>
                          <td className="px-4 py-3 text-slate-500">
                            {formatDateShort(p.created_at)}
                          </td>
                          <td className="px-4 py-3">
                            <Badge variant="slate">{p.source}</Badge>
                          </td>
                          <td className="px-4 py-3 text-right">
                            {p.url ? (
                              <a
                                href={p.url}
                                target="_blank"
                                rel="noreferrer"
                                className="inline-flex items-center gap-1 font-medium text-indigo-600 hover:underline"
                              >
                                View
                                <ExternalLink className="h-3 w-3" />
                              </a>
                            ) : (
                              "—"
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
        )}

        {activeTab === "run_notes" && (
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            {/* Methodology */}
            <Card>
              <CardHeader>
                <h2 className="text-base font-semibold text-slate-900">
                  Methodology & Limitations
                </h2>
              </CardHeader>
              <CardContent className="space-y-4 text-xs">
                {Object.entries(brief.methodology).map(([k, v]) => (
                  <div key={k}>
                    <p className="font-semibold capitalize text-slate-800">
                      {k.replace(/_/g, " ")}
                    </p>
                    <p className="mt-0.5 leading-relaxed text-slate-600">{v}</p>
                  </div>
                ))}
                <div className="border-t border-slate-100 pt-3">
                  <p className="font-semibold text-slate-800">
                    Disclosed Limitations
                  </p>
                  <ul className="mt-1 space-y-1 text-slate-600">
                    {brief.limitations.map((lim, i) => (
                      <li key={i}>• {lim}</li>
                    ))}
                  </ul>
                </div>
              </CardContent>
            </Card>

            {/* Run Notes & Search Attempts */}
            <Card>
              <CardHeader>
                <h2 className="text-base font-semibold text-slate-900">
                  Agent Run Notes & Audit Trail
                </h2>
              </CardHeader>
              <CardContent className="space-y-4 text-xs">
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                  <div className="rounded-lg bg-slate-50 p-3">
                    <p className="text-slate-500">Fetched</p>
                    <p className="mt-1 font-mono text-sm font-bold text-slate-900">
                      {brief.run_notes.total_fetched}
                    </p>
                  </div>
                  <div className="rounded-lg bg-slate-50 p-3">
                    <p className="text-slate-500">Unique</p>
                    <p className="mt-1 font-mono text-sm font-bold text-emerald-700">
                      {brief.run_notes.unique_postings}
                    </p>
                  </div>
                  <div className="rounded-lg bg-slate-50 p-3">
                    <p className="text-slate-500">Duplicates</p>
                    <p className="mt-1 font-mono text-sm font-bold text-amber-700">
                      {brief.run_notes.deduplication.duplicates_removed}
                    </p>
                  </div>
                  <div className="rounded-lg bg-slate-50 p-3">
                    <p className="text-slate-500">Filtered</p>
                    <p className="mt-1 font-mono text-sm font-bold text-slate-700">
                      {brief.run_notes.deduplication.irrelevant_filtered}
                    </p>
                  </div>
                </div>

                {brief.run_notes.search_attempts.length > 0 && (
                  <div className="space-y-2">
                    <p className="font-semibold text-slate-800">
                      Search Attempts ({brief.run_notes.search_attempts.length})
                    </p>
                    {brief.run_notes.search_attempts.map((sa) => (
                      <div
                        key={sa.attempt}
                        className="rounded-lg border border-slate-200 p-3"
                      >
                        <div className="flex items-center justify-between font-medium text-slate-800">
                          <span>
                            Attempt {sa.attempt + 1} · {sa.location}
                          </span>
                          <span className="font-mono text-indigo-700">
                            {sa.fetched_count} fetched → {sa.unique_after_dedup} unique
                          </span>
                        </div>
                        <p className="mt-1 text-slate-500">
                          Queries: {sa.queries.join(", ")}
                        </p>
                        <p className="mt-0.5 text-slate-600">{sa.reason}</p>
                      </div>
                    ))}
                  </div>
                )}

                {Object.keys(brief.run_notes.answers_received).length > 0 && (
                  <div>
                    <p className="font-semibold text-slate-800">
                      Clarification Answers Received
                    </p>
                    <pre className="mt-1 overflow-x-auto rounded-lg bg-slate-50 p-2.5 font-mono text-[11px] text-slate-700">
                      {JSON.stringify(brief.run_notes.answers_received, null, 2)}
                    </pre>
                  </div>
                )}

                {brief.run_notes.batch_processing_used && (
                  <div className="flex items-center gap-2 rounded-lg bg-indigo-50 px-3 py-2 text-indigo-800">
                    <CheckCircle2 className="h-4 w-4" />
                    <span>
                      Parallel LangGraph Send() batch analysis executed across{" "}
                      {brief.run_notes.batches_processed} batches (&gt;200 postings).
                    </span>
                  </div>
                )}
              </CardContent>
            </Card>
          </div>
        )}

        {activeTab === "markdown" && (
          <Card>
            <CardHeader className="flex items-center justify-between">
              <div>
                <h2 className="text-base font-semibold text-slate-900">
                  Markdown Market Brief
                </h2>
                <p className="text-xs text-slate-500">
                  Generated directly from the validated Pydantic MarketBrief schema (1:1 consistent with JSON)
                </p>
              </div>
              <Button
                variant="outline"
                size="sm"
                onClick={() => {
                  navigator.clipboard.writeText(data?.markdown_report || "");
                  setCopiedMd(true);
                  setTimeout(() => setCopiedMd(false), 2000);
                }}
              >
                {copiedMd ? <Check className="h-3.5 w-3.5 text-emerald-600" /> : <Copy className="h-3.5 w-3.5" />}
                {copiedMd ? "Copied" : "Copy Markdown"}
              </Button>
            </CardHeader>
            <CardContent>
              <pre className="max-h-[640px] overflow-auto rounded-lg border border-slate-200 bg-slate-50 p-4 font-mono text-xs leading-relaxed text-slate-800 whitespace-pre-wrap">
                {data?.markdown_report}
              </pre>
            </CardContent>
          </Card>
        )}
      </div>
    </DashboardLayout>
  );
}

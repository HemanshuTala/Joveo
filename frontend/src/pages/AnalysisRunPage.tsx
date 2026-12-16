import React, { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowRight,
  Bot,
  CheckCircle2,
  Clock,
  GitBranch,
  HelpCircle,
  Loader2,
  Send,
  SlidersHorizontal,
  Terminal,
  User,
} from "lucide-react";

import { DashboardLayout } from "@/layouts/DashboardLayout";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  Skeleton,
  StatusBadge,
} from "@/components/ui";
import { fetchAnalysisStatus, resumeAnalysis } from "@/services/api";
import type { SearchPlan } from "@/types/analysis";
import { cn } from "@/utils/format";

const PIPELINE_STAGES = [
  "Understanding request",
  "Waiting for clarification",
  "Planning search",
  "Fetching job postings",
  "Removing duplicates",
  "Analysing compensation & skills",
  "Generating report",
  "Completed",
];

export function AnalysisRunPage() {
  const { threadId = "" } = useParams<{ threadId: string }>();
  const navigate = useNavigate();

  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [extraContext, setExtraContext] = useState("");
  const [editedQueries, setEditedQueries] = useState("");
  const [editedLocation, setEditedLocation] = useState("");
  const [submitError, setSubmitError] = useState<string | null>(null);

  const { data: statusData, isLoading, isError, refetch } = useQuery({
    queryKey: ["analysis-status", threadId],
    queryFn: () => fetchAnalysisStatus(threadId),
    enabled: Boolean(threadId),
    refetchInterval: (query) => {
      const st = query.state.data?.status;
      if (st === "completed" || st === "failed" || st === "waiting_for_clarification" || st === "waiting_for_approval") {
        return false;
      }
      return 1200;
    },
  });

  useEffect(() => {
    if (statusData?.search_plan) {
      setEditedQueries((statusData.search_plan.primary_queries || []).join(", "));
      setEditedLocation(statusData.search_plan.location || "");
    }
  }, [statusData?.search_plan]);

  const resumeMutation = useMutation({
    mutationFn: (payload: Parameters<typeof resumeAnalysis>[1]) =>
      resumeAnalysis(threadId, payload),
    onSuccess: () => {
      setSubmitError(null);
      refetch();
    },
    onError: (err: unknown) => {
      const msg =
        (err as { response?: { data?: { detail?: string } } })?.response?.data
          ?.detail || "Failed to resume execution.";
      setSubmitError(msg);
    },
  });

  const handleClarificationSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitError(null);
    resumeMutation.mutate({
      answers,
      additional_context: extraContext.trim() || undefined,
    });
  };

  const handlePlanApproval = (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitError(null);
    const editedPlan: Partial<SearchPlan> = {
      primary_queries: editedQueries
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean),
      location: editedLocation.trim(),
    };
    resumeMutation.mutate({
      answers: {},
      approved: true,
      edited_search_plan: editedPlan,
    });
  };

  const currentStage = statusData?.execution_stage || "Understanding request";
  const currentStageIndex = PIPELINE_STAGES.findIndex((s) =>
    currentStage.toLowerCase().includes(s.toLowerCase().split(" ")[0])
  );

  return (
    <DashboardLayout
      currentTitle={
        statusData?.role
          ? `${statusData.role}${statusData.location ? ` · ${statusData.location}` : ""}`
          : "Agent Execution"
      }
    >
      <div className="mx-auto max-w-5xl space-y-6">
        {isLoading ? (
          <Card>
            <CardContent className="space-y-4 p-6">
              <Skeleton className="h-6 w-64" />
              <Skeleton className="h-24 w-full" />
              <Skeleton className="h-32 w-full" />
            </CardContent>
          </Card>
        ) : isError || !statusData ? (
          <Card>
            <CardContent className="p-8 text-center">
              <AlertTriangle className="mx-auto h-8 w-8 text-rose-500" />
              <h2 className="mt-3 text-base font-semibold text-slate-900">
                Analysis thread not found
              </h2>
              <p className="mt-1 text-sm text-slate-500">
                Thread <code className="font-mono">{threadId}</code> does not exist or has expired.
              </p>
              <Button className="mt-4" onClick={() => navigate("/analysis/new")}>
                Start New Analysis
              </Button>
            </CardContent>
          </Card>
        ) : (
          <>
            {/* Status Header */}
            <Card>
              <CardContent className="flex flex-col justify-between gap-4 p-5 sm:flex-row sm:items-center">
                <div className="space-y-1">
                  <div className="flex items-center gap-2.5">
                    <h1 className="text-lg font-bold text-slate-900">
                      {statusData.role || "Talent Market Research"}
                    </h1>
                    <StatusBadge status={statusData.status} />
                  </div>
                  <p className="text-xs text-slate-500">
                    Thread <span className="font-mono">{statusData.thread_id}</span> · Current Stage:{" "}
                    <span className="font-medium text-indigo-700">
                      {statusData.execution_stage}
                    </span>
                  </p>
                </div>

                {statusData.status === "completed" && (
                  <Button
                    size="md"
                    onClick={() => navigate(`/analysis/result/${threadId}`)}
                  >
                    Open Analytics Dashboard
                    <ArrowRight className="h-4 w-4" />
                  </Button>
                )}
              </CardContent>
            </Card>

            <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
              {/* Left 2 cols: Conversational Thread & HITL Controls */}
              <div className="space-y-4 lg:col-span-2">
                {/* User Message */}
                <Card>
                  <CardContent className="flex items-start gap-3 p-4">
                    <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-slate-900 text-white">
                      <User className="h-4 w-4" />
                    </div>
                    <div className="min-w-0 flex-1">
                      <p className="text-xs font-semibold text-slate-500">
                        Hiring Request
                      </p>
                      <p className="mt-1 text-sm text-slate-900">
                        {statusData.role || "Custom Hiring Request"}
                        {statusData.location ? ` in ${statusData.location}` : ""}
                      </p>
                    </div>
                  </CardContent>
                </Card>

                {/* Agent Progress Bubble */}
                <Card>
                  <CardContent className="flex items-start gap-3 p-4">
                    <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-indigo-600 text-white">
                      <Bot className="h-4 w-4" />
                    </div>
                    <div className="min-w-0 flex-1 space-y-2">
                      <div className="flex items-center justify-between">
                        <p className="text-xs font-semibold text-indigo-700">
                          Talent Market Scout Agent
                        </p>
                        {statusData.status === "running" && (
                          <span className="inline-flex items-center gap-1.5 text-xs text-indigo-600">
                            <Loader2 className="h-3.5 w-3.5 animate-spin" />
                            {statusData.execution_stage}
                          </span>
                        )}
                      </div>

                      {statusData.search_plan && (
                        <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs">
                          <p className="font-semibold text-slate-800">
                            Generated Search Plan
                          </p>
                          <p className="mt-1 text-slate-600">
                            {statusData.search_plan.rationale}
                          </p>
                          <div className="mt-2 flex flex-wrap gap-1.5">
                            {statusData.search_plan.primary_queries.map((q) => (
                              <Badge key={q} variant="indigo">
                                Query: {q}
                              </Badge>
                            ))}
                            {statusData.search_plan.location && (
                              <Badge variant="slate">
                                Location: {statusData.search_plan.location}
                              </Badge>
                            )}
                          </div>
                        </div>
                      )}

                      {statusData.warnings.length > 0 && (
                        <div className="space-y-1.5">
                          {statusData.warnings.map((w, i) => (
                            <div
                              key={i}
                              className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800"
                            >
                              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                              <span>{w}</span>
                            </div>
                          ))}
                        </div>
                      )}

                      {statusData.errors.length > 0 && (
                        <div className="space-y-1.5">
                          {statusData.errors.map((err, i) => (
                            <div
                              key={i}
                              className="flex items-start gap-2 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700"
                            >
                              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                              <span>{err}</span>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  </CardContent>
                </Card>

                {/* HITL: Clarification Questions Card */}
                {statusData.status === "waiting_for_clarification" &&
                  statusData.clarification_questions.length > 0 && (
                    <Card className="border-amber-300 ring-2 ring-amber-100">
                      <CardHeader className="bg-amber-50/60">
                        <div className="flex items-center gap-2">
                          <HelpCircle className="h-4 w-4 text-amber-700" />
                          <h2 className="text-sm font-semibold text-slate-900">
                            Clarification Required to Target Search
                          </h2>
                        </div>
                        <p className="mt-0.5 text-xs text-slate-600">
                          Execution paused via LangGraph <code className="font-mono">interrupt()</code>. Answer below to resume on thread{" "}
                          <code className="font-mono">{threadId}</code>.
                        </p>
                      </CardHeader>
                      <CardContent>
                        <form
                          onSubmit={handleClarificationSubmit}
                          className="space-y-4"
                        >
                          {submitError && (
                            <p className="rounded-md bg-rose-50 p-2.5 text-xs text-rose-700">
                              {submitError}
                            </p>
                          )}

                          {statusData.clarification_questions.map((q) => (
                            <div key={q.id} className="space-y-2">
                              <label className="block text-sm font-medium text-slate-800">
                                {q.question}
                                {q.required && (
                                  <span className="ml-1 text-rose-500">*</span>
                                )}
                              </label>
                              {q.options && q.options.length > 0 && (
                                <div className="flex flex-wrap gap-1.5">
                                  {q.options.map((opt) => (
                                    <button
                                      key={opt}
                                      type="button"
                                      onClick={() =>
                                        setAnswers((prev) => ({
                                          ...prev,
                                          [q.id]: opt,
                                        }))
                                      }
                                      className={cn(
                                        "rounded-full border px-3 py-1 text-xs font-medium cursor-pointer transition-colors",
                                        answers[q.id] === opt
                                          ? "border-indigo-600 bg-indigo-600 text-white"
                                          : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                                      )}
                                    >
                                      {opt}
                                    </button>
                                  ))}
                                </div>
                              )}
                              <input
                                type="text"
                                value={answers[q.id] || ""}
                                onChange={(e) =>
                                  setAnswers((prev) => ({
                                    ...prev,
                                    [q.id]: e.target.value,
                                  }))
                                }
                                placeholder={q.placeholder || "Type your answer..."}
                                className="w-full rounded-lg border border-slate-200 px-3.5 py-2 text-sm focus:border-indigo-500 focus:outline-none"
                              />
                            </div>
                          ))}

                          <div>
                            <label className="block text-xs font-medium text-slate-600">
                              Additional Context (Optional)
                            </label>
                            <input
                              type="text"
                              value={extraContext}
                              onChange={(e) => setExtraContext(e.target.value)}
                              placeholder="Any extra skills, work mode, or constraints..."
                              className="mt-1 w-full rounded-lg border border-slate-200 px-3.5 py-2 text-sm focus:border-indigo-500 focus:outline-none"
                            />
                          </div>

                          <div className="flex justify-end">
                            <Button
                              type="submit"
                              disabled={resumeMutation.isPending}
                            >
                              <Send className="h-3.5 w-3.5" />
                              {resumeMutation.isPending
                                ? "Resuming Agent..."
                                : "Submit Answers & Resume"}
                            </Button>
                          </div>
                        </form>
                      </CardContent>
                    </Card>
                  )}

                {/* HITL: Optional Plan Approval Card */}
                {statusData.status === "waiting_for_approval" &&
                  statusData.search_plan && (
                    <Card className="border-indigo-300 ring-2 ring-indigo-100">
                      <CardHeader className="bg-indigo-50/50">
                        <div className="flex items-center gap-2">
                          <SlidersHorizontal className="h-4 w-4 text-indigo-700" />
                          <h2 className="text-sm font-semibold text-slate-900">
                            Review & Approve Search Plan
                          </h2>
                        </div>
                      </CardHeader>
                      <CardContent>
                        <form onSubmit={handlePlanApproval} className="space-y-4">
                          <div>
                            <label className="block text-xs font-medium text-slate-700">
                              Search Queries (comma-separated)
                            </label>
                            <input
                              type="text"
                              value={editedQueries}
                              onChange={(e) => setEditedQueries(e.target.value)}
                              className="mt-1 w-full rounded-lg border border-slate-200 px-3.5 py-2 text-sm focus:border-indigo-500 focus:outline-none"
                            />
                          </div>
                          <div>
                            <label className="block text-xs font-medium text-slate-700">
                              Target Location
                            </label>
                            <input
                              type="text"
                              value={editedLocation}
                              onChange={(e) => setEditedLocation(e.target.value)}
                              className="mt-1 w-full rounded-lg border border-slate-200 px-3.5 py-2 text-sm focus:border-indigo-500 focus:outline-none"
                            />
                          </div>
                          <div className="flex justify-end">
                            <Button
                              type="submit"
                              disabled={resumeMutation.isPending}
                            >
                              {resumeMutation.isPending
                                ? "Approving..."
                                : "Approve & Fetch Postings"}
                            </Button>
                          </div>
                        </form>
                      </CardContent>
                    </Card>
                  )}

                {/* Completion Banner */}
                {statusData.status === "completed" && (
                  <Card className="border-emerald-200 bg-emerald-50/40">
                    <CardContent className="flex flex-col justify-between gap-4 p-5 sm:flex-row sm:items-center">
                      <div className="flex items-center gap-3">
                        <CheckCircle2 className="h-6 w-6 text-emerald-600" />
                        <div>
                          <p className="text-sm font-semibold text-slate-900">
                            Market Intelligence Brief Ready
                          </p>
                          <p className="text-xs text-slate-600">
                            All postings deduplicated, normalized, and validated against Pydantic schemas.
                          </p>
                        </div>
                      </div>
                      <Button
                        onClick={() => navigate(`/analysis/result/${threadId}`)}
                      >
                        View Market Brief
                        <ArrowRight className="h-4 w-4" />
                      </Button>
                    </CardContent>
                  </Card>
                )}
              </div>

              {/* Right Column: Live Pipeline Stepper & Trace Log */}
              <div className="space-y-4">
                <Card>
                  <CardHeader>
                    <h3 className="text-sm font-semibold text-slate-900">
                      LangGraph Execution Stages
                    </h3>
                  </CardHeader>
                  <CardContent className="space-y-2.5 p-4">
                    {PIPELINE_STAGES.map((stage, idx) => {
                      const isDone =
                        statusData.status === "completed" ||
                        (currentStageIndex > idx && currentStageIndex !== -1);
                      const isCurrent =
                        statusData.status !== "completed" &&
                        currentStageIndex === idx;
                      return (
                        <div
                          key={stage}
                          className="flex items-center gap-2.5 text-xs"
                        >
                          {isDone ? (
                            <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
                          ) : isCurrent ? (
                            statusData.status === "waiting_for_clarification" ||
                            statusData.status === "waiting_for_approval" ? (
                              <Clock className="h-4 w-4 shrink-0 text-amber-500" />
                            ) : (
                              <Loader2 className="h-4 w-4 shrink-0 animate-spin text-indigo-600" />
                            )
                          ) : (
                            <span className="h-4 w-4 shrink-0 rounded-full border border-slate-200 bg-slate-50" />
                          )}
                          <span
                            className={cn(
                              isDone
                                ? "font-medium text-slate-800"
                                : isCurrent
                                  ? "font-semibold text-indigo-700"
                                  : "text-slate-400"
                            )}
                          >
                            {stage}
                          </span>
                        </div>
                      );
                    })}
                  </CardContent>
                </Card>

                <Card>
                  <CardHeader className="flex items-center gap-2">
                    <GitBranch className="h-4 w-4 text-indigo-600" />
                    <h3 className="text-sm font-semibold text-slate-900">
                      LangGraph Conditional Routing
                    </h3>
                  </CardHeader>
                  <CardContent className="space-y-2 p-4 text-xs">
                    {(() => {
                      const notesText = statusData.progress_notes.join("\n").toLowerCase();
                      const hitClarify =
                        statusData.status === "waiting_for_clarification" ||
                        notesText.includes("requires clarification") ||
                        notesText.includes("clarification round");
                      const hitBroaden = notesText.includes("broadening search");
                      const hitBatch = notesText.includes("parallel analysis batches");
                      return (
                        <div className="space-y-2">
                          <div className="flex items-center justify-between rounded-md bg-slate-50 px-2.5 py-1.5">
                            <span className="text-slate-600">Clarity Decision</span>
                            <Badge variant={hitClarify ? "amber" : "emerald"}>
                              {hitClarify ? "interrupt() → clarify" : "Clear → plan_search"}
                            </Badge>
                          </div>
                          <div className="flex items-center justify-between rounded-md bg-slate-50 px-2.5 py-1.5">
                            <span className="text-slate-600">Broadening Loop</span>
                            <Badge variant={hitBroaden ? "indigo" : "slate"}>
                              {hitBroaden ? "broaden_search active" : "0 retries needed"}
                            </Badge>
                          </div>
                          <div className="flex items-center justify-between rounded-md bg-slate-50 px-2.5 py-1.5">
                            <span className="text-slate-600">Analysis Mode</span>
                            <Badge variant={hitBatch ? "indigo" : "slate"}>
                              {hitBatch ? "Send() Parallel Batches" : "Standard Single-Pass"}
                            </Badge>
                          </div>
                        </div>
                      );
                    })()}
                  </CardContent>
                </Card>

                <Card>
                  <CardHeader className="flex items-center gap-2">
                    <Terminal className="h-4 w-4 text-slate-500" />
                    <h3 className="text-sm font-semibold text-slate-900">
                      Execution Trace
                    </h3>
                  </CardHeader>
                  <CardContent className="max-h-72 space-y-2 overflow-y-auto p-4 font-mono text-[11px] text-slate-600">
                    {statusData.progress_notes.length === 0 ? (
                      <p className="text-slate-400">Waiting for node updates...</p>
                    ) : (
                      statusData.progress_notes.map((note, i) => (
                        <div
                          key={i}
                          className="border-l-2 border-indigo-200 pl-2.5 leading-relaxed"
                        >
                          {note}
                        </div>
                      ))
                    )}
                  </CardContent>
                </Card>
              </div>
            </div>
          </>
        )}
      </div>
    </DashboardLayout>
  );
}

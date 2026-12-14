import { useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bookmark, BookmarkCheck, FileText, Trash2 } from "lucide-react";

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
import { deleteAnalysis, fetchHistory, toggleSaveReport } from "@/services/api";
import { formatDateShort, formatSalary } from "@/utils/format";

export function HistoryPage({ savedOnly = false }: { savedOnly?: boolean }) {
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const { data, isLoading } = useQuery({
    queryKey: ["history", savedOnly],
    queryFn: () => fetchHistory(savedOnly),
  });

  const saveMutation = useMutation({
    mutationFn: ({ id, saved }: { id: string; saved: boolean }) =>
      toggleSaveReport(id, saved),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["history"] });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: deleteAnalysis,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["history"] });
      queryClient.invalidateQueries({ queryKey: ["overview"] });
    },
  });

  return (
    <DashboardLayout>
      <div className="space-y-6">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-slate-900">
              {savedOnly ? "Saved Reports" : "Analysis History"}
            </h1>
            <p className="mt-1 text-sm text-slate-600">
              {savedOnly
                ? "Bookmarked talent market briefs ready for stakeholder sharing."
                : "All persisted Talent Market Scout workflows and completed briefs."}
            </p>
          </div>
          <Button onClick={() => navigate("/analysis/new")}>
            New Market Analysis
          </Button>
        </div>

        <Card>
          <CardHeader>
            <h2 className="text-sm font-semibold text-slate-900">
              {data ? `${data.length} record(s)` : "Loading..."}
            </h2>
          </CardHeader>
          <CardContent className="p-0">
            {isLoading ? (
              <div className="space-y-3 p-5">
                <Skeleton className="h-10 w-full" />
                <Skeleton className="h-10 w-full" />
              </div>
            ) : !data || data.length === 0 ? (
              <div className="flex flex-col items-center justify-center p-12 text-center">
                <FileText className="h-8 w-8 text-slate-300" />
                <p className="mt-3 text-sm font-medium text-slate-900">
                  {savedOnly ? "No saved reports yet" : "No analysis runs recorded"}
                </p>
                <p className="mt-1 text-xs text-slate-500">
                  {savedOnly
                    ? "Bookmark a completed market brief to pin it here."
                    : "Start a new market research request to see execution history."}
                </p>
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead>
                    <tr className="border-b border-slate-100 bg-slate-50/70 text-xs font-medium uppercase tracking-wider text-slate-500">
                      <th className="px-5 py-3">Role</th>
                      <th className="px-5 py-3">Location</th>
                      <th className="px-5 py-3">Postings</th>
                      <th className="px-5 py-3">Median Salary</th>
                      <th className="px-5 py-3">Outlook</th>
                      <th className="px-5 py-3">Status</th>
                      <th className="px-5 py-3">Date</th>
                      <th className="px-5 py-3 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {data.map((item) => (
                      <tr key={item.thread_id} className="hover:bg-slate-50/70">
                        <td className="px-5 py-3.5 font-medium text-slate-900">
                          {item.role}
                        </td>
                        <td className="px-5 py-3.5 text-slate-600">
                          {item.location || "Unspecified"}
                        </td>
                        <td className="px-5 py-3.5 font-mono text-xs">
                          {item.postings_count}
                        </td>
                        <td className="px-5 py-3.5 font-mono text-xs text-slate-700">
                          {item.median_salary != null
                            ? formatSalary(item.median_salary, item.currency || "INR")
                            : "—"}
                        </td>
                        <td className="px-5 py-3.5">
                          <OutlookBadge outlook={item.hiring_outlook} />
                        </td>
                        <td className="px-5 py-3.5">
                          <StatusBadge status={item.status} />
                        </td>
                        <td className="px-5 py-3.5 text-xs text-slate-500">
                          {formatDateShort(item.created_at)}
                        </td>
                        <td className="px-5 py-3.5 text-right">
                          <div className="inline-flex items-center gap-1.5">
                            <Button
                              variant="outline"
                              size="sm"
                              onClick={() =>
                                navigate(
                                  item.status === "completed"
                                    ? `/analysis/result/${item.thread_id}`
                                    : `/analysis/run/${item.thread_id}`
                                )
                              }
                            >
                              {item.status === "completed" ? "Report" : "Open"}
                            </Button>
                            <button
                              type="button"
                              onClick={() =>
                                saveMutation.mutate({
                                  id: item.thread_id,
                                  saved: !item.is_saved,
                                })
                              }
                              className="rounded-md p-1.5 text-slate-400 hover:bg-slate-100 hover:text-indigo-600 cursor-pointer"
                              title={item.is_saved ? "Unsave" : "Save report"}
                            >
                              {item.is_saved ? (
                                <BookmarkCheck className="h-4 w-4 text-indigo-600" />
                              ) : (
                                <Bookmark className="h-4 w-4" />
                              )}
                            </button>
                            <button
                              type="button"
                              onClick={() => deleteMutation.mutate(item.thread_id)}
                              className="rounded-md p-1.5 text-slate-400 hover:bg-rose-50 hover:text-rose-600 cursor-pointer"
                              title="Delete"
                            >
                              <Trash2 className="h-4 w-4" />
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </DashboardLayout>
  );
}

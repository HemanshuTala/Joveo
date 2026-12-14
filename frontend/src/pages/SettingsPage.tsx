import React, { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Save } from "lucide-react";

import { DashboardLayout } from "@/layouts/DashboardLayout";
import { Button, Card, CardContent, CardHeader } from "@/components/ui";
import { fetchPreferences, updatePreferences } from "@/services/api";

export function SettingsPage() {
  const queryClient = useQueryClient();
  const { data } = useQuery({
    queryKey: ["preferences"],
    queryFn: fetchPreferences,
  });

  const [currency, setCurrency] = useState("INR");
  const [country, setCountry] = useState("in");
  const [workMode, setWorkMode] = useState("");
  const [requireApproval, setRequireApproval] = useState(false);
  const [savedBanner, setSavedBanner] = useState(false);

  useEffect(() => {
    if (data) {
      setCurrency(data.default_currency || "INR");
      setCountry(data.default_country || "in");
      setWorkMode(data.default_work_mode || "");
      setRequireApproval(Boolean(data.require_plan_approval));
    }
  }, [data]);

  const mutation = useMutation({
    mutationFn: updatePreferences,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["preferences"] });
      setSavedBanner(true);
      setTimeout(() => setSavedBanner(false), 3000);
    },
  });

  const handleSave = (e: React.FormEvent) => {
    e.preventDefault();
    mutation.mutate({
      default_currency: currency,
      default_country: country,
      default_work_mode: workMode,
      require_plan_approval: requireApproval,
    });
  };

  return (
    <DashboardLayout>
      <div className="mx-auto max-w-3xl space-y-6">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Workspace Preferences
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Long-term defaults remembered across separate Talent Market Scout runs (persisted in SQLAlchemy & LangGraph Store).
          </p>
        </div>

        <form onSubmit={handleSave}>
          <Card>
            <CardHeader>
              <h2 className="text-sm font-semibold text-slate-900">
                Agent & Normalization Defaults
              </h2>
            </CardHeader>
            <CardContent className="space-y-5">
              {savedBanner && (
                <div className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs font-medium text-emerald-700">
                  <CheckCircle2 className="h-4 w-4" />
                  Preferences saved and synced to LangGraph long-term memory.
                </div>
              )}

              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <div>
                  <label className="block text-xs font-medium text-slate-700">
                    Default Currency
                  </label>
                  <select
                    value={currency}
                    onChange={(e) => setCurrency(e.target.value)}
                    className="mt-1.5 w-full rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-sm focus:border-indigo-500 focus:outline-none"
                  >
                    <option value="INR">INR</option>
                    <option value="USD">USD</option>
                    <option value="GBP">GBP</option>
                    <option value="EUR">EUR</option>
                    <option value="CAD">CAD</option>
                    <option value="AUD">AUD</option>
                    <option value="SGD">SGD</option>
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-medium text-slate-700">
                    Default Adzuna Country
                  </label>
                  <select
                    value={country}
                    onChange={(e) => setCountry(e.target.value)}
                    className="mt-1.5 w-full rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-sm focus:border-indigo-500 focus:outline-none"
                  >
                    <option value="in">India (in)</option>
                    <option value="us">United States (us)</option>
                    <option value="gb">United Kingdom (gb)</option>
                    <option value="ca">Canada (ca)</option>
                    <option value="au">Australia (au)</option>
                    <option value="sg">Singapore (sg)</option>
                    <option value="de">Germany (de)</option>
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-medium text-slate-700">
                    Default Work Mode
                  </label>
                  <select
                    value={workMode}
                    onChange={(e) => setWorkMode(e.target.value)}
                    className="mt-1.5 w-full rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-sm focus:border-indigo-500 focus:outline-none"
                  >
                    <option value="">No preference</option>
                    <option value="Remote">Remote</option>
                    <option value="Hybrid">Hybrid</option>
                    <option value="On-site">On-site</option>
                  </select>
                </div>
              </div>

              <label className="flex items-center gap-2.5 text-xs text-slate-700 cursor-pointer">
                <input
                  type="checkbox"
                  checked={requireApproval}
                  onChange={(e) => setRequireApproval(e.target.checked)}
                  className="h-4 w-4 rounded border-slate-300 text-indigo-600"
                />
                Always pause for search plan approval before fetching job postings
              </label>

              <div className="flex justify-end border-t border-slate-100 pt-4">
                <Button type="submit" disabled={mutation.isPending}>
                  <Save className="h-4 w-4" />
                  {mutation.isPending ? "Saving..." : "Save Preferences"}
                </Button>
              </div>
            </CardContent>
          </Card>
        </form>
      </div>
    </DashboardLayout>
  );
}

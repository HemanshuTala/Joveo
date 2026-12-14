import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import {
  AlertCircle,
  ArrowRight,
  CheckSquare,
  Compass,
  Sparkles,
} from "lucide-react";

import { DashboardLayout } from "@/layouts/DashboardLayout";
import { Button, Card, CardContent, CardHeader } from "@/components/ui";
import { fetchPreferences, startAnalysis } from "@/services/api";
import type { AnalysisStartPayload } from "@/types/analysis";

const PRESET_EXAMPLES = [
  {
    label: "Clear Request: Senior React · Bangalore",
    data: {
      prompt: "",
      job_title: "Senior React Developer",
      location: "Bangalore, India",
      experience_level: "Senior",
      min_experience: "3",
      max_experience: "5",
      employment_type: "Full-time",
      work_mode: "Hybrid",
      currency: "INR",
      salary_period: "annual",
      salary_preference: "25-40 LPA",
      additional_requirements: "React, TypeScript, Next.js, Node.js",
    },
  },
  {
    label: "Ambiguous Request (Triggers HITL Clarification)",
    data: {
      prompt: "We need to hire a senior developer soon for our product team.",
      job_title: "",
      location: "",
      experience_level: "",
      min_experience: "",
      max_experience: "",
      employment_type: "Full-time",
      work_mode: "",
      currency: "",
      salary_period: "annual",
      salary_preference: "",
      additional_requirements: "",
    },
  },
  {
    label: "Python AI/ML Engineer · London",
    data: {
      prompt: "",
      job_title: "Python Machine Learning Engineer",
      location: "London, UK",
      experience_level: "Senior",
      min_experience: "4",
      max_experience: "7",
      employment_type: "Full-time",
      work_mode: "Hybrid",
      currency: "GBP",
      salary_period: "annual",
      salary_preference: "",
      additional_requirements: "Python, PyTorch, LLMs, AWS, Docker",
    },
  },
];

export function NewAnalysisPage() {
  const navigate = useNavigate();
  const { data: prefs } = useQuery({
    queryKey: ["preferences"],
    queryFn: fetchPreferences,
  });

  const [prompt, setPrompt] = useState("");
  const [jobTitle, setJobTitle] = useState("");
  const [location, setLocation] = useState("");
  const [experienceLevel, setExperienceLevel] = useState("");
  const [minExp, setMinExp] = useState("");
  const [maxExp, setMaxExp] = useState("");
  const [employmentType, setEmploymentType] = useState("Full-time");
  const [workMode, setWorkMode] = useState("");
  const [currency, setCurrency] = useState("INR");
  const [salaryPeriod, setSalaryPeriod] = useState("annual");
  const [salaryPref, setSalaryPref] = useState("");
  const [additionalReq, setAdditionalReq] = useState("");
  const [requireApproval, setRequireApproval] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  useEffect(() => {
    if (prefs) {
      if (prefs.default_currency) setCurrency(prefs.default_currency);
      if (prefs.default_work_mode) setWorkMode(prefs.default_work_mode);
      setRequireApproval(Boolean(prefs.require_plan_approval));
    }
  }, [prefs]);

  const mutation = useMutation({
    mutationFn: startAnalysis,
    onSuccess: (res) => {
      navigate(`/analysis/run/${res.thread_id}`);
    },
    onError: (err: unknown) => {
      const msg =
        (err as { response?: { data?: { detail?: string } } })?.response?.data
          ?.detail || "Failed to start analysis. Check backend connectivity.";
      setFormError(msg);
    },
  });

  const applyPreset = (preset: (typeof PRESET_EXAMPLES)[number]) => {
    const d = preset.data;
    setPrompt(d.prompt);
    setJobTitle(d.job_title);
    setLocation(d.location);
    setExperienceLevel(d.experience_level);
    setMinExp(d.min_experience);
    setMaxExp(d.max_experience);
    setEmploymentType(d.employment_type);
    setWorkMode(d.work_mode);
    setCurrency(d.currency || "INR");
    setSalaryPeriod(d.salary_period || "annual");
    setSalaryPref(d.salary_preference);
    setAdditionalReq(d.additional_requirements);
    setFormError(null);
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setFormError(null);

    if (!prompt.trim() && !jobTitle.trim()) {
      setFormError("Please enter a Job Title or a natural-language hiring request.");
      return;
    }

    const minNum = minExp ? Number(minExp) : undefined;
    const maxNum = maxExp ? Number(maxExp) : undefined;
    if (minNum !== undefined && maxNum !== undefined && minNum > maxNum) {
      setFormError("Minimum experience cannot exceed maximum experience.");
      return;
    }

    const payload: AnalysisStartPayload = {
      prompt: prompt.trim() || undefined,
      job_title: jobTitle.trim() || undefined,
      location: location.trim() || undefined,
      experience_level: experienceLevel || undefined,
      min_experience: minNum,
      max_experience: maxNum,
      employment_type: employmentType || undefined,
      work_mode: workMode || undefined,
      currency: currency || undefined,
      salary_period: salaryPeriod || "annual",
      salary_preference: salaryPref.trim() || undefined,
      additional_requirements: additionalReq.trim() || undefined,
      require_plan_approval: requireApproval,
    };

    mutation.mutate(payload);
  };

  return (
    <DashboardLayout>
      <div className="mx-auto max-w-4xl space-y-6">
        {/* Header & Presets */}
        <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-slate-900">
              New Market Analysis
            </h1>
            <p className="mt-1 text-sm text-slate-600">
              Specify your target role and market criteria, or enter a quick hiring brief for the AI agent to evaluate.
            </p>
          </div>
        </div>

        {/* Example Presets */}
        <div className="flex flex-wrap items-center gap-2">
          <span className="inline-flex items-center gap-1 text-xs font-medium text-slate-500">
            <Sparkles className="h-3.5 w-3.5 text-indigo-600" />
            Load example:
          </span>
          {PRESET_EXAMPLES.map((ex) => (
            <button
              key={ex.label}
              type="button"
              onClick={() => applyPreset(ex)}
              className="rounded-full border border-slate-200 bg-white px-3 py-1 text-xs font-medium text-slate-700 hover:border-indigo-300 hover:bg-indigo-50 hover:text-indigo-700 cursor-pointer transition-colors"
            >
              {ex.label}
            </button>
          ))}
        </div>

        <form onSubmit={handleSubmit}>
          <Card>
            <CardHeader>
              <div className="flex items-center gap-2">
                <Compass className="h-4 w-4 text-indigo-600" />
                <h2 className="text-base font-semibold text-slate-900">
                  Hiring Request Parameters
                </h2>
              </div>
            </CardHeader>

            <CardContent className="space-y-6">
              {formError && (
                <div className="flex items-start gap-2.5 rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
                  <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                  <span>{formError}</span>
                </div>
              )}

              {/* Free-text prompt */}
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-600">
                  Natural Language Hiring Request (Optional)
                </label>
                <textarea
                  rows={2}
                  value={prompt}
                  onChange={(e) => setPrompt(e.target.value)}
                  placeholder='e.g. "Find Senior React Developers in Bangalore with 3–5 years of experience."'
                  className="mt-1.5 w-full rounded-lg border border-slate-200 bg-slate-50/50 px-3.5 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 focus:border-indigo-500 focus:bg-white focus:outline-none"
                />
                <p className="mt-1 text-xs text-slate-500">
                  Leave structured fields blank below if you want the agent to parse your prompt and ask clarifying questions if anything is ambiguous.
                </p>
              </div>

              <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
                <div>
                  <label className="block text-xs font-medium text-slate-700">
                    Job Title <span className="text-rose-500">*</span>
                  </label>
                  <input
                    type="text"
                    value={jobTitle}
                    onChange={(e) => setJobTitle(e.target.value)}
                    placeholder="e.g., Senior React Developer"
                    className="mt-1.5 w-full rounded-lg border border-slate-200 px-3.5 py-2 text-sm focus:border-indigo-500 focus:outline-none"
                  />
                </div>

                <div>
                  <label className="block text-xs font-medium text-slate-700">
                    Location <span className="text-rose-500">*</span>
                  </label>
                  <input
                    type="text"
                    value={location}
                    onChange={(e) => setLocation(e.target.value)}
                    placeholder="e.g., Bangalore, India"
                    className="mt-1.5 w-full rounded-lg border border-slate-200 px-3.5 py-2 text-sm focus:border-indigo-500 focus:outline-none"
                  />
                </div>

                <div>
                  <label className="block text-xs font-medium text-slate-700">
                    Experience Level
                  </label>
                  <select
                    value={experienceLevel}
                    onChange={(e) => setExperienceLevel(e.target.value)}
                    className="mt-1.5 w-full rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-sm focus:border-indigo-500 focus:outline-none"
                  >
                    <option value="">Select level (optional)</option>
                    <option value="Entry">Entry / Junior</option>
                    <option value="Mid-level">Mid-level</option>
                    <option value="Senior">Senior</option>
                    <option value="Lead">Lead</option>
                    <option value="Staff">Staff / Principal</option>
                  </select>
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs font-medium text-slate-700">
                      Min Experience (yrs)
                    </label>
                    <input
                      type="number"
                      min={0}
                      max={40}
                      value={minExp}
                      onChange={(e) => setMinExp(e.target.value)}
                      placeholder="3"
                      className="mt-1.5 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-slate-700">
                      Max Experience (yrs)
                    </label>
                    <input
                      type="number"
                      min={0}
                      max={40}
                      value={maxExp}
                      onChange={(e) => setMaxExp(e.target.value)}
                      placeholder="5"
                      className="mt-1.5 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
                    />
                  </div>
                </div>

                <div>
                  <label className="block text-xs font-medium text-slate-700">
                    Employment Type
                  </label>
                  <select
                    value={employmentType}
                    onChange={(e) => setEmploymentType(e.target.value)}
                    className="mt-1.5 w-full rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-sm focus:border-indigo-500 focus:outline-none"
                  >
                    <option value="Full-time">Full-time</option>
                    <option value="Contract">Contract</option>
                    <option value="Part-time">Part-time</option>
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-medium text-slate-700">
                    Work Mode
                  </label>
                  <select
                    value={workMode}
                    onChange={(e) => setWorkMode(e.target.value)}
                    className="mt-1.5 w-full rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-sm focus:border-indigo-500 focus:outline-none"
                  >
                    <option value="">Any / Flexible</option>
                    <option value="Remote">Remote</option>
                    <option value="Hybrid">Hybrid</option>
                    <option value="On-site">On-site</option>
                  </select>
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs font-medium text-slate-700">
                      Currency
                    </label>
                    <select
                      value={currency}
                      onChange={(e) => setCurrency(e.target.value)}
                      className="mt-1.5 w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
                    >
                      <option value="INR">INR (₹)</option>
                      <option value="USD">USD ($)</option>
                      <option value="GBP">GBP (£)</option>
                      <option value="EUR">EUR (€)</option>
                      <option value="CAD">CAD ($)</option>
                      <option value="AUD">AUD ($)</option>
                      <option value="SGD">SGD ($)</option>
                    </select>
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-slate-700">
                      Compensation Period
                    </label>
                    <select
                      value={salaryPeriod}
                      onChange={(e) => setSalaryPeriod(e.target.value)}
                      className="mt-1.5 w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
                    >
                      <option value="annual">Annual</option>
                      <option value="monthly">Monthly</option>
                      <option value="daily">Daily</option>
                      <option value="hourly">Hourly</option>
                    </select>
                  </div>
                </div>

                <div>
                  <label className="block text-xs font-medium text-slate-700">
                    Target Salary Preference (Optional)
                  </label>
                  <input
                    type="text"
                    value={salaryPref}
                    onChange={(e) => setSalaryPref(e.target.value)}
                    placeholder="e.g., 25–40 LPA or $140k–$170k"
                    className="mt-1.5 w-full rounded-lg border border-slate-200 px-3.5 py-2 text-sm focus:border-indigo-500 focus:outline-none"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-700">
                  Additional Requirements & Core Skills
                </label>
                <textarea
                  rows={2}
                  value={additionalReq}
                  onChange={(e) => setAdditionalReq(e.target.value)}
                  placeholder="e.g., React, TypeScript, Next.js, Node.js"
                  className="mt-1.5 w-full rounded-lg border border-slate-200 px-3.5 py-2 text-sm focus:border-indigo-500 focus:outline-none"
                />
              </div>

              <label className="flex items-center gap-2.5 rounded-lg border border-slate-200 bg-slate-50 px-4 py-3 text-xs text-slate-700 cursor-pointer">
                <input
                  type="checkbox"
                  checked={requireApproval}
                  onChange={(e) => setRequireApproval(e.target.checked)}
                  className="h-4 w-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
                />
                <CheckSquare className="h-4 w-4 text-indigo-600" />
                <span>
                  Pause for search plan review & editing before fetching live job postings (Human-in-the-Loop approval)
                </span>
              </label>

              <div className="flex items-center justify-end gap-3 border-t border-slate-100 pt-4">
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => navigate("/")}
                >
                  Cancel
                </Button>
                <Button
                  type="submit"
                  size="lg"
                  disabled={mutation.isPending}
                >
                  {mutation.isPending ? "Starting Agent..." : "Start Market Research"}
                  <ArrowRight className="h-4 w-4" />
                </Button>
              </div>
            </CardContent>
          </Card>
        </form>
      </div>
    </DashboardLayout>
  );
}

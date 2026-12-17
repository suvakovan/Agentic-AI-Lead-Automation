import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { KeyRound } from "lucide-react";
import { api } from "../api/endpoints";
import { getStaffRole, getStaffToken, setStaffToken } from "../api/client";
import { LoadingSkeleton, PageHeader } from "../components/States";

export function Settings() {
  const qc = useQueryClient();
  const [token, setToken] = useState(getStaffToken());
  const [role, setRole] = useState(getStaffRole());
  const [saved, setSaved] = useState(false);

  const { data: runtime, isLoading } = useQuery({ queryKey: ["runtime"], queryFn: api.runtimeSettings });
  const { data: health } = useQuery({ queryKey: ["health"], queryFn: api.health });

  const saveAuth = (e: React.FormEvent) => {
    e.preventDefault();
    setStaffToken(token, role);
    setSaved(true);
    qc.invalidateQueries();
    setTimeout(() => setSaved(false), 2000);
  };

  if (isLoading) return <LoadingSkeleton rows={6} />;

  return (
    <div className="space-y-6">
      <PageHeader title="Settings" subtitle="Staff session authentication and read-only backend runtime configuration." />

      {runtime?.app_env === "demo" ? (
        <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <div>
            <h2 className="font-semibold">Demo staff session</h2>
            <p className="mt-1 text-sm text-slate-500">Use synthetic contacts. Messages and calendar bookings are simulated.</p>
          </div>
          <form method="post" action="/session/logout">
            <button className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white" type="submit">Sign out</button>
          </form>
        </div>
      ) : (
      <form onSubmit={saveAuth} className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
        <div className="mb-3 flex items-center justify-between">
          <div className="flex items-center gap-2 text-sm font-semibold">
            <KeyRound className="h-4 w-4 text-indigo-600" /> Staff Reviewer Access (Session)
          </div>
          <span className={`rounded-md px-2 py-0.5 text-[11px] font-medium ${token.trim() ? "bg-emerald-50 text-emerald-700" : "bg-amber-50 text-amber-700"}`}>
            {token.trim() ? "Token saved in browser" : "No token set in browser"}
          </span>
        </div>
        <p className="mb-3 text-xs text-slate-500">
          Enter the local <code>WORKFLOW_REVIEWER_TOKEN</code> to unlock protected staff endpoints (Human Review, Evaluation, Meetings, Conversations). Stored in browser localStorage only.
        </p>
        <div className="flex flex-wrap gap-2 text-xs">
          <input
            type="password"
            value={token}
            onChange={(e) => setToken(e.target.value)}
            placeholder="Bearer token..."
            className="h-9 flex-1 min-w-60 rounded-lg border border-slate-200 px-3 dark:border-slate-700 dark:bg-slate-800"
          />
          <select value={role} onChange={(e) => setRole(e.target.value)} className="h-9 rounded-lg border border-slate-200 px-3 dark:border-slate-700 dark:bg-slate-800">
            <option value="ADMIN">ADMIN</option>
            <option value="SALES_MANAGER">SALES_MANAGER</option>
            <option value="SALES_REP">SALES_REP</option>
          </select>
          <button type="submit" className="rounded-lg bg-[#4F46E5] px-4 py-2 font-medium text-white hover:bg-[#4338CA]">
            {saved ? "Saved!" : "Save Session"}
          </button>
        </div>
      </form>
      )}

      {runtime && (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <div className="rounded-xl border border-slate-200 bg-white p-5 text-xs dark:border-slate-800 dark:bg-slate-900">
            <h2 className="mb-3 text-sm font-semibold">AI & Automation Runtime (Read-Only)</h2>
            <div className="space-y-2">
              <div className="flex justify-between"><span className="text-slate-500">Mode</span><span className="font-medium">{runtime.mode}</span></div>
              <div className="flex justify-between"><span className="text-slate-500">Provider</span><span className="font-medium">{runtime.provider}</span></div>
              <div className="flex justify-between"><span className="text-slate-500">Model</span><span className="font-medium">{runtime.model}</span></div>
              <div className="flex justify-between"><span className="text-slate-500">Prompt Version</span><span className="font-medium">{runtime.prompt_version}</span></div>
              <div className="flex justify-between"><span className="text-slate-500">Delivery / Calendar</span><span className="font-medium">{runtime.delivery_mode} / {runtime.calendar_mode}</span></div>
              <div className="flex justify-between"><span className="text-slate-500">Business Hours</span><span className="font-medium">{runtime.business_hours} ({runtime.business_timezone})</span></div>
            </div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5 text-xs dark:border-slate-800 dark:bg-slate-900">
            <h2 className="mb-3 text-sm font-semibold">Scoring Rubric & System Health</h2>
            <div className="space-y-2">
              <div className="flex justify-between"><span className="text-slate-500">Rubric Version</span><span className="font-medium">v{runtime.rubric.version}</span></div>
              <div className="flex justify-between"><span className="text-slate-500">Minimum Budget</span><span className="font-medium tabular-nums">₹{runtime.rubric.minimum_budget.toLocaleString("en-IN")}</span></div>
              <div className="flex justify-between"><span className="text-slate-500">Urgent Window</span><span className="font-medium tabular-nums">{runtime.rubric.urgent_timeline_days} days</span></div>
              <div className="flex justify-between"><span className="text-slate-500">Hot / Warm Gates</span><span className="font-medium tabular-nums">{runtime.rubric.thresholds.hot} / {runtime.rubric.thresholds.warm}</span></div>
              <div className="flex justify-between"><span className="text-slate-500">Backend & SQLite</span><span className="font-medium text-emerald-600">{health?.status === "ok" ? "Healthy" : "Unavailable"}</span></div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

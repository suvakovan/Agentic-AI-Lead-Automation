import { useQuery } from "@tanstack/react-query";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { BarChart3, ShieldCheck, TrendingUp, Users } from "lucide-react";
import { api } from "../api/endpoints";
import { extractApiError } from "../api/client";
import { MetricCard } from "../components/MetricCard";
import { ErrorState, LoadingSkeleton, PageHeader } from "../components/States";

export function Analytics() {
  const { data: crm, isLoading, error, refetch } = useQuery({ queryKey: ["analyticsSummary"], queryFn: api.analyticsSummary });
  const { data: scoring } = useQuery({ queryKey: ["scoringStats"], queryFn: api.scoringStats, retry: false });
  const { data: reps = [] } = useQuery({ queryKey: ["repAnalytics"], queryFn: api.repAnalytics, retry: false });

  if (isLoading) return <LoadingSkeleton rows={6} />;
  if (error) return <ErrorState message={extractApiError(error)} onRetry={() => refetch()} />;

  const sourceData = Object.entries(crm?.by_source || {}).map(([name, value]) => ({ name, value }));

  return (
    <div className="space-y-6">
      <PageHeader title="Business Analytics" subtitle="CRM funnel metrics, scoring averages, and representative workloads." />

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <MetricCard label="Total Scored Leads" value={scoring?.total_scored_leads ?? crm?.total_leads ?? 0} icon={Users} />
        <MetricCard label="Average Score" value={scoring?.average_score != null ? scoring.average_score.toFixed(1) : "—"} icon={TrendingUp} accent="text-indigo-600" />
        <MetricCard label="Average Confidence" value={scoring?.average_confidence != null ? scoring.average_confidence.toFixed(2) : "—"} icon={ShieldCheck} accent="text-teal-600" />
        <MetricCard label="Human Reviews" value={scoring?.human_review_count ?? crm?.pending_reviews ?? 0} icon={BarChart3} accent="text-violet-600" />
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
          <h2 className="mb-3 text-sm font-semibold">Lead Source Distribution</h2>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={sourceData}>
                <XAxis dataKey="name" tick={{ fontSize: 11 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="value" fill="#4F46E5" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
          <h2 className="mb-3 text-sm font-semibold">Representative Workload</h2>
          {reps.length === 0 ? (
            <p className="text-xs text-slate-500">No representatives seeded or staff token not configured.</p>
          ) : (
            <div className="space-y-2 text-xs">
              {reps.map((r: { representative_id: number; full_name: string; active_tickets: number; resolved_tickets: number; maximum_active_leads: number }) => (
                <div key={r.representative_id} className="flex items-center justify-between rounded-lg border border-slate-100 p-2.5 dark:border-slate-800">
                  <span className="font-medium">{r.full_name}</span>
                  <span className="tabular-nums text-slate-600 dark:text-slate-300">
                    Active: {r.active_tickets}/{r.maximum_active_leads} · Resolved: {r.resolved_tickets}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

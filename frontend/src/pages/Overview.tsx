import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  Area,
  AreaChart,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { CalendarCheck, Flame, ShieldAlert, Users } from "lucide-react";
import { api } from "../api/endpoints";
import { extractApiError } from "../api/client";
import { ClassificationBadge, LeadScore, SourceBadge, StatusBadge } from "../components/Badges";
import { MetricCard } from "../components/MetricCard";
import { EmptyState, ErrorState, LoadingSkeleton, PageHeader } from "../components/States";

const DONUT_COLORS: Record<string, string> = { Hot: "#DC2626", Warm: "#D97706", Cold: "#2563EB" };

export function Overview() {
  const navigate = useNavigate();
  const [days, setDays] = useState(30);
  const { data: summary, isLoading, error, refetch } = useQuery({
    queryKey: ["analyticsSummary"],
    queryFn: api.analyticsSummary,
  });
  const { data: leads = [] } = useQuery({ queryKey: ["leads", "overview"], queryFn: () => api.leads() });

  const volumeData = useMemo(() => {
    const cutoff = Date.now() - days * 86400_000;
    const byDay: Record<string, number> = {};
    for (const l of leads) {
      const ts = new Date(l.updated).getTime();
      if (!Number.isNaN(ts) && ts >= cutoff) {
        const d = l.updated.slice(0, 10);
        byDay[d] = (byDay[d] || 0) + 1;
      }
    }
    return Object.entries(byDay)
      .sort(([a], [b]) => a.localeCompare(b))
      .map(([date, count]) => ({ date, count }));
  }, [leads, days]);

  const donutData = useMemo(() => {
    const byScore = summary?.by_score || {};
    return ["Hot", "Warm", "Cold"].map((name) => ({ name, value: byScore[name] || 0 }));
  }, [summary]);

  if (isLoading) return <LoadingSkeleton rows={6} />;
  if (error) return <ErrorState message={extractApiError(error)} onRetry={() => refetch()} />;

  const hotCount = summary?.by_score?.Hot || 0;
  const warmCount = summary?.by_score?.Warm || 0;
  const coldCount = summary?.by_score?.Cold || 0;
  const meetingsCount = (summary?.by_status?.Invited || 0) + (summary?.by_status?.["Time requested"] || 0);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Overview"
        subtitle="Monitor your lead pipeline and AI sales activity."
        actions={
          <>
            <button onClick={() => navigate("/simulator")} className="rounded-lg bg-[#4F46E5] px-3.5 py-2 text-xs font-medium text-white hover:bg-[#4338CA]">
              Add New Lead
            </button>
            <button onClick={() => navigate("/human-review")} className="rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200">
              Review Pending ({summary?.pending_reviews || 0})
            </button>
            <button onClick={() => navigate("/evaluation")} className="rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200">
              View AI Evaluation
            </button>
          </>
        }
      />

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <MetricCard label="Total Leads" value={summary?.total_leads || 0} icon={Users} context={`${summary?.webhook_events || 0} webhook events`} />
        <MetricCard label="Hot Leads" value={hotCount} icon={Flame} accent="text-red-600" context={`${warmCount} Warm · ${coldCount} Cold`} />
        <MetricCard label="Meetings / Invites" value={meetingsCount} icon={CalendarCheck} accent="text-teal-600" context={`${summary?.messages_logged || 0} simulated sends`} />
        <MetricCard label="Pending Human Reviews" value={summary?.pending_reviews || 0} icon={ShieldAlert} accent="text-violet-600" context={`${summary?.opted_out || 0} opted out`} />
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <div className="rounded-xl border border-slate-200 bg-white p-4 lg:col-span-2 dark:border-slate-800 dark:bg-slate-900">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-semibold">Lead Volume</h2>
            <div className="flex gap-1">
              {[7, 30, 90].map((d) => (
                <button
                  key={d}
                  onClick={() => setDays(d)}
                  className={`rounded-md px-2 py-1 text-xs font-medium ${days === d ? "bg-indigo-50 text-indigo-700" : "text-slate-500 hover:bg-slate-100"}`}
                >
                  {d}d
                </button>
              ))}
            </div>
          </div>
          {volumeData.length === 0 ? (
            <EmptyState title="No recent leads" description="Submit a lead in the Lead Simulator to see volume trends." />
          ) : (
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={volumeData}>
                  <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Area type="monotone" dataKey="count" stroke="#4F46E5" fill="#E0E7FF" strokeWidth={2} />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
          <h2 className="mb-3 text-sm font-semibold">Lead Classification</h2>
          <div className="relative h-56">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie data={donutData} dataKey="value" nameKey="name" innerRadius={52} outerRadius={78} paddingAngle={2}>
                  {donutData.map((entry) => (
                    <Cell key={entry.name} fill={DONUT_COLORS[entry.name]} />
                  ))}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
            <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
              <span className="text-xl font-semibold tabular-nums">{summary?.total_leads || 0}</span>
              <span className="text-[11px] text-slate-500">Total</span>
            </div>
          </div>
          <div className="mt-2 flex justify-center gap-4 text-xs">
            <span className="text-red-600 font-medium">Hot: {hotCount}</span>
            <span className="text-amber-600 font-medium">Warm: {warmCount}</span>
            <span className="text-blue-600 font-medium">Cold: {coldCount}</span>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
          <h2 className="mb-3 text-sm font-semibold">Sources & Pipeline</h2>
          <div className="space-y-2 text-xs">
            <div className="flex justify-between"><span>Website</span><span className="font-semibold tabular-nums">{summary?.by_source?.website || 0}</span></div>
            <div className="flex justify-between"><span>Instagram</span><span className="font-semibold tabular-nums">{summary?.by_source?.instagram || 0}</span></div>
            <div className="flex justify-between"><span>WhatsApp</span><span className="font-semibold tabular-nums">{summary?.by_source?.whatsapp || 0}</span></div>
            <hr className="my-2 border-slate-100 dark:border-slate-800" />
            {Object.entries(summary?.by_status || {}).map(([st, cnt]) => (
              <div key={st} className="flex justify-between"><span className="text-slate-600 dark:text-slate-400">{st}</span><span className="font-semibold tabular-nums">{cnt}</span></div>
            ))}
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4 lg:col-span-2 dark:border-slate-800 dark:bg-slate-900">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-semibold">Recent Leads</h2>
            <button onClick={() => navigate("/leads")} className="text-xs font-medium text-indigo-600 hover:underline">View all</button>
          </div>
          {leads.length === 0 ? (
            <EmptyState title="No leads captured yet" description="Use Lead Simulator or seed demo data to populate the CRM." />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-200 text-slate-500 dark:border-slate-800">
                  <tr>
                    <th className="py-2 pr-3">ID</th>
                    <th className="py-2 pr-3">Source</th>
                    <th className="py-2 pr-3">Service</th>
                    <th className="py-2 pr-3">Score</th>
                    <th className="py-2 pr-3">Tier</th>
                    <th className="py-2 pr-3">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {leads.slice(0, 6).map((l) => (
                    <tr key={l.id} onClick={() => navigate(`/leads/${l.id}`)} className="cursor-pointer hover:bg-slate-50 dark:hover:bg-slate-800/50">
                      <td className="py-2.5 pr-3 font-medium">#{l.id}</td>
                      <td className="py-2.5 pr-3"><SourceBadge source={l.source} /></td>
                      <td className="py-2.5 pr-3 capitalize">{l.need || "—"}</td>
                      <td className="py-2.5 pr-3"><LeadScore points={l.points} /></td>
                      <td className="py-2.5 pr-3"><ClassificationBadge tier={l.score} /></td>
                      <td className="py-2.5 pr-3"><StatusBadge status={l.status} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, Clock, ShieldCheck } from "lucide-react";
import { api } from "../api/endpoints";
import { extractApiError } from "../api/client";
import { ClassificationBadge, StatusBadge } from "../components/Badges";
import { MetricCard } from "../components/MetricCard";
import { EmptyState, ErrorState, LoadingSkeleton, PageHeader } from "../components/States";

export function HumanReview() {
  const qc = useQueryClient();
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [justification, setJustification] = useState("Reviewed by sales team");

  const { data: tickets = [], isLoading, error, refetch } = useQuery({
    queryKey: ["handovers"],
    queryFn: () => api.handovers(),
    retry: false,
  });
  const { data: stats } = useQuery({ queryKey: ["handoverStats"], queryFn: api.handoverAnalytics, retry: false });

  const activeTicket = tickets.find((t) => t.id === selectedId) || tickets[0] || null;

  const invalidate = () => {
    qc.invalidateQueries({ queryKey: ["handovers"] });
    qc.invalidateQueries({ queryKey: ["handoverStats"] });
    qc.invalidateQueries({ queryKey: ["analyticsSummary"] });
  };

  const acceptMut = useMutation({
    mutationFn: () => api.acceptHandover(activeTicket!.id, activeTicket!.version),
    onSuccess: invalidate,
  });

  const decisionMut = useMutation({
    mutationFn: (decision_type: string) =>
      api.reviewHandover(activeTicket!.id, {
        expected_version: activeTicket!.version,
        decision_type,
        justification: justification || "Reviewer action",
        idempotency_key: `ui-${activeTicket!.id}-${activeTicket!.version}-${Date.now()}`,
      }),
    onSuccess: invalidate,
  });

  const takeoverMut = useMutation({
    mutationFn: () => api.takeoverHandover(activeTicket!.id, activeTicket!.version),
    onSuccess: invalidate,
  });

  if (isLoading) return <LoadingSkeleton rows={6} />;
  if (error) return <ErrorState message={extractApiError(error)} onRetry={() => refetch()} />;

  const activeErr = acceptMut.error || decisionMut.error || takeoverMut.error;

  return (
    <div className="space-y-6">
      <PageHeader title="Human Review" subtitle="Manage escalated leads, SLA priorities, manual takeovers, and approvals." />

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <MetricCard label="Total Handovers" value={stats?.total_handovers || 0} icon={ShieldCheck} accent="text-violet-600" />
        <MetricCard label="Pending Reviews" value={stats?.pending_reviews || 0} icon={Clock} accent="text-amber-600" />
        <MetricCard label="Critical (P0)" value={stats?.critical_tickets || 0} icon={AlertTriangle} accent="text-red-600" />
        <MetricCard label="Resolved Tickets" value={stats?.resolved_tickets || 0} icon={CheckCircle2} accent="text-emerald-600" />
      </div>

      {activeErr && <ErrorState message={extractApiError(activeErr)} />}

      {tickets.length === 0 ? (
        <EmptyState title="No handover tickets" description="Escalated leads (human requests, complaints, prompt injections) appear here." />
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <div className="space-y-2 rounded-xl border border-slate-200 bg-white p-3 dark:border-slate-800 dark:bg-slate-900">
            {tickets.map((t) => (
              <button
                key={t.id}
                onClick={() => setSelectedId(t.id)}
                className={`w-full rounded-lg border p-3 text-left text-xs transition ${t.id === activeTicket?.id ? "border-indigo-400 bg-indigo-50/50 dark:bg-indigo-950/40" : "border-slate-100 hover:bg-slate-50 dark:border-slate-800"}`}
              >
                <div className="flex items-center justify-between font-semibold">
                  <span>Ticket #{t.id} · Lead #{t.lead_id}</span>
                  <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[11px]">{t.priority}</span>
                </div>
                <div className="mt-1 text-slate-600 dark:text-slate-300">{t.reason_code}</div>
                <div className="mt-2 flex items-center justify-between">
                  <StatusBadge status={t.status} />
                  {t.ai_classification && <ClassificationBadge tier={t.ai_classification} />}
                </div>
              </button>
            ))}
          </div>

          {activeTicket && (
            <div className="rounded-xl border border-slate-200 bg-white p-5 lg:col-span-2 dark:border-slate-800 dark:bg-slate-900">
              <div className="mb-4 flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3 dark:border-slate-800">
                <div>
                  <h2 className="text-base font-semibold">Ticket #{activeTicket.id} (Lead #{activeTicket.lead_id})</h2>
                  <p className="text-xs text-slate-500">{activeTicket.reason_description} · Version {activeTicket.version}</p>
                </div>
                <StatusBadge status={activeTicket.status} />
              </div>

              {activeTicket.review_summary && (
                <div className="mb-4 rounded-lg bg-slate-50 p-3 text-xs dark:bg-slate-800">
                  <div className="mb-1 font-semibold">Grounded Review Summary</div>
                  <pre className="whitespace-pre-wrap font-sans text-slate-600 dark:text-slate-300">
                    {JSON.stringify(JSON.parse(activeTicket.review_summary), null, 2)}
                  </pre>
                </div>
              )}

              <div className="space-y-3 text-xs">
                <div>
                  <label className="mb-1 block font-medium text-slate-600">Reviewer Justification</label>
                  <input value={justification} onChange={(e) => setJustification(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 dark:border-slate-700 dark:bg-slate-800" />
                </div>
                <div className="flex flex-wrap gap-2">
                  <button onClick={() => acceptMut.mutate()} className="rounded-lg border border-slate-200 px-3 py-1.5 font-medium hover:bg-slate-50 dark:border-slate-700">Accept</button>
                  <button onClick={() => takeoverMut.mutate()} className="rounded-lg border border-violet-200 bg-violet-50 px-3 py-1.5 font-medium text-violet-700">Manual Takeover</button>
                  <button onClick={() => decisionMut.mutate("APPROVE")} className="rounded-lg bg-emerald-600 px-3 py-1.5 font-medium text-white hover:bg-emerald-700">Approve</button>
                  <button onClick={() => decisionMut.mutate("REJECT")} className="rounded-lg bg-red-600 px-3 py-1.5 font-medium text-white hover:bg-red-700">Reject</button>
                  <button onClick={() => decisionMut.mutate("CLOSE_LEAD")} className="rounded-lg border border-slate-300 px-3 py-1.5 font-medium">Close Lead</button>
                </div>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

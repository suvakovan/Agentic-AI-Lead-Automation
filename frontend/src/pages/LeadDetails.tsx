import { useParams, useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, RefreshCw } from "lucide-react";
import { api } from "../api/endpoints";
import { extractApiError } from "../api/client";
import { ClassificationBadge, LeadScore, SourceBadge, StatusBadge } from "../components/Badges";
import { ErrorState, LoadingSkeleton, PageHeader } from "../components/States";

export function LeadDetails() {
  const { leadId } = useParams();
  const id = Number(leadId);
  const navigate = useNavigate();
  const qc = useQueryClient();

  const { data: lead, isLoading, error, refetch } = useQuery({
    queryKey: ["lead", id],
    queryFn: () => api.lead(id),
    enabled: Number.isFinite(id) && id > 0,
  });

  const rescoreMut = useMutation({
    mutationFn: () => api.rescoreLead(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["lead", id] }),
  });

  if (isLoading) return <LoadingSkeleton rows={8} />;
  if (error || !lead) return <ErrorState message={extractApiError(error)} onRetry={() => refetch()} />;

  const breakdown = lead.decision?.breakdown || [];

  return (
    <div className="space-y-6">
      <button onClick={() => navigate("/leads")} className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-500 hover:text-slate-900">
        <ArrowLeft className="h-3.5 w-3.5" /> Back to Leads
      </button>

      <PageHeader
        title={lead.contact.name || `Lead #${lead.id}`}
        subtitle={lead.fields.company ? `${lead.fields.company} · ${lead.fields.location || "Location not provided"}` : `Lead ID #${lead.id}`}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <ClassificationBadge tier={lead.score} />
            <StatusBadge status={lead.status} />
            <SourceBadge source={lead.source} />
            <button onClick={() => navigate(`/conversations?lead=${id}`)} className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800">
              View Conversation
            </button>
            <button
              onClick={() => rescoreMut.mutate()}
              disabled={rescoreMut.isPending}
              className="inline-flex items-center gap-1 rounded-lg bg-[#4F46E5] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#4338CA] disabled:opacity-50"
            >
              <RefreshCw className="h-3.5 w-3.5" /> Rescore
            </button>
          </div>
        }
      />

      {rescoreMut.isError && <ErrorState message={extractApiError(rescoreMut.error)} />}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="space-y-5 lg:col-span-2">
          <section className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
            <h2 className="mb-3 text-sm font-semibold">AI Score Explanation ({lead.points}/100)</h2>
            <div className="mb-4"><LeadScore points={lead.points} /></div>
            <p className="mb-4 text-xs text-slate-600 dark:text-slate-300">{lead.reason}</p>
            <div className="space-y-2.5">
              {breakdown.map((sig) => (
                <div key={sig.id} className="rounded-lg border border-slate-100 bg-slate-50 p-3 text-xs dark:border-slate-800 dark:bg-slate-800/50">
                  <div className="flex items-center justify-between font-medium">
                    <span>{sig.name}</span>
                    <span className="tabular-nums">{sig.awarded} / {sig.maximum}</span>
                  </div>
                  <div className="mt-1 text-slate-500">{sig.explanation} {sig.evidence !== null ? `(Evidence: ${sig.evidence})` : "(Missing)"}</div>
                </div>
              ))}
            </div>
          </section>

          <section className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
            <h2 className="mb-3 text-sm font-semibold">Extracted Qualification</h2>
            <dl className="grid grid-cols-2 gap-3 text-xs sm:grid-cols-3">
              <div><dt className="text-slate-500">Service</dt><dd className="font-medium capitalize">{lead.fields.need || "Not provided"}</dd></div>
              <div><dt className="text-slate-500">Budget (INR)</dt><dd className="font-medium tabular-nums">{lead.fields.budget_inr ? `₹${lead.fields.budget_inr.toLocaleString("en-IN")}` : "Not provided"}</dd></div>
              <div><dt className="text-slate-500">Timeline</dt><dd className="font-medium tabular-nums">{lead.fields.timeline_days !== null ? `${lead.fields.timeline_days} days` : "Not provided"}</dd></div>
              <div><dt className="text-slate-500">Authority</dt><dd className="font-medium">{lead.fields.role || "Not provided"}</dd></div>
              <div><dt className="text-slate-500">Intent</dt><dd className="font-medium">{lead.fields.intent}</dd></div>
              <div><dt className="text-slate-500">Risk</dt><dd className="font-medium">{lead.fields.risk}</dd></div>
            </dl>
          </section>

          <section className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
            <h2 className="mb-3 text-sm font-semibold">Messages & Activity</h2>
            <div className="space-y-2 text-xs">
              {lead.messages.length === 0 ? (
                <div className="text-slate-500">No outbound messages logged.</div>
              ) : (
                lead.messages.map((m, idx) => (
                  <div key={m.id ?? `${m.kind}-${m.created}-${idx}`} className="rounded-lg border border-slate-200 p-3 dark:border-slate-700">
                    <div className="flex justify-between text-[11px] text-slate-500">
                      <span className="font-semibold uppercase">{m.kind} ({m.state})</span>
                      <span>{m.created.slice(0, 19)}</span>
                    </div>
                    <p className="mt-1">{m.body}</p>
                  </div>
                ))
              )}
            </div>
          </section>
        </div>

        <div className="space-y-4">
          <div className="rounded-xl border border-slate-200 bg-white p-4 text-xs dark:border-slate-800 dark:bg-slate-900">
            <h3 className="mb-2.5 text-sm font-semibold">Customer & Guardrails</h3>
            <div className="space-y-2">
              <div className="flex justify-between"><span className="text-slate-500">Email</span><span>{lead.contact.email || "Not provided"}</span></div>
              <div className="flex justify-between"><span className="text-slate-500">Phone</span><span>{lead.contact.phone || "Not provided"}</span></div>
              <div className="flex justify-between"><span className="text-slate-500">Handle</span><span>{lead.contact.handle || "Not provided"}</span></div>
              <hr className="border-slate-100 dark:border-slate-800" />
              <div className="flex justify-between"><span className="text-slate-500">Confidence</span><span className="font-semibold tabular-nums">{lead.confidence}</span></div>
              <div className="flex justify-between"><span className="text-slate-500">Route</span><span className="font-semibold">{lead.decision.route}</span></div>
              <div className="flex justify-between"><span className="text-slate-500">Guardrail Flag</span><span>{lead.decision.flag || "None"}</span></div>
              <div className="flex justify-between"><span className="text-slate-500">Opted Out</span><span>{lead.opted_out ? "Yes (Terminal)" : "No"}</span></div>
              <div className="flex justify-between"><span className="text-slate-500">Rubric Version</span><span>{lead.decision.rubric_version || "v1"}</span></div>
            </div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-4 text-xs dark:border-slate-800 dark:bg-slate-900">
            <h3 className="mb-2.5 text-sm font-semibold">Activity Timeline</h3>
            <div className="space-y-2 max-h-72 overflow-y-auto">
              {lead.history.map((h, idx) => (
                <div key={h.id ?? `${h.at}-${h.step}-${idx}`} className="border-l-2 border-indigo-200 pl-2.5">
                  <div className="font-medium capitalize">{h.step}</div>
                  <div className="text-[11px] text-slate-500">{h.at.slice(0, 19)}</div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

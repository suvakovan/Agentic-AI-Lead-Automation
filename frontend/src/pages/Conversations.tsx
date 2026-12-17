import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Send } from "lucide-react";
import { api } from "../api/endpoints";
import { extractApiError } from "../api/client";
import { ClassificationBadge, SourceBadge, StatusBadge } from "../components/Badges";
import { EmptyState, ErrorState, LoadingSkeleton, PageHeader } from "../components/States";

export function Conversations() {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [params] = useSearchParams();
  const [selectedLeadId, setSelectedLeadId] = useState<number | null>(Number(params.get("lead")) || null);
  const [replyText, setReplyText] = useState("");

  const { data: leads = [], isLoading, error } = useQuery({ queryKey: ["leads"], queryFn: () => api.leads() });
  const activeLeadId = selectedLeadId || leads[0]?.id || null;

  const { data: leadDetail } = useQuery({
    queryKey: ["lead", activeLeadId],
    queryFn: () => api.lead(activeLeadId!),
    enabled: Boolean(activeLeadId),
  });

  const { data: convs = [] } = useQuery({
    queryKey: ["leadConvs", activeLeadId],
    queryFn: () => api.leadConversations(activeLeadId!),
    enabled: Boolean(activeLeadId),
    retry: false,
  });

  const activeConvId = convs[0]?.id || null;
  const { data: thread = [] } = useQuery({
    queryKey: ["conversationMessages", activeConvId],
    queryFn: () => api.conversationMessages(activeConvId!),
    enabled: Boolean(activeConvId),
  });
  const replyMut = useMutation({
    mutationFn: () => api.replyConversation(activeConvId!, replyText, leadDetail?.source || "website"),
    onSuccess: () => {
      setReplyText("");
      qc.invalidateQueries({ queryKey: ["lead", activeLeadId] });
      qc.invalidateQueries({ queryKey: ["leadConvs", activeLeadId] });
      qc.invalidateQueries({ queryKey: ["conversationMessages", activeConvId] });
      qc.invalidateQueries({ queryKey: ["meetings"] });
    },
  });

  if (isLoading) return <LoadingSkeleton rows={6} />;
  if (error) return <ErrorState message={extractApiError(error)} />;
  if (leads.length === 0) return <EmptyState title="No conversations" description="Submit a lead in Lead Simulator to start a conversation." />;

  return (
    <div className="space-y-4">
      <PageHeader title="Conversations" subtitle="Multi-channel customer messaging, AI follow-ups, and consent enforcement." />
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-4">
        <div className="rounded-xl border border-slate-200 bg-white p-3 dark:border-slate-800 dark:bg-slate-900">
          <div className="mb-2 text-xs font-semibold text-slate-500">Leads</div>
          <div className="space-y-1 max-h-[520px] overflow-y-auto">
            {leads.map((l) => (
              <button
                key={l.id}
                onClick={() => setSelectedLeadId(l.id)}
                className={`w-full rounded-lg p-2.5 text-left text-xs transition ${l.id === activeLeadId ? "bg-indigo-50 dark:bg-indigo-950/50" : "hover:bg-slate-50 dark:hover:bg-slate-800"}`}
              >
                <div className="flex items-center justify-between">
                  <span className="font-semibold">Lead #{l.id}</span>
                  <ClassificationBadge tier={l.score} />
                </div>
                <div className="mt-1 flex items-center justify-between text-[11px] text-slate-500">
                  <SourceBadge source={l.source} />
                  <span>{l.status}</span>
                </div>
              </button>
            ))}
          </div>
        </div>

        <div className="flex flex-col rounded-xl border border-slate-200 bg-white p-4 lg:col-span-2 dark:border-slate-800 dark:bg-slate-900">
          <div className="mb-3 flex items-center justify-between border-b border-slate-100 pb-2 dark:border-slate-800">
            <div className="text-sm font-semibold">{leadDetail?.contact.name || `Lead #${activeLeadId}`}</div>
            {leadDetail && <StatusBadge status={leadDetail.status} />}
          </div>

          <div className="flex-1 space-y-3 overflow-y-auto max-h-96">
            {thread.length ? (
              thread.map((m: {id:number; direction:string; template_id:string; delivery_status:string; created_at:string; content:string}) => (
                <div key={m.id} className="rounded-lg border border-indigo-100 bg-indigo-50/60 p-3 text-xs dark:border-indigo-900 dark:bg-indigo-950/30">
                  <div className="flex justify-between text-[11px] text-slate-500">
                    <span className="font-semibold">{m.direction === "inbound" ? "Customer" : "Relay AI"} ({m.delivery_status})</span>
                    <span>{m.created_at.slice(0, 19)}</span>
                  </div>
                  <p className="mt-1">{m.content}</p>
                </div>
              ))
            ) : (
              <div className="text-xs text-slate-500">No outbound messages sent yet.</div>
            )}
          </div>

          <div className="mt-4 border-t border-slate-100 pt-3 dark:border-slate-800">
            {leadDetail?.opted_out ? (
              <div className="rounded-lg bg-slate-100 p-2.5 text-xs text-slate-600">Customer has opted out. Outbound messaging is permanently disabled.</div>
            ) : activeConvId ? (
              <div className="flex gap-2">
                <input
                  value={replyText}
                  onChange={(e) => setReplyText(e.target.value)}
                  placeholder="Simulate customer reply (e.g. Tomorrow at 3 PM IST)..."
                  className="h-9 flex-1 rounded-lg border border-slate-200 px-3 text-xs dark:border-slate-700 dark:bg-slate-800"
                />
                <button
                  onClick={() => replyMut.mutate()}
                  disabled={!replyText.trim() || replyMut.isPending}
                  className="inline-flex items-center gap-1 rounded-lg bg-[#4F46E5] px-3 text-xs font-medium text-white hover:bg-[#4338CA] disabled:opacity-50"
                >
                  <Send className="h-3.5 w-3.5" /> Send
                </button>
              </div>
            ) : (
              <div className="text-xs text-slate-500">Configure staff token in Settings to inspect conversation threads and simulate replies.</div>
            )}
            {replyMut.isError && <div className="mt-2"><ErrorState message={extractApiError(replyMut.error)} /></div>}
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4 text-xs dark:border-slate-800 dark:bg-slate-900">
          <h3 className="mb-3 text-sm font-semibold">Lead Context</h3>
          {leadDetail && (
            <div className="space-y-2">
              <div className="flex justify-between"><span className="text-slate-500">Score</span><span className="font-semibold">{leadDetail.points}/100</span></div>
              <div className="flex justify-between"><span className="text-slate-500">Service</span><span className="capitalize">{leadDetail.fields.need || "—"}</span></div>
              <div className="flex justify-between"><span className="text-slate-500">Opted Out</span><span>{leadDetail.opted_out ? "Yes" : "No"}</span></div>
              <button onClick={() => navigate(`/leads/${leadDetail.id}`)} className="mt-3 w-full rounded-lg border border-slate-200 py-1.5 font-medium hover:bg-slate-50 dark:border-slate-700">
                Open Full Lead Details
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

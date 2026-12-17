import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Calendar, Check, XCircle } from "lucide-react";
import { api } from "../api/endpoints";
import { extractApiError } from "../api/client";
import { StatusBadge } from "../components/Badges";
import { EmptyState, ErrorState, LoadingSkeleton, PageHeader } from "../components/States";

export function Meetings() {
  const qc = useQueryClient();
  const { data: meetings = [], isLoading, error, refetch } = useQuery({
    queryKey: ["meetings"],
    queryFn: api.meetings,
    retry: false,
  });
  const { data: slots = [] } = useQuery({
    queryKey: ["availability"],
    queryFn: api.availability,
    retry: false,
  });

  const confirmMut = useMutation({
    mutationFn: (id: number) => api.confirmMeeting(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["meetings"] }),
  });

  const cancelMut = useMutation({
    mutationFn: (id: number) => api.cancelMeeting(id, "Cancelled from dashboard"),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["meetings"] }),
  });

  if (isLoading) return <LoadingSkeleton rows={5} />;
  if (error) return <ErrorState message={extractApiError(error)} onRetry={() => refetch()} />;

  return (
    <div className="space-y-6">
      <PageHeader title="Meetings & Bookings" subtitle="Simulated and Google Calendar consultation bookings with conflict protection." />

      <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
        <h2 className="mb-2 text-sm font-semibold">Next Verified Available Slots (Asia/Kolkata)</h2>
        <div className="flex flex-wrap gap-2 text-xs">
          {slots.map((s: { start_at: string; display: string; timezone: string }) => (
            <span key={s.start_at} className="inline-flex items-center gap-1.5 rounded-lg border border-teal-200 bg-teal-50 px-3 py-1.5 font-medium text-teal-800">
              <Calendar className="h-3.5 w-3.5" /> {s.display} ({s.timezone})
            </span>
          ))}
        </div>
      </div>

      {meetings.length === 0 ? (
        <EmptyState title="No meetings booked yet" description="Book a slot for a Hot lead via the Lead Simulator or API to see meetings here." />
      ) : (
        <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 bg-slate-50 text-slate-500 dark:border-slate-800 dark:bg-slate-800/50">
              <tr>
                <th className="px-4 py-2.5">Ref</th>
                <th className="px-4 py-2.5">Lead</th>
                <th className="px-4 py-2.5">Title</th>
                <th className="px-4 py-2.5">Start (UTC)</th>
                <th className="px-4 py-2.5">Mode</th>
                <th className="px-4 py-2.5">Status</th>
                <th className="px-4 py-2.5">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {meetings.map((m) => (
                <tr key={m.id}>
                  <td className="px-4 py-3 font-mono text-[11px]">{m.calendar_event_ref || `M-${m.id}`}</td>
                  <td className="px-4 py-3">Lead #{m.lead_id}</td>
                  <td className="px-4 py-3">{m.title}</td>
                  <td className="px-4 py-3 tabular-nums">{m.start_at.slice(0, 16).replace("T", " ")}</td>
                  <td className="px-4 py-3 capitalize">{m.execution_mode}</td>
                  <td className="px-4 py-3"><StatusBadge status={m.status} /></td>
                  <td className="px-4 py-3">
                    <div className="flex gap-1.5">
                      {m.status !== "CANCELLED" && (
                        <>
                          <button onClick={() => confirmMut.mutate(m.id)} className="inline-flex items-center gap-1 rounded border border-emerald-200 bg-emerald-50 px-2 py-1 text-[11px] font-medium text-emerald-700">
                            <Check className="h-3 w-3" /> Confirm
                          </button>
                          <button onClick={() => cancelMut.mutate(m.id)} className="inline-flex items-center gap-1 rounded border border-red-200 bg-red-50 px-2 py-1 text-[11px] font-medium text-red-700">
                            <XCircle className="h-3 w-3" /> Cancel
                          </button>
                        </>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

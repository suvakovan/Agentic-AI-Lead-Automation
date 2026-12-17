import { useQuery } from "@tanstack/react-query";
import { api } from "../api/endpoints";
import { extractApiError } from "../api/client";
import { EmptyState, ErrorState, LoadingSkeleton, PageHeader } from "../components/States";

export function ActivityLogs() {
  const { data: events = [], isLoading, error, refetch } = useQuery({
    queryKey: ["guardrailEvents"],
    queryFn: api.guardrailEvents,
    retry: false,
  });

  if (isLoading) return <LoadingSkeleton rows={6} />;
  if (error) return <ErrorState message={extractApiError(error)} onRetry={() => refetch()} />;

  return (
    <div className="space-y-6">
      <PageHeader title="Activity & Audit Logs" subtitle="Sanitized guardrail, consent, and workflow audit events." />
      {events.length === 0 ? (
        <EmptyState title="No audit events" description="Guardrail, consent, and action events will appear here." />
      ) : (
        <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 bg-slate-50 text-slate-500 dark:border-slate-800 dark:bg-slate-800/50">
              <tr>
                <th className="px-4 py-2.5">Timestamp</th>
                <th className="px-4 py-2.5">Event</th>
                <th className="px-4 py-2.5">Lead</th>
                <th className="px-4 py-2.5">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {events.map((ev: { id: number; at: string; step: string; lead_id: number; detail: Record<string, unknown> }) => (
                <tr key={ev.id}>
                  <td className="px-4 py-3 tabular-nums text-slate-500">{ev.at.slice(0, 19).replace("T", " ")}</td>
                  <td className="px-4 py-3 font-medium">{ev.step}</td>
                  <td className="px-4 py-3">#{ev.lead_id}</td>
                  <td className="px-4 py-3 font-mono text-[11px] text-slate-600 dark:text-slate-300">{JSON.stringify(ev.detail)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

import { useQuery } from "@tanstack/react-query";
import { api } from "@/api/endpoints";
import { extractApiError } from "@/api/client";
import { ErrorState, PageHeader } from "@/components/States";

export function Automation() {
  const status = useQuery({ queryKey: ["n8n-status"], queryFn: api.n8nStatus, retry: false });
  const runs = useQuery({ queryKey: ["n8n-runs"], queryFn: api.n8nExecutions, retry: false });
  return <div className="space-y-6">
    <PageHeader title="Automation" subtitle="Inspect n8n transport and recorded Relay execution outcomes." />
    <section className="rounded-xl border bg-white p-5 dark:bg-slate-900">
      <h2 className="font-semibold">n8n connection</h2>
      {status.isError ? <ErrorState message={extractApiError(status.error)} /> :
        <p className="mt-2 text-sm">{status.isLoading ? "Checking…" : !status.data?.enabled ? "Disabled" :
          status.data?.reachable ? "Server reachable. Workflow availability is not verified." : "Server unreachable."}</p>}
      {status.data?.editor_url && <a className="mt-2 inline-block text-sm text-indigo-600" href={status.data.editor_url} target="_blank" rel="noreferrer">Open n8n editor</a>}
    </section>
    <section className="rounded-xl border bg-white p-5 dark:bg-slate-900">
      <h2 className="font-semibold">Recent transport executions</h2>
      {runs.isError ? <ErrorState message={extractApiError(runs.error)} /> : !runs.data?.length ?
        <p className="mt-2 text-sm text-slate-500">No n8n submissions recorded.</p> :
        <div className="mt-3 overflow-x-auto"><table className="w-full text-left text-sm">
          <thead><tr><th>Started</th><th>Source</th><th>Status</th><th>Lead</th><th>Action</th><th>Duration (ms)</th><th>Error</th></tr></thead>
          <tbody>{runs.data.map((r: Record<string, string | number | null>) => <tr key={String(r.id)} className="border-t">
            <td>{r.started_at}</td><td>{r.source}</td><td>{r.status}</td><td>{r.lead_id ?? "—"}</td><td>{r.action ?? "—"}</td><td>{r.duration_ms ?? "—"}</td><td>{r.error_category ?? "—"}</td>
          </tr>)}</tbody>
        </table></div>}
    </section>
  </div>;
}

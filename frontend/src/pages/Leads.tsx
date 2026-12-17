import { useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Download, Kanban, RefreshCw, Table2 } from "lucide-react";
import { api } from "../api/endpoints";
import { extractApiError } from "../api/client";
import { ClassificationBadge, LeadScore, SourceBadge, StatusBadge } from "../components/Badges";
import { EmptyState, ErrorState, LoadingSkeleton, PageHeader } from "../components/States";

export function Leads() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const [search, setSearch] = useState(searchParams.get("search") || "");
  const [scoreFilter, setScoreFilter] = useState("");
  const [sourceFilter, setSourceFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [view, setView] = useState<"table" | "kanban">("table");

  const params = useMemo(() => {
    const p: Record<string, string> = {};
    if (search.trim()) p.search = search.trim();
    if (scoreFilter) p.score = scoreFilter;
    if (sourceFilter) p.source = sourceFilter;
    if (statusFilter) p.status = statusFilter;
    return p;
  }, [search, scoreFilter, sourceFilter, statusFilter]);

  const { data: leads = [], isLoading, error, refetch } = useQuery({
    queryKey: ["leads", params],
    queryFn: () => api.leads(Object.keys(params).length ? params : undefined),
  });

  const exportCsv = () => {
    const header = "id,source,score,points,need,status,owner,updated\n";
    const rows = leads.map((l) => `${l.id},${l.source},${l.score},${l.points},${l.need || ""},${l.status},${l.owner},${l.updated}`).join("\n");
    const blob = new Blob([header + rows], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "relay_leads.csv";
    a.click();
    URL.revokeObjectURL(url);
  };

  const kanbanCols = ["Invited", "Followed up", "Review", "Assigned", "Parked", "Opted out", "Closed"];

  return (
    <div className="space-y-5">
      <PageHeader
        title="Leads CRM"
        subtitle="Inspect captured leads, qualification scores, and ownership."
        actions={
          <>
            <button onClick={() => setView(view === "table" ? "kanban" : "table")} className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800">
              {view === "table" ? <Kanban className="h-3.5 w-3.5" /> : <Table2 className="h-3.5 w-3.5" />}
              {view === "table" ? "Kanban View" : "Table View"}
            </button>
            <button onClick={exportCsv} className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800">
              <Download className="h-3.5 w-3.5" /> Export CSV
            </button>
            <button onClick={() => refetch()} className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800">
              <RefreshCw className="h-3.5 w-3.5" /> Refresh
            </button>
          </>
        }
      />

      <div className="flex flex-wrap gap-2 rounded-xl border border-slate-200 bg-white p-3 dark:border-slate-800 dark:bg-slate-900">
        <input
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search name, email, company, service..."
          className="h-8 flex-1 min-w-48 rounded-lg border border-slate-200 px-3 text-xs dark:border-slate-700 dark:bg-slate-800"
        />
        <select value={scoreFilter} onChange={(e) => setScoreFilter(e.target.value)} className="h-8 rounded-lg border border-slate-200 px-2.5 text-xs dark:border-slate-700 dark:bg-slate-800">
          <option value="">All Tiers</option>
          <option value="Hot">Hot</option>
          <option value="Warm">Warm</option>
          <option value="Cold">Cold</option>
        </select>
        <select value={sourceFilter} onChange={(e) => setSourceFilter(e.target.value)} className="h-8 rounded-lg border border-slate-200 px-2.5 text-xs dark:border-slate-700 dark:bg-slate-800">
          <option value="">All Sources</option>
          <option value="website">Website</option>
          <option value="instagram">Instagram</option>
          <option value="whatsapp">WhatsApp</option>
        </select>
        <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="h-8 rounded-lg border border-slate-200 px-2.5 text-xs dark:border-slate-700 dark:bg-slate-800">
          <option value="">All Statuses</option>
          {kanbanCols.map((s) => <option key={s} value={s}>{s}</option>)}
        </select>
        {(search || scoreFilter || sourceFilter || statusFilter) && (
          <button onClick={() => { setSearch(""); setScoreFilter(""); setSourceFilter(""); setStatusFilter(""); }} className="text-xs font-medium text-indigo-600 px-2">
            Clear
          </button>
        )}
      </div>

      {isLoading ? <LoadingSkeleton rows={6} /> : error ? <ErrorState message={extractApiError(error)} onRetry={() => refetch()} /> : leads.length === 0 ? (
        <EmptyState title="No matching leads" description="Try adjusting filters or submit a new lead in the Lead Simulator." />
      ) : view === "table" ? (
        <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 bg-slate-50 text-slate-500 dark:border-slate-800 dark:bg-slate-800/50">
              <tr>
                <th className="px-4 py-2.5">Lead</th>
                <th className="px-4 py-2.5">Source</th>
                <th className="px-4 py-2.5">Service</th>
                <th className="px-4 py-2.5">Score</th>
                <th className="px-4 py-2.5">Tier</th>
                <th className="px-4 py-2.5">Owner</th>
                <th className="px-4 py-2.5">Status</th>
                <th className="px-4 py-2.5">Updated</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {leads.map((l) => (
                <tr key={l.id} onClick={() => navigate(`/leads/${l.id}`)} className="cursor-pointer hover:bg-slate-50 dark:hover:bg-slate-800/40">
                  <td className="px-4 py-3 font-medium">#{l.id}</td>
                  <td className="px-4 py-3"><SourceBadge source={l.source} /></td>
                  <td className="px-4 py-3 capitalize">{l.need || "Not provided"}</td>
                  <td className="px-4 py-3"><LeadScore points={l.points} /></td>
                  <td className="px-4 py-3"><ClassificationBadge tier={l.score} /></td>
                  <td className="px-4 py-3">{l.owner}</td>
                  <td className="px-4 py-3"><StatusBadge status={l.status} /></td>
                  <td className="px-4 py-3 text-slate-500 tabular-nums">{l.updated.slice(0, 16).replace("T", " ")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-3 md:grid-cols-3 lg:grid-cols-4">
          {kanbanCols.map((col) => {
            const items = leads.filter((l) => l.status === col);
            return (
              <div key={col} className="rounded-xl border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-900">
                <div className="mb-2 flex items-center justify-between text-xs font-semibold">
                  <span>{col}</span>
                  <span className="rounded bg-slate-200 px-1.5 py-0.5 tabular-nums dark:bg-slate-800">{items.length}</span>
                </div>
                <div className="space-y-2">
                  {items.map((l) => (
                    <div key={l.id} onClick={() => navigate(`/leads/${l.id}`)} className="cursor-pointer rounded-lg border border-slate-200 bg-white p-2.5 text-xs hover:border-indigo-400 dark:border-slate-700 dark:bg-slate-800">
                      <div className="flex items-center justify-between">
                        <span className="font-semibold">Lead #{l.id}</span>
                        <ClassificationBadge tier={l.score} />
                      </div>
                      <div className="mt-1 capitalize text-slate-500">{l.need || "Unknown service"} · {l.points} pts</div>
                    </div>
                  ))}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

import { useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Background, Controls, ReactFlow, type Edge, type Node } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { api } from "@/api/endpoints";
import { extractApiError } from "@/api/client";
import { EmptyState, ErrorState, PageHeader } from "@/components/States";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

const BASE_NODES: Array<{ id: string; label: string; x: number; y: number }> = [
  { id: "intake", label: "Intake", x: 20, y: 120 },
  { id: "idempotency", label: "Idempotency", x: 180, y: 120 },
  { id: "identity", label: "Identity", x: 350, y: 120 },
  { id: "guardrails", label: "Guardrails", x: 510, y: 120 },
  { id: "qualify", label: "AI Qualify", x: 680, y: 40 },
  { id: "screened_qualification", label: "Screened Qualify", x: 680, y: 200 },
  { id: "validate", label: "Validate Schema", x: 870, y: 120 },
  { id: "clarify", label: "Clarify", x: 1050, y: 40 },
  { id: "score_and_route", label: "Score & Route", x: 1050, y: 160 },
  { id: "store_invite", label: "Booking / Invite", x: 1250, y: 20 },
  { id: "store_follow_up", label: "Follow-up", x: 1250, y: 100 },
  { id: "store_park", label: "Park Cold", x: 1250, y: 180 },
  { id: "store_review", label: "Hold Review", x: 1250, y: 260 },
  { id: "human_review", label: "Human Review", x: 1450, y: 260 },
  { id: "finalize", label: "Finalize", x: 1640, y: 140 },
];

const BASE_EDGES: Edge[] = [
  { id: "e1", source: "intake", target: "idempotency" },
  { id: "e2", source: "idempotency", target: "identity" },
  { id: "e3", source: "identity", target: "guardrails" },
  { id: "e4", source: "guardrails", target: "qualify", label: "normal" },
  { id: "e5", source: "guardrails", target: "screened_qualification", label: "risk" },
  { id: "e6", source: "qualify", target: "validate" },
  { id: "e7", source: "screened_qualification", target: "validate" },
  { id: "e8", source: "validate", target: "clarify", label: "missing" },
  { id: "e9", source: "validate", target: "score_and_route" },
  { id: "e10", source: "clarify", target: "score_and_route" },
  { id: "e11", source: "score_and_route", target: "store_invite", label: "Hot" },
  { id: "e12", source: "score_and_route", target: "store_follow_up", label: "Warm" },
  { id: "e13", source: "score_and_route", target: "store_park", label: "Cold" },
  { id: "e14", source: "score_and_route", target: "store_review", label: "Review" },
  { id: "e15", source: "store_review", target: "human_review", label: "interrupt" },
  { id: "e16", source: "store_invite", target: "finalize" },
  { id: "e17", source: "store_follow_up", target: "finalize" },
  { id: "e18", source: "store_park", target: "finalize" },
  { id: "e19", source: "human_review", target: "finalize" },
];

export function Workflow() {
  const [params] = useSearchParams();
  const [wfId, setWfId] = useState(params.get("id") || "");
  const [selectedNode, setSelectedNode] = useState<string | null>(null);

  const { data: status, error, isFetching, refetch } = useQuery({
    queryKey: ["workflow", wfId],
    queryFn: () => api.workflowStatus(wfId.trim()),
    enabled: Boolean(wfId.trim()),
    retry: false,
  });

  const { data: traces = [] } = useQuery({
    queryKey: ["workflowHistory", wfId],
    queryFn: () => api.workflowHistory(wfId.trim()),
    enabled: Boolean(wfId.trim() && status),
    retry: false,
  });

  const completed = useMemo(() => new Set<string>(status?.completed_nodes || []), [status]);

  const nodes: Node[] = useMemo(
    () =>
      BASE_NODES.map((n) => {
        const isCurrent = status?.current_node === n.id;
        const isDone = completed.has(n.id);
        return {
          id: n.id,
          position: { x: n.x, y: n.y },
          data: { label: n.label },
          style: {
            borderRadius: 8,
            padding: "6px 10px",
            fontSize: 12,
            fontWeight: 600,
            border: isCurrent ? "2px solid #4F46E5" : isDone ? "1.5px solid #16A34A" : "1px solid #CBD5E1",
            background: isCurrent ? "#EEF2FF" : isDone ? "#ECFDF5" : "#FFFFFF",
            color: isCurrent ? "#3730A3" : isDone ? "#166534" : "#334155",
          },
        };
      }),
    [status, completed]
  );

  const activeTrace = traces.find((t: Record<string, unknown>) => t.node === selectedNode);

  return (
    <div className="space-y-6">
      <PageHeader title="AI Workflow" subtitle="Interactive LangGraph execution visualization, conditional branches, and node trace details." />

      <div className="flex gap-2 rounded-xl border border-slate-200 bg-white p-3 dark:border-slate-800 dark:bg-slate-900">
        <Input
          value={wfId}
          onChange={(e) => setWfId(e.target.value)}
          placeholder="Paste a LangGraph workflow UUID (e.g. from Lead Simulator)..."
          className="h-8 flex-1 text-xs"
        />
        <Button onClick={() => refetch()} disabled={!wfId.trim() || isFetching} size="sm">
          Inspect
        </Button>
      </div>

      {error && <ErrorState message={extractApiError(error)} />}

      <div className="h-[380px] w-full overflow-hidden rounded-xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
        <ReactFlow
          nodes={nodes}
          edges={BASE_EDGES}
          fitView
          onNodeClick={(_, node) => setSelectedNode(node.id)}
        >
          <Background />
          <Controls />
        </ReactFlow>
      </div>

      {!wfId.trim() ? (
        <EmptyState title="No workflow selected" description="Run a lead in the Lead Simulator and click 'Inspect Workflow' or paste a workflow UUID above." />
      ) : activeTrace ? (
        <div className="rounded-xl border border-slate-200 bg-white p-5 text-xs dark:border-slate-800 dark:bg-slate-900">
          <h3 className="mb-2 text-sm font-semibold">Node Trace: {String(activeTrace.node)}</h3>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div><span className="text-slate-500">Result:</span> <span className="font-medium">{String(activeTrace.result)}</span></div>
            <div><span className="text-slate-500">Duration:</span> <span className="font-medium tabular-nums">{String(activeTrace.duration_ms)} ms</span></div>
            <div><span className="text-slate-500">Provider:</span> <span className="font-medium">{String(activeTrace.provider || "—")}</span></div>
            <div><span className="text-slate-500">Prompt:</span> <span className="font-medium">{String(activeTrace.prompt_version || "—")}</span></div>
          </div>
        </div>
      ) : status ? (
        <div className="rounded-xl border border-slate-200 bg-white p-5 text-xs dark:border-slate-800 dark:bg-slate-900">
          <div className="font-semibold">Workflow Status: {status.workflow_status} · CRM Status: {status.crm_status}</div>
          <p className="mt-1 text-slate-500">Click any node in the graph above to view its persisted execution timing and metadata.</p>
        </div>
      ) : null}
    </div>
  );
}

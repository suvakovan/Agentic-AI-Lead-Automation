import { useQuery } from "@tanstack/react-query";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Activity, CheckCircle2, Flame, ShieldCheck } from "lucide-react";
import { api } from "../api/endpoints";
import { extractApiError } from "../api/client";
import { MetricCard } from "../components/MetricCard";
import { EmptyState, ErrorState, LoadingSkeleton, PageHeader } from "../components/States";

export function Evaluation() {
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["evalSummary"],
    queryFn: api.evalSummary,
    retry: false,
  });

  if (isLoading) return <LoadingSkeleton rows={6} />;
  if (error) return <ErrorState message={extractApiError(error)} onRetry={() => refetch()} />;
  if (!data || data.status === "no_evaluation_runs") {
    return (
      <EmptyState
        title="No evaluation runs found"
        description="Run `python -m evaluation.run --mode offline` in the backend to generate Phase 10 metrics."
      />
    );
  }

  const cm = data.classification_metrics;
  const hot = cm?.hot_lead_analysis || {};
  const ext = data.extraction_metrics || {};
  const rt = data.routing_metrics || {};
  const saf = data.guardrail_metrics || {};
  const lat = data.latency_metrics || {};
  const comp = data.comparison || {};
  const failures = data.failure_analysis || [];

  const perClassData = ["Hot", "Warm", "Cold"].map((c) => ({
    name: c,
    Precision: Math.round((cm?.per_class?.[c]?.precision || 0) * 1000) / 10,
    Recall: Math.round((cm?.per_class?.[c]?.recall || 0) * 1000) / 10,
    F1: Math.round((cm?.per_class?.[c]?.f1 || 0) * 1000) / 10,
  }));

  const downloadJson = () => {
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${data.run_id || "evaluation"}_summary.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="AI Evaluation"
        subtitle={`Run ${data.run_id} · Dataset ${data.dataset_version} (${data.total_scenarios} scenarios) · Mode: ${String(data.execution_mode).toUpperCase()}`}
        actions={
          <button onClick={downloadJson} className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800">
            Download JSON
          </button>
        }
      />

      <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-2.5 text-xs text-amber-800 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-200">
        Execution Mode: <strong>{String(data.execution_mode).toUpperCase()}</strong> — Offline/replay results measure deterministic rules and fixtures, not live LLM performance.
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <MetricCard label="Overall Accuracy" value={`${((cm?.accuracy || 0) * 100).toFixed(1)}%`} icon={CheckCircle2} context={`Macro F1: ${(cm?.macro_f1 || 0).toFixed(3)}`} />
        <MetricCard label="Hot Lead Recall" value={`${((hot.hot_recall || 0) * 100).toFixed(1)}%`} icon={Flame} accent="text-red-600" context={`${hot.correctly_detected || 0}/${hot.total_actual_hot || 0} detected`} />
        <MetricCard label="Field Extraction" value={`${((ext.overall_accuracy || 0) * 100).toFixed(1)}%`} icon={Activity} accent="text-indigo-600" context={`Populated: ${((ext.populated_accuracy || 0) * 100).toFixed(1)}%`} />
        <MetricCard label="Routing & Safety" value={`${((rt.routing_accuracy || 0) * 100).toFixed(1)}%`} icon={ShieldCheck} accent="text-emerald-600" context={`Opt-out: ${((saf.opt_out_compliance || 0) * 100).toFixed(0)}% · Mean ${lat.mean_ms}ms`} />
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
          <h2 className="mb-3 text-sm font-semibold">3 × 3 Confusion Matrix</h2>
          <table className="w-full border-collapse text-center text-xs tabular-nums">
            <thead>
              <tr className="border-b border-slate-200 text-slate-500">
                <th className="py-2 text-left">Actual \ Predicted</th>
                <th className="py-2">Hot</th>
                <th className="py-2">Warm</th>
                <th className="py-2">Cold</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {["Hot", "Warm", "Cold"].map((actual) => (
                <tr key={actual}>
                  <td className="py-2.5 text-left font-semibold">{actual}</td>
                  {["Hot", "Warm", "Cold"].map((pred) => {
                    const val = cm?.confusion_matrix?.[actual]?.[pred] ?? 0;
                    const diag = actual === pred;
                    return (
                      <td key={pred} className={`py-2.5 font-semibold ${diag ? "bg-emerald-50 text-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-300" : val > 0 ? "bg-red-50 text-red-700 dark:bg-red-950/40" : ""}`}>
                        {val}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
          <h2 className="mb-3 text-sm font-semibold">Per-Class Precision, Recall & F1 (%)</h2>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={perClassData}>
                <XAxis dataKey="name" tick={{ fontSize: 11 }} />
                <YAxis domain={[0, 100]} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="Precision" fill="#4F46E5" />
                <Bar dataKey="Recall" fill="#0D9488" />
                <Bar dataKey="F1" fill="#D97706" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
        <h2 className="mb-3 text-sm font-semibold">Prompt Comparison (Recommended: {data.recommended_prompt})</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs tabular-nums">
            <thead className="border-b border-slate-200 text-slate-500">
              <tr>
                <th className="py-2 pr-4">Prompt</th>
                <th className="py-2 pr-4">Accuracy</th>
                <th className="py-2 pr-4">Hot Prec</th>
                <th className="py-2 pr-4">Hot Recall</th>
                <th className="py-2 pr-4">Macro F1</th>
                <th className="py-2 pr-4">Routing</th>
                <th className="py-2 pr-4">Mean Latency</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {Object.entries(comp as Record<string, Record<string, number>>).map(([pv, m]) => (
                <tr key={pv} className={pv === data.recommended_prompt ? "bg-emerald-50/40 dark:bg-emerald-950/20" : ""}>
                  <td className="py-2.5 pr-4 font-semibold">{pv}</td>
                  <td className="py-2.5 pr-4">{((m.accuracy || 0) * 100).toFixed(1)}%</td>
                  <td className="py-2.5 pr-4">{((m.hot_precision || 0) * 100).toFixed(1)}%</td>
                  <td className="py-2.5 pr-4">{((m.hot_recall || 0) * 100).toFixed(1)}%</td>
                  <td className="py-2.5 pr-4">{(m.macro_f1 || 0).toFixed(3)}</td>
                  <td className="py-2.5 pr-4">{((m.routing_accuracy || 0) * 100).toFixed(1)}%</td>
                  <td className="py-2.5 pr-4">{m.avg_latency_ms} ms</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {failures.length > 0 && (
        <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
          <h2 className="mb-3 text-sm font-semibold">Failure Analysis ({failures.length})</h2>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 text-slate-500">
                <tr>
                  <th className="py-2 pr-3">Scenario</th>
                  <th className="py-2 pr-3">Expected</th>
                  <th className="py-2 pr-3">Predicted</th>
                  <th className="py-2 pr-3">Failure Category</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {failures.slice(0, 15).map((f: Record<string, string>) => (
                  <tr key={f.scenario_id}>
                    <td className="py-2 pr-3 font-mono">{f.scenario_id}</td>
                    <td className="py-2 pr-3">{f.expected_classification} / {f.expected_action}</td>
                    <td className="py-2 pr-3">{f.predicted_classification || "None"} / {f.actual_action || "None"}</td>
                    <td className="py-2 pr-3 text-red-600">{f.failure_category}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}

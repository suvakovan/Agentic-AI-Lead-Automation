import { Globe, Instagram, MessageCircle } from "lucide-react";

const CLASS_STYLES: Record<string, string> = {
  Hot: "bg-red-50 text-red-700 border-red-200 dark:bg-red-950/40 dark:text-red-300 dark:border-red-800",
  Warm: "bg-amber-50 text-amber-700 border-amber-200 dark:bg-amber-950/40 dark:text-amber-300 dark:border-amber-800",
  Cold: "bg-blue-50 text-blue-700 border-blue-200 dark:bg-blue-950/40 dark:text-blue-300 dark:border-blue-800",
};

const STATUS_STYLES: Record<string, string> = {
  Invited: "bg-emerald-50 text-emerald-700 border-emerald-200",
  "Followed up": "bg-amber-50 text-amber-700 border-amber-200",
  Review: "bg-violet-50 text-violet-700 border-violet-200",
  Assigned: "bg-violet-50 text-violet-700 border-violet-200",
  "Opted out": "bg-slate-100 text-slate-600 border-slate-300",
  Parked: "bg-slate-100 text-slate-600 border-slate-200",
  "Time requested": "bg-teal-50 text-teal-700 border-teal-200",
  Closed: "bg-slate-100 text-slate-700 border-slate-300",
};

export function ClassificationBadge({ tier }: { tier: string }) {
  const cls = CLASS_STYLES[tier] || "bg-slate-100 text-slate-700 border-slate-200";
  return (
    <span className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium ${cls}`}>
      {tier}
    </span>
  );
}

export function StatusBadge({ status }: { status: string }) {
  const cls = STATUS_STYLES[status] || "bg-slate-100 text-slate-700 border-slate-200";
  return (
    <span className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium ${cls}`}>
      {status}
    </span>
  );
}

export function LeadScore({ points }: { points: number }) {
  const color = points >= 90 ? "bg-red-500" : points >= 50 ? "bg-amber-500" : "bg-blue-500";
  return (
    <div className="flex items-center gap-2 tabular-nums">
      <div className="h-1.5 w-12 overflow-hidden rounded-full bg-slate-200 dark:bg-slate-700">
        <div className={`h-full ${color}`} style={{ width: `${Math.min(100, Math.max(0, points))}%` }} />
      </div>
      <span className="text-xs font-semibold">{points}</span>
    </div>
  );
}

export function SourceBadge({ source }: { source: string }) {
  if (source === "instagram") {
    return (
      <span className="inline-flex items-center gap-1 text-xs text-slate-600 dark:text-slate-300">
        <Instagram className="h-3.5 w-3.5 text-pink-600" />
        Instagram
      </span>
    );
  }
  if (source === "whatsapp") {
    return (
      <span className="inline-flex items-center gap-1 text-xs text-slate-600 dark:text-slate-300">
        <MessageCircle className="h-3.5 w-3.5 text-emerald-600" />
        WhatsApp
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 text-xs text-slate-600 dark:text-slate-300">
      <Globe className="h-3.5 w-3.5 text-indigo-600" />
      Website
    </span>
  );
}

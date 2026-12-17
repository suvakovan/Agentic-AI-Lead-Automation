import { useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  BarChart3,
  Calendar,
  FlaskConical,
  GitBranch,
  Inbox,
  LayoutDashboard,
  Menu,
  MessageSquare,
  Moon,
  Plus,
  Search,
  Settings as SettingsIcon,
  ShieldCheck,
  Sun,
  TrendingUp,
  X,
} from "lucide-react";
import { api } from "../api/endpoints";
import { getStaffRole } from "../api/client";

const NAV_GROUPS = [
  {
    label: "WORKSPACE",
    items: [
      { to: "/", label: "Overview", icon: LayoutDashboard },
      { to: "/leads", label: "Leads", icon: Inbox },
      { to: "/conversations", label: "Conversations", icon: MessageSquare },
      { to: "/meetings", label: "Meetings", icon: Calendar },
    ],
  },
  {
    label: "AI OPERATIONS",
    items: [
      { to: "/simulator", label: "Lead Simulator", icon: FlaskConical },
      { to: "/workflow", label: "AI Workflow", icon: GitBranch },
      { to: "/automation", label: "Automation", icon: Activity },
      { to: "/human-review", label: "Human Review", icon: ShieldCheck, badge: true },
      { to: "/evaluation", label: "AI Evaluation", icon: BarChart3 },
    ],
  },
  {
    label: "INSIGHTS",
    items: [
      { to: "/analytics", label: "Analytics", icon: TrendingUp },
      { to: "/activity", label: "Activity Logs", icon: Activity },
    ],
  },
  {
    label: "SYSTEM",
    items: [{ to: "/settings", label: "Settings", icon: SettingsIcon }],
  },
];

function RelayLogo() {
  return (
    <svg viewBox="0 0 28 28" className="h-7 w-7 shrink-0" aria-hidden="true">
      <rect width="28" height="28" rx="7" fill="#4F46E5" />
      <circle cx="8" cy="14" r="2.3" fill="#FFFFFF" />
      <circle cx="19" cy="8.5" r="2.3" fill="#5EEAD4" />
      <circle cx="19" cy="19.5" r="2.3" fill="#FFFFFF" />
      <path d="M10.1 12.9L16.9 9.6M10.1 15.1L16.9 18.4" stroke="#E0E7FF" strokeWidth="1.7" strokeLinecap="round" />
    </svg>
  );
}

export function AppShell() {
  const [mobileOpen, setMobileOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const [dark, setDark] = useState(false);
  const [search, setSearch] = useState("");
  const navigate = useNavigate();
  const location = useLocation();

  const { data: health } = useQuery({ queryKey: ["health"], queryFn: api.health, retry: 1, refetchInterval: 30000 });
  const { data: runtime } = useQuery({ queryKey: ["runtime"], queryFn: api.runtimeSettings, retry: 1 });
  const { data: summary } = useQuery({ queryKey: ["analyticsSummary"], queryFn: api.analyticsSummary, retry: 1 });

  const toggleDark = () => {
    document.documentElement.classList.toggle("dark");
    setDark(!dark);
  };

  const onSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    navigate(`/leads?search=${encodeURIComponent(search.trim())}`);
  };

  const pendingReviews = summary?.pending_reviews ?? 0;
  const pageName =
    NAV_GROUPS.flatMap((g) => g.items).find((i) => i.to === location.pathname)?.label || "Lead Workspace";

  return (
    <div className="flex min-h-screen bg-[var(--bg-app)] text-[var(--text-primary)]">
      {mobileOpen && (
        <div className="fixed inset-0 z-30 bg-black/40 lg:hidden" onClick={() => setMobileOpen(false)} />
      )}

      <aside
        className={`fixed inset-y-0 left-0 z-40 flex flex-col border-r border-[var(--border-subtle)] bg-[var(--bg-surface)] transition-all lg:static ${
          mobileOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0"
        } ${collapsed ? "lg:w-16" : "w-60"}`}
      >
        <div className="flex h-14 items-center justify-between border-b border-[var(--border-subtle)] px-4">
          <div className="flex items-center gap-2.5 overflow-hidden">
            <RelayLogo />
            {!collapsed && <span className="font-semibold tracking-tight text-slate-900 dark:text-white">Relay AI</span>}
          </div>
          <button
            onClick={() => (mobileOpen ? setMobileOpen(false) : setCollapsed(!collapsed))}
            className="rounded-md p-1 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
            aria-label="Toggle sidebar"
          >
            {mobileOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
          </button>
        </div>

        <nav className="flex-1 space-y-5 overflow-y-auto px-2.5 py-4">
          {NAV_GROUPS.map((group) => (
            <div key={group.label}>
              {!collapsed && (
                <div className="mb-1.5 px-2.5 text-[11px] font-semibold tracking-wider text-slate-400">
                  {group.label}
                </div>
              )}
              <div className="space-y-0.5">
                {group.items.map((item) => {
                  const Icon = item.icon;
                  return (
                    <NavLink
                      key={item.to}
                      to={item.to}
                      end={item.to === "/"}
                      onClick={() => setMobileOpen(false)}
                      className={({ isActive }) =>
                        `flex items-center justify-between rounded-lg px-2.5 py-2 text-sm font-medium transition-colors ${
                          isActive
                            ? "bg-indigo-50 text-indigo-700 dark:bg-indigo-950/60 dark:text-indigo-300"
                            : "text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
                        }`
                      }
                    >
                      <span className="flex items-center gap-2.5">
                        <Icon className="h-4 w-4 shrink-0" />
                        {!collapsed && <span>{item.label}</span>}
                      </span>
                      {!collapsed && item.badge && pendingReviews > 0 && (
                        <span className="rounded-full bg-violet-100 px-2 py-0.5 text-[11px] font-semibold tabular-nums text-violet-700">
                          {pendingReviews}
                        </span>
                      )}
                    </NavLink>
                  );
                })}
              </div>
            </div>
          ))}
        </nav>

        <div className="border-t border-[var(--border-subtle)] p-3 text-xs">
          <div className="flex items-center gap-2">
            <span className={`h-2 w-2 rounded-full ${health?.status === "ok" ? "bg-emerald-500" : "bg-red-500"}`} />
            {!collapsed && (
              <span className="font-medium text-slate-700 dark:text-slate-200">
                {health?.status === "ok" ? "Backend Connected" : "Backend Offline"}
              </span>
            )}
          </div>
          {!collapsed && (
            <div className="mt-1 text-slate-500">
              Role: <span className="font-medium">{getStaffRole()}</span>
            </div>
          )}
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex h-14 items-center justify-between gap-3 border-b border-[var(--border-subtle)] bg-[var(--bg-surface)] px-4 lg:px-6">
          <div className="flex items-center gap-3">
            <button onClick={() => setMobileOpen(true)} className="rounded-md p-1.5 text-slate-500 hover:bg-slate-100 lg:hidden" aria-label="Open menu">
              <Menu className="h-5 w-5" />
            </button>
            <div className="hidden items-center gap-1.5 text-xs text-slate-500 sm:flex">
              <span>Relay AI</span>
              <span>/</span>
              <span className="font-medium text-slate-900 dark:text-slate-100">{pageName}</span>
            </div>
            {runtime && (
              <span className="rounded-md border border-teal-200 bg-teal-50 px-2 py-0.5 text-[11px] font-medium text-teal-700 dark:border-teal-800 dark:bg-teal-950/50 dark:text-teal-300">
                Mode: {runtime.mode} · {runtime.delivery_mode}
              </span>
            )}
          </div>

          <div className="flex items-center gap-2">
            <form onSubmit={onSearchSubmit} className="relative hidden md:block">
              <Search className="absolute top-2.5 left-2.5 h-3.5 w-3.5 text-slate-400" />
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search leads..."
                className="h-8 w-52 rounded-lg border border-slate-200 bg-slate-50 pr-3 pl-8 text-xs focus:border-indigo-500 focus:outline-none dark:border-slate-700 dark:bg-slate-800"
              />
            </form>
            <button
              onClick={toggleDark}
              className="rounded-lg border border-slate-200 p-1.5 text-slate-600 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
              aria-label="Toggle theme"
            >
              {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
            <button
              onClick={() => navigate("/simulator")}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#4F46E5] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#4338CA]"
            >
              <Plus className="h-3.5 w-3.5" />
              New Lead
            </button>
          </div>
        </header>

        <main className="mx-auto w-full max-w-7xl flex-1 p-4 lg:p-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}

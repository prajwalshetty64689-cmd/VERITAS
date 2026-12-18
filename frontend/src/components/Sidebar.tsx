import {
  Sparkles,
  Search,
  FileCheck2,
  GitBranch,
  ClipboardCheck,
  History,
  Activity,
  X,
  PanelLeftClose,
  PanelLeftOpen,
  ShieldCheck,
} from "lucide-react";

export type MenuSection =
  | "ask"
  | "verify"
  | "report"
  | "pipeline"
  | "review"
  | "history"
  | "system";

interface SidebarProps {
  activeMenu: MenuSection;
  onSelectMenu: (section: MenuSection) => void;
  hasActiveClaim: boolean;
  claimsCount: number;
  mobileOpen: boolean;
  onCloseMobile: () => void;
  collapsed: boolean;
  onToggleCollapse: () => void;
}

interface NavItem {
  id: MenuSection;
  label: string;
  description: string;
  icon: typeof Search;
  requiresClaim?: boolean;
  badge?: string | number;
}

export function Sidebar({
  activeMenu,
  onSelectMenu,
  hasActiveClaim,
  claimsCount,
  mobileOpen,
  onCloseMobile,
  collapsed,
  onToggleCollapse,
}: SidebarProps) {
  const items: NavItem[] = [
    {
      id: "ask",
      label: "AI Search & Chat",
      description: "4 parallel agents (Free)",
      icon: Sparkles,
    },
    {
      id: "verify",
      label: "Verify Claim",
      description: "Fact-check console",
      icon: Search,
    },
    {
      id: "report",
      label: "Verification Report",
      description: "Verdict & citations",
      icon: FileCheck2,
      requiresClaim: true,
    },
    {
      id: "pipeline",
      label: "Agent Pipeline",
      description: "LangGraph trace",
      icon: GitBranch,
      requiresClaim: true,
    },
    {
      id: "review",
      label: "Human Review",
      description: "Audit & override",
      icon: ClipboardCheck,
      requiresClaim: true,
    },
    {
      id: "history",
      label: "Claim History",
      description: "Workspace archive",
      icon: History,
      badge: claimsCount > 0 ? claimsCount : undefined,
    },
    {
      id: "system",
      label: "System & APIs",
      description: "LLM & Vector DB",
      icon: Activity,
    },
  ];

  const handleSelect = (id: MenuSection) => {
    onSelectMenu(id);
    onCloseMobile();
  };

  const renderNavItems = (isCompact: boolean) => (
    <div className="space-y-1.5">
      {!isCompact && (
        <p className="px-3 pb-2 text-[10px] font-semibold uppercase tracking-widest text-slate-500">
          Navigation
        </p>
      )}
      {items.map((item) => {
        const Icon = item.icon;
        const isActive = activeMenu === item.id;
        const disabled = Boolean(item.requiresClaim && !hasActiveClaim);

        return (
          <button
            key={item.id}
            type="button"
            disabled={disabled}
            title={isCompact ? item.label : undefined}
            onClick={() => handleSelect(item.id)}
            className={`group relative flex w-full items-center ${
              isCompact ? "justify-center px-2 py-3" : "justify-between gap-3 px-3.5 py-2.5"
            } rounded-xl text-left transition-all duration-200 ${
              isActive
                ? "bg-gradient-to-r from-rose-600 to-indigo-600 text-white shadow-lg shadow-rose-600/20 ring-1 ring-white/15"
                : disabled
                ? "cursor-not-allowed text-slate-600 opacity-45"
                : "text-slate-300 hover:bg-white/[0.06] hover:text-white"
            }`}
          >
            <div className={`flex min-w-0 items-center ${isCompact ? "" : "gap-3"}`}>
              <Icon
                className={`h-[18px] w-[18px] shrink-0 transition-transform duration-200 group-hover:scale-105 ${
                  isActive ? "text-white" : disabled ? "text-slate-600" : "text-slate-400 group-hover:text-rose-400"
                }`}
              />
              {!isCompact && (
                <div className="min-w-0">
                  <div className="truncate text-sm font-medium leading-tight">{item.label}</div>
                  <div
                    className={`mt-0.5 truncate text-[11px] ${
                      isActive ? "text-rose-100/90" : "text-slate-500"
                    }`}
                  >
                    {item.description}
                  </div>
                </div>
              )}
            </div>
            {!isCompact && item.badge !== undefined && (
              <span
                className={`shrink-0 rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                  isActive ? "bg-white/20 text-white" : "bg-slate-800 text-slate-300"
                }`}
              >
                {item.badge}
              </span>
            )}
          </button>
        );
      })}
    </div>
  );

  return (
    <>
      {/* Desktop Collapsible Animated Sidebar */}
      <aside
        className={`hidden shrink-0 border-r border-white/[0.08] bg-[#040712]/45 backdrop-blur-lg transition-all duration-300 ease-out lg:block ${
          collapsed ? "w-20" : "w-72"
        }`}
      >
        <div className="sticky top-[61px] flex h-[calc(100vh-61px)] flex-col justify-between p-3.5">
          <div className="overflow-y-auto">{renderNavItems(collapsed)}</div>

          <div className="space-y-3 border-t border-white/[0.07] pt-3">
            {!collapsed && (
              <div className="rounded-xl border border-white/[0.06] bg-white/[0.03] p-3 text-[11px] text-slate-400">
                <p className="font-medium text-slate-200">Multi-Agent Engine</p>
                <p className="mt-1 leading-relaxed text-slate-400">
                  7 specialized LangGraph agents with vector grounding & human review.
                </p>
              </div>
            )}
            <button
              type="button"
              onClick={onToggleCollapse}
              className="flex w-full items-center justify-center gap-2 rounded-xl border border-white/[0.08] bg-white/[0.03] px-3 py-2 text-xs font-medium text-slate-300 transition hover:bg-white/[0.08] hover:text-white"
            >
              {collapsed ? (
                <PanelLeftOpen className="h-4 w-4 text-rose-400" />
              ) : (
                <>
                  <PanelLeftClose className="h-4 w-4 text-slate-400" />
                  <span>Collapse Menu</span>
                </>
              )}
            </button>
          </div>
        </div>
      </aside>

      {/* Mobile Smooth Sliding Drawer */}
      <div
        className={`fixed inset-0 z-50 lg:hidden transition-all duration-300 ${
          mobileOpen ? "pointer-events-auto visible" : "pointer-events-none invisible"
        }`}
        aria-hidden={!mobileOpen}
      >
        <div
          onClick={onCloseMobile}
          className={`fixed inset-0 bg-black/70 backdrop-blur-sm transition-opacity duration-300 ${
            mobileOpen ? "opacity-100" : "opacity-0"
          }`}
        />
        <aside
          className={`relative z-50 flex h-full w-72 max-w-[85vw] flex-col border-r border-white/10 bg-[#090f1f]/95 shadow-2xl backdrop-blur-xl transition-transform duration-300 ease-out ${
            mobileOpen ? "translate-x-0" : "-translate-x-full"
          }`}
        >
          <div className="flex items-center justify-between border-b border-white/10 px-4 py-4">
            <div className="flex items-center gap-2.5">
              <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-rose-500/20 text-rose-400 ring-1 ring-rose-500/40">
                <ShieldCheck className="h-4 w-4" />
              </div>
              <span className="text-sm font-semibold tracking-tight text-white">VERITAS Menu</span>
            </div>
            <button
              type="button"
              onClick={onCloseMobile}
              aria-label="Close navigation"
              className="rounded-lg border border-white/10 bg-white/5 p-1.5 text-slate-400 hover:text-white"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
          <div className="flex-1 overflow-y-auto p-4">{renderNavItems(false)}</div>
        </aside>
      </div>
    </>
  );
}

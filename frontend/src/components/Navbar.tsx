import { ShieldCheck, LogOut, Menu } from "lucide-react";
import type { HealthInfo, User } from "../types/veritas";
import type { MenuSection } from "./Sidebar";

interface NavbarProps {
  user: User;
  health: HealthInfo | null;
  activeMenu: MenuSection;
  hasActiveClaim: boolean;
  onSelectMenu: (section: MenuSection) => void;
  onLogout: () => void;
  onToggleMobileMenu: () => void;
}

const TOP_LINKS: { id: MenuSection; label: string; requiresClaim?: boolean }[] = [
  { id: "ask", label: "AI Chat" },
  { id: "verify", label: "Verify" },
  { id: "report", label: "Report", requiresClaim: true },
  { id: "pipeline", label: "Pipeline", requiresClaim: true },
  { id: "review", label: "Review", requiresClaim: true },
  { id: "history", label: "History" },
  { id: "system", label: "System" },
];

export function Navbar({
  user,
  health,
  activeMenu,
  hasActiveClaim,
  onSelectMenu,
  onLogout,
  onToggleMobileMenu,
}: NavbarProps) {
  const initials = user.full_name
    .split(" ")
    .map((p) => p[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();

  return (
    <header className="sticky top-0 z-30 border-b border-white/[0.08] bg-[#040712]/70 backdrop-blur-xl">
      <div className="flex items-center justify-between px-4 py-3 sm:px-6">
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={onToggleMobileMenu}
            aria-label="Open menu"
            className="rounded-xl border border-white/10 bg-white/5 p-2 text-slate-300 transition hover:bg-white/10 hover:text-white lg:hidden"
          >
            <Menu className="h-4 w-4" />
          </button>

          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-rose-500/15 text-rose-400 ring-1 ring-rose-500/35">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <div className="flex items-center gap-2.5">
            <span className="text-base font-bold tracking-[0.14em] text-white">VERITAS</span>
            <span className="hidden rounded-full border border-white/10 bg-white/[0.05] px-2.5 py-0.5 text-[11px] font-medium text-slate-300 sm:inline-block">
              {user.workspace_name || "Workspace"}
            </span>
          </div>
        </div>

        <nav className="hidden items-center gap-1 xl:flex">
          {TOP_LINKS.map((link) => {
            const active = activeMenu === link.id;
            const disabled = Boolean(link.requiresClaim && !hasActiveClaim);
            return (
              <button
                key={link.id}
                type="button"
                disabled={disabled}
                onClick={() => onSelectMenu(link.id)}
                className={`relative px-3 py-1.5 text-xs font-medium tracking-wide transition ${
                  active
                    ? "text-white"
                    : disabled
                    ? "cursor-not-allowed text-slate-600"
                    : "text-slate-400 hover:text-white"
                }`}
              >
                {link.label}
                {active && (
                  <span className="absolute inset-x-2 -bottom-0.5 h-[2px] rounded-full bg-rose-500 shadow-[0_0_8px_rgba(244,63,94,0.8)]" />
                )}
              </button>
            );
          })}
        </nav>

        <div className="flex items-center gap-3">
          {health && (
            <span className="hidden items-center gap-2 rounded-full border border-emerald-500/25 bg-emerald-500/10 px-3 py-1 text-[11px] font-medium text-emerald-300 md:inline-flex">
              <span className="relative flex h-2 w-2">
                <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-75" />
                <span className="relative inline-flex h-2 w-2 rounded-full bg-emerald-400" />
              </span>
              {health.llm_provider} • {health.database_backend}
            </span>
          )}

          <div className="flex items-center gap-2.5 border-l border-white/10 pl-3">
            <div className="flex h-8 w-8 items-center justify-center rounded-full bg-gradient-to-br from-rose-500 to-indigo-600 text-xs font-bold text-white ring-2 ring-white/10">
              {initials || "U"}
            </div>
            <button
              onClick={onLogout}
              className="inline-flex items-center gap-1.5 rounded-full border border-rose-500/35 bg-rose-500/15 px-3.5 py-1.5 text-xs font-medium text-rose-200 transition hover:bg-rose-500/25 hover:text-white"
            >
              <LogOut className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Sign out</span>
            </button>
          </div>
        </div>
      </div>
    </header>
  );
}

import { History, Trash2, ArrowRight } from "lucide-react";
import type { ClaimSummary } from "../types/veritas";

interface ClaimHistoryListProps {
  claims: ClaimSummary[];
  selectedId?: string;
  onSelect: (claimId: string) => void;
  onDelete: (claimId: string) => void;
}

export function ClaimHistoryList({ claims, selectedId, onSelect, onDelete }: ClaimHistoryListProps) {
  return (
    <section className="grand-card animate-fadeSlideUp rounded-2xl p-6">
      <div className="mb-5 flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-blue-500/15 text-blue-400 ring-1 ring-blue-500/30">
            <History className="h-4 w-4" />
          </div>
          <div>
            <h2 className="text-base font-semibold text-white">Workspace Verification History</h2>
            <p className="text-xs text-slate-400">Select any past claim to reopen its report and traces.</p>
          </div>
        </div>
        <span className="rounded-full border border-white/10 bg-white/5 px-3 py-1 text-xs font-medium text-slate-300">
          {claims.length} total
        </span>
      </div>

      {claims.length === 0 ? (
        <p className="rounded-xl border border-white/[0.07] bg-slate-950/60 p-5 text-xs text-slate-400">
          No verified claims yet. Go to <strong>Verify Claim</strong> to submit your first claim.
        </p>
      ) : (
        <div className="space-y-3">
          {claims.map((item) => {
            const active = item.id === selectedId;
            return (
              <div
                key={item.id}
                className={`flex flex-wrap items-center justify-between gap-4 rounded-2xl border p-4 transition ${
                  active
                    ? "border-blue-500/50 bg-blue-500/10"
                    : "border-white/[0.07] bg-slate-950/70 hover:border-white/15"
                }`}
              >
                <button
                  type="button"
                  onClick={() => onSelect(item.id)}
                  className="min-w-0 flex-1 text-left"
                >
                  <p className="text-sm font-medium text-slate-100">{item.raw_input}</p>
                  <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-slate-400">
                    <span className="rounded-full bg-blue-500/15 px-2.5 py-0.5 font-semibold text-blue-300">
                      {item.verdict || item.status}
                    </span>
                    {item.confidence_score != null && (
                      <span>Confidence: {item.confidence_score.toFixed(1)}%</span>
                    )}
                    <span>• {item.iteration_count} loop(s)</span>
                    <span>• {new Date(item.created_at).toLocaleString()}</span>
                  </div>
                </button>

                <div className="flex shrink-0 items-center gap-2">
                  <button
                    type="button"
                    onClick={() => onSelect(item.id)}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-white/10 bg-white/5 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:border-blue-500/50 hover:bg-blue-500/15 hover:text-white"
                  >
                    Open Report <ArrowRight className="h-3.5 w-3.5" />
                  </button>
                  <button
                    type="button"
                    title="Delete claim"
                    onClick={() => onDelete(item.id)}
                    className="rounded-xl border border-white/10 bg-white/5 p-2 text-slate-400 transition hover:border-rose-500/40 hover:bg-rose-500/10 hover:text-rose-400"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}

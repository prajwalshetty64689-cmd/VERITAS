import { FormEvent, useState } from "react";
import { Search, Sparkles, Loader2, ArrowUpRight } from "lucide-react";

interface ClaimSubmitFormProps {
  isSubmitting: boolean;
  onSubmit: (claim: string, maxIterations: number, deepSearch: boolean) => Promise<void>;
}

const SAMPLE_CLAIMS = [
  "Is electric vehicle technology better for the environment?",
  "Human greenhouse gas emissions are the primary driver of recent global warming.",
  "Drinking 8 glasses of water daily is strictly required by clinical guidelines for all adults.",
];

export function ClaimSubmitForm({ isSubmitting, onSubmit }: ClaimSubmitFormProps) {
  const [claim, setClaim] = useState("");
  const [maxIterations, setMaxIterations] = useState(2);
  const [deepSearch, setDeepSearch] = useState(true);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!claim.trim() || isSubmitting) return;
    await onSubmit(claim.trim(), maxIterations, deepSearch);
  };

  return (
    <section className="grand-card animate-fadeSlideUp rounded-2xl p-6">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-lg font-semibold tracking-tight text-white">
            Verify a Claim with Multi-Agent AI
          </h2>
          <p className="mt-0.5 text-xs text-slate-400">
            Decomposes claims, discovers scholarly & official sources, cross-checks contradictions, and calculates calibrated confidence.
          </p>
        </div>
      </div>

      <form onSubmit={handleSubmit} className="space-y-4">
        <div className="relative">
          <textarea
            rows={4}
            value={claim}
            onChange={(e) => setClaim(e.target.value)}
            placeholder='Enter any factual statement or question (e.g., "Is electric vehicle technology better for the environment?")'
            className="w-full rounded-2xl border border-white/10 bg-slate-950/90 px-4 py-3.5 text-sm text-slate-100 placeholder-slate-500 shadow-inner transition focus:border-rose-500/70 focus:outline-none focus:ring-4 focus:ring-rose-500/15"
          />
          <span className="absolute bottom-3 right-3 text-[10px] text-slate-500">
            {claim.length} / 2000
          </span>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-white/[0.06] bg-slate-950/60 px-4 py-3">
          <div className="flex flex-wrap items-center gap-5 text-xs text-slate-300">
            <label className="flex items-center gap-2">
              <span className="text-slate-400">Orchestrator Depth:</span>
              <select
                value={maxIterations}
                onChange={(e) => setMaxIterations(Number(e.target.value))}
                className="rounded-lg border border-white/10 bg-slate-900 px-2.5 py-1.5 text-xs text-slate-100 focus:border-rose-500 focus:outline-none"
              >
                <option value={1}>1 pass (Fast)</option>
                <option value={2}>2 passes (Balanced)</option>
                <option value={3}>3 passes (Thorough)</option>
              </select>
            </label>

            <label className="inline-flex cursor-pointer items-center gap-2">
              <input
                type="checkbox"
                checked={deepSearch}
                onChange={(e) => setDeepSearch(e.target.checked)}
                className="h-4 w-4 rounded border-slate-600 bg-slate-900 text-rose-500 focus:ring-rose-500"
              />
              <span>Deep Academic & Official Search</span>
            </label>
          </div>

          <button
            type="submit"
            disabled={isSubmitting || claim.trim().length < 5}
            className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-rose-600 to-indigo-600 px-5 py-2.5 text-sm font-semibold text-white shadow-lg shadow-rose-600/25 transition hover:from-rose-500 hover:to-indigo-500 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {isSubmitting ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                Running 7 Agents...
              </>
            ) : (
              <>
                <Search className="h-4 w-4" />
                Verify Claim
              </>
            )}
          </button>
        </div>
      </form>

      <div className="mt-5 border-t border-white/[0.07] pt-4">
        <p className="mb-2.5 inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
          <Sparkles className="h-3.5 w-3.5 text-rose-400" /> Benchmark Claims
        </p>
        <div className="grid gap-2.5 sm:grid-cols-3">
          {SAMPLE_CLAIMS.map((sample) => (
            <button
              key={sample}
              type="button"
              onClick={() => setClaim(sample)}
              className="group flex items-start justify-between gap-2 rounded-xl border border-white/[0.07] bg-slate-950/70 p-3 text-left text-xs text-slate-300 transition hover:border-rose-500/40 hover:bg-slate-900 hover:text-white"
            >
              <span className="line-clamp-2 leading-relaxed">{sample}</span>
              <ArrowUpRight className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-500 transition group-hover:text-rose-400" />
            </button>
          ))}
        </div>
      </div>
    </section>
  );
}

import { FormEvent, useState } from "react";
import { ClipboardCheck, Check } from "lucide-react";
import type { HumanFeedback } from "../types/veritas";

interface HumanReviewPanelProps {
  claimId: string;
  feedbackItems: HumanFeedback[];
  onSubmitFeedback: (
    claimId: string,
    payload: {
      decision: "approved" | "needs_revision" | "disputed";
      reviewer_notes: string;
      adjusted_verdict?: string;
    }
  ) => Promise<void>;
}

export function HumanReviewPanel({ claimId, feedbackItems, onSubmitFeedback }: HumanReviewPanelProps) {
  const [decision, setDecision] = useState<"approved" | "needs_revision" | "disputed">("approved");
  const [notes, setNotes] = useState("");
  const [adjustedVerdict, setAdjustedVerdict] = useState("");
  const [saving, setSaving] = useState(false);
  const [savedBanner, setSavedBanner] = useState(false);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setSavedBanner(false);
    try {
      await onSubmitFeedback(claimId, {
        decision,
        reviewer_notes: notes,
        adjusted_verdict: adjustedVerdict || undefined,
      });
      setNotes("");
      setAdjustedVerdict("");
      setSavedBanner(true);
      setTimeout(() => setSavedBanner(false), 3000);
    } finally {
      setSaving(false);
    }
  };

  return (
    <section className="grand-card animate-fadeSlideUp rounded-2xl p-6">
      <div className="mb-4 flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-blue-500/15 text-blue-400 ring-1 ring-blue-500/30">
            <ClipboardCheck className="h-4 w-4" />
          </div>
          <div>
            <h3 className="text-base font-semibold text-white">Human Review & Feedback</h3>
            <p className="text-xs text-slate-400">
              Audit the AI verdict, log domain notes, or override the final determination.
            </p>
          </div>
        </div>
        {savedBanner && (
          <span className="animate-fadeIn rounded-full border border-emerald-500/30 bg-emerald-500/15 px-3 py-1 text-xs font-medium text-emerald-300">
            Review recorded
          </span>
        )}
      </div>

      <form onSubmit={handleSubmit} className="space-y-4">
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="block text-xs text-slate-300">
            <span className="mb-1.5 block font-medium">Review Decision</span>
            <select
              value={decision}
              onChange={(e) => setDecision(e.target.value as "approved" | "needs_revision" | "disputed")}
              className="w-full rounded-xl border border-white/10 bg-slate-950 px-3 py-2.5 text-xs text-slate-100 focus:border-blue-500 focus:outline-none"
            >
              <option value="approved">Approved</option>
              <option value="needs_revision">Needs Revision</option>
              <option value="disputed">Disputed</option>
            </select>
          </label>

          <label className="block text-xs text-slate-300">
            <span className="mb-1.5 block font-medium">Optional Verdict Override</span>
            <select
              value={adjustedVerdict}
              onChange={(e) => setAdjustedVerdict(e.target.value)}
              className="w-full rounded-xl border border-white/10 bg-slate-950 px-3 py-2.5 text-xs text-slate-100 focus:border-blue-500 focus:outline-none"
            >
              <option value="">Keep AI Verdict</option>
              <option value="TRUE">TRUE</option>
              <option value="MOSTLY TRUE">MOSTLY TRUE</option>
              <option value="MIXED / NUANCED">MIXED / NUANCED</option>
              <option value="MOSTLY FALSE">MOSTLY FALSE</option>
              <option value="FALSE">FALSE</option>
              <option value="INSUFFICIENT EVIDENCE">INSUFFICIENT EVIDENCE</option>
            </select>
          </label>
        </div>

        <textarea
          rows={3}
          value={notes}
          onChange={(e) => setNotes(e.target.value)}
          placeholder="Add reviewer commentary, domain caveats, or source observations..."
          className="w-full rounded-xl border border-white/10 bg-slate-950 px-3.5 py-2.5 text-xs text-slate-100 placeholder-slate-500 focus:border-blue-500 focus:outline-none"
        />

        <button
          type="submit"
          disabled={saving}
          className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-blue-600 to-indigo-600 px-4 py-2.5 text-xs font-semibold text-white shadow-md shadow-blue-600/20 transition hover:from-blue-500 hover:to-indigo-500 disabled:opacity-50"
        >
          <Check className="h-3.5 w-3.5" />
          {saving ? "Recording Review..." : "Submit Human Review"}
        </button>
      </form>

      {feedbackItems.length > 0 && (
        <div className="mt-6 space-y-2.5 border-t border-white/[0.07] pt-5">
          <h4 className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
            Review Audit Trail ({feedbackItems.length})
          </h4>
          {feedbackItems.map((fb) => (
            <div key={fb.id} className="rounded-xl border border-white/[0.07] bg-slate-950/70 px-4 py-3 text-xs">
              <div className="flex items-center justify-between">
                <span className="rounded-full bg-blue-500/15 px-2.5 py-0.5 font-semibold uppercase text-blue-300">
                  {fb.decision.replace("_", " ")}
                </span>
                <span className="text-[11px] text-slate-500">
                  {new Date(fb.created_at).toLocaleString()}
                </span>
              </div>
              {fb.adjusted_verdict && (
                <p className="mt-1.5 text-[11px] text-amber-300">Verdict adjusted to: {fb.adjusted_verdict}</p>
              )}
              {fb.reviewer_notes && <p className="mt-1.5 text-slate-200">{fb.reviewer_notes}</p>}
            </div>
          ))}
        </div>
      )}
    </section>
  );
}

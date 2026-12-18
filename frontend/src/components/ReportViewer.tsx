import { useState } from "react";
import {
  AlertTriangle,
  Download,
  ExternalLink,
  Eye,
  FileText,
  LayoutDashboard,
  Scale,
  Shield,
  Copy,
  Check,
  Award,
  Layers,
} from "lucide-react";
import { veritasApi } from "../services/api";
import type { ClaimDetail, SourceRecord } from "../types/veritas";
import { SlideOverDrawer } from "./SlideOverDrawer";

interface ReportViewerProps {
  claim: ClaimDetail;
}

type ReportTab = "overview" | "evidence" | "contradictions" | "citations";

function verdictStyle(verdict?: string | null): string {
  switch (verdict) {
    case "TRUE":
    case "MOSTLY TRUE":
      return "border-emerald-500/40 bg-emerald-500/15 text-emerald-300 shadow-emerald-500/15";
    case "FALSE":
    case "MOSTLY FALSE":
      return "border-rose-500/40 bg-rose-500/15 text-rose-300 shadow-rose-500/15";
    case "MIXED / NUANCED":
      return "border-amber-500/40 bg-amber-500/15 text-amber-300 shadow-amber-500/15";
    default:
      return "border-slate-600 bg-slate-800 text-slate-300";
  }
}

function stanceBadge(stance: string): string {
  switch (stance) {
    case "supports":
      return "bg-emerald-500/15 text-emerald-300 border-emerald-500/30";
    case "refutes":
      return "bg-rose-500/15 text-rose-300 border-rose-500/30";
    case "nuanced":
      return "bg-amber-500/15 text-amber-300 border-amber-500/30";
    default:
      return "bg-slate-800 text-slate-300 border-slate-700";
  }
}

function ConfidenceRing({ value }: { value: number }) {
  const radius = 36;
  const circumference = 2 * Math.PI * radius;
  const clamped = Math.max(0, Math.min(100, value));
  const strokeDashoffset = circumference - (clamped / 100) * circumference;

  return (
    <div className="relative flex h-24 w-24 shrink-0 items-center justify-center">
      <svg className="h-24 w-24 -rotate-90" viewBox="0 0 88 88">
        <defs>
          <linearGradient id="veritasRingGrad" x1="0%" y1="0%" x2="100%" y2="0%">
            <stop offset="0%" stopColor="#3b82f6" />
            <stop offset="100%" stopColor="#10b981" />
          </linearGradient>
        </defs>
        <circle cx="44" cy="44" r={radius} strokeWidth="7" className="fill-none stroke-slate-800" />
        <circle
          cx="44"
          cy="44"
          r={radius}
          strokeWidth="7"
          strokeLinecap="round"
          stroke="url(#veritasRingGrad)"
          strokeDasharray={circumference}
          strokeDashoffset={strokeDashoffset}
          className="fill-none transition-all duration-700 ease-out"
        />
      </svg>
      <div className="absolute text-center">
        <div className="font-mono text-base font-bold text-white">{clamped.toFixed(0)}%</div>
        <div className="text-[9px] uppercase tracking-wider text-slate-400">Confidence</div>
      </div>
    </div>
  );
}

export function ReportViewer({ claim }: ReportViewerProps) {
  const [activeTab, setActiveTab] = useState<ReportTab>("overview");
  const [inspectedSource, setInspectedSource] = useState<SourceRecord | null>(null);
  const [previewOpen, setPreviewOpen] = useState(false);
  const [copied, setCopied] = useState(false);

  const confidence = claim.confidence_score ?? 0;
  const uncertainty = claim.uncertainty_score ?? 100 - confidence;
  const sourceById = new Map(claim.sources.map((s) => [s.id, s]));
  const metrics = claim.report_json?.cross_reference_metrics;

  const sourceTypeCounts = claim.sources.reduce<Record<string, number>>((acc, s) => {
    acc[s.source_type] = (acc[s.source_type] || 0) + 1;
    return acc;
  }, {});

  const tier1Count = claim.sources.filter((s) => s.credibility_tier.startsWith("Tier 1")).length;
  const tier2Count = claim.sources.filter((s) => s.credibility_tier.startsWith("Tier 2")).length;
  const tier3Count = claim.sources.filter((s) => s.credibility_tier.startsWith("Tier 3")).length;

  const tabs: { id: ReportTab; label: string; icon: typeof LayoutDashboard; count?: number }[] = [
    { id: "overview", label: "Executive Dashboard", icon: LayoutDashboard },
    { id: "evidence", label: "Evidence Matrix", icon: Scale, count: claim.evidence_items.length },
    { id: "contradictions", label: "Contradictions", icon: AlertTriangle, count: claim.contradictions.length },
    { id: "citations", label: "Credibility & Citations", icon: Shield, count: claim.sources.length },
  ];

  const handleCopyMarkdown = async () => {
    if (!claim.report_markdown) return;
    await navigator.clipboard.writeText(claim.report_markdown);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  return (
    <div className="animate-fadeSlideUp space-y-5">
      <section className="grand-card rounded-2xl p-6">
        <div className="flex flex-wrap items-start justify-between gap-5">
          <div className="min-w-0 flex-1 space-y-2.5">
            <div className="flex flex-wrap items-center gap-2">
              <span
                className={`rounded-full border px-3.5 py-1 text-xs font-bold tracking-wide shadow-md ${verdictStyle(
                  claim.verdict
                )}`}
              >
                VERDICT: {claim.verdict || "PENDING"}
              </span>
              <span className="rounded-full border border-white/10 bg-white/5 px-2.5 py-1 text-[11px] text-slate-300">
                Status: {claim.status}
              </span>
              <span className="rounded-full border border-indigo-500/30 bg-indigo-500/10 px-2.5 py-1 text-[11px] text-indigo-300">
                {claim.sources.length} Sources • {claim.evidence_items.length} Evidence Items
              </span>
            </div>
            <h2 className="text-xl font-bold leading-snug tracking-tight text-white sm:text-2xl">
              {claim.extracted_claim || claim.raw_input}
            </h2>
            {claim.extracted_claim && claim.extracted_claim !== claim.raw_input && (
              <p className="text-xs text-slate-400">Original user input: "{claim.raw_input}"</p>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => setPreviewOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-xl border border-blue-500/35 bg-blue-500/15 px-3.5 py-2 text-xs font-semibold text-blue-200 transition hover:bg-blue-500/25 hover:text-white"
            >
              <Eye className="h-3.5 w-3.5" /> Preview Report
            </button>
            <button
              type="button"
              onClick={() => veritasApi.downloadReport(claim.id, "markdown")}
              className="inline-flex items-center gap-1.5 rounded-xl border border-white/10 bg-white/5 px-3 py-2 text-xs font-medium text-slate-200 transition hover:border-blue-500/50 hover:bg-white/10"
            >
              <Download className="h-3.5 w-3.5" /> MD
            </button>
            <button
              type="button"
              onClick={() => veritasApi.downloadReport(claim.id, "json")}
              className="inline-flex items-center gap-1.5 rounded-xl border border-white/10 bg-white/5 px-3 py-2 text-xs font-medium text-slate-200 transition hover:border-blue-500/50 hover:bg-white/10"
            >
              <FileText className="h-3.5 w-3.5" /> JSON
            </button>
          </div>
        </div>

        <div className="mt-6 flex flex-wrap gap-2 border-t border-white/[0.08] pt-4">
          {tabs.map((tab) => {
            const Icon = tab.icon;
            const active = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => setActiveTab(tab.id)}
                className={`inline-flex items-center gap-2 rounded-xl px-4 py-2 text-xs font-medium transition-all duration-200 ${
                  active
                    ? "bg-gradient-to-r from-blue-600 to-indigo-600 text-white shadow-lg shadow-blue-600/25"
                    : "border border-white/[0.08] bg-white/[0.03] text-slate-300 hover:bg-white/[0.08] hover:text-white"
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                <span>{tab.label}</span>
                {tab.count !== undefined && (
                  <span
                    className={`rounded-full px-1.5 py-0.5 text-[10px] font-semibold ${
                      active ? "bg-white/20 text-white" : "bg-slate-800 text-slate-300"
                    }`}
                  >
                    {tab.count}
                  </span>
                )}
              </button>
            );
          })}
        </div>
      </section>

      {activeTab === "overview" && (
        <section className="grand-card animate-fadeSlideUp space-y-6 rounded-2xl p-6">
          <div className="grid gap-4 md:grid-cols-12">
            <div className="flex items-center gap-4 rounded-2xl border border-white/[0.08] bg-slate-950/75 p-4 md:col-span-5">
              <ConfidenceRing value={confidence} />
              <div className="min-w-0 flex-1 space-y-2">
                <div>
                  <p className="text-xs font-semibold text-white">Calibration & Uncertainty</p>
                  <p className="text-[11px] text-slate-400">
                    Residual Uncertainty: <strong className="text-amber-300">{uncertainty.toFixed(1)}%</strong>
                  </p>
                </div>
                <div className="h-2 w-full overflow-hidden rounded-full bg-slate-800">
                  <div
                    className="h-full rounded-full bg-gradient-to-r from-blue-500 to-emerald-400 transition-all duration-700"
                    style={{ width: `${Math.min(100, confidence)}%` }}
                  />
                </div>
              </div>
            </div>

            <div className="flex flex-col justify-center rounded-2xl border border-white/[0.08] bg-slate-950/75 p-4 md:col-span-7">
              <div className="mb-2 flex items-center justify-between text-xs">
                <span className="font-semibold text-slate-200">Weighted Source Stance Consensus</span>
                <span className="text-[11px] text-slate-400">
                  {metrics?.high_credibility_sources ?? tier1Count} Authoritative Sources
                </span>
              </div>
              {metrics ? (
                <div className="space-y-2.5">
                  <div className="flex h-3 w-full overflow-hidden rounded-full bg-slate-800">
                    <div
                      className="bg-emerald-500 transition-all duration-700"
                      style={{ width: `${metrics.support_ratio * 100}%` }}
                    />
                    <div
                      className="bg-amber-500 transition-all duration-700"
                      style={{ width: `${metrics.nuance_ratio * 100}%` }}
                    />
                    <div
                      className="bg-rose-500 transition-all duration-700"
                      style={{ width: `${metrics.refute_ratio * 100}%` }}
                    />
                  </div>
                  <div className="flex flex-wrap gap-4 text-[11px] text-slate-300">
                    <span className="inline-flex items-center gap-1.5">
                      <span className="h-2 w-2 rounded-full bg-emerald-500" />
                      Supports: <strong>{Math.round(metrics.support_ratio * 100)}%</strong>
                    </span>
                    <span className="inline-flex items-center gap-1.5">
                      <span className="h-2 w-2 rounded-full bg-amber-500" />
                      Nuanced: <strong>{Math.round(metrics.nuance_ratio * 100)}%</strong>
                    </span>
                    <span className="inline-flex items-center gap-1.5">
                      <span className="h-2 w-2 rounded-full bg-rose-500" />
                      Refutes: <strong>{Math.round(metrics.refute_ratio * 100)}%</strong>
                    </span>
                  </div>
                </div>
              ) : (
                <p className="text-xs text-slate-400">Weighted consensus computed across discovered sources.</p>
              )}
            </div>
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <div className="rounded-2xl border border-white/[0.08] bg-slate-950/65 p-4">
              <div className="mb-3 flex items-center gap-2 text-xs font-semibold text-white">
                <Layers className="h-4 w-4 text-blue-400" />
                Source Diversity Breakdown
              </div>
              <div className="space-y-2 text-xs">
                {["official", "research", "encyclopedia", "news"].map((kind) => {
                  const count = sourceTypeCounts[kind] || 0;
                  const pct = claim.sources.length ? (count / claim.sources.length) * 100 : 0;
                  return (
                    <div key={kind} className="space-y-1">
                      <div className="flex justify-between text-[11px] text-slate-300">
                        <span className="capitalize">{kind}</span>
                        <span className="font-mono">{count}</span>
                      </div>
                      <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
                        <div className="h-full rounded-full bg-blue-500/80" style={{ width: `${pct}%` }} />
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            <div className="rounded-2xl border border-white/[0.08] bg-slate-950/65 p-4">
              <div className="mb-3 flex items-center gap-2 text-xs font-semibold text-white">
                <Award className="h-4 w-4 text-emerald-400" />
                Credibility Tier Distribution
              </div>
              <div className="grid grid-cols-3 gap-2.5 pt-1 text-center">
                <div className="rounded-xl border border-emerald-500/25 bg-emerald-500/10 p-3">
                  <p className="text-lg font-bold text-emerald-300">{tier1Count}</p>
                  <p className="mt-0.5 text-[10px] font-medium text-emerald-200/80">Tier 1 Auth</p>
                </div>
                <div className="rounded-xl border border-blue-500/25 bg-blue-500/10 p-3">
                  <p className="text-lg font-bold text-blue-300">{tier2Count}</p>
                  <p className="mt-0.5 text-[10px] font-medium text-blue-200/80">Tier 2 Reliable</p>
                </div>
                <div className="rounded-xl border border-amber-500/25 bg-amber-500/10 p-3">
                  <p className="text-lg font-bold text-amber-300">{tier3Count}</p>
                  <p className="mt-0.5 text-[10px] font-medium text-amber-200/80">Tier 3 Mixed</p>
                </div>
              </div>
            </div>
          </div>

          {claim.report_json?.executive_summary && (
            <div className="rounded-2xl border border-white/[0.08] bg-slate-950/65 p-5">
              <h4 className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-blue-300">
                Executive Synthesis
              </h4>
              <p className="text-sm leading-relaxed text-slate-200">{claim.report_json.executive_summary}</p>
            </div>
          )}

          {claim.sub_claims.length > 0 && (
            <div>
              <h4 className="mb-3 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                Sub-Claim Verification Matrix ({claim.sub_claims.length})
              </h4>
              <div className="grid gap-3 sm:grid-cols-2">
                {claim.sub_claims.map((sc, idx) => {
                  const matchedEvidence = claim.evidence_items.filter((e) => e.sub_claim === sc);
                  return (
                    <div
                      key={idx}
                      className="rounded-xl border border-white/[0.08] bg-slate-950/65 p-4 text-xs"
                    >
                      <div className="mb-2 flex items-center justify-between">
                        <span className="inline-flex h-5 items-center rounded-md bg-blue-500/15 px-2 font-mono text-[10px] font-bold text-blue-300">
                          Sub-Claim #{idx + 1}
                        </span>
                        <span className="text-[11px] text-slate-400">
                          {matchedEvidence.length} evidence match(es)
                        </span>
                      </div>
                      <p className="leading-relaxed text-slate-200">{sc}</p>
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </section>
      )}

      {activeTab === "evidence" && (
        <section className="grand-card animate-fadeSlideUp rounded-2xl p-6">
          <h3 className="mb-4 text-sm font-semibold text-white">
            Cross-Referenced Evidence ({claim.evidence_items.length})
          </h3>
          {claim.evidence_items.length === 0 ? (
            <p className="text-xs text-slate-400">No evidence items recorded for this claim.</p>
          ) : (
            <div className="space-y-3">
              {claim.evidence_items.map((ev) => {
                const src = ev.source_id ? sourceById.get(ev.source_id) : undefined;
                return (
                  <article
                    key={ev.id}
                    className="rounded-2xl border border-white/[0.08] bg-slate-950/75 p-4 transition hover:border-blue-500/30"
                  >
                    <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                      <span
                        className={`rounded-full border px-2.5 py-0.5 text-[11px] font-semibold uppercase ${stanceBadge(
                          ev.stance
                        )}`}
                      >
                        {ev.stance}
                      </span>
                      <span className="text-[11px] text-slate-400">
                        Semantic Relevance: <strong className="text-slate-200">{Math.round(ev.relevance_score * 100)}%</strong>
                      </span>
                    </div>
                    <p className="text-xs font-medium text-blue-300">{ev.sub_claim}</p>
                    <p className="mt-1.5 text-sm leading-relaxed text-slate-200">{ev.excerpt}</p>
                    {src && (
                      <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-white/[0.06] pt-2.5 text-xs text-slate-400">
                        <span>
                          Source: <strong className="text-slate-200">{src.title}</strong> ({src.credibility_tier})
                        </span>
                        <button
                          type="button"
                          onClick={() => setInspectedSource(src)}
                          className="inline-flex items-center gap-1 font-medium text-blue-400 hover:text-blue-300"
                        >
                          Inspect source <Eye className="h-3 w-3" />
                        </button>
                      </div>
                    )}
                  </article>
                );
              })}
            </div>
          )}
        </section>
      )}

      {activeTab === "contradictions" && (
        <section className="grand-card animate-fadeSlideUp space-y-5 rounded-2xl p-6">
          <div>
            <h3 className="mb-3 text-sm font-semibold text-white">
              Contradictions & Scope Caveats ({claim.contradictions.length})
            </h3>
            {claim.contradictions.length === 0 ? (
              <p className="rounded-xl border border-white/[0.07] bg-slate-950/60 p-4 text-xs text-slate-400">
                No significant contradictions detected across reviewed sources.
              </p>
            ) : (
              <div className="space-y-3">
                {claim.contradictions.map((c) => (
                  <div key={c.id} className="rounded-2xl border border-amber-500/25 bg-amber-500/[0.06] p-4 text-xs">
                    <span className="inline-block rounded-md bg-amber-500/20 px-2 py-0.5 font-semibold uppercase text-amber-300">
                      {c.severity} severity
                    </span>
                    <p className="mt-2 text-sm text-slate-100">{c.description}</p>
                    {c.resolution_note && (
                      <p className="mt-2 text-slate-300">
                        <strong className="text-amber-200">Resolution:</strong> {c.resolution_note}
                      </p>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>

          {claim.report_json?.uncertainty_factors && claim.report_json.uncertainty_factors.length > 0 && (
            <div className="border-t border-white/[0.07] pt-4">
              <h4 className="mb-2.5 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                Uncertainty Factors
              </h4>
              <ul className="list-disc space-y-1.5 pl-5 text-xs text-slate-300">
                {claim.report_json.uncertainty_factors.map((uf, i) => (
                  <li key={i}>{uf}</li>
                ))}
              </ul>
            </div>
          )}
        </section>
      )}

      {activeTab === "citations" && (
        <section className="grand-card animate-fadeSlideUp rounded-2xl p-6">
          <div className="mb-4 flex items-center justify-between">
            <h3 className="text-sm font-semibold text-white">
              Source Credibility & Citations ({claim.sources.length})
            </h3>
            <span className="text-[11px] text-slate-400">Click any card to inspect full metadata</span>
          </div>
          <div className="grid gap-3 md:grid-cols-2">
            {claim.sources.map((src) => (
              <div
                key={src.id}
                onClick={() => setInspectedSource(src)}
                className="group flex cursor-pointer flex-col justify-between rounded-2xl border border-white/[0.08] bg-slate-950/75 p-4 text-xs transition hover:border-blue-500/45 hover:bg-slate-900/90"
              >
                <div>
                  <div className="flex items-start justify-between gap-3">
                    <span className="font-semibold text-blue-300 group-hover:text-blue-200">{src.title}</span>
                    <span className="shrink-0 rounded-lg bg-emerald-500/15 px-2 py-0.5 font-mono text-[11px] font-semibold text-emerald-300">
                      {(src.credibility_score * 100).toFixed(0)}%
                    </span>
                  </div>
                  <div className="mt-2 flex flex-wrap items-center gap-2 text-[11px] text-slate-400">
                    <span>{src.domain}</span>
                    <span>•</span>
                    <span className="uppercase">{src.source_type}</span>
                    <span>•</span>
                    <span className="text-slate-300">{src.credibility_tier}</span>
                  </div>
                  {src.credibility_rationale && (
                    <p className="mt-2 line-clamp-2 text-[11px] leading-relaxed text-slate-400">
                      {src.credibility_rationale}
                    </p>
                  )}
                </div>
                <div className="mt-3 flex items-center justify-between border-t border-white/[0.06] pt-2.5 text-[11px]">
                  <span className="text-slate-400 group-hover:text-slate-200">Click to inspect</span>
                  <a
                    href={src.url}
                    target="_blank"
                    rel="noreferrer"
                    onClick={(e) => e.stopPropagation()}
                    className="inline-flex items-center gap-1 font-medium text-blue-400 hover:underline"
                  >
                    Open URL <ExternalLink className="h-3 w-3" />
                  </a>
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      <SlideOverDrawer
        open={Boolean(inspectedSource)}
        onClose={() => setInspectedSource(null)}
        title={inspectedSource?.title || "Source Inspector"}
        subtitle={inspectedSource ? `${inspectedSource.domain} • ${inspectedSource.credibility_tier}` : undefined}
      >
        {inspectedSource && (
          <div className="space-y-5 text-xs">
            <div className="grid grid-cols-2 gap-3">
              <div className="rounded-xl border border-white/10 bg-white/[0.03] p-3.5">
                <p className="text-slate-400">Credibility Score</p>
                <p className="mt-1 font-mono text-lg font-bold text-emerald-300">
                  {(inspectedSource.credibility_score * 100).toFixed(1)}%
                </p>
              </div>
              <div className="rounded-xl border border-white/10 bg-white/[0.03] p-3.5">
                <p className="text-slate-400">Source Type</p>
                <p className="mt-1 text-base font-semibold uppercase text-white">
                  {inspectedSource.source_type}
                </p>
              </div>
            </div>

            <div className="rounded-xl border border-white/10 bg-white/[0.03] p-4">
              <p className="mb-1.5 font-semibold uppercase tracking-wider text-slate-400">Credibility Rationale</p>
              <p className="text-sm leading-relaxed text-slate-200">
                {inspectedSource.credibility_rationale || "Evaluated via domain authority and metadata checks."}
              </p>
            </div>

            <div className="rounded-xl border border-white/10 bg-white/[0.03] p-4">
              <p className="mb-1.5 font-semibold uppercase tracking-wider text-slate-400">Extracted Snippet</p>
              <p className="text-sm leading-relaxed text-slate-200">{inspectedSource.snippet}</p>
            </div>

            <div className="flex items-center justify-between rounded-xl border border-white/10 bg-white/[0.03] p-4">
              <div>
                <p className="text-slate-400">Published Date</p>
                <p className="mt-0.5 font-medium text-white">{inspectedSource.published_date || "Not specified"}</p>
              </div>
              <a
                href={inspectedSource.url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1.5 rounded-xl bg-blue-600 px-4 py-2 font-semibold text-white transition hover:bg-blue-500"
              >
                Visit Original Source <ExternalLink className="h-3.5 w-3.5" />
              </a>
            </div>
          </div>
        )}
      </SlideOverDrawer>

      <SlideOverDrawer
        open={previewOpen}
        onClose={() => setPreviewOpen(false)}
        title="Full Verification Report Preview"
        subtitle={`Markdown Export • Claim ID ${claim.id.slice(0, 8)}`}
      >
        <div className="space-y-4">
          <div className="flex items-center justify-end gap-2">
            <button
              type="button"
              onClick={handleCopyMarkdown}
              className="inline-flex items-center gap-1.5 rounded-xl border border-white/10 bg-white/5 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-white/10"
            >
              {copied ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
              {copied ? "Copied!" : "Copy Markdown"}
            </button>
            <button
              type="button"
              onClick={() => veritasApi.downloadReport(claim.id, "markdown")}
              className="inline-flex items-center gap-1.5 rounded-xl bg-blue-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-500"
            >
              <Download className="h-3.5 w-3.5" /> Download .md
            </button>
          </div>
          <pre className="whitespace-pre-wrap rounded-2xl border border-white/10 bg-slate-950 p-4 font-mono text-xs leading-relaxed text-slate-200">
            {claim.report_markdown || "No Markdown report available."}
          </pre>
        </div>
      </SlideOverDrawer>
    </div>
  );
}

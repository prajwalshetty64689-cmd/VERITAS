import { useState } from "react";
import {
  CheckCircle2,
  Clock,
  GitBranch,
  Loader2,
  RefreshCw,
  Cpu,
  Eye,
  ArrowRight,
} from "lucide-react";
import type { AgentTrace } from "../types/veritas";
import { SlideOverDrawer } from "./SlideOverDrawer";

interface AgentPipelineTrackerProps {
  traces: AgentTrace[];
  iterationCount: number;
  isLoading?: boolean;
}

interface StageMeta {
  name: string;
  short: string;
  role: string;
  layer: string;
}

const PIPELINE_STAGES: StageMeta[] = [
  { name: "Orchestrator Agent", short: "Orchestrator", role: "Routes LangGraph state & sufficiency loops", layer: "Control" },
  { name: "Claim Extraction Agent", short: "Claim Extraction", role: "Extracts core claim & atomic sub-claims", layer: "NLP" },
  { name: "Source Discovery Agent", short: "Source Discovery", role: "Queries web, official & scholarly APIs", layer: "Search" },
  { name: "Evidence Analysis Agent", short: "Evidence Analysis", role: "pgvector cosine similarity & stance", layer: "Vector" },
  { name: "Contradiction Agent", short: "Contradiction", role: "Detects conflicting findings & caveats", layer: "Reasoning" },
  { name: "Source Credibility Agent", short: "Credibility", role: "Evaluates domain & peer-review authority", layer: "Trust" },
  { name: "Cross-Reference Agent", short: "Cross-Reference", role: "Computes weighted consensus & sufficiency", layer: "Synthesis" },
  { name: "Report Generation Agent", short: "Report Gen", role: "Generates verdict, confidence & citations", layer: "Output" },
];

export function AgentPipelineTracker({ traces, iterationCount, isLoading }: AgentPipelineTrackerProps) {
  const [selectedStage, setSelectedStage] = useState<string | null>(null);
  const completedNames = new Set(traces.map((t) => t.agent_name));
  const totalDurationMs = traces.reduce((sum, t) => sum + (t.duration_ms || 0), 0);

  const selectedTraces = selectedStage
    ? traces.filter((t) => t.agent_name === selectedStage)
    : [];

  return (
    <section className="grand-card animate-fadeSlideUp space-y-6 rounded-2xl p-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-gradient-to-br from-blue-500/25 to-indigo-500/20 text-blue-400 ring-1 ring-blue-400/30">
            <GitBranch className="h-5 w-5" />
          </div>
          <div>
            <h3 className="text-lg font-semibold tracking-tight text-white">
              LangGraph Multi-Agent Orchestration Graph
            </h3>
            <p className="text-xs text-slate-400">
              {isLoading
                ? "Agents are collaborating across discovery, vector grounding, and cross-reference loops..."
                : `Completed ${traces.length} agent step(s) across ${iterationCount} loop(s) in ${totalDurationMs}ms`}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2.5">
          <span className="inline-flex items-center gap-1.5 rounded-full border border-white/10 bg-white/5 px-3 py-1 text-xs text-slate-300">
            <RefreshCw className={`h-3.5 w-3.5 text-indigo-400 ${isLoading ? "animate-spin" : ""}`} />
            {iterationCount} Loop{iterationCount === 1 ? "" : "s"}
          </span>
          <span
            className={`inline-flex items-center gap-2 rounded-full border px-3.5 py-1 text-xs font-semibold ${
              isLoading
                ? "border-blue-500/40 bg-blue-500/15 text-blue-300"
                : "border-emerald-500/35 bg-emerald-500/10 text-emerald-300"
            }`}
          >
            {isLoading && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
            {isLoading ? "Executing Graph" : "Verified & Complete"}
          </span>
        </div>
      </div>

      <div className="rounded-2xl border border-white/[0.07] bg-[#040814]/90 p-5">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-400">
          <span className="font-semibold uppercase tracking-wider text-blue-300">
            Interactive Agent Topology (Click any node to inspect trace)
          </span>
          {iterationCount > 1 && (
            <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-500/30 bg-amber-500/10 px-2.5 py-0.5 text-amber-300">
              <RefreshCw className="h-3 w-3" /> Sufficiency Loop Triggered ({iterationCount} passes)
            </span>
          )}
        </div>

        <div className="grid gap-3 md:grid-cols-4">
          {PIPELINE_STAGES.slice(0, 4).map((stage, idx) => {
            const done = completedNames.has(stage.name);
            const stageTraces = traces.filter((t) => t.agent_name === stage.name);
            const ms = stageTraces.reduce((s, t) => s + t.duration_ms, 0);

            return (
              <div key={stage.name} className="relative flex items-center">
                <button
                  type="button"
                  onClick={() => setSelectedStage(stage.name)}
                  className={`group w-full rounded-xl border p-3.5 text-left transition-all duration-200 ${
                    done
                      ? "border-emerald-500/40 bg-gradient-to-br from-emerald-500/15 to-slate-900/90 hover:border-emerald-400/70"
                      : isLoading
                      ? "border-blue-500/40 bg-blue-500/10 animate-pulse"
                      : "border-white/10 bg-slate-900/70 hover:border-blue-500/40"
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="rounded bg-white/10 px-1.5 py-0.5 font-mono text-[10px] text-slate-300">
                      0{idx + 1} • {stage.layer}
                    </span>
                    {done ? (
                      <CheckCircle2 className="h-4 w-4 text-emerald-400" />
                    ) : isLoading ? (
                      <Loader2 className="h-4 w-4 animate-spin text-blue-400" />
                    ) : (
                      <Clock className="h-4 w-4 text-slate-600" />
                    )}
                  </div>
                  <p className="mt-2.5 text-xs font-semibold text-white">{stage.short}</p>
                  <p className="mt-0.5 line-clamp-2 text-[11px] text-slate-400">{stage.role}</p>
                  <div className="mt-2.5 flex items-center justify-between border-t border-white/[0.06] pt-2 text-[10px] text-slate-400">
                    <span className="font-mono">{done ? `${ms}ms` : "Pending"}</span>
                    <span className="inline-flex items-center gap-1 text-blue-400 opacity-80 group-hover:opacity-100">
                      Inspect <Eye className="h-3 w-3" />
                    </span>
                  </div>
                </button>
                {idx < 3 && (
                  <ArrowRight className="mx-1 hidden h-4 w-4 shrink-0 text-blue-500/50 md:block" />
                )}
              </div>
            );
          })}
        </div>

        <div className="my-2 hidden items-center justify-between px-10 md:flex">
          <span className="text-[10px] font-mono text-slate-500">
            ↺ Conditional Feedback Loop: Evidence sufficient? → No → Re-query Orchestrator
          </span>
          <svg className="h-6 w-28" viewBox="0 0 112 24">
            <path
              d="M 100 2 L 100 12 L 12 12 L 12 22"
              fill="none"
              stroke="rgba(96,165,250,0.55)"
              strokeWidth="2"
              strokeDasharray="6 4"
              className="animate-flowDash"
            />
          </svg>
        </div>

        <div className="mt-3 grid gap-3 md:mt-0 md:grid-cols-4">
          {PIPELINE_STAGES.slice(4, 8).map((stage, idx) => {
            const done = completedNames.has(stage.name);
            const stageTraces = traces.filter((t) => t.agent_name === stage.name);
            const ms = stageTraces.reduce((s, t) => s + t.duration_ms, 0);

            return (
              <div key={stage.name} className="relative flex items-center">
                <button
                  type="button"
                  onClick={() => setSelectedStage(stage.name)}
                  className={`group w-full rounded-xl border p-3.5 text-left transition-all duration-200 ${
                    done
                      ? "border-emerald-500/40 bg-gradient-to-br from-emerald-500/15 to-slate-900/90 hover:border-emerald-400/70"
                      : isLoading
                      ? "border-blue-500/40 bg-blue-500/10 animate-pulse"
                      : "border-white/10 bg-slate-900/70 hover:border-blue-500/40"
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="rounded bg-white/10 px-1.5 py-0.5 font-mono text-[10px] text-slate-300">
                      0{idx + 5} • {stage.layer}
                    </span>
                    {done ? (
                      <CheckCircle2 className="h-4 w-4 text-emerald-400" />
                    ) : isLoading ? (
                      <Loader2 className="h-4 w-4 animate-spin text-blue-400" />
                    ) : (
                      <Clock className="h-4 w-4 text-slate-600" />
                    )}
                  </div>
                  <p className="mt-2.5 text-xs font-semibold text-white">{stage.short}</p>
                  <p className="mt-0.5 line-clamp-2 text-[11px] text-slate-400">{stage.role}</p>
                  <div className="mt-2.5 flex items-center justify-between border-t border-white/[0.06] pt-2 text-[10px] text-slate-400">
                    <span className="font-mono">{done ? `${ms}ms` : "Pending"}</span>
                    <span className="inline-flex items-center gap-1 text-blue-400 opacity-80 group-hover:opacity-100">
                      Inspect <Eye className="h-3 w-3" />
                    </span>
                  </div>
                </button>
                {idx < 3 && (
                  <ArrowRight className="mx-1 hidden h-4 w-4 shrink-0 text-blue-500/50 md:block" />
                )}
              </div>
            );
          })}
        </div>
      </div>

      {traces.length > 0 && (
        <div className="space-y-2.5">
          <h4 className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
            Execution Log ({traces.length} events)
          </h4>
          <div className="divide-y divide-white/[0.06] overflow-hidden rounded-2xl border border-white/[0.08] bg-slate-950/75">
            {traces.map((trace) => (
              <div
                key={trace.id}
                onClick={() => setSelectedStage(trace.agent_name)}
                className="flex cursor-pointer items-center justify-between gap-4 px-4 py-3 text-xs transition hover:bg-white/[0.04]"
              >
                <div className="flex min-w-0 items-center gap-3">
                  <span className="rounded-md bg-blue-500/15 px-2 py-0.5 font-mono text-[10px] font-semibold text-blue-300">
                    #{trace.step_order}
                  </span>
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="font-semibold text-white">{trace.agent_name}</span>
                      <span className="rounded-full bg-white/5 px-2 py-0.5 text-[10px] text-slate-400">
                        Loop {trace.iteration}
                      </span>
                    </div>
                    <p className="mt-0.5 truncate text-slate-400">{trace.summary}</p>
                  </div>
                </div>
                <span className="shrink-0 font-mono text-[11px] text-emerald-300">{trace.duration_ms}ms</span>
              </div>
            ))}
          </div>
        </div>
      )}

      <SlideOverDrawer
        open={Boolean(selectedStage)}
        onClose={() => setSelectedStage(null)}
        title={selectedStage || "Agent Inspector"}
        subtitle={
          PIPELINE_STAGES.find((s) => s.name === selectedStage)?.role ||
          "Agent execution details and structured telemetry"
        }
      >
        {selectedTraces.length === 0 ? (
          <div className="rounded-xl border border-white/10 bg-white/[0.03] p-4 text-xs text-slate-400">
            No recorded trace yet for this node.
          </div>
        ) : (
          <div className="space-y-4">
            {selectedTraces.map((tr) => (
              <div key={tr.id} className="space-y-3 rounded-2xl border border-white/10 bg-white/[0.03] p-4 text-xs">
                <div className="flex items-center justify-between">
                  <span className="inline-flex items-center gap-1.5 font-semibold text-blue-300">
                    <Cpu className="h-3.5 w-3.5" /> Step #{tr.step_order} • Iteration {tr.iteration}
                  </span>
                  <span className="font-mono text-emerald-300">{tr.duration_ms}ms</span>
                </div>
                <p className="text-sm text-slate-200">{tr.summary}</p>
                {tr.payload_json && Object.keys(tr.payload_json).length > 0 && (
                  <div>
                    <p className="mb-1.5 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                      Agent State Payload
                    </p>
                    <pre className="overflow-x-auto rounded-xl border border-white/10 bg-black/50 p-3 font-mono text-[11px] text-slate-300">
                      {JSON.stringify(tr.payload_json, null, 2)}
                    </pre>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </SlideOverDrawer>
    </section>
  );
}

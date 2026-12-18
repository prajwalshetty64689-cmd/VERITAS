import { useCallback, useEffect, useState } from "react";
import {
  Cpu,
  Database,
  Globe,
  GitBranch,
  ArrowRight,
  PlusCircle,
  CheckCircle2,
  Gauge,
  Layers,
} from "lucide-react";
import { AgentPipelineTracker } from "../components/AgentPipelineTracker";
import { AskConsole } from "../components/AskConsole";
import { ClaimHistoryList } from "../components/ClaimHistoryList";
import { ClaimSubmitForm } from "../components/ClaimSubmitForm";
import { HumanReviewPanel } from "../components/HumanReviewPanel";
import { Navbar } from "../components/Navbar";
import { ReportViewer } from "../components/ReportViewer";
import { Sidebar, type MenuSection } from "../components/Sidebar";
import { SlideOverDrawer } from "../components/SlideOverDrawer";
import { veritasApi } from "../services/api";
import type { AgentTrace, ClaimDetail, ClaimSummary, HealthInfo, User } from "../types/veritas";

interface DashboardPageProps {
  user: User;
  onLogout: () => void;
}

export function DashboardPage({ user, onLogout }: DashboardPageProps) {
  const [activeMenu, setActiveMenu] = useState<MenuSection>("ask");
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [switcherOpen, setSwitcherOpen] = useState(false);

  const [health, setHealth] = useState<HealthInfo | null>(null);
  const [claims, setClaims] = useState<ClaimSummary[]>([]);
  const [activeClaim, setActiveClaim] = useState<ClaimDetail | null>(null);
  const [liveTraces, setLiveTraces] = useState<AgentTrace[]>([]);
  const [isVerifying, setIsVerifying] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [heroPhraseIdx, setHeroPhraseIdx] = useState(0);

  // Runtime AI Provider Config form state
  const [cfgProvider, setCfgProvider] = useState("auto");
  const [cfgGeminiKey, setCfgGeminiKey] = useState("");
  const [cfgGroqKey, setCfgGroqKey] = useState("");
  const [cfgOpenRouterKey, setCfgOpenRouterKey] = useState("");
  const [cfgOpenAIKey, setCfgOpenAIKey] = useState("");
  const [cfgOllamaUrl, setCfgOllamaUrl] = useState("http://localhost:11434");
  const [cfgOllamaModel, setCfgOllamaModel] = useState("llama3.2");
  const [savingCfg, setSavingCfg] = useState(false);
  const [cfgMessage, setCfgMessage] = useState<string | null>(null);

  const heroPhrases = ["fact verification.", "evidence synthesis.", "source credibility."];

  useEffect(() => {
    const timer = setInterval(() => setHeroPhraseIdx((i) => (i + 1) % 3), 2600);
    return () => clearInterval(timer);
  }, []);

  const loadWorkspaceData = useCallback(async () => {
    try {
      const [healthRes, listRes] = await Promise.all([veritasApi.getHealth(), veritasApi.listClaims()]);
      setHealth(healthRes);
      setClaims(listRes);
      if (listRes.length > 0 && !activeClaim) {
        const detail = await veritasApi.getClaim(listRes[0].id);
        setActiveClaim(detail);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load workspace data");
    }
  }, [activeClaim]);

  useEffect(() => {
    void loadWorkspaceData();
  }, [loadWorkspaceData]);

  const handleVerifyClaim = async (claimText: string, maxIterations: number, deepSearch: boolean) => {
    setError(null);
    setLiveTraces([]);
    setIsVerifying(true);
    setActiveMenu("pipeline");
    try {
      await veritasApi.verifyClaimStream(
        {
          claim: claimText,
          max_iterations: maxIterations,
          deep_search: deepSearch,
        },
        (ev) => {
          if (ev.type === "node_update" && ev.trace) {
            const tr: AgentTrace = {
              ...ev.trace,
              id: `live-${ev.trace.step_order}`,
            };
            setLiveTraces((prev) => [...prev, tr]);
          } else if (ev.type === "saved") {
            setActiveClaim(ev.claim);
            setLiveTraces([]);
          }
        }
      );
      const list = await veritasApi.listClaims();
      setClaims(list);
      setActiveMenu("report");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Claim verification failed");
      setActiveMenu("verify");
    } finally {
      setIsVerifying(false);
    }
  };

  const handleSelectClaim = async (claimId: string) => {
    setError(null);
    setSwitcherOpen(false);
    try {
      const detail = await veritasApi.getClaim(claimId);
      setActiveClaim(detail);
      setActiveMenu("report");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load claim details");
    }
  };

  const handleDeleteClaim = async (claimId: string) => {
    setError(null);
    try {
      await veritasApi.deleteClaim(claimId);
      const updated = claims.filter((c) => c.id !== claimId);
      setClaims(updated);
      if (activeClaim?.id === claimId) {
        setActiveClaim(updated.length > 0 ? await veritasApi.getClaim(updated[0].id) : null);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete claim");
    }
  };

  const handleFeedback = async (
    claimId: string,
    payload: {
      decision: "approved" | "needs_revision" | "disputed";
      reviewer_notes: string;
      adjusted_verdict?: string;
    }
  ) => {
    setError(null);
    await veritasApi.submitFeedback(claimId, payload);
    const refreshed = await veritasApi.getClaim(claimId);
    setActiveClaim(refreshed);
    setClaims(await veritasApi.listClaims());
  };

  const handleSaveProviders = async () => {
    setSavingCfg(true);
    setCfgMessage(null);
    setError(null);
    try {
      const res = await veritasApi.configureProviders({
        llm_provider: cfgProvider,
        gemini_api_key: cfgGeminiKey || undefined,
        groq_api_key: cfgGroqKey || undefined,
        openrouter_api_key: cfgOpenRouterKey || undefined,
        openai_api_key: cfgOpenAIKey || undefined,
        ollama_base_url: cfgOllamaUrl || undefined,
        ollama_model: cfgOllamaModel || undefined,
      });
      setHealth(await veritasApi.getHealth());
      setCfgGeminiKey("");
      setCfgGroqKey("");
      setCfgOpenRouterKey("");
      setCfgOpenAIKey("");
      setCfgMessage(`Saved! Active AI engine is now: ${res.llm_provider}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save AI provider configuration");
    } finally {
      setSavingCfg(false);
    }
  };

  const avgConfidence =
    claims.length > 0
      ? claims.reduce((acc, item) => acc + (item.confidence_score ?? 0), 0) / claims.length
      : 0;

  return (
    <div className="min-h-screen text-slate-100">
      <Navbar
        user={user}
        health={health}
        activeMenu={activeMenu}
        hasActiveClaim={Boolean(activeClaim) || isVerifying}
        onSelectMenu={setActiveMenu}
        onLogout={onLogout}
        onToggleMobileMenu={() => setMobileMenuOpen((prev) => !prev)}
      />

      <div className="flex min-h-[calc(100vh-61px)]">
        <Sidebar
          activeMenu={activeMenu}
          onSelectMenu={setActiveMenu}
          hasActiveClaim={Boolean(activeClaim) || isVerifying}
          claimsCount={claims.length}
          mobileOpen={mobileMenuOpen}
          onCloseMobile={() => setMobileMenuOpen(false)}
          collapsed={sidebarCollapsed}
          onToggleCollapse={() => setSidebarCollapsed((prev) => !prev)}
        />

        <main className="min-w-0 flex-1 px-4 py-7 sm:px-8">
          <div className="mx-auto max-w-6xl space-y-6">
            {error && (
              <div className="animate-fadeIn rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-xs text-rose-300">
                {error}
              </div>
            )}

            {activeClaim && !isVerifying && (activeMenu === "report" || activeMenu === "pipeline" || activeMenu === "review") && (
              <div className="grand-card flex flex-wrap items-center justify-between gap-3 rounded-2xl px-5 py-3 text-xs">
                <div className="min-w-0 flex-1">
                  <span className="text-slate-400">Active Investigation: </span>
                  <span className="font-semibold text-white">{activeClaim.raw_input}</span>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setSwitcherOpen(true)}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-white/10 bg-white/5 px-3 py-1.5 text-[11px] font-medium text-slate-200 transition hover:border-rose-500/50 hover:text-white"
                  >
                    <Layers className="h-3.5 w-3.5 text-rose-400" /> Switch Claim
                  </button>
                  <button
                    type="button"
                    onClick={() => setActiveMenu("verify")}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-white/10 bg-white/5 px-3 py-1.5 text-[11px] font-medium text-slate-200 transition hover:border-blue-500/50 hover:text-white"
                  >
                    <PlusCircle className="h-3.5 w-3.5" /> New Claim
                  </button>
                  {activeMenu !== "report" && (
                    <button
                      type="button"
                      onClick={() => setActiveMenu("report")}
                      className="inline-flex items-center gap-1.5 rounded-xl bg-rose-500/20 px-3 py-1.5 text-[11px] font-semibold text-rose-200 transition hover:bg-rose-500/30"
                    >
                      Open Report <ArrowRight className="h-3.5 w-3.5" />
                    </button>
                  )}
                </div>
              </div>
            )}

            {activeMenu === "ask" && <AskConsole />}

            {activeMenu === "verify" && (
              <div className="animate-fadeSlideUp space-y-6">
                <section className="grid items-end gap-6 py-2 lg:grid-cols-12">
                  <div className="space-y-2 lg:col-span-7">
                    <p className="text-[11px] font-semibold uppercase tracking-[0.26em] text-slate-400">
                      01 · VERIFICATION STUDIO
                    </p>
                    <h1 className="text-3xl font-extrabold leading-tight tracking-tight text-white sm:text-4xl">
                      A thoughtful approach to{" "}
                      <span key={heroPhraseIdx} className="inline-block animate-fadeSlideUp text-rose-500">
                        {heroPhrases[heroPhraseIdx]}
                      </span>
                    </h1>
                  </div>
                  <p className="text-xs leading-relaxed text-slate-300 sm:text-sm lg:col-span-5">
                    Every claim is decomposed into testable statements, grounded against official & peer-reviewed sources, and scored for confidence and uncertainty.
                  </p>
                </section>

                <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                  <div className="grand-card grand-card-hover rounded-2xl p-4">
                    <div className="flex items-center justify-between text-xs text-slate-400">
                      <span>Verified Claims</span>
                      <CheckCircle2 className="h-4 w-4 text-emerald-400" />
                    </div>
                    <p className="mt-2 text-2xl font-bold text-white">{claims.length}</p>
                    <p className="mt-0.5 text-[11px] text-slate-500">Workspace audit log</p>
                  </div>

                  <div className="grand-card grand-card-hover rounded-2xl p-4">
                    <div className="flex items-center justify-between text-xs text-slate-400">
                      <span>Avg Confidence</span>
                      <Gauge className="h-4 w-4 text-rose-400" />
                    </div>
                    <p className="mt-2 text-2xl font-bold text-white">
                      {claims.length > 0 ? `${avgConfidence.toFixed(1)}%` : "—"}
                    </p>
                    <p className="mt-0.5 text-[11px] text-slate-500">Calibrated certainty</p>
                  </div>

                  <div className="grand-card grand-card-hover rounded-2xl p-4">
                    <div className="flex items-center justify-between text-xs text-slate-400">
                      <span>AI Reasoning Engine</span>
                      <Cpu className="h-4 w-4 text-indigo-400" />
                    </div>
                    <p className="mt-2 truncate text-lg font-bold uppercase text-white">
                      {health?.llm_provider || "loading"}
                    </p>
                    <p className="mt-0.5 text-[11px] text-slate-500">
                      {health?.ml_nlp_stack?.active_libraries?.length
                        ? `${health.ml_nlp_stack.active_libraries.slice(0, 3).join(" · ")}`
                        : "Gemini / OpenAI / Local ML"}
                    </p>
                  </div>

                  <div className="grand-card grand-card-hover rounded-2xl p-4">
                    <div className="flex items-center justify-between text-xs text-slate-400">
                      <span>Vector Backend</span>
                      <Database className="h-4 w-4 text-cyan-400" />
                    </div>
                    <p className="mt-2 truncate text-lg font-bold text-white">
                      {health?.database_backend || "loading"}
                    </p>
                    <p className="mt-0.5 text-[11px] text-slate-500">384-dim embeddings</p>
                  </div>
                </div>

                <ClaimSubmitForm isSubmitting={isVerifying} onSubmit={handleVerifyClaim} />

                {activeClaim && (
                  <div className="grand-card flex flex-wrap items-center justify-between gap-3 rounded-2xl px-5 py-4 text-xs">
                    <span className="text-slate-300">
                      Latest investigation: <strong className="text-white">{activeClaim.raw_input}</strong>{" "}
                      <span className="ml-1.5 rounded-full bg-rose-500/20 px-2.5 py-0.5 font-semibold text-rose-300">
                        {activeClaim.verdict}
                      </span>
                    </span>
                    <button
                      type="button"
                      onClick={() => setActiveMenu("report")}
                      className="inline-flex items-center gap-1.5 font-semibold text-rose-400 hover:text-rose-300"
                    >
                      Open Verification Report <ArrowRight className="h-3.5 w-3.5" />
                    </button>
                  </div>
                )}
              </div>
            )}

            {activeMenu === "report" && activeClaim && !isVerifying && <ReportViewer claim={activeClaim} />}

            {activeMenu === "pipeline" && (activeClaim || isVerifying) && (
              <AgentPipelineTracker
                traces={isVerifying ? liveTraces : activeClaim?.traces || []}
                iterationCount={
                  isVerifying
                    ? Math.max(1, ...liveTraces.map((t) => t.iteration))
                    : activeClaim?.iteration_count || 1
                }
                isLoading={isVerifying}
              />
            )}

            {activeMenu === "review" && activeClaim && !isVerifying && (
              <HumanReviewPanel
                claimId={activeClaim.id}
                feedbackItems={activeClaim.feedback_items}
                onSubmitFeedback={handleFeedback}
              />
            )}

            {activeMenu === "history" && (
              <ClaimHistoryList
                claims={claims}
                selectedId={activeClaim?.id}
                onSelect={handleSelectClaim}
                onDelete={handleDeleteClaim}
              />
            )}

            {activeMenu === "system" && (
              <div className="animate-fadeSlideUp space-y-6">
                <section className="grand-card rounded-2xl p-6">
                  <p className="text-[11px] font-semibold uppercase tracking-[0.24em] text-slate-400">
                    06 · DIAGNOSTICS
                  </p>
                  <h2 className="mt-1 text-2xl font-bold text-white">
                    System &{" "}
                    <span className="text-rose-500">integrations.</span>
                  </h2>

                  {health ? (
                    <div className="mt-6 grid gap-4 sm:grid-cols-2">
                      <div className="rounded-2xl border border-white/[0.08] bg-black/45 p-4">
                        <div className="flex items-center gap-2 text-xs text-slate-400">
                          <Cpu className="h-4 w-4 text-emerald-400" />
                          <span>Active LLM Provider</span>
                        </div>
                        <p className="mt-2 text-base font-semibold text-white">{health.llm_provider}</p>
                      </div>

                      <div className="rounded-2xl border border-white/[0.08] bg-black/45 p-4">
                        <div className="flex items-center gap-2 text-xs text-slate-400">
                          <Globe className="h-4 w-4 text-blue-400" />
                          <span>Active Search Provider</span>
                        </div>
                        <p className="mt-2 text-base font-semibold text-white">{health.search_provider}</p>
                      </div>

                      <div className="rounded-2xl border border-white/[0.08] bg-black/45 p-4">
                        <div className="flex items-center gap-2 text-xs text-slate-400">
                          <Database className="h-4 w-4 text-purple-400" />
                          <span>Database & Vector Store</span>
                        </div>
                        <p className="mt-2 text-base font-semibold text-white">{health.database_backend}</p>
                      </div>

                      <div className="rounded-2xl border border-white/[0.08] bg-black/45 p-4">
                        <div className="flex items-center gap-2 text-xs text-slate-400">
                          <GitBranch className="h-4 w-4 text-rose-400" />
                          <span>LangGraph Orchestrator</span>
                        </div>
                        <p className="mt-2 text-base font-semibold text-white">
                          {health.langgraph_enabled ? "Enabled (StateGraph)" : "Fallback Runner"}
                        </p>
                      </div>

                      {health.ml_nlp_stack && (
                        <div className="rounded-2xl border border-indigo-500/25 bg-indigo-950/20 p-4 sm:col-span-2">
                          <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-indigo-300">
                            <span className="font-semibold uppercase tracking-wider">Local AI/ML & Neural NLP Stack</span>
                            <div className="flex flex-wrap gap-1.5">
                              {health.ml_nlp_stack.active_libraries.map((lib) => (
                                <span
                                  key={lib}
                                  className="rounded-full border border-indigo-400/30 bg-indigo-500/15 px-2.5 py-0.5 text-[10px] font-semibold text-indigo-200"
                                >
                                  {lib}
                                </span>
                              ))}
                            </div>
                          </div>
                          <div className="mt-3 grid gap-2 text-xs text-slate-300 sm:grid-cols-2">
                            <p><strong className="text-white">Semantic Vectors:</strong> {health.ml_nlp_stack.embedding_model}</p>
                            <p><strong className="text-white">Neural NLI / Stance:</strong> {health.ml_nlp_stack.nli_model}</p>
                            <p><strong className="text-white">ML Intent Model:</strong> {health.ml_nlp_stack.ml_classifier}</p>
                            <p><strong className="text-white">NLP Pipeline:</strong> {health.ml_nlp_stack.classical_nlp}</p>
                          </div>
                        </div>
                      )}
                    </div>
                  ) : (
                    <p className="mt-4 text-xs text-slate-400">Loading system status...</p>
                  )}
                </section>

                {/* Connect Free Generative LLM Engine (Gemini / Groq / OpenRouter / Ollama / OpenAI) */}
                <section className="grand-card rounded-2xl p-6">
                  <h3 className="text-base font-semibold text-white">
                    Connect Full Generative AI Engine (Free Tier or Local Ollama)
                  </h3>
                  <p className="mt-1 text-xs leading-relaxed text-slate-400">
                    Built-in mode handles memory, math, and live Wikipedia/academic lookup. To unlock unrestricted ChatGPT-style coding, writing, and open-ended reasoning across all 4 agents, add a free{" "}
                    <strong className="text-slate-200">Google Gemini</strong> key (aistudio.google.com),{" "}
                    <strong className="text-slate-200">Groq</strong> key (console.groq.com),{" "}
                    <strong className="text-slate-200">OpenRouter</strong> free key, or{" "}
                    <strong className="text-slate-200">Ollama</strong> locally.
                  </p>

                  {cfgMessage && (
                    <div className="mt-4 rounded-xl border border-emerald-500/40 bg-emerald-500/10 px-4 py-2.5 text-xs text-emerald-300">
                      {cfgMessage}
                    </div>
                  )}

                  <div className="mt-5 grid gap-4 sm:grid-cols-2">
                    <label className="block text-xs text-slate-300">
                      <span className="mb-1 block font-medium">Preferred Engine Mode</span>
                      <select
                        value={cfgProvider}
                        onChange={(e) => setCfgProvider(e.target.value)}
                        className="w-full rounded-xl border border-white/10 bg-black/50 px-3 py-2.5 text-xs text-white focus:border-rose-500 focus:outline-none"
                      >
                        <option value="auto">Auto (Use first configured key)</option>
                        <option value="gemini">Google Gemini (Free Tier)</option>
                        <option value="groq">Groq Llama 3.3 70B (Free Tier)</option>
                        <option value="openrouter">OpenRouter Free Models</option>
                        <option value="ollama">Local Ollama (100% Offline Free)</option>
                        <option value="openai">OpenAI GPT</option>
                        <option value="heuristic">Built-in Search & Rules Only</option>
                      </select>
                    </label>

                    <label className="block text-xs text-slate-300">
                      <span className="mb-1 block font-medium">
                        Gemini API Key {health?.configured_providers?.gemini ? "(Configured)" : ""}
                      </span>
                      <input
                        type="password"
                        value={cfgGeminiKey}
                        onChange={(e) => setCfgGeminiKey(e.target.value)}
                        placeholder="AIza... (from aistudio.google.com)"
                        className="w-full rounded-xl border border-white/10 bg-black/50 px-3 py-2.5 text-xs text-white placeholder-slate-500 focus:border-rose-500 focus:outline-none"
                      />
                    </label>

                    <label className="block text-xs text-slate-300">
                      <span className="mb-1 block font-medium">
                        Groq API Key {health?.configured_providers?.groq ? "(Configured)" : ""}
                      </span>
                      <input
                        type="password"
                        value={cfgGroqKey}
                        onChange={(e) => setCfgGroqKey(e.target.value)}
                        placeholder="gsk_... (from console.groq.com)"
                        className="w-full rounded-xl border border-white/10 bg-black/50 px-3 py-2.5 text-xs text-white placeholder-slate-500 focus:border-rose-500 focus:outline-none"
                      />
                    </label>

                    <label className="block text-xs text-slate-300">
                      <span className="mb-1 block font-medium">
                        OpenRouter API Key {health?.configured_providers?.openrouter ? "(Configured)" : ""}
                      </span>
                      <input
                        type="password"
                        value={cfgOpenRouterKey}
                        onChange={(e) => setCfgOpenRouterKey(e.target.value)}
                        placeholder="sk-or-... (free tier supported)"
                        className="w-full rounded-xl border border-white/10 bg-black/50 px-3 py-2.5 text-xs text-white placeholder-slate-500 focus:border-rose-500 focus:outline-none"
                      />
                    </label>

                    <label className="block text-xs text-slate-300">
                      <span className="mb-1 block font-medium">Ollama URL & Model</span>
                      <div className="flex gap-2">
                        <input
                          type="text"
                          value={cfgOllamaUrl}
                          onChange={(e) => setCfgOllamaUrl(e.target.value)}
                          className="w-2/3 rounded-xl border border-white/10 bg-black/50 px-3 py-2.5 text-xs text-white focus:border-rose-500 focus:outline-none"
                        />
                        <input
                          type="text"
                          value={cfgOllamaModel}
                          onChange={(e) => setCfgOllamaModel(e.target.value)}
                          className="w-1/3 rounded-xl border border-white/10 bg-black/50 px-3 py-2.5 text-xs text-white focus:border-rose-500 focus:outline-none"
                        />
                      </div>
                    </label>

                    <label className="block text-xs text-slate-300">
                      <span className="mb-1 block font-medium">
                        OpenAI API Key {health?.configured_providers?.openai ? "(Configured)" : ""}
                      </span>
                      <input
                        type="password"
                        value={cfgOpenAIKey}
                        onChange={(e) => setCfgOpenAIKey(e.target.value)}
                        placeholder="sk-..."
                        className="w-full rounded-xl border border-white/10 bg-black/50 px-3 py-2.5 text-xs text-white placeholder-slate-500 focus:border-rose-500 focus:outline-none"
                      />
                    </label>
                  </div>

                  <button
                    type="button"
                    disabled={savingCfg}
                    onClick={() => void handleSaveProviders()}
                    className="mt-5 inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-rose-600 to-indigo-600 px-5 py-2.5 text-xs font-semibold text-white shadow-lg shadow-rose-600/20 transition hover:from-rose-500 hover:to-indigo-500 disabled:opacity-50"
                  >
                    {savingCfg ? "Saving..." : "Save & Activate AI Engine"}
                  </button>
                </section>
              </div>
            )}
          </div>
        </main>
      </div>

      <SlideOverDrawer
        open={switcherOpen}
        onClose={() => setSwitcherOpen(false)}
        title="Switch Investigation"
        subtitle={`${claims.length} verified claim(s) in workspace`}
      >
        <div className="space-y-2.5">
          {claims.map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => handleSelectClaim(item.id)}
              className={`w-full rounded-xl border p-3.5 text-left transition ${
                item.id === activeClaim?.id
                  ? "border-rose-500/60 bg-rose-500/15"
                  : "border-white/10 bg-white/[0.03] hover:border-white/20 hover:bg-white/[0.06]"
              }`}
            >
              <p className="text-xs font-semibold text-white">{item.raw_input}</p>
              <div className="mt-1.5 flex items-center gap-2 text-[11px] text-slate-400">
                <span className="rounded bg-rose-500/20 px-2 py-0.5 font-semibold text-rose-300">
                  {item.verdict || item.status}
                </span>
                {item.confidence_score != null && <span>{item.confidence_score.toFixed(0)}% confidence</span>}
              </div>
            </button>
          ))}
        </div>
      </SlideOverDrawer>
    </div>
  );
}

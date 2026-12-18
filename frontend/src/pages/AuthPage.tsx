import { FormEvent, useEffect, useState } from "react";
import {
  ShieldCheck,
  Lock,
  Mail,
  User as UserIcon,
  Building2,
  Zap,
  ArrowRight,
} from "lucide-react";
import { veritasApi } from "../services/api";
import type { AuthResponse } from "../types/veritas";

interface AuthPageProps {
  onAuthenticated: (auth: AuthResponse) => void;
}

export function AuthPage({ onAuthenticated }: AuthPageProps) {
  const [mode, setMode] = useState<"login" | "register">("register");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [workspaceName, setWorkspaceName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [phraseIdx, setPhraseIdx] = useState(0);

  const heroPhrases = ["cross-checked.", "verified.", "source-grounded."];
  useEffect(() => {
    const timer = setInterval(() => setPhraseIdx((i) => (i + 1) % 3), 2400);
    return () => clearInterval(timer);
  }, []);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const auth =
        mode === "register"
          ? await veritasApi.register({
              email,
              password,
              full_name: fullName,
              workspace_name: workspaceName || undefined,
            })
          : await veritasApi.login({ email, password });
      onAuthenticated(auth);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setLoading(false);
    }
  };

  const handleGuestLogin = async () => {
    setError(null);
    setLoading(true);
    const guestEmail = "analyst@veritas.ai";
    const guestPass = "veritas123";
    try {
      const auth = await veritasApi.login({ email: guestEmail, password: guestPass });
      onAuthenticated(auth);
    } catch {
      try {
        const auth = await veritasApi.register({
          email: guestEmail,
          password: guestPass,
          full_name: "Lead Analyst",
          workspace_name: "VERITAS Research Workspace",
        });
        onAuthenticated(auth);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Guest workspace login failed");
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center px-4 py-12 sm:px-8">
      <div className="grid w-full max-w-6xl items-center gap-12 lg:grid-cols-12">
        <div className="space-y-6 lg:col-span-6">
          <p className="text-[11px] font-semibold uppercase tracking-[0.28em] text-slate-400">
            01 · MULTI-AGENT VERIFICATION ENGINE
          </p>

          <h1 className="text-4xl font-extrabold leading-[1.08] tracking-tight text-white sm:text-5xl">
            Truth,{" "}
            <span key={phraseIdx} className="inline-block animate-fadeSlideUp text-rose-500">
              {heroPhrases[phraseIdx]}
            </span>
            <br />
            Evidence,{" "}
            <span className="text-rose-500">tangible.</span>
          </h1>

          <p className="max-w-lg text-sm leading-relaxed text-slate-300">
            VERITAS orchestrates 7 specialized LangGraph agents across live scholarly literature, official institutions, and PostgreSQL pgvector memory to produce calibrated, citation-backed verdicts.
          </p>

          <div className="flex flex-wrap items-center gap-3 pt-1">
            <button
              type="button"
              disabled={loading}
              onClick={handleGuestLogin}
              className="inline-flex items-center gap-2 rounded-full border border-rose-500/45 bg-rose-500/20 px-5 py-2.5 text-xs font-semibold text-white shadow-[0_0_24px_rgba(244,63,94,0.3)] transition hover:bg-rose-500/30 disabled:opacity-50"
            >
              <Zap className="h-3.5 w-3.5 text-rose-300" />
              Continue as Guest Analyst
              <ArrowRight className="h-3.5 w-3.5" />
            </button>
            <span className="text-[11px] text-slate-400">
              LangGraph • FastAPI • pgvector • React
            </span>
          </div>
        </div>

        <div className="grand-card animate-fadeSlideUp rounded-3xl p-7 lg:col-span-6">
          <div className="mb-6 flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-rose-500/15 text-rose-400 ring-1 ring-rose-500/35">
              <ShieldCheck className="h-6 w-6" />
            </div>
            <div>
              <h2 className="text-xl font-bold tracking-wider text-white">VERITAS</h2>
              <p className="text-xs text-slate-400">Create or sign in to your workspace</p>
            </div>
          </div>

          <div className="mb-5 grid grid-cols-2 rounded-xl border border-white/10 bg-black/40 p-1 text-xs font-medium">
            <button
              type="button"
              onClick={() => {
                setMode("register");
                setError(null);
              }}
              className={`rounded-lg py-2 transition ${
                mode === "register"
                  ? "bg-gradient-to-r from-rose-600 to-indigo-600 text-white shadow"
                  : "text-slate-400 hover:text-white"
              }`}
            >
              Create Workspace
            </button>
            <button
              type="button"
              onClick={() => {
                setMode("login");
                setError(null);
              }}
              className={`rounded-lg py-2 transition ${
                mode === "login"
                  ? "bg-gradient-to-r from-rose-600 to-indigo-600 text-white shadow"
                  : "text-slate-400 hover:text-white"
              }`}
            >
              Sign In
            </button>
          </div>

          {error && (
            <div className="mb-4 rounded-xl border border-rose-500/40 bg-rose-500/10 px-3.5 py-2.5 text-xs text-rose-300">
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-3.5">
            {mode === "register" && (
              <>
                <label className="block text-xs text-slate-300">
                  <span className="mb-1 block font-medium">Full Name</span>
                  <div className="relative">
                    <UserIcon className="absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
                    <input
                      required
                      type="text"
                      value={fullName}
                      onChange={(e) => setFullName(e.target.value)}
                      placeholder="Alex Researcher"
                      className="w-full rounded-xl border border-white/10 bg-black/50 py-2.5 pl-9 pr-3 text-sm text-white placeholder-slate-500 focus:border-rose-500 focus:outline-none"
                    />
                  </div>
                </label>

                <label className="block text-xs text-slate-300">
                  <span className="mb-1 block font-medium">Workspace Name (Optional)</span>
                  <div className="relative">
                    <Building2 className="absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
                    <input
                      type="text"
                      value={workspaceName}
                      onChange={(e) => setWorkspaceName(e.target.value)}
                      placeholder="FactCheck Lab"
                      className="w-full rounded-xl border border-white/10 bg-black/50 py-2.5 pl-9 pr-3 text-sm text-white placeholder-slate-500 focus:border-rose-500 focus:outline-none"
                    />
                  </div>
                </label>
              </>
            )}

            <label className="block text-xs text-slate-300">
              <span className="mb-1 block font-medium">Email</span>
              <div className="relative">
                <Mail className="absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
                <input
                  required
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="analyst@veritas.ai"
                  className="w-full rounded-xl border border-white/10 bg-black/50 py-2.5 pl-9 pr-3 text-sm text-white placeholder-slate-500 focus:border-rose-500 focus:outline-none"
                />
              </div>
            </label>

            <label className="block text-xs text-slate-300">
              <span className="mb-1 block font-medium">Password</span>
              <div className="relative">
                <Lock className="absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
                <input
                  required
                  minLength={6}
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="At least 6 characters"
                  className="w-full rounded-xl border border-white/10 bg-black/50 py-2.5 pl-9 pr-3 text-sm text-white placeholder-slate-500 focus:border-rose-500 focus:outline-none"
                />
              </div>
            </label>

            <button
              type="submit"
              disabled={loading}
              className="mt-2 w-full rounded-xl bg-gradient-to-r from-rose-600 to-indigo-600 py-2.5 text-sm font-semibold text-white shadow-lg shadow-rose-600/20 transition hover:from-rose-500 hover:to-indigo-500 disabled:opacity-50"
            >
              {loading ? "Authenticating..." : mode === "register" ? "Enter Workspace" : "Sign In"}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}

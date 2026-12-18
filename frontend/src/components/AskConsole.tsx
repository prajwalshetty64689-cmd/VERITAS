import {
  ChangeEvent,
  ClipboardEvent,
  FormEvent,
  useCallback,
  useEffect,
  useRef,
  useState,
} from "react";
import {
  Send,
  Trophy,
  Users,
  ExternalLink,
  Plus,
  MessageSquare,
  Trash2,
  Loader2,
  Copy,
  Check,
  History,
  ImagePlus,
  Mic,
  MicOff,
  Volume2,
  VolumeX,
  X,
  Cpu,
  Globe,
  CheckCircle2,
  Terminal,
  Video,
  Download,
} from "lucide-react";
import { veritasApi } from "../services/api";
import type {
  AgentCandidate,
  ChatMessage,
  ConversationSummary,
  VisualResult,
  VoiceAssessment,
} from "../types/veritas";
import { SlideOverDrawer } from "./SlideOverDrawer";

const BENCHMARK_QUERIES = [
  "Generate a video explaining how quantum computers work",
  "Who is the current Prime Minister of India?",
  "Is electric vehicle technology better for the environment?",
  "What are the latest breakthroughs in CRISPR gene editing?",
];

interface SpeechRecognitionAlternativeLike {
  transcript: string;
  confidence: number;
}
interface SpeechRecognitionResultLike {
  isFinal: boolean;
  length: number;
  [index: number]: SpeechRecognitionAlternativeLike;
}
interface SpeechRecognitionEventLike {
  results: {
    length: number;
    [index: number]: SpeechRecognitionResultLike;
  };
}
interface SpeechRecognitionLike {
  continuous: boolean;
  interimResults: boolean;
  lang: string;
  onresult: ((event: SpeechRecognitionEventLike) => void) | null;
  onerror: ((event: { error: string }) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
}

interface LiveExecutionState {
  intent?: string;
  focusedQuery?: string;
  planMessage?: string;
  toolMessage?: string;
  sourceCount?: number;
  topDomains?: string[];
  searchMs?: number;
  agentsStarted: { agent_id: string; agent_name: string; specialty: string }[];
  completedAgents: Record<
    string,
    {
      agent_id: string;
      agent_name: string;
      specialty: string;
      answer: string;
      citations_used: number[];
      duration_ms: number;
    }
  >;
  referee?: {
    winner_agent_id: string;
    winner_agent_name: string;
    winner_score: number;
    selection_rationale: string;
    agent_responses: AgentCandidate[];
  };
  streamedText: string;
}

type MessageViewTab = "answer" | "agents" | "trace";

function FormattedAnswer({ text }: { text: string }) {
  const lines = text.split("\n");
  return (
    <div className="space-y-2 text-sm leading-relaxed text-slate-100">
      {lines.map((line, i) => {
        const trimmed = line.trim();
        if (!trimmed) return <div key={i} className="h-1" />;
        const isBullet = trimmed.startsWith("- ");
        const bodyText = isBullet ? trimmed.slice(2) : trimmed;
        const parts = bodyText.split(/(\*\*.*?\*\*)/g);
        const rendered = parts.map((part, idx) =>
          part.startsWith("**") && part.endsWith("**") ? (
            <strong key={idx} className="font-semibold text-white">
              {part.slice(2, -2)}
            </strong>
          ) : (
            <span key={idx}>{part}</span>
          )
        );
        if (isBullet) {
          return (
            <div key={i} className="flex gap-2 pl-2">
              <span className="text-rose-400">•</span>
              <div>{rendered}</div>
            </div>
          );
        }
        return <p key={i}>{rendered}</p>;
      })}
    </div>
  );
}

function stripSpeechFormatting(text: string): string {
  return text
    .replace(/\*\*/g, "")
    .replace(/\[\d+\]/g, "")
    .replace(/[#_`]/g, "")
    .replace(/\s+/g, " ")
    .trim();
}

export function AskConsole() {
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [activeConvId, setActiveConvId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [msgTabById, setMsgTabById] = useState<Record<string, MessageViewTab>>({});
  const [query, setQuery] = useState("");
  const [deepSearch, setDeepSearch] = useState(true);
  const [isAsking, setIsAsking] = useState(false);
  const [liveState, setLiveState] = useState<LiveExecutionState | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [attachedImage, setAttachedImage] = useState<{ url: string; name: string } | null>(null);
  const [zoomedImage, setZoomedImage] = useState<VisualResult | null>(null);
  const [videoMode, setVideoMode] = useState(false);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [isRecording, setIsRecording] = useState(false);
  const [audioLevel, setAudioLevel] = useState(0);
  const [voiceAssessment, setVoiceAssessment] = useState<VoiceAssessment | null>(null);
  const [autoSpeak, setAutoSpeak] = useState(false);
  const [speakingMsgId, setSpeakingMsgId] = useState<string | null>(null);

  const recognitionRef = useRef<SpeechRecognitionLike | null>(null);
  const recordStartRef = useRef<number>(0);
  const confidencesRef = useRef<number[]>([]);
  const audioStreamRef = useRef<MediaStream | null>(null);
  const audioRafRef = useRef<number>(0);

  const [historyDrawerOpen, setHistoryDrawerOpen] = useState(false);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement | null>(null);

  const loadConversations = useCallback(async () => {
    try {
      const list = await veritasApi.listConversations();
      setConversations(list);
    } catch {
      // ignore initial empty load
    }
  }, []);

  useEffect(() => {
    void loadConversations();
  }, [loadConversations]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, liveState, isAsking]);

  const stopAudioMonitor = () => {
    if (audioRafRef.current) cancelAnimationFrame(audioRafRef.current);
    audioStreamRef.current?.getTracks().forEach((t) => t.stop());
    audioStreamRef.current = null;
    setAudioLevel(0);
  };

  useEffect(() => {
    return () => {
      stopAudioMonitor();
      window.speechSynthesis?.cancel();
    };
  }, []);

  const speakText = (msgId: string, rawText: string) => {
    if (!("speechSynthesis" in window)) {
      setError("Text-to-Speech is not supported in this browser.");
      return;
    }
    window.speechSynthesis.cancel();
    if (speakingMsgId === msgId) {
      setSpeakingMsgId(null);
      return;
    }
    const utterance = new SpeechSynthesisUtterance(stripSpeechFormatting(rawText));
    utterance.rate = 1.02;
    utterance.onend = () => setSpeakingMsgId(null);
    utterance.onerror = () => setSpeakingMsgId(null);
    setSpeakingMsgId(msgId);
    window.speechSynthesis.speak(utterance);
  };

  const startVoiceCapture = async () => {
    setError(null);
    const w = window as unknown as {
      SpeechRecognition?: new () => SpeechRecognitionLike;
      webkitSpeechRecognition?: new () => SpeechRecognitionLike;
    };
    const SpeechRec = w.SpeechRecognition || w.webkitSpeechRecognition;
    if (!SpeechRec) {
      setError("Voice recognition requires Chrome, Edge, or a Web Speech compatible browser.");
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      audioStreamRef.current = stream;
      const audioCtx = new AudioContext();
      const analyser = audioCtx.createAnalyser();
      analyser.fftSize = 64;
      const source = audioCtx.createMediaStreamSource(stream);
      source.connect(analyser);
      const dataArray = new Uint8Array(analyser.frequencyBinCount);
      const updateLevel = () => {
        analyser.getByteFrequencyData(dataArray);
        const avg = dataArray.reduce((a, b) => a + b, 0) / Math.max(1, dataArray.length);
        setAudioLevel(Math.min(100, Math.round((avg / 140) * 100)));
        audioRafRef.current = requestAnimationFrame(updateLevel);
      };
      audioRafRef.current = requestAnimationFrame(updateLevel);
    } catch {
      // Optional visual meter
    }

    const recognition = new SpeechRec();
    recognition.continuous = true;
    recognition.interimResults = true;
    recognition.lang = "en-US";
    recordStartRef.current = performance.now();
    confidencesRef.current = [];

    let latestTranscript = "";
    recognition.onresult = (event) => {
      let fullText = "";
      for (let i = 0; i < event.results.length; i++) {
        const res = event.results[i];
        const alt = res[0];
        if (alt) {
          fullText += alt.transcript + " ";
          if (res.isFinal && alt.confidence > 0) {
            confidencesRef.current.push(alt.confidence);
          }
        }
      }
      latestTranscript = fullText.trim();
      setQuery(latestTranscript);
    };

    recognition.onerror = (evt) => {
      setError(`Voice capture error: ${evt.error}`);
      setIsRecording(false);
      stopAudioMonitor();
    };

    recognition.onend = () => {
      setIsRecording(false);
      stopAudioMonitor();
      const durationSec = Math.max(0.6, (performance.now() - recordStartRef.current) / 1000);
      const words = latestTranscript.trim() ? latestTranscript.trim().split(/\s+/).length : 0;
      const avgConf =
        confidencesRef.current.length > 0
          ? confidencesRef.current.reduce((a, b) => a + b, 0) / confidencesRef.current.length
          : 0.9;
      if (words > 0) {
        setVoiceAssessment({
          duration_sec: Number(durationSec.toFixed(1)),
          word_count: words,
          wpm: Math.round((words / durationSec) * 60),
          clarity_score: Number((avgConf * 100).toFixed(1)),
          transcript_confidence: Number(avgConf.toFixed(3)),
        });
      }
    };

    recognitionRef.current = recognition;
    setIsRecording(true);
    recognition.start();
  };

  const stopVoiceCapture = () => {
    recognitionRef.current?.stop();
    setIsRecording(false);
    stopAudioMonitor();
  };

  const readImageFile = (file: File) => {
    if (!file.type.startsWith("image/")) {
      setError("Only image files (PNG, JPG, WebP, GIF) are supported.");
      return;
    }
    if (file.size > 5 * 1024 * 1024) {
      setError("Please choose an image smaller than 5 MB.");
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === "string") {
        setAttachedImage({ url: reader.result, name: file.name });
      }
    };
    reader.readAsDataURL(file);
  };

  const handleFileChange = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) readImageFile(file);
    e.target.value = "";
  };

  const handlePaste = (e: ClipboardEvent<HTMLTextAreaElement>) => {
    const items = e.clipboardData?.items;
    if (!items) return;
    for (let i = 0; i < items.length; i++) {
      if (items[i].type.startsWith("image/")) {
        const file = items[i].getAsFile();
        if (file) {
          e.preventDefault();
          readImageFile(file);
          break;
        }
      }
    }
  };

  const handleOpenConversation = async (convId: string) => {
    setError(null);
    setHistoryDrawerOpen(false);
    try {
      const detail = await veritasApi.getConversation(convId);
      setActiveConvId(detail.id);
      setMessages(detail.messages);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load conversation");
    }
  };

  const handleDeleteConversation = async (convId: string) => {
    try {
      await veritasApi.deleteConversation(convId);
      setConversations((prev) => prev.filter((c) => c.id !== convId));
      if (activeConvId === convId) {
        setActiveConvId(null);
        setMessages([]);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete conversation");
    }
  };

  const handleNewChat = () => {
    setActiveConvId(null);
    setMessages([]);
    setLiveState(null);
    setAttachedImage(null);
    setVoiceAssessment(null);
    setError(null);
    window.speechSynthesis?.cancel();
    setSpeakingMsgId(null);
  };

  const submitQuery = async (text: string) => {
    const rawTrimmed = text.trim();
    if ((!rawTrimmed && !attachedImage) || isAsking) return;
    if (isRecording) stopVoiceCapture();
    const trimmed =
      videoMode && rawTrimmed && !/\b(video|clip|animation|reel|movie)\b/i.test(rawTrimmed)
        ? `Generate a video about ${rawTrimmed}`
        : videoMode && !rawTrimmed && attachedImage
        ? `Generate a video animating attached image (${attachedImage.name})`
        : rawTrimmed;
    setError(null);
    setIsAsking(true);

    const pendingImg = attachedImage;
    const pendingVoice = voiceAssessment;

    const optimisticUserMsg: ChatMessage = {
      id: `temp-${Date.now()}`,
      conversation_id: activeConvId || "pending",
      role: "user",
      content: trimmed || `Analyze attached image (${pendingImg?.name || "image"})`,
      attached_image_url: pendingImg?.url,
      voice_assessment: pendingVoice,
      duration_ms: 0,
      created_at: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, optimisticUserMsg]);
    setQuery("");
    setAttachedImage(null);
    setVoiceAssessment(null);
    setLiveState({
      agentsStarted: [],
      completedAgents: {},
      streamedText: "",
    });

    try {
      await veritasApi.askCouncilStream(
        {
          query: trimmed,
          conversation_id: activeConvId || undefined,
          deep_search: deepSearch,
          image_data_url: pendingImg?.url,
          image_name: pendingImg?.name,
          voice_assessment: pendingVoice || undefined,
        },
        (ev) => {
          if (ev.type === "plan") {
            setLiveState((prev) =>
              prev
                ? {
                    ...prev,
                    intent: ev.intent,
                    focusedQuery: ev.focused_query,
                    planMessage: ev.message,
                  }
                : prev
            );
          } else if (ev.type === "tool_result") {
            setLiveState((prev) =>
              prev
                ? {
                    ...prev,
                    toolMessage: ev.message,
                    sourceCount: ev.source_count,
                    topDomains: ev.top_domains,
                    searchMs: ev.duration_ms,
                  }
                : prev
            );
          } else if (ev.type === "agents_started") {
            setLiveState((prev) => (prev ? { ...prev, agentsStarted: ev.agents } : prev));
          } else if (ev.type === "agent_done") {
            setLiveState((prev) =>
              prev
                ? {
                    ...prev,
                    completedAgents: {
                      ...prev.completedAgents,
                      [ev.candidate.agent_id]: ev.candidate,
                    },
                  }
                : prev
            );
          } else if (ev.type === "referee_done") {
            setLiveState((prev) =>
              prev
                ? {
                    ...prev,
                    referee: {
                      winner_agent_id: ev.winner_agent_id,
                      winner_agent_name: ev.winner_agent_name,
                      winner_score: ev.winner_score,
                      selection_rationale: ev.selection_rationale,
                      agent_responses: ev.agent_responses,
                    },
                  }
                : prev
            );
          } else if (ev.type === "answer_chunk") {
            setLiveState((prev) =>
              prev ? { ...prev, streamedText: prev.streamedText + ev.delta } : prev
            );
          } else if (ev.type === "saved") {
            setActiveConvId(ev.conversation_id);
            setMessages((prev) => [
              ...prev.filter((m) => m.id !== optimisticUserMsg.id),
              ev.user_message,
              ev.assistant_message,
            ]);
            setLiveState(null);
            if (autoSpeak) {
              speakText(ev.assistant_message.id, ev.assistant_message.content);
            }
          }
        }
      );
      await loadConversations();
    } catch (err) {
      setMessages((prev) => prev.filter((m) => m.id !== optimisticUserMsg.id));
      setLiveState(null);
      setError(err instanceof Error ? err.message : "Multi-agent execution failed");
    } finally {
      setIsAsking(false);
    }
  };

  const handleFormSubmit = async (e: FormEvent) => {
    e.preventDefault();
    await submitQuery(query);
  };

  const handleCopy = async (id: string, text: string) => {
    await navigator.clipboard.writeText(text);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 1600);
  };

  return (
    <div className="animate-fadeSlideUp space-y-5">
      {/* Top Workspace Strip */}
      <div className="grand-card flex flex-wrap items-center justify-between gap-3 rounded-2xl px-5 py-3.5">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/35 bg-emerald-500/15 px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider text-emerald-300">
              Live SSE Agent Swarm
            </span>
            <h1 className="text-base font-bold text-white sm:text-lg">
              Multi-Agent Search & Research Console
            </h1>
          </div>
          <p className="mt-0.5 text-xs text-slate-400">
            Orchestrator plans retrieval → 4 specialized agents race in parallel → Referee selects and streams the highest-grounded answer.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setAutoSpeak((v) => !v)}
            className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-2 text-xs font-medium transition ${
              autoSpeak
                ? "border-emerald-500/45 bg-emerald-500/15 text-emerald-300"
                : "border-white/10 bg-white/5 text-slate-300 hover:text-white"
            }`}
          >
            {autoSpeak ? <Volume2 className="h-3.5 w-3.5" /> : <VolumeX className="h-3.5 w-3.5" />}
            Auto-Speak
          </button>
          <button
            type="button"
            onClick={() => setHistoryDrawerOpen(true)}
            className="inline-flex items-center gap-1.5 rounded-xl border border-white/10 bg-white/5 px-3 py-2 text-xs font-medium text-slate-200 transition hover:border-blue-500/50 hover:text-white"
          >
            <History className="h-3.5 w-3.5 text-blue-400" />
            Threads ({conversations.length})
          </button>
          <button
            type="button"
            onClick={handleNewChat}
            className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-rose-600 to-indigo-600 px-3.5 py-2 text-xs font-semibold text-white shadow transition hover:from-rose-500 hover:to-indigo-500"
          >
            <Plus className="h-3.5 w-3.5" /> New Thread
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-xs text-rose-300">
          {error}
        </div>
      )}

      {/* Main Agentic Chat Canvas */}
      <div className="grand-card flex min-h-[560px] flex-col justify-between rounded-3xl p-5 sm:p-6">
        <div className="max-h-[60vh] space-y-6 overflow-y-auto pr-1">
          {messages.length === 0 && !isAsking ? (
            <div className="flex flex-col items-center justify-center py-8 text-center">
              <div className="mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-gradient-to-br from-rose-500/25 to-indigo-500/25 text-rose-400 ring-1 ring-rose-500/35">
                <Cpu className="h-7 w-7" />
              </div>
              <h2 className="text-2xl font-bold tracking-tight text-white sm:text-3xl">
                Watch 4 AI agents <span className="text-rose-500">reason in real time.</span>
              </h2>
              <p className="mt-2 max-w-xl text-xs leading-relaxed text-slate-400 sm:text-sm">
                Every query launches an Orchestrator plan, live tool calls across Wikipedia, OpenAlex, arXiv & web search, 4 parallel answer agents, and a Referee scoring panel.
              </p>

              <div className="mt-7 grid w-full max-w-3xl gap-3 sm:grid-cols-2">
                {BENCHMARK_QUERIES.map((sample) => (
                  <button
                    key={sample}
                    type="button"
                    onClick={() => void submitQuery(sample)}
                    className="rounded-2xl border border-white/10 bg-black/45 p-4 text-left text-xs text-slate-200 transition hover:border-rose-500/45 hover:bg-white/[0.06] hover:text-white"
                  >
                    {sample}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((msg) => {
              if (msg.role === "user") {
                return (
                  <div key={msg.id} className="flex flex-col items-end gap-1.5">
                    <div className="max-w-2xl space-y-2 rounded-2xl rounded-tr-sm border border-blue-500/30 bg-blue-600/20 px-4 py-3 text-sm text-white">
                      {msg.attached_image_url && (
                        <img
                          src={msg.attached_image_url}
                          alt="Attached query visual"
                          className="max-h-44 rounded-xl border border-white/15 object-contain"
                        />
                      )}
                      <p>{msg.content}</p>
                    </div>
                    {msg.voice_assessment && (
                      <span className="inline-flex items-center gap-2 rounded-full border border-indigo-500/30 bg-indigo-500/15 px-3 py-0.5 text-[10px] text-indigo-200">
                        <Mic className="h-3 w-3 text-rose-400" />
                        Voice Assessment: {msg.voice_assessment.clarity_score}% clarity • {msg.voice_assessment.wpm} WPM • {msg.voice_assessment.duration_sec}s
                      </span>
                    )}
                  </div>
                );
              }

              const activeTab = msgTabById[msg.id] || "answer";
              const setTab = (tab: MessageViewTab) =>
                setMsgTabById((prev) => ({ ...prev, [msg.id]: tab }));

              return (
                <div key={msg.id} className="rounded-2xl rounded-tl-sm border border-white/10 bg-black/50 p-5">
                  {/* Top Bar: Winner Referral + Inline Agentic View Tabs */}
                  <div className="mb-4 flex flex-wrap items-center justify-between gap-3 border-b border-white/[0.08] pb-3">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-500/40 bg-amber-500/15 px-3 py-1 text-[11px] font-bold text-amber-300">
                        <Trophy className="h-3.5 w-3.5" />
                        Best Referral: {msg.winner_agent_name || "Synthesizer"}
                      </span>
                      {msg.winner_score != null && (
                        <span className="rounded-full bg-emerald-500/15 px-2.5 py-0.5 font-mono text-[11px] font-semibold text-emerald-300">
                          {msg.winner_score}/100
                        </span>
                      )}
                      <span className="font-mono text-[11px] text-slate-500">{msg.duration_ms}ms</span>
                    </div>

                    <div className="flex flex-wrap items-center gap-1.5">
                      <button
                        type="button"
                        onClick={() => setTab("answer")}
                        className={`rounded-lg px-2.5 py-1 text-[11px] font-medium transition ${
                          activeTab === "answer"
                            ? "bg-rose-600 text-white"
                            : "bg-white/5 text-slate-300 hover:text-white"
                        }`}
                      >
                        Synthesis
                      </button>
                      {msg.agent_responses && msg.agent_responses.length > 0 && (
                        <button
                          type="button"
                          onClick={() => setTab("agents")}
                          className={`inline-flex items-center gap-1 rounded-lg px-2.5 py-1 text-[11px] font-medium transition ${
                            activeTab === "agents"
                              ? "bg-indigo-600 text-white"
                              : "bg-white/5 text-slate-300 hover:text-white"
                          }`}
                        >
                          <Users className="h-3 w-3" />4 Agents ({msg.agent_responses.length})
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => setTab("trace")}
                        className={`inline-flex items-center gap-1 rounded-lg px-2.5 py-1 text-[11px] font-medium transition ${
                          activeTab === "trace"
                            ? "bg-blue-600 text-white"
                            : "bg-white/5 text-slate-300 hover:text-white"
                        }`}
                      >
                        <Terminal className="h-3 w-3" /> Sources ({msg.sources?.length || 0})
                      </button>

                      <button
                        type="button"
                        onClick={() => speakText(msg.id, msg.content)}
                        className={`ml-1 inline-flex items-center gap-1 rounded-lg border px-2.5 py-1 text-[11px] font-medium transition ${
                          speakingMsgId === msg.id
                            ? "border-rose-500/50 bg-rose-500/20 text-rose-200"
                            : "border-white/10 bg-white/5 text-slate-300 hover:text-white"
                        }`}
                      >
                        {speakingMsgId === msg.id ? <VolumeX className="h-3 w-3" /> : <Volume2 className="h-3 w-3" />}
                        {speakingMsgId === msg.id ? "Stop" : "Listen"}
                      </button>

                      <button
                        type="button"
                        onClick={() => void handleCopy(msg.id, msg.content)}
                        className="rounded-lg border border-white/10 bg-white/5 p-1.5 text-slate-300 hover:text-white"
                        title="Copy response"
                      >
                        {copiedId === msg.id ? (
                          <Check className="h-3 w-3 text-emerald-400" />
                        ) : (
                          <Copy className="h-3 w-3" />
                        )}
                      </button>
                    </div>
                  </div>

                  {/* Tab 1: Winning Answer */}
                  {activeTab === "answer" && (() => {
                    const videoItems = (msg.visual_results || []).filter((v) => v.media_type === "video");
                    const imageItems = (msg.visual_results || []).filter((v) => v.media_type !== "video");
                    return (
                    <div>
                      {videoItems.length > 0 && (
                        <div className="mb-4 space-y-3">
                          {videoItems.map((vid) => (
                            <div
                              key={vid.url}
                              className="overflow-hidden rounded-2xl border border-indigo-500/35 bg-black/70 shadow-xl"
                            >
                              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/[0.08] bg-white/[0.03] px-4 py-2.5 text-xs">
                                <div className="flex items-center gap-2">
                                  <Video className="h-4 w-4 text-rose-400" />
                                  <span className="font-semibold text-white">{vid.title}</span>
                                  {vid.resolution && (
                                    <span className="rounded bg-white/10 px-1.5 py-0.5 font-mono text-[10px] text-slate-300">
                                      {vid.resolution} · {vid.duration_sec}s
                                    </span>
                                  )}
                                </div>
                                {vid.engine && (
                                  <span className="text-[11px] text-indigo-300">{vid.engine}</span>
                                )}
                              </div>

                              <video
                                src={vid.url}
                                controls
                                autoPlay
                                muted
                                loop
                                playsInline
                                className="max-h-[420px] w-full bg-black object-contain"
                              />

                              <div className="flex flex-wrap items-center justify-between gap-2 border-t border-white/[0.08] bg-white/[0.02] px-4 py-2.5 text-xs">
                                <div className="flex flex-wrap items-center gap-2">
                                  {vid.narration_script && (
                                    <button
                                      type="button"
                                      onClick={() => speakText(`${msg.id}-narration`, vid.narration_script || "")}
                                      className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-[11px] font-medium transition ${
                                        speakingMsgId === `${msg.id}-narration`
                                          ? "border-rose-500/50 bg-rose-500/20 text-rose-200"
                                          : "border-white/10 bg-white/5 text-slate-200 hover:border-indigo-400/50"
                                      }`}
                                    >
                                      {speakingMsgId === `${msg.id}-narration` ? (
                                        <VolumeX className="h-3.5 w-3.5" />
                                      ) : (
                                        <Volume2 className="h-3.5 w-3.5 text-indigo-400" />
                                      )}
                                      {speakingMsgId === `${msg.id}-narration` ? "Stop Narration" : "Narrate Video"}
                                    </button>
                                  )}
                                  <a
                                    href={vid.url}
                                    download={`${vid.title.toLowerCase().replace(/[^a-z0-9]+/g, "-") || "veritas-video"}.mp4`}
                                    className="inline-flex items-center gap-1.5 rounded-lg border border-white/10 bg-white/5 px-2.5 py-1 text-[11px] font-medium text-slate-200 transition hover:border-emerald-400/50 hover:text-white"
                                  >
                                    <Download className="h-3.5 w-3.5 text-emerald-400" />
                                    Download MP4
                                  </a>
                                </div>
                                {vid.scenes && vid.scenes.length > 0 && (
                                  <span className="text-[11px] text-slate-400">
                                    {vid.scenes.length} AI-scripted scenes
                                  </span>
                                )}
                              </div>
                            </div>
                          ))}
                        </div>
                      )}

                      <FormattedAnswer text={msg.content} />

                      {imageItems.length > 0 && (
                        <div className="mt-4 border-t border-white/[0.07] pt-3">
                          <p className="mb-2 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                            Visual Context ({imageItems.length})
                          </p>
                          <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
                            {imageItems.map((img) => (
                              <button
                                key={img.url}
                                type="button"
                                onClick={() => setZoomedImage(img)}
                                className="group overflow-hidden rounded-xl border border-white/10 bg-black/50 text-left transition hover:border-blue-500/50"
                              >
                                <img
                                  src={img.url}
                                  alt={img.title}
                                  className="h-24 w-full object-cover transition duration-300 group-hover:scale-105"
                                />
                                <p className="truncate px-2 py-1.5 text-[10px] text-slate-300">
                                  {img.title.replace("Wikipedia – ", "")}
                                </p>
                              </button>
                            ))}
                          </div>
                        </div>
                      )}

                      {msg.selection_rationale && (
                        <p className="mt-4 rounded-xl border border-white/[0.06] bg-white/[0.03] px-3.5 py-2 text-[11px] text-slate-400">
                          <strong className="text-slate-200">Referee Reasoning:</strong>{" "}
                          {msg.selection_rationale.replace(/\*\*/g, "")}
                        </p>
                      )}

                      {msg.sources && msg.sources.length > 0 && (
                        <div className="mt-3 flex flex-wrap gap-2">
                          {msg.sources.slice(0, 6).map((src, idx) => (
                            <a
                              key={src.url}
                              href={src.url}
                              target="_blank"
                              rel="noreferrer"
                              className="inline-flex items-center gap-1.5 rounded-lg border border-white/10 bg-white/[0.04] px-2.5 py-1 text-[11px] text-slate-300 transition hover:border-blue-500/50 hover:text-white"
                            >
                              <span className="font-mono text-rose-400">[{idx + 1}]</span>
                              <span className="max-w-[180px] truncate">{src.title}</span>
                              <ExternalLink className="h-3 w-3 shrink-0 text-slate-500" />
                            </a>
                          ))}
                        </div>
                      )}
                    </div>
                    );
                  })()}

                  {/* Tab 2: Inline 4 Parallel Agents Comparison */}
                  {activeTab === "agents" && msg.agent_responses && (
                    <div className="grid gap-3 md:grid-cols-2">
                      {msg.agent_responses.map((cand: AgentCandidate, rankIdx: number) => {
                        const isWinner = cand.agent_id === msg.winner_agent_id;
                        return (
                          <div
                            key={cand.agent_id}
                            className={`rounded-2xl border p-4 text-xs ${
                              isWinner
                                ? "border-amber-500/45 bg-amber-500/[0.07]"
                                : "border-white/10 bg-white/[0.02]"
                            }`}
                          >
                            <div className="mb-2 flex items-center justify-between gap-2">
                              <div className="flex items-center gap-1.5">
                                <span className="rounded bg-white/10 px-1.5 py-0.5 font-mono text-[10px]">
                                  #{rankIdx + 1}
                                </span>
                                <span className="font-semibold text-white">{cand.agent_name}</span>
                              </div>
                              <span className="font-mono font-bold text-emerald-300">{cand.score}/100</span>
                            </div>
                            <p className="mb-2 text-[11px] text-slate-400">
                              Relevance {cand.relevance_metric}% • Grounding {cand.grounding_metric}% • {cand.duration_ms}ms
                            </p>
                            <div className="rounded-xl border border-white/[0.06] bg-black/45 p-3">
                              <FormattedAnswer text={cand.answer} />
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  )}

                  {/* Tab 3: Grounded Sources & Credibility Audit */}
                  {activeTab === "trace" && (
                    <div className="space-y-2.5 text-xs">
                      {msg.sources && msg.sources.length > 0 ? (
                        msg.sources.map((src, idx) => (
                          <div
                            key={src.url}
                            className="rounded-xl border border-white/10 bg-white/[0.03] p-3"
                          >
                            <div className="flex items-start justify-between gap-2">
                              <a
                                href={src.url}
                                target="_blank"
                                rel="noreferrer"
                                className="font-semibold text-blue-300 hover:underline"
                              >
                                [{idx + 1}] {src.title}
                              </a>
                              <span className="shrink-0 rounded bg-emerald-500/15 px-2 py-0.5 font-mono text-[10px] text-emerald-300">
                                {(src.credibility_score * 100).toFixed(0)}% trust
                              </span>
                            </div>
                            <p className="mt-1 text-[11px] text-slate-400">
                              {src.domain} • {src.source_type.toUpperCase()} • {src.credibility_tier}
                            </p>
                            <p className="mt-1.5 line-clamp-2 text-slate-300">{src.snippet}</p>
                          </div>
                        ))
                      ) : (
                        <p className="text-slate-400">No external sources attached to this turn.</p>
                      )}
                    </div>
                  )}
                </div>
              );
            })
          )}

          {/* LIVE STREAMING AGENTIC EXECUTION MONITOR */}
          {isAsking && liveState && (
            <div className="space-y-4 rounded-2xl border border-blue-500/35 bg-[#050a18]/90 p-5 text-xs">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2 font-semibold text-blue-200">
                  <Loader2 className="h-4 w-4 animate-spin text-rose-400" />
                  Live Multi-Agent Execution Stream
                </div>
                {liveState.intent && (
                  <span className="rounded-full border border-indigo-500/35 bg-indigo-500/15 px-2.5 py-0.5 font-mono text-[10px] text-indigo-200">
                    intent: {liveState.intent}
                  </span>
                )}
              </div>

              {/* Step 1 & 2: Orchestrator & Tool Calls */}
              <div className="space-y-2 rounded-xl border border-white/10 bg-black/50 p-3 font-mono text-[11px]">
                <div className="flex items-start gap-2 text-slate-300">
                  <Cpu className="mt-0.5 h-3.5 w-3.5 shrink-0 text-rose-400" />
                  <span>{liveState.planMessage || "Orchestrator planning retrieval strategy..."}</span>
                </div>
                {liveState.toolMessage && (
                  <div className="flex items-start gap-2 text-emerald-300">
                    <Globe className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                    <span>
                      {liveState.toolMessage} ({liveState.searchMs}ms)
                    </span>
                  </div>
                )}
              </div>

              {/* Step 3: Live 4 Parallel Agent Swimlanes */}
              {liveState.agentsStarted.length > 0 && (
                <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
                  {liveState.agentsStarted.map((ag) => {
                    const done = liveState.completedAgents[ag.agent_id];
                    return (
                      <div
                        key={ag.agent_id}
                        className={`rounded-xl border p-3 transition-all ${
                          done
                            ? "border-emerald-500/45 bg-emerald-500/10"
                            : "border-blue-500/30 bg-blue-500/10 animate-pulse"
                        }`}
                      >
                        <div className="flex items-center justify-between">
                          <span className="font-semibold text-white">{ag.agent_name.replace(" Agent", "")}</span>
                          {done ? (
                            <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
                          ) : (
                            <Loader2 className="h-3.5 w-3.5 animate-spin text-blue-400" />
                          )}
                        </div>
                        <p className="mt-1 text-[10px] text-slate-400">
                          {done ? `Finished in ${done.duration_ms}ms • ${done.citations_used.length} cites` : ag.specialty}
                        </p>
                      </div>
                    );
                  })}
                </div>
              )}

              {/* Step 4: Live Token-Streamed Answer */}
              {liveState.referee && (
                <div className="space-y-2 rounded-xl border border-amber-500/35 bg-black/50 p-4">
                  <div className="flex items-center gap-2 text-[11px] font-bold text-amber-300">
                    <Trophy className="h-3.5 w-3.5" />
                    Referee Selected: {liveState.referee.winner_agent_name} ({liveState.referee.winner_score}/100)
                  </div>
                  <FormattedAnswer text={liveState.streamedText} />
                </div>
              )}
            </div>
          )}

          <div ref={bottomRef} />
        </div>

        {/* Prompt Bar */}
        <form onSubmit={handleFormSubmit} className="mt-5 space-y-3 border-t border-white/[0.08] pt-4">
          {(isRecording || voiceAssessment || attachedImage) && (
            <div className="flex flex-wrap items-center gap-3 rounded-xl border border-white/10 bg-black/50 px-3.5 py-2.5 text-xs">
              {isRecording && (
                <div className="flex flex-1 items-center gap-3">
                  <span className="inline-flex items-center gap-1.5 font-semibold text-rose-400">
                    <span className="h-2 w-2 animate-ping rounded-full bg-rose-500" />
                    Listening...
                  </span>
                  <div className="h-2 w-32 overflow-hidden rounded-full bg-slate-800">
                    <div
                      className="h-full rounded-full bg-gradient-to-r from-emerald-400 to-rose-500 transition-all duration-75"
                      style={{ width: `${Math.max(12, audioLevel)}%` }}
                    />
                  </div>
                </div>
              )}

              {voiceAssessment && !isRecording && (
                <div className="flex items-center gap-2 text-[11px] text-emerald-300">
                  <Mic className="h-3.5 w-3.5" />
                  <span>
                    Voice Ready: <strong>{voiceAssessment.clarity_score}%</strong> clarity •{" "}
                    <strong>{voiceAssessment.wpm}</strong> WPM • {voiceAssessment.duration_sec}s
                  </span>
                  <button
                    type="button"
                    onClick={() => setVoiceAssessment(null)}
                    className="text-slate-400 hover:text-white"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </div>
              )}

              {attachedImage && (
                <div className="flex items-center gap-2 rounded-lg border border-white/10 bg-white/5 px-2.5 py-1">
                  <img
                    src={attachedImage.url}
                    alt={attachedImage.name}
                    className="h-8 w-8 rounded object-cover"
                  />
                  <span className="max-w-[160px] truncate text-[11px] text-slate-200">
                    {attachedImage.name}
                  </span>
                  <button
                    type="button"
                    onClick={() => setAttachedImage(null)}
                    className="text-slate-400 hover:text-rose-400"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </div>
              )}
            </div>
          )}

          <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
            <input
              ref={fileInputRef}
              type="file"
              accept="image/*"
              onChange={handleFileChange}
              className="hidden"
            />

            <div className="relative flex-1">
              <textarea
                rows={2}
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                onPaste={handlePaste}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    void submitQuery(query);
                  }
                }}
                placeholder={
                  videoMode
                    ? "Describe the AI video you want VERITAS + Gemini to generate..."
                    : "Ask any question, generate a video, paste/upload an image, or use Voice..."
                }
                className="w-full rounded-2xl border border-white/10 bg-black/60 px-4 py-3 text-sm text-white placeholder-slate-500 focus:border-rose-500/70 focus:outline-none focus:ring-2 focus:ring-rose-500/20"
              />
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 sm:flex-col sm:items-end">
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => setVideoMode((v) => !v)}
                  className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-2 text-xs font-medium transition ${
                    videoMode
                      ? "border-indigo-500 bg-indigo-500/25 text-indigo-100"
                      : "border-white/10 bg-white/5 text-slate-200 hover:border-indigo-500/50 hover:text-white"
                  }`}
                >
                  <Video className="h-4 w-4 text-indigo-400" />
                  Video
                </button>

                <button
                  type="button"
                  onClick={() => fileInputRef.current?.click()}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-white/10 bg-white/5 px-3 py-2 text-xs font-medium text-slate-200 transition hover:border-blue-500/50 hover:text-white"
                >
                  <ImagePlus className="h-4 w-4 text-blue-400" />
                  Image
                </button>

                <button
                  type="button"
                  onClick={() => (isRecording ? stopVoiceCapture() : void startVoiceCapture())}
                  className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-2 text-xs font-medium transition ${
                    isRecording
                      ? "border-rose-500 bg-rose-500/25 text-rose-200 animate-pulse"
                      : "border-white/10 bg-white/5 text-slate-200 hover:border-rose-500/50 hover:text-white"
                  }`}
                >
                  {isRecording ? <MicOff className="h-4 w-4" /> : <Mic className="h-4 w-4 text-rose-400" />}
                  {isRecording ? "Stop Mic" : "Voice"}
                </button>

                <label className="hidden cursor-pointer items-center gap-1.5 text-[11px] text-slate-400 md:inline-flex">
                  <input
                    type="checkbox"
                    checked={deepSearch}
                    onChange={(e) => setDeepSearch(e.target.checked)}
                    className="h-3.5 w-3.5 rounded border-slate-600 bg-slate-900 text-rose-500"
                  />
                  Deep Search
                </label>
              </div>

              <button
                type="submit"
                disabled={isAsking || (query.trim().length < 2 && !attachedImage)}
                className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-rose-600 to-indigo-600 px-5 py-2.5 text-sm font-semibold text-white shadow-lg shadow-rose-600/25 transition hover:from-rose-500 hover:to-indigo-500 disabled:opacity-50"
              >
                <Send className="h-4 w-4" />
                Run Agents
              </button>
            </div>
          </div>
        </form>
      </div>

      {/* Visual Image Zoom Drawer */}
      <SlideOverDrawer
        open={Boolean(zoomedImage)}
        onClose={() => setZoomedImage(null)}
        title={zoomedImage?.title || "Visual Reference"}
        subtitle="Retrieved from Wikimedia / Wikipedia"
      >
        {zoomedImage && (
          <div className="space-y-4 text-xs">
            <img
              src={zoomedImage.url}
              alt={zoomedImage.title}
              className="w-full rounded-2xl border border-white/10 object-contain"
            />
            <a
              href={zoomedImage.source_url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 rounded-xl bg-blue-600 px-4 py-2 font-semibold text-white hover:bg-blue-500"
            >
              Open Source Page <ExternalLink className="h-3.5 w-3.5" />
            </a>
          </div>
        )}
      </SlideOverDrawer>

      {/* Conversation History Drawer */}
      <SlideOverDrawer
        open={historyDrawerOpen}
        onClose={() => setHistoryDrawerOpen(false)}
        title="Conversation History"
        subtitle={`${conversations.length} saved session(s)`}
      >
        <div className="space-y-2.5">
          {conversations.length === 0 ? (
            <p className="text-xs text-slate-400">No chat history yet.</p>
          ) : (
            conversations.map((conv) => (
              <div
                key={conv.id}
                className={`flex items-center justify-between gap-2 rounded-xl border p-3 text-xs transition ${
                  conv.id === activeConvId
                    ? "border-rose-500/60 bg-rose-500/15"
                    : "border-white/10 bg-white/[0.03] hover:border-white/20"
                }`}
              >
                <button
                  type="button"
                  onClick={() => void handleOpenConversation(conv.id)}
                  className="flex min-w-0 flex-1 items-center gap-2 text-left"
                >
                  <MessageSquare className="h-3.5 w-3.5 shrink-0 text-blue-400" />
                  <span className="truncate font-medium text-white">{conv.title}</span>
                </button>
                <button
                  type="button"
                  onClick={() => void handleDeleteConversation(conv.id)}
                  className="rounded p-1 text-slate-400 hover:text-rose-400"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            ))
          )}
        </div>
      </SlideOverDrawer>
    </div>
  );
}

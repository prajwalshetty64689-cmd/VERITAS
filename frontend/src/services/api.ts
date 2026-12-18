import type {
  AgentCandidate,
  AgentTrace,
  AskResponse,
  AuthResponse,
  ChatMessage,
  ClaimDetail,
  ClaimSummary,
  ConversationDetail,
  ConversationSummary,
  HealthInfo,
  HumanFeedback,
  User,
  VoiceAssessment,
} from "../types/veritas";

const TOKEN_STORAGE_KEY = "veritas_jwt_token";

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_STORAGE_KEY);
}

export function setStoredToken(token: string | null): void {
  if (token) {
    localStorage.setItem(TOKEN_STORAGE_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
  }
}

function formatApiErrorMessage(errPayload: unknown, status: number): string {
  if (errPayload && typeof errPayload === "object") {
    const record = errPayload as { detail?: unknown; message?: unknown };
    const detail = record.detail ?? record.message;
    if (typeof detail === "string" && detail.trim()) {
      return detail.trim();
    }
    if (Array.isArray(detail) && detail.length > 0) {
      const formatted = detail
        .map((item) => {
          if (typeof item === "string") return item;
          if (item && typeof item === "object") {
            const v = item as { loc?: unknown[]; msg?: unknown };
            const field = Array.isArray(v.loc) ? String(v.loc[v.loc.length - 1] ?? "") : "";
            const msg = typeof v.msg === "string" ? v.msg : JSON.stringify(item);
            return field && field !== "body" ? `${field}: ${msg}` : msg;
          }
          return String(item);
        })
        .filter(Boolean)
        .join(" • ");
      if (formatted) return formatted;
    }
    if (detail && typeof detail === "object") {
      return JSON.stringify(detail);
    }
  }
  return `Request failed (${status})`;
}

async function parseHttpError(response: Response): Promise<Error> {
  const rawText = await response.text().catch(() => "");
  let errPayload: unknown = null;
  try {
    errPayload = rawText ? JSON.parse(rawText) : null;
  } catch {
    errPayload = null;
  }
  if (!errPayload && response.status >= 500) {
    return new Error(
      "Cannot reach VERITAS backend on port 8008. Start the FastAPI server (uvicorn main:app --reload --port 8008) in backend/."
    );
  }
  return new Error(formatApiErrorMessage(errPayload, response.status));
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(options.headers || {});
  if (!headers.has("Content-Type") && !(options.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const response = await fetch(path, { ...options, headers });
  if (!response.ok) {
    throw await parseHttpError(response);
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return response.json() as Promise<T>;
}

export type AskStreamEvent =
  | {
      type: "plan";
      agent: string;
      intent: string;
      focused_query: string;
      provider_mode: string;
      message: string;
    }
  | {
      type: "tool_result";
      agent: string;
      tool: string;
      source_count: number;
      visual_count: number;
      duration_ms: number;
      top_domains: string[];
      message: string;
    }
  | {
      type: "agents_started";
      agents: { agent_id: string; agent_name: string; specialty: string }[];
    }
  | {
      type: "agent_done";
      candidate: Omit<AgentCandidate, "score" | "relevance_metric" | "grounding_metric">;
    }
  | {
      type: "referee_done";
      winner_agent_id: string;
      winner_agent_name: string;
      winner_score: number;
      selection_rationale: string;
      agent_responses: AgentCandidate[];
    }
  | {
      type: "answer_chunk";
      delta: string;
    }
  | {
      type: "saved";
      conversation_id: string;
      title: string;
      user_message: ChatMessage;
      assistant_message: ChatMessage;
    };

export type VerifyStreamEvent =
  | {
      type: "node_update";
      node: string;
      trace: Omit<AgentTrace, "id"> | null;
    }
  | {
      type: "saved";
      claim: ClaimDetail;
    };

async function readSSEStream<T>(
  path: string,
  body: unknown,
  onEvent: (event: T) => void
): Promise<void> {
  const token = getStoredToken();
  const headers = new Headers({ "Content-Type": "application/json" });
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  const response = await fetch(path, {
    method: "POST",
    headers,
    body: JSON.stringify(body),
  });
  if (!response.ok) {
    throw await parseHttpError(response);
  }

  const reader = response.body?.getReader();
  if (!reader) throw new Error("Streaming not supported by browser.");
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const events = buffer.split("\n\n");
    buffer = events.pop() || "";

    for (const chunk of events) {
      const line = chunk
        .split("\n")
        .find((l) => l.startsWith("data: "));
      if (!line) continue;
      const jsonStr = line.slice(6).trim();
      if (!jsonStr) continue;
      onEvent(JSON.parse(jsonStr) as T);
    }
  }
}

export const veritasApi = {
  getHealth(): Promise<HealthInfo> {
    return request<HealthInfo>("/api/health");
  },

  configureProviders(payload: {
    llm_provider: string;
    gemini_api_key?: string;
    groq_api_key?: string;
    openrouter_api_key?: string;
    openai_api_key?: string;
    ollama_base_url?: string;
    ollama_model?: string;
  }): Promise<{ status: string; llm_provider: string }> {
    return request<{ status: string; llm_provider: string }>("/api/health/configure", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  register(payload: {
    email: string;
    password: string;
    full_name: string;
    workspace_name?: string;
  }): Promise<AuthResponse> {
    return request<AuthResponse>("/api/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  login(payload: { email: string; password: string }): Promise<AuthResponse> {
    return request<AuthResponse>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  me(): Promise<User> {
    return request<User>("/api/auth/me");
  },

  verifyClaim(payload: {
    claim: string;
    max_iterations: number;
    deep_search: boolean;
  }): Promise<ClaimDetail> {
    return request<ClaimDetail>("/api/claims/verify", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  verifyClaimStream(
    payload: {
      claim: string;
      max_iterations: number;
      deep_search: boolean;
    },
    onEvent: (event: VerifyStreamEvent) => void
  ): Promise<void> {
    return readSSEStream<VerifyStreamEvent>("/api/claims/verify/stream", payload, onEvent);
  },

  listClaims(): Promise<ClaimSummary[]> {
    return request<ClaimSummary[]>("/api/claims");
  },

  getClaim(claimId: string): Promise<ClaimDetail> {
    return request<ClaimDetail>(`/api/claims/${claimId}`);
  },

  submitFeedback(
    claimId: string,
    payload: {
      decision: "approved" | "needs_revision" | "disputed";
      reviewer_notes: string;
      adjusted_verdict?: string;
    }
  ): Promise<HumanFeedback> {
    return request<HumanFeedback>(`/api/claims/${claimId}/feedback`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  deleteClaim(claimId: string): Promise<void> {
    return request<void>(`/api/claims/${claimId}`, { method: "DELETE" });
  },

  askCouncil(payload: {
    query: string;
    conversation_id?: string;
    deep_search?: boolean;
    image_data_url?: string;
    image_name?: string;
    voice_assessment?: VoiceAssessment;
  }): Promise<AskResponse> {
    return request<AskResponse>("/api/ask", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  askCouncilStream(
    payload: {
      query: string;
      conversation_id?: string;
      deep_search?: boolean;
      image_data_url?: string;
      image_name?: string;
      voice_assessment?: VoiceAssessment;
    },
    onEvent: (event: AskStreamEvent) => void
  ): Promise<void> {
    return readSSEStream<AskStreamEvent>("/api/ask/stream", payload, onEvent);
  },

  listConversations(): Promise<ConversationSummary[]> {
    return request<ConversationSummary[]>("/api/ask/conversations");
  },

  getConversation(conversationId: string): Promise<ConversationDetail> {
    return request<ConversationDetail>(`/api/ask/conversations/${conversationId}`);
  },

  deleteConversation(conversationId: string): Promise<void> {
    return request<void>(`/api/ask/conversations/${conversationId}`, { method: "DELETE" });
  },

  async downloadReport(claimId: string, format: "markdown" | "json"): Promise<void> {
    const token = getStoredToken();
    const res = await fetch(`/api/claims/${claimId}/report/export?format=${format}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) {
      throw new Error("Failed to export verification report");
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `veritas-report-${claimId.slice(0, 8)}.${format === "markdown" ? "md" : "json"}`;
    a.click();
    URL.revokeObjectURL(url);
  },
};

export interface User {
  id: string;
  email: string;
  full_name: string;
  role: string;
  workspace_id: string;
  workspace_name?: string;
  created_at: string;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface HealthInfo {
  status: string;
  service: string;
  version: string;
  database_backend: string;
  langgraph_enabled: boolean;
  llm_provider: string;
  search_provider: string;
  configured_providers?: {
    gemini: boolean;
    groq: boolean;
    openrouter: boolean;
    openai: boolean;
    ollama_url: string;
  };
  ml_nlp_stack?: {
    embedding_model: string;
    nli_model: string;
    ml_classifier: string;
    classical_nlp: string;
    ocr_engine: string;
    active_libraries: string[];
  };
}

export interface SourceRecord {
  id: string;
  url: string;
  title: string;
  domain: string;
  source_type: string;
  snippet: string;
  published_date?: string | null;
  credibility_score: number;
  credibility_tier: string;
  credibility_rationale: string;
}

export interface EvidenceItem {
  id: string;
  source_id?: string | null;
  sub_claim: string;
  excerpt: string;
  stance: "supports" | "refutes" | "nuanced" | "neutral" | string;
  relevance_score: number;
  analysis_notes: string;
}

export interface ContradictionItem {
  id: string;
  source_a_title: string;
  source_b_title: string;
  description: string;
  severity: "low" | "medium" | "high" | string;
  resolution_note: string;
}

export interface AgentTrace {
  id: string;
  step_order: number;
  agent_name: string;
  iteration: number;
  status: string;
  summary: string;
  payload_json?: Record<string, unknown> | null;
  duration_ms: number;
}

export interface HumanFeedback {
  id: string;
  claim_id: string;
  user_id: string;
  decision: "approved" | "needs_revision" | "disputed";
  reviewer_notes: string;
  adjusted_verdict?: string | null;
  created_at: string;
}

export interface ClaimSummary {
  id: string;
  raw_input: string;
  extracted_claim?: string | null;
  status: string;
  verdict?: string | null;
  confidence_score?: number | null;
  uncertainty_score?: number | null;
  iteration_count: number;
  created_at: string;
}

export interface ReportJson {
  raw_input: string;
  extracted_claim: string;
  verdict: string;
  confidence_score: number;
  uncertainty_score: number;
  executive_summary: string;
  sub_claims: string[];
  uncertainty_factors: string[];
  cross_reference_metrics?: {
    support_ratio: number;
    nuance_ratio: number;
    refute_ratio: number;
    high_credibility_sources: number;
  };
}

export interface ClaimDetail {
  id: string;
  workspace_id: string;
  user_id: string;
  raw_input: string;
  extracted_claim?: string | null;
  sub_claims: string[];
  verification_scope?: string | null;
  status: string;
  iteration_count: number;
  verdict?: string | null;
  confidence_score?: number | null;
  uncertainty_score?: number | null;
  report_json?: ReportJson | null;
  report_markdown?: string | null;
  created_at: string;
  updated_at: string;
  sources: SourceRecord[];
  evidence_items: EvidenceItem[];
  contradictions: ContradictionItem[];
  traces: AgentTrace[];
  feedback_items: HumanFeedback[];
}

export interface AgentCandidate {
  agent_id: string;
  agent_name: string;
  specialty: string;
  answer: string;
  citations_used: number[];
  duration_ms: number;
  score: number;
  relevance_metric: number;
  grounding_metric: number;
}

export interface AskSource {
  url: string;
  title: string;
  domain: string;
  source_type: string;
  snippet: string;
  published_date?: string | null;
  credibility_score: number;
  credibility_tier: string;
  credibility_rationale: string;
}

export interface VideoScene {
  heading: string;
  caption: string;
  narration: string;
  visual_keyword?: string;
  motion?: string;
}

export interface VisualResult {
  url: string;
  title: string;
  source_url: string;
  media_type?: "image" | "video";
  duration_sec?: number;
  resolution?: string;
  engine?: string;
  narration_script?: string;
  scenes?: VideoScene[];
}

export interface VoiceAssessment {
  duration_sec: number;
  word_count: number;
  wpm: number;
  clarity_score: number;
  transcript_confidence: number;
}

export interface ChatMessage {
  id: string;
  conversation_id: string;
  role: "user" | "assistant";
  content: string;
  winner_agent_id?: string | null;
  winner_agent_name?: string | null;
  winner_score?: number | null;
  selection_rationale?: string | null;
  agent_responses?: AgentCandidate[] | null;
  sources?: AskSource[] | null;
  visual_results?: VisualResult[] | null;
  attached_image_url?: string | null;
  voice_assessment?: VoiceAssessment | null;
  duration_ms: number;
  created_at: string;
}

export interface ConversationSummary {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface ConversationDetail extends ConversationSummary {
  messages: ChatMessage[];
}

export interface AskResponse {
  conversation_id: string;
  title: string;
  user_message: ChatMessage;
  assistant_message: ChatMessage;
}

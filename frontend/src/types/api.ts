export type RoleTier = 'Intern' | 'Full-Time' | 'Executive';

export type PipelineMode = 'baseline_b0' | 'optimized_b4';

export type RouteTaken = 'semantic_cache_hit' | 'small_llm' | 'large_llm' | 'escalated_hr';

export interface PolicyCitation {
  policy_id: string;
  section: string;
  clause_id: string;
  snippet: string;
}

export interface CostBreakdown8Stage {
  llm_inference: number;
  embeddings: number;
  vector_db_ops: number;
  document_retrieval: number;
  reranking: number;
  context_processing: number;
  ingestion_share: number;
  infrastructure_share: number;
}

export interface ChatRequest {
  session_id: string;
  query: string;
  role_tier: RoleTier;
  pipeline_mode: PipelineMode;
}

export interface ChatResponse {
  session_id: string;
  answer: string;
  rewritten_query: string;
  citations: PolicyCitation[];
  route_taken: RouteTaken;
  turn_cost_inr: number;
  baseline_equivalent_cost_inr: number;
  latency_ms: number;
  confidence: number;
  escalated_to_hr: boolean;
  slots_json: Record<string, string | number | null>;
  cost_breakdown: CostBreakdown8Stage;
}

export interface AblationVariantMetrics {
  variant: 'B0' | 'B4';
  label: string;
  avg_cost_per_turn_inr: number;
  cache_hit_rate_pct: number;
  citation_accuracy_pct: number;
  avg_latency_ms: number;
}

export interface AblationMetricsResponse {
  policy_version: string;
  total_eval_turns: number;
  variants: {
    B0: AblationVariantMetrics;
    B4: AblationVariantMetrics;
  };
}

export interface ChatMessage {
  id: string;
  sender: 'user' | 'assistant';
  text: string;
  role_tier: RoleTier;
  pipeline_mode: PipelineMode;
  timestamp: string;
  rewritten_query?: string;
  citations?: PolicyCitation[];
  route_taken?: RouteTaken;
  turn_cost_inr?: number;
  latency_ms?: number;
  confidence?: number;
  escalated_to_hr?: boolean;
  cost_breakdown?: CostBreakdown8Stage;
}

export interface PolicyClauseRecord {
  clause_id: string;
  policy_id: string;
  section: string;
  allowed_roles: Array<"Intern" | "Full-Time" | "Executive">;
  content: string;
  version_hash: string;
}

export interface EscalationTicket {
  ticket_id: string;
  role_tier: "Intern" | "Full-Time" | "Executive";
  query: string;
  extracted_slots: Record<string, string | number>;
  confidence_score: number;
  status: "Pending HR Review" | "Approved Exception" | "Rejected";
  created_at: string;
}

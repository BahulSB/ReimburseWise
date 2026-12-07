import {
  AblationMetricsResponse,
  ChatRequest,
  ChatResponse,
  CostBreakdown8Stage,
} from '../types/api';

const sessionSlotsStore: Record<string, Record<string, string | number | null>> = {};
const semanticCacheKeys = new Set<string>();

export const MOCK_ABLATION_METRICS: AblationMetricsResponse = {
  policy_version: 'HR-POL-2026.4-REV2',
  total_eval_turns: 25,
  variants: {
    B0: {
      variant: 'B0',
      label: 'Baseline B0 (Unrouted Pro + Top-12)',
      avg_cost_per_turn_inr: 0.942,
      cache_hit_rate_pct: 0.0,
      citation_accuracy_pct: 92.0,
      avg_latency_ms: 1480,
    },
    B4: {
      variant: 'B4',
      label: 'Optimized B4 (Scoped Cache + Routed + Pruned)',
      avg_cost_per_turn_inr: 0.148,
      cache_hit_rate_pct: 36.0,
      citation_accuracy_pct: 96.0,
      avg_latency_ms: 310,
    },
  },
};

function roundCost(val: number): number {
  return Number(val.toFixed(4));
}

function sumBreakdown(b: CostBreakdown8Stage): number {
  return roundCost(
    b.llm_inference +
      b.embeddings +
      b.vector_db_ops +
      b.document_retrieval +
      b.reranking +
      b.context_processing +
      b.ingestion_share +
      b.infrastructure_share
  );
}

export async function runMockChat(req: ChatRequest): Promise<ChatResponse> {
  await new Promise((r) => setTimeout(r, req.pipeline_mode === 'baseline_b0' ? 680 : 190));

  const qLower = req.query.trim().toLowerCase();
  const isB0 = req.pipeline_mode === 'baseline_b0';
  const prevSlots = sessionSlotsStore[req.session_id] || {};

  if (qLower.includes('cab fare') && !qLower.includes('1,800') && !qLower.includes('1800')) {
    sessionSlotsStore[req.session_id] = { category: 'local_travel', mode: 'cab' };
    const rewritten = `Can a ${req.role_tier} employee claim local cab fare reimbursement?`;
    const breakdown: CostBreakdown8Stage = isB0
      ? {
          llm_inference: 0.785,
          embeddings: 0.012,
          vector_db_ops: 0.024,
          document_retrieval: 0.018,
          reranking: 0.0,
          context_processing: 0.042,
          ingestion_share: 0.008,
          infrastructure_share: 0.015,
        }
      : {
          llm_inference: 0.068,
          embeddings: 0.002,
          vector_db_ops: 0.006,
          document_retrieval: 0.004,
          reranking: 0.005,
          context_processing: 0.006,
          ingestion_share: 0.003,
          infrastructure_share: 0.005,
        };

    const limitText =
      req.role_tier === 'Intern'
        ? 'up to ₹800/day with manager pre-approval'
        : req.role_tier === 'Full-Time'
          ? 'up to ₹2,500/trip for client visits or airport transfers'
          : 'actuals with digital receipt (no daily cap)';

    return {
      session_id: req.session_id,
      answer: `Yes, **${req.role_tier}** employees can claim local cab fare for official business travel (${limitText}). Please specify the **trip purpose** and **amount** so I can confirm exact eligibility under \`[TRV-1.2]\`.`,
      rewritten_query: rewritten,
      citations: [
        {
          policy_id: 'POL-TRV-2026',
          section: 'Local Conveyance',
          clause_id: 'TRV-1.2',
          snippet:
            'Official local cab transit is reimbursable against GST-compliant e-receipts. Caps: Intern ₹800/day; Full-Time ₹2,500/trip; Executive actuals.',
        },
      ],
      route_taken: isB0 ? 'large_llm' : 'small_llm',
      turn_cost_inr: sumBreakdown(breakdown),
      baseline_equivalent_cost_inr: 0.904,
      latency_ms: isB0 ? 1320 : 185,
      confidence: 0.95,
      escalated_to_hr: false,
      slots_json: sessionSlotsStore[req.session_id],
      cost_breakdown: breakdown,
    };
  }

  const isCab1800 =
    (qLower.includes('client visit') && (qLower.includes('1,800') || qLower.includes('1800'))) ||
    (prevSlots.category === 'local_travel' && (qLower.includes('1,800') || qLower.includes('1800')));

  if (isCab1800) {
    const cacheKey = `${req.role_tier}:cab_1800_client_visit`;
    const isCacheHit = !isB0 && semanticCacheKeys.has(cacheKey);
    if (!isB0) {
      semanticCacheKeys.add(cacheKey);
    }

    const rewritten = `Can a ${req.role_tier} employee claim ₹1,800 cab fare for an official client visit?`;

    const breakdown: CostBreakdown8Stage = isCacheHit
      ? {
          llm_inference: 0.0,
          embeddings: 0.002,
          vector_db_ops: 0.003,
          document_retrieval: 0.0,
          reranking: 0.0,
          context_processing: 0.0,
          ingestion_share: 0.001,
          infrastructure_share: 0.003,
        }
      : isB0
        ? {
            llm_inference: 0.842,
            embeddings: 0.012,
            vector_db_ops: 0.025,
            document_retrieval: 0.019,
            reranking: 0.0,
            context_processing: 0.048,
            ingestion_share: 0.008,
            infrastructure_share: 0.015,
          }
        : {
            llm_inference: 0.072,
            embeddings: 0.002,
            vector_db_ops: 0.006,
            document_retrieval: 0.004,
            reranking: 0.005,
            context_processing: 0.006,
            ingestion_share: 0.003,
            infrastructure_share: 0.005,
          };

    const answer =
      req.role_tier === 'Intern'
        ? `**Partially Eligible (Cap Exceeded):** For **Interns**, local cab reimbursement is capped at **₹800/day** under \`[TRV-1.2]\`. Out of your ₹1,800 client visit fare, **₹800** is reimbursable; the remaining ₹1,000 requires VP exception sign-off.`
        : `**Approved:** As a **${req.role_tier}** employee, your **₹1,800** cab fare for an official client visit is fully reimbursable (within the ₹2,500 per-trip ceiling). Upload the Uber/Ola invoice with client meeting ID in Concur within 15 days.`;

    return {
      session_id: req.session_id,
      answer,
      rewritten_query: rewritten,
      citations: [
        {
          policy_id: 'POL-TRV-2026',
          section: 'Local Conveyance',
          clause_id: 'TRV-1.2',
          snippet:
            'Official local cab transit is reimbursable against GST-compliant e-receipts. Caps: Intern ₹800/day; Full-Time ₹2,500/trip; Executive actuals.',
        },
        {
          policy_id: 'POL-TRV-2026',
          section: 'Client Visit Verification',
          clause_id: 'TRV-1.4',
          snippet:
            'Client-site travel claims exceeding ₹1,000 must reference a valid CRM meeting ID or calendar invite.',
        },
      ],
      route_taken: isCacheHit ? 'semantic_cache_hit' : isB0 ? 'large_llm' : 'small_llm',
      turn_cost_inr: sumBreakdown(breakdown),
      baseline_equivalent_cost_inr: 0.969,
      latency_ms: isCacheHit ? 38 : isB0 ? 1510 : 194,
      confidence: 0.98,
      escalated_to_hr: false,
      slots_json: { category: 'local_travel', purpose: 'client_visit', amount_inr: 1800 },
      cost_breakdown: breakdown,
    };
  }

  if (qLower.includes('relocation') || qLower.includes('movers')) {
    const rewritten = `Is a ${req.role_tier} employee eligible for household relocation movers reimbursement?`;
    const breakdown: CostBreakdown8Stage = isB0
      ? {
          llm_inference: 0.895,
          embeddings: 0.012,
          vector_db_ops: 0.026,
          document_retrieval: 0.02,
          reranking: 0.0,
          context_processing: 0.052,
          ingestion_share: 0.008,
          infrastructure_share: 0.015,
        }
      : {
          llm_inference: 0.215,
          embeddings: 0.002,
          vector_db_ops: 0.006,
          document_retrieval: 0.004,
          reranking: 0.005,
          context_processing: 0.008,
          ingestion_share: 0.003,
          infrastructure_share: 0.005,
        };

    const answer =
      req.role_tier === 'Intern'
        ? `**Not Eligible:** Under role-scoped policy \`[REL-3.1]\`, **Interns** are ineligible for household goods & movers relocation reimbursement (restricted to Full-Time L3+ and Executive hires).`
        : req.role_tier === 'Full-Time'
          ? `**Eligible (up to ₹75,000):** **Full-Time** employees relocating >100 km for a mandatory office transfer qualify for packed household movers up to **₹75,000** against IBA-approved transporter bills (\`[REL-3.1]\`), subject to a 12-month clawback clause.`
          : `**Eligible (up to ₹2,50,000):** **Executive** tier hires qualify for comprehensive door-to-door relocation & transit insurance up to **₹2,50,000** (\`[REL-3.2]\`).`;

    return {
      session_id: req.session_id,
      answer,
      rewritten_query: rewritten,
      citations: [
        {
          policy_id: 'POL-REL-2026',
          section: 'Relocation Assistance',
          clause_id: req.role_tier === 'Executive' ? 'REL-3.2' : 'REL-3.1',
          snippet:
            'Relocation movers allowance applies exclusively to Full-Time (cap ₹75,000) and Executive (cap ₹2,50,000) roles transferring >100 km. Interns are excluded.',
        },
      ],
      route_taken: 'large_llm',
      turn_cost_inr: sumBreakdown(breakdown),
      baseline_equivalent_cost_inr: 1.028,
      latency_ms: isB0 ? 1640 : 420,
      confidence: 0.97,
      escalated_to_hr: false,
      slots_json: { category: 'relocation', subcategory: 'movers' },
      cost_breakdown: breakdown,
    };
  }

  if (qLower.includes('vacation') || qLower.includes('family')) {
    const rewritten = `Can a ${req.role_tier} employee expense personal family vacation flight tickets?`;
    const breakdown: CostBreakdown8Stage = isB0
      ? {
          llm_inference: 0.81,
          embeddings: 0.012,
          vector_db_ops: 0.024,
          document_retrieval: 0.018,
          reranking: 0.0,
          context_processing: 0.044,
          ingestion_share: 0.008,
          infrastructure_share: 0.015,
        }
      : {
          llm_inference: 0.0,
          embeddings: 0.002,
          vector_db_ops: 0.006,
          document_retrieval: 0.004,
          reranking: 0.005,
          context_processing: 0.0,
          ingestion_share: 0.003,
          infrastructure_share: 0.005,
        };

    return {
      session_id: req.session_id,
      answer: `**Ineligible / Escalated to HR Policy Desk:** Personal or family leisure travel is excluded from corporate expense reimbursement (\`[GEN-0.4]\`). Because cross-encoder grounding confidence fell below the **0.35 safety threshold** (24%), LLM generation was skipped to prevent hallucination and a ticket has been queued for HR People Operations.`,
      rewritten_query: rewritten,
      citations: [
        {
          policy_id: 'POL-GEN-2026',
          section: 'Non-Reimbursable Expenses',
          clause_id: 'GEN-0.4',
          snippet:
            'Personal leisure trips, companion/family airfare, and non-business extensions are strictly non-reimbursable unless tied to an approved LTA benefit.',
        },
      ],
      route_taken: isB0 ? 'large_llm' : 'escalated_hr',
      turn_cost_inr: sumBreakdown(breakdown),
      baseline_equivalent_cost_inr: 0.931,
      latency_ms: isB0 ? 1390 : 92,
      confidence: 0.24,
      escalated_to_hr: true,
      slots_json: { category: 'personal_travel', flagged: 'non_business' },
      cost_breakdown: breakdown,
    };
  }

  const defaultBreakdown: CostBreakdown8Stage = isB0
    ? {
        llm_inference: 0.82,
        embeddings: 0.012,
        vector_db_ops: 0.024,
        document_retrieval: 0.018,
        reranking: 0.0,
        context_processing: 0.045,
        ingestion_share: 0.008,
        infrastructure_share: 0.015,
      }
    : {
        llm_inference: 0.074,
        embeddings: 0.002,
        vector_db_ops: 0.006,
        document_retrieval: 0.004,
        reranking: 0.005,
        context_processing: 0.006,
        ingestion_share: 0.003,
        infrastructure_share: 0.005,
      };

  return {
    session_id: req.session_id,
    answer: `For **${req.role_tier}** employees, standard business meals are capped at **₹1,200/day** on domestic travel and require itemized GST receipts (\`[MEAL-2.1]\`).`,
    rewritten_query: `What are the meal reimbursement rules for a ${req.role_tier} employee?`,
    citations: [
      {
        policy_id: 'POL-MEAL-2026',
        section: 'Per Diem & Meals',
        clause_id: 'MEAL-2.1',
        snippet:
          'Domestic business meal claims require itemized tax invoices; alcohol is excluded.',
      },
    ],
    route_taken: isB0 ? 'large_llm' : 'small_llm',
    turn_cost_inr: sumBreakdown(defaultBreakdown),
    baseline_equivalent_cost_inr: 0.942,
    latency_ms: isB0 ? 1420 : 168,
    confidence: 0.93,
    escalated_to_hr: false,
    slots_json: { category: 'meals' },
    cost_breakdown: defaultBreakdown,
  };
}
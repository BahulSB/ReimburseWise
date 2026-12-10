import { useState, useEffect, useCallback } from 'react';
import { TopControlBar } from './components/TopControlBar';
import { ChatPanel } from './components/ChatPanel';
import { CostXRayPanel } from './components/CostXRayPanel';
import { PolicyVaultModal } from './components/PolicyVaultModal';
import { EscalationDrawer } from './components/EscalationDrawer';
import {
  AblationMetricsResponse,
  ChatMessage,
  ChatRequest,
  ChatResponse,
  CostBreakdown8Stage,
  EscalationTicket,
  PipelineMode,
  PolicyClauseRecord,
  RoleTier,
} from './types/api';
import { MOCK_ABLATION_METRICS, runMockChat } from './data/mockEngine';

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';

const DEFAULT_POLICIES: PolicyClauseRecord[] = [
  {
    clause_id: 'TRV-1.2',
    policy_id: 'POL-TRV-2026',
    section: 'Local Conveyance',
    allowed_roles: ['Intern', 'Full-Time', 'Executive'],
    content:
      'Interns are capped at Rs. 800/day for local cab fare; Full-Time employees up to Rs. 2,500/day for client visits; Executives have no daily cap with valid GST receipts.',
    version_hash: 'v2026.4-rev2',
  },
  {
    clause_id: 'TRV-1.4',
    policy_id: 'POL-TRV-2026',
    section: 'Exception Approval',
    allowed_roles: ['Intern', 'Full-Time', 'Executive'],
    content:
      'Any local conveyance claim exceeding the role ceiling requires VP Finance sign-off within 7 business days.',
    version_hash: 'v2026.4-rev2',
  },
  {
    clause_id: 'MEAL-2.1',
    policy_id: 'POL-MEAL-2026',
    section: 'Client & Travel Meals',
    allowed_roles: ['Intern', 'Full-Time', 'Executive'],
    content:
      'Daily meal allowance during outstation travel is Rs. 600 for Interns, Rs. 1,500 for Full-Time, and Rs. 3,500 for Executives. Alcohol is strictly non-reimbursable.',
    version_hash: 'v2026.4-rev2',
  },
  {
    clause_id: 'REL-3.1',
    policy_id: 'POL-REL-2026',
    section: 'Relocation Flight & Stay',
    allowed_roles: ['Full-Time', 'Executive'],
    content:
      'Full-Time new hires receive economy airfare and up to 14 days of company-booked hotel stay. Interns are not eligible for relocation benefits.',
    version_hash: 'v2026.4-rev2',
  },
  {
    clause_id: 'REL-3.2',
    policy_id: 'POL-REL-2026',
    section: 'Household Movers & Packers',
    allowed_roles: ['Executive'],
    content:
      'Executive-tier hires may claim up to Rs. 2,50,000 for insured household goods transport.',
    version_hash: 'v2026.4-rev2',
  },
  {
    clause_id: 'WFH-4.1',
    policy_id: 'POL-WFH-2026',
    section: 'Home Office Setup',
    allowed_roles: ['Full-Time', 'Executive'],
    content:
      'One-time ergonomic desk/monitor reimbursement up to Rs. 15,000 for Full-Time and Rs. 30,000 for Executive employees.',
    version_hash: 'v2026.4-rev2',
  },
  {
    clause_id: 'GEN-0.4',
    policy_id: 'POL-GEN-2026',
    section: 'Personal & Family Travel Exclusion',
    allowed_roles: ['Intern', 'Full-Time', 'Executive'],
    content:
      'Personal vacations, family travel, and non-business leisure expenses are strictly ineligible across all employee tiers.',
    version_hash: 'v2026.4-rev2',
  },
];

function generateSessionId(): string {
  return `rw-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`;
}

export default function App() {
  const [sessionId, setSessionId] = useState<string>(() => generateSessionId());
  const [roleTier, setRoleTier] = useState<RoleTier>('Full-Time');
  const [pipelineMode, setPipelineMode] = useState<PipelineMode>('optimized_b4');

  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [isLoading, setIsLoading] = useState<boolean>(false);

  const [latestTurnCost, setLatestTurnCost] = useState<number>(0);
  const [cumulativeSessionCost, setCumulativeSessionCost] = useState<number>(0);
  const [cumulativeBaselineEquivalent, setCumulativeBaselineEquivalent] = useState<number>(0);
  const [latestBreakdown, setLatestBreakdown] = useState<CostBreakdown8Stage | null>(null);
  const [ablationMetrics, setAblationMetrics] = useState<AblationMetricsResponse | null>(null);

  const [isVaultOpen, setIsVaultOpen] = useState<boolean>(false);
  const [isEscalationOpen, setIsEscalationOpen] = useState<boolean>(false);
  const [policyHash, setPolicyHash] = useState<string>('v2026.4-rev2');
  const [policies, setPolicies] = useState<PolicyClauseRecord[]>(DEFAULT_POLICIES);
  const [tickets, setTickets] = useState<EscalationTicket[]>([
    {
      ticket_id: 'ESC-1042',
      role_tier: 'Intern',
      query: 'Am I eligible for relocation movers reimbursement?',
      extracted_slots: { category: 'relocation_movers' },
      confidence_score: 0.21,
      status: 'Pending HR Review',
      created_at: 'Seeded Demo Ticket',
    },
  ]);

  const resetSessionState = useCallback(() => {
    setSessionId(generateSessionId());
    setMessages([]);
    setLatestTurnCost(0);
    setCumulativeSessionCost(0);
    setCumulativeBaselineEquivalent(0);
    setLatestBreakdown(null);
  }, []);

  const fetchAblationMetrics = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE_URL}/api/metrics/ablation`);
      if (!res.ok) throw new Error('Backend unreachable');
      const data: AblationMetricsResponse = await res.json();
      setAblationMetrics(data);
    } catch {
      setAblationMetrics(MOCK_ABLATION_METRICS);
    }
  }, []);

  useEffect(() => {
    fetchAblationMetrics();
  }, [fetchAblationMetrics]);

  const handleRoleChange = (newRole: RoleTier) => {
    if (newRole === roleTier) return;
    setRoleTier(newRole);
    resetSessionState();
  };

  const handleModeChange = (newMode: PipelineMode) => {
    setPipelineMode(newMode);
  };

  const handleSendMessage = async (query: string) => {
    const userMsg: ChatMessage = {
      id: `u-${Date.now()}`,
      sender: 'user',
      text: query,
      role_tier: roleTier,
      pipeline_mode: pipelineMode,
      timestamp: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, userMsg]);
    setIsLoading(true);

    const roleMap: Record<string, string> = {
      'Intern': 'intern',
      'Full-Time': 'full_time',
      'Executive': 'executive',
    };
    const apiRole = roleMap[roleTier] ?? roleTier.toLowerCase();

    try {
      const res = await fetch(`${API_BASE_URL}/api/chat`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'X-Role-Tier': apiRole,
        },
        body: JSON.stringify({
          session_id: sessionId,
          user_id: 'demo-user-1',
          query,
          role_tier: apiRole,
          mode: pipelineMode,
        }),
      });
      if (!res.ok) {
        const errText = await res.text();
        throw new Error(`HTTP ${res.status}: ${errText}`);
      }
      const raw = await res.json();
      const cb = raw.cost_breakdown ?? {};
      const normalizedBreakdown: CostBreakdown8Stage = {
        llm_inference: Number(cb.llm_inference ?? cb.c_llm ?? 0),
        embeddings: Number(cb.embeddings ?? cb.c_embed ?? 0),
        vector_db_ops: Number(cb.vector_db_ops ?? cb.c_vectordb ?? 0),
        document_retrieval: Number(cb.document_retrieval ?? cb.c_retrieve ?? 0),
        reranking: Number(cb.reranking ?? cb.c_rerank ?? 0),
        context_processing: Number(cb.context_processing ?? cb.c_context ?? 0),
        ingestion_share: Number(cb.ingestion_share ?? cb.c_ingest_alloc ?? 0),
        infrastructure_share: Number(cb.infrastructure_share ?? cb.c_infra_alloc ?? 0),
      };
      const normalizedRoute: RouteTaken =
        raw.route_taken === 'hr_escalation' ? 'escalated_hr' : raw.route_taken;

      const responseData: ChatResponse = {
        ...raw,
        route_taken: normalizedRoute,
        turn_cost_inr: Number(raw.turn_cost_inr ?? cb.total_cost_inr ?? 0),
        baseline_equivalent_cost_inr: Number(raw.baseline_equivalent_cost_inr ?? 0.72),
        confidence: Number(raw.confidence ?? raw.confidence_score ?? 0.9),
        escalated_to_hr: Boolean(
          raw.escalated_to_hr ?? (raw.route_taken === 'hr_escalation')
        ),
        slots_json: raw.slots_json ?? {},
        cost_breakdown: normalizedBreakdown,
      };

      const assistantMsg: ChatMessage = {
        id: `a-${Date.now()}`,
        sender: 'assistant',
        text: responseData.answer,
        role_tier: roleTier,
        pipeline_mode: pipelineMode,
        timestamp: new Date().toISOString(),
        rewritten_query: responseData.rewritten_query,
        citations: responseData.citations,
        route_taken: responseData.route_taken,
        turn_cost_inr: responseData.turn_cost_inr,
        latency_ms: responseData.latency_ms,
        confidence: responseData.confidence,
        escalated_to_hr: responseData.escalated_to_hr,
        cost_breakdown: responseData.cost_breakdown,
      };

      if (responseData.escalated_to_hr) {
        const newTicket: EscalationTicket = {
          ticket_id: `ESC-${Math.floor(1043 + Math.random() * 8900)}`,
          role_tier: roleTier,
          query: responseData.rewritten_query || query,
          extracted_slots: { role_tier: roleTier },
          confidence_score: responseData.confidence ?? 0.24,
          status: 'Pending HR Review',
          created_at: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
        };
        setTickets((prev) => [newTicket, ...prev]);
      }

      setMessages((prev) => [...prev, assistantMsg]);
      setLatestTurnCost(responseData.turn_cost_inr);
      setCumulativeSessionCost((prev) => Number((prev + responseData.turn_cost_inr).toFixed(4)));
      setCumulativeBaselineEquivalent((prev) =>
        Number((prev + responseData.baseline_equivalent_cost_inr).toFixed(4))
      );
      setLatestBreakdown(responseData.cost_breakdown);
    } catch (err) {
      const errMsg: ChatMessage = {
        id: `err-${Date.now()}`,
        sender: 'assistant',
        text: `Live API Error: ${err instanceof Error ? err.message : String(err)}`,
        role_tier: roleTier,
        pipeline_mode: pipelineMode,
        timestamp: new Date().toISOString(),
      };
      setMessages((prev) => [...prev, errMsg]);
    } finally {
      setIsLoading(false);
    }
  };

  const pendingEscalations = tickets.filter((t) => t.status === 'Pending HR Review').length;

  return (
    <div className="h-screen flex flex-col bg-slate-100 text-slate-900 overflow-hidden">
      <TopControlBar
        roleTier={roleTier}
        onRoleChange={handleRoleChange}
        pipelineMode={pipelineMode}
        onModeChange={handleModeChange}
        onNewConversation={resetSessionState}
        sessionId={sessionId}
      />

      <div className="flex items-center justify-between border-b border-slate-200 bg-white px-4 py-1.5 text-xs">
        <div className="flex items-center gap-2 text-slate-600">
          <span className="font-semibold text-slate-800">Active Policy Index:</span>
          <span className="rounded bg-slate-100 px-2 py-0.5 font-mono text-[11px] text-slate-700">
            {policyHash}
          </span>
          <span className="hidden sm:inline text-slate-400">
            • {policies.length} RBAC-indexed clauses
          </span>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setIsVaultOpen(true)}
            className="rounded-md border border-emerald-600/30 bg-emerald-50 px-2.5 py-1 font-medium text-emerald-700 hover:bg-emerald-100 transition"
          >
            Policy Vault ({policies.length})
          </button>
          <button
            type="button"
            onClick={() => setIsEscalationOpen(true)}
            className="rounded-md border border-amber-600/30 bg-amber-50 px-2.5 py-1 font-medium text-amber-800 hover:bg-amber-100 transition"
          >
            HR Queue ({pendingEscalations})
          </button>
        </div>
      </div>

      <main className="flex-1 flex flex-col lg:flex-row overflow-hidden">
        <div className="w-full lg:w-[60%] h-full overflow-hidden">
          <ChatPanel
            messages={messages}
            isLoading={isLoading}
            roleTier={roleTier}
            pipelineMode={pipelineMode}
            onSendMessage={handleSendMessage}
          />
        </div>

        <div className="w-full lg:w-[40%] h-full overflow-hidden">
          <CostXRayPanel
            latestTurnCost={latestTurnCost}
            cumulativeSessionCost={cumulativeSessionCost}
            cumulativeBaselineEquivalent={cumulativeBaselineEquivalent}
            latestBreakdown={latestBreakdown}
            ablationMetrics={ablationMetrics}
            pipelineMode={pipelineMode}
          />
        </div>
      </main>

      <PolicyVaultModal
        isOpen={isVaultOpen}
        onClose={() => setIsVaultOpen(false)}
        isLiveApi={true}
        apiBaseUrl={API_BASE_URL}
        policies={policies}
        onPolicyAdded={(newPolicy, newHash) => {
          setPolicies((prev) => [newPolicy, ...prev]);
          setPolicyHash(newHash);
        }}
      />

      <EscalationDrawer
        isOpen={isEscalationOpen}
        onClose={() => setIsEscalationOpen(false)}
        tickets={tickets}
        onResolveTicket={(ticketId, decision) =>
          setTickets((prev) =>
            prev.map((t) => (t.ticket_id === ticketId ? { ...t, status: decision } : t))
          )
        }
      />
    </div>
  );
}
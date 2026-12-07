import React, { useState, useEffect, useCallback } from 'react';
import { TopControlBar } from './components/TopControlBar';
import { ChatPanel } from './components/ChatPanel';
import { CostXRayPanel } from './components/CostXRayPanel';
import {
  AblationMetricsResponse,
  ChatMessage,
  ChatRequest,
  ChatResponse,
  CostBreakdown8Stage,
  PipelineMode,
  RoleTier,
} from './types/api';
import { MOCK_ABLATION_METRICS, runMockChat } from './data/mockEngine';

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';

function generateSessionId(): string {
  return `rw-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`;
}

export default function App() {
  const [sessionId, setSessionId] = useState<string>(() => generateSessionId());
  const [roleTier, setRoleTier] = useState<RoleTier>('Full-Time');
  const [pipelineMode, setPipelineMode] = useState<PipelineMode>('optimized_b4');
  const [demoMockMode, setDemoMockMode] = useState<boolean>(false);

  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [isLoading, setIsLoading] = useState<boolean>(false);

  const [latestTurnCost, setLatestTurnCost] = useState<number>(0);
  const [cumulativeSessionCost, setCumulativeSessionCost] = useState<number>(0);
  const [cumulativeBaselineEquivalent, setCumulativeBaselineEquivalent] = useState<number>(0);
  const [latestBreakdown, setLatestBreakdown] = useState<CostBreakdown8Stage | null>(null);
  const [ablationMetrics, setAblationMetrics] = useState<AblationMetricsResponse | null>(null);

  const resetSessionState = useCallback(() => {
    setSessionId(generateSessionId());
    setMessages([]);
    setLatestTurnCost(0);
    setCumulativeSessionCost(0);
    setCumulativeBaselineEquivalent(0);
    setLatestBreakdown(null);
  }, []);

  const fetchAblationMetrics = useCallback(async () => {
    if (demoMockMode) {
      setAblationMetrics(MOCK_ABLATION_METRICS);
      return;
    }
    try {
      const res = await fetch(`${API_BASE_URL}/api/metrics/ablation`);
      if (!res.ok) throw new Error('Backend unreachable');
      const data: AblationMetricsResponse = await res.json();
      setAblationMetrics(data);
    } catch {
      setDemoMockMode(true);
      setAblationMetrics(MOCK_ABLATION_METRICS);
    }
  }, [demoMockMode]);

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

    const payload: ChatRequest = {
      session_id: sessionId,
      query,
      role_tier: roleTier,
      pipeline_mode: pipelineMode,
    };

    try {
      let responseData: ChatResponse;

      if (demoMockMode) {
        responseData = await runMockChat(payload);
      } else {
        try {
          const res = await fetch(`${API_BASE_URL}/api/chat`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
          });
          if (!res.ok) throw new Error(`HTTP ${res.status}`);
          responseData = await res.json();
        } catch {
          setDemoMockMode(true);
          responseData = await runMockChat(payload);
        }
      }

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

      setMessages((prev) => [...prev, assistantMsg]);
      setLatestTurnCost(responseData.turn_cost_inr);
      setCumulativeSessionCost((prev) => Number((prev + responseData.turn_cost_inr).toFixed(4)));
      setCumulativeBaselineEquivalent((prev) =>
        Number((prev + responseData.baseline_equivalent_cost_inr).toFixed(4))
      );
      setLatestBreakdown(responseData.cost_breakdown);
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="h-screen flex flex-col bg-slate-100 text-slate-900 overflow-hidden">
      <TopControlBar
        roleTier={roleTier}
        onRoleChange={handleRoleChange}
        pipelineMode={pipelineMode}
        onModeChange={handleModeChange}
        onNewConversation={resetSessionState}
        demoMockMode={demoMockMode}
        onToggleDemoMock={() => setDemoMockMode((v) => !v)}
        sessionId={sessionId}
      />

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
    </div>
  );
}
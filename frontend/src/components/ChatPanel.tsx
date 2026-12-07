import React, { useState, useRef, useEffect } from 'react';
import {
  Send,
  Sparkles,
  FileText,
  ChevronDown,
  ChevronUp,
  AlertTriangle,
  Bot,
  User,
  CornerDownRight,
} from 'lucide-react';
import { ChatMessage, PipelineMode, PolicyCitation, RoleTier } from '../types/api';

interface ChatPanelProps {
  messages: ChatMessage[];
  isLoading: boolean;
  roleTier: RoleTier;
  pipelineMode: PipelineMode;
  onSendMessage: (query: string) => void;
}

const DEMO_PRESETS = [
  {
    id: 'p1',
    badge: '1. Multi-Turn Slot',
    prompt: 'Can I claim cab fare?',
    followUpHint: 'Client visit, ₹1,800',
  },
  {
    id: 'p2',
    badge: '2. Cache Hit (₹0 LLM)',
    prompt: 'Can I claim ₹1,800 cab fare for a client visit?',
  },
  {
    id: 'p3',
    badge: '3. Role Guardrail',
    prompt: 'Am I eligible for relocation movers reimbursement?',
  },
  {
    id: 'p4',
    badge: '4. Low-Conf Escalation',
    prompt: 'Can I expense a family vacation flight?',
  },
];

function formatRouteBadge(route?: string): { label: string; color: string } {
  switch (route) {
    case 'semantic_cache_hit':
      return {
        label: 'Semantic Cache Hit',
        color: 'bg-emerald-100 text-emerald-800 border-emerald-300',
      };
    case 'small_llm':
      return {
        label: 'Flash (gemini-2.5-flash)',
        color: 'bg-sky-100 text-sky-800 border-sky-300',
      };
    case 'large_llm':
      return {
        label: 'Pro (gemini-2.5-pro)',
        color: 'bg-indigo-100 text-indigo-800 border-indigo-300',
      };
    case 'escalated_hr':
      return {
        label: 'Abstain -> HR Escalation',
        color: 'bg-amber-100 text-amber-800 border-amber-300',
      };
    default:
      return {
        label: 'Routed',
        color: 'bg-slate-100 text-slate-700 border-slate-300',
      };
  }
}

export const ChatPanel: React.FC<ChatPanelProps> = ({
  messages,
  isLoading,
  roleTier,
  pipelineMode,
  onSendMessage,
}) => {
  const [input, setInput] = useState('');
  const [expandedCitations, setExpandedCitations] = useState<Record<string, boolean>>({});
  const bottomRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, isLoading]);

  const toggleCitation = (key: string) => {
    setExpandedCitations((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!input.trim() || isLoading) return;
    onSendMessage(input.trim());
    setInput('');
  };

  return (
    <section className="flex flex-col h-full bg-slate-50 border-r border-slate-200">
      <div className="px-5 py-2.5 bg-white border-b border-slate-200 flex items-center justify-between text-xs">
        <div className="flex items-center gap-2 text-slate-600">
          <span className="font-semibold text-slate-900">Active Policy Scope:</span>
          <span className="px-2 py-0.5 rounded bg-sky-50 text-sky-700 font-semibold border border-sky-200">
            {roleTier} Tier
          </span>
          <span className="text-slate-400">|</span>
          <span>
            Cache &amp; Vector retrieval strictly isolated to{' '}
            <code className="font-mono text-slate-800">{roleTier}</code>
          </span>
        </div>
        <span
          className={`px-2 py-0.5 rounded font-mono text-[11px] font-semibold ${
            pipelineMode === 'optimized_b4'
              ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
              : 'bg-rose-50 text-rose-700 border border-rose-200'
          }`}
        >
          {pipelineMode === 'optimized_b4' ? 'MODE: B4 FINOPS' : 'MODE: B0 BASELINE'}
        </span>
      </div>

      <div className="flex-1 overflow-y-auto p-5 space-y-5">
        {messages.length === 0 && (
          <div className="h-full flex flex-col items-center justify-center text-center max-w-md mx-auto py-10">
            <div className="w-12 h-12 rounded-2xl bg-slate-900 text-emerald-400 flex items-center justify-center mb-3 shadow-sm">
              <Sparkles className="w-6 h-6" />
            </div>
            <h2 className="text-base font-bold text-slate-900">
              Ask any HR Expense or Reimbursement Question
            </h2>
            <p className="text-xs text-slate-500 mt-1.5 leading-relaxed">
              Test multi-turn slot resolution, semantic cache hits, role-tier boundaries, and
              accuracy-gated HR escalations. Switch between <strong>Baseline B0</strong> and{' '}
              <strong>Optimized B4</strong> to compare cost live.
            </p>
          </div>
        )}

        {messages.map((msg) => {
          const isUser = msg.sender === 'user';
          const routeMeta = formatRouteBadge(msg.route_taken);

          return (
            <div
              key={msg.id}
              className={`flex flex-col ${isUser ? 'items-end' : 'items-start'}`}
            >
              <div className="flex items-center gap-1.5 mb-1 px-1">
                {isUser ? (
                  <>
                    <span className="text-[11px] font-semibold text-slate-500">
                      Employee ({msg.role_tier})
                    </span>
                    <User className="w-3.5 h-3.5 text-slate-400" />
                  </>
                ) : (
                  <>
                    <Bot className="w-3.5 h-3.5 text-emerald-600" />
                    <span className="text-[11px] font-semibold text-slate-700">
                      ReimburseWise ({msg.role_tier} Policy)
                    </span>
                  </>
                )}
              </div>

              <div
                className={`max-w-[88%] rounded-2xl px-4 py-3 text-sm leading-relaxed shadow-sm ${
                  isUser
                    ? 'bg-slate-900 text-white rounded-tr-sm'
                    : msg.escalated_to_hr
                      ? 'bg-amber-50/90 text-slate-900 border border-amber-300 rounded-tl-sm'
                      : 'bg-white text-slate-800 border border-slate-200 rounded-tl-sm'
                }`}
              >
                {!isUser && msg.rewritten_query && (
                  <div className="mb-2.5 flex items-start gap-1.5 bg-slate-100/90 border border-slate-200 rounded-lg px-2.5 py-1.5 text-[11px] text-slate-600">
                    <CornerDownRight className="w-3.5 h-3.5 text-sky-600 shrink-0 mt-0.5" />
                    <div>
                      <span className="font-semibold text-slate-700">Standalone Rewrite: </span>
                      <span className="italic">{msg.rewritten_query}</span>
                    </div>
                  </div>
                )}

                {!isUser && msg.escalated_to_hr && (
                  <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-amber-800">
                    <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0" />
                    <span>Accuracy Gate Triggered (&lt;0.35 Confidence) — Escalated to HR</span>
                  </div>
                )}

                <div className="whitespace-pre-line">{msg.text}</div>

                {!isUser && msg.citations && msg.citations.length > 0 && (
                  <div className="mt-3 pt-2.5 border-t border-slate-100">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="text-[11px] font-semibold text-slate-500 mr-1">
                        Citations:
                      </span>
                      {msg.citations.map((cit: PolicyCitation, idx: number) => {
                        const citKey = `${msg.id}-${cit.clause_id}-${idx}`;
                        const isOpen = !!expandedCitations[citKey];
                        return (
                          <button
                            key={citKey}
                            onClick={() => toggleCitation(citKey)}
                            className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-xs font-mono font-semibold bg-sky-50 hover:bg-sky-100 text-sky-800 border border-sky-200 transition-colors"
                          >
                            <FileText className="w-3 h-3" />
                            [{cit.clause_id}]
                            {isOpen ? (
                              <ChevronUp className="w-3 h-3" />
                            ) : (
                              <ChevronDown className="w-3 h-3" />
                            )}
                          </button>
                        );
                      })}
                    </div>

                    {msg.citations.map((cit: PolicyCitation, idx: number) => {
                      const citKey = `${msg.id}-${cit.clause_id}-${idx}`;
                      if (!expandedCitations[citKey]) return null;
                      return (
                        <div
                          key={`${citKey}-detail`}
                          className="mt-2 p-2.5 rounded-lg bg-slate-50 border border-slate-200 text-xs text-slate-700"
                        >
                          <div className="font-semibold text-slate-900">
                            {cit.policy_id} • {cit.section} ({cit.clause_id})
                          </div>
                          <p className="mt-1 text-slate-600 italic">"{cit.snippet}"</p>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>

              {!isUser && typeof msg.turn_cost_inr === 'number' && (
                <div className="mt-1.5 flex flex-wrap items-center gap-2 text-[11px] font-mono text-slate-600 bg-white border border-slate-200 rounded-lg px-2.5 py-1 shadow-2xs">
                  <span
                    className={`px-1.5 py-0.2 rounded border font-sans font-semibold text-[10px] ${routeMeta.color}`}
                  >
                    Route: {routeMeta.label}
                  </span>
                  <span className="text-slate-300">|</span>
                  <span>
                    Turn Cost:{' '}
                    <strong className="text-slate-900">
                      ₹{msg.turn_cost_inr.toFixed(3)}
                    </strong>
                  </span>
                  <span className="text-slate-300">|</span>
                  <span>
                    Latency: <strong className="text-slate-900">{msg.latency_ms} ms</strong>
                  </span>
                  <span className="text-slate-300">|</span>
                  <span>
                    Confidence:{' '}
                    <strong
                      className={
                        (msg.confidence ?? 0) < 0.35 ? 'text-amber-600' : 'text-emerald-700'
                      }
                    >
                      {Math.round((msg.confidence ?? 0) * 100)}%
                    </strong>
                  </span>
                </div>
              )}
            </div>
          );
        })}

        {isLoading && (
          <div className="flex items-center gap-2 text-xs text-slate-500 font-medium px-2">
            <div className="w-2 h-2 rounded-full bg-emerald-500 animate-bounce" />
            <span>Running rewrite, role-filtered hybrid retrieval &amp; cost metering...</span>
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      <div className="px-4 pt-2.5 pb-2 bg-white border-t border-slate-200">
        <div className="flex items-center justify-between mb-1.5">
          <span className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
            Judge Demo Preset Prompts
          </span>
          <span className="text-[11px] text-slate-400">Click to run immediately</span>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-1.5">
          {DEMO_PRESETS.map((preset) => (
            <div
              key={preset.id}
              className="flex items-center justify-between gap-1 bg-slate-50 hover:bg-slate-100 border border-slate-200 rounded-lg px-2.5 py-1.5 transition-colors"
            >
              <button
                type="button"
                disabled={isLoading}
                onClick={() => onSendMessage(preset.prompt)}
                className="text-left flex-1 min-w-0"
              >
                <div className="text-[10px] font-bold text-sky-700">{preset.badge}</div>
                <div className="text-xs text-slate-800 truncate">"{preset.prompt}"</div>
              </button>
              {preset.followUpHint && (
                <button
                  type="button"
                  disabled={isLoading}
                  onClick={() => onSendMessage(preset.followUpHint!)}
                  title="Send Turn-2 follow-up"
                  className="shrink-0 px-2 py-1 rounded bg-emerald-600 hover:bg-emerald-700 text-white text-[10px] font-semibold"
                >
                  + Follow-up
                </button>
              )}
            </div>
          ))}
        </div>
      </div>

      <form
        onSubmit={handleSubmit}
        className="p-3.5 bg-white border-t border-slate-200 flex items-center gap-2.5"
      >
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder={`Ask a reimbursement question as ${roleTier}...`}
          className="flex-1 rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm text-slate-900 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-emerald-500 focus:border-emerald-500"
        />
        <button
          type="submit"
          disabled={isLoading || !input.trim()}
          className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl bg-slate-900 hover:bg-slate-800 disabled:opacity-40 text-white text-sm font-semibold transition-colors"
        >
          <span>Send</span>
          <Send className="w-4 h-4" />
        </button>
      </form>
    </section>
  );
};
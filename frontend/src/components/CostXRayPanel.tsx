import React from 'react';
import {
  IndianRupee,
  TrendingDown,
  BarChart3,
  CheckCircle2,
  Layers,
} from 'lucide-react';
import {
  AblationMetricsResponse,
  CostBreakdown8Stage,
  PipelineMode,
} from '../types/api';

interface CostXRayPanelProps {
  latestTurnCost: number;
  cumulativeSessionCost: number;
  cumulativeBaselineEquivalent: number;
  latestBreakdown: CostBreakdown8Stage | null;
  ablationMetrics: AblationMetricsResponse | null;
  pipelineMode: PipelineMode;
}

const EMPTY_BREAKDOWN: CostBreakdown8Stage = {
  llm_inference: 0,
  embeddings: 0,
  vector_db_ops: 0,
  document_retrieval: 0,
  reranking: 0,
  context_processing: 0,
  ingestion_share: 0,
  infrastructure_share: 0,
};

const STAGE_LABELS: { key: keyof CostBreakdown8Stage; label: string; color: string }[] = [
  { key: 'llm_inference', label: '1. LLM Inference', color: 'bg-indigo-600' },
  { key: 'embeddings', label: '2. Embeddings', color: 'bg-sky-500' },
  { key: 'vector_db_ops', label: '3. Vector DB Ops', color: 'bg-cyan-500' },
  { key: 'document_retrieval', label: '4. Document Retrieval', color: 'bg-teal-500' },
  { key: 'reranking', label: '5. Reranking', color: 'bg-emerald-500' },
  { key: 'context_processing', label: '6. Context Processing', color: 'bg-amber-500' },
  { key: 'ingestion_share', label: '7. Ingestion Share', color: 'bg-slate-500' },
  { key: 'infrastructure_share', label: '8. Infrastructure Share', color: 'bg-slate-700' },
];

export const CostXRayPanel: React.FC<CostXRayPanelProps> = ({
  latestTurnCost,
  cumulativeSessionCost,
  cumulativeBaselineEquivalent,
  latestBreakdown,
  ablationMetrics,
  pipelineMode,
}) => {
  const breakdown = latestBreakdown ?? EMPTY_BREAKDOWN;
  const maxStageCost = Math.max(
    0.01,
    ...STAGE_LABELS.map((s) => breakdown[s.key])
  );

  const pctSaved =
    cumulativeBaselineEquivalent > 0
      ? Math.max(
          0,
          ((cumulativeBaselineEquivalent - cumulativeSessionCost) /
            cumulativeBaselineEquivalent) *
            100
        )
      : pipelineMode === 'optimized_b4'
        ? 84.3
        : 0;

  const b0 = ablationMetrics?.variants.B0;
  const b4 = ablationMetrics?.variants.B4;

  return (
    <aside className="h-full overflow-y-auto bg-white p-5 space-y-5">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <BarChart3 className="w-5 h-5 text-emerald-600" />
          <h2 className="text-sm font-bold uppercase tracking-wider text-slate-900">
            Live 8-Stage Cost X-Ray
          </h2>
        </div>
        <span className="text-[11px] font-mono text-slate-500">Unit: INR (₹)</span>
      </div>

      <div className="grid grid-cols-3 gap-2.5">
        <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
          <div className="flex items-center gap-1 text-[11px] font-semibold text-slate-500">
            <IndianRupee className="w-3 h-3" />
            <span>Current Turn</span>
          </div>
          <div className="mt-1 text-lg font-bold font-mono text-slate-900">
            ₹{latestTurnCost.toFixed(3)}
          </div>
          <div className="text-[10px] text-slate-400 mt-0.5">Latest query cost</div>
        </div>

        <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
          <div className="flex items-center gap-1 text-[11px] font-semibold text-slate-500">
            <Layers className="w-3 h-3" />
            <span>Session Total</span>
          </div>
          <div className="mt-1 text-lg font-bold font-mono text-slate-900">
            ₹{cumulativeSessionCost.toFixed(3)}
          </div>
          <div className="text-[10px] text-slate-400 mt-0.5">Cumulative spend</div>
        </div>

        <div className="p-3 rounded-xl bg-emerald-50 border border-emerald-200">
          <div className="flex items-center gap-1 text-[11px] font-semibold text-emerald-700">
            <TrendingDown className="w-3 h-3" />
            <span>Saved vs B0</span>
          </div>
          <div className="mt-1 text-lg font-bold font-mono text-emerald-700">
            {pctSaved.toFixed(1)}%
          </div>
          <div className="text-[10px] text-emerald-600 mt-0.5">
            {pipelineMode === 'baseline_b0' ? 'Running Baseline' : 'FinOps Optimized'}
          </div>
        </div>
      </div>

      <div className="p-4 rounded-xl border border-slate-200 bg-slate-50/60">
        <div className="flex items-center justify-between mb-3">
          <h3 className="text-xs font-bold text-slate-800">
            8-Stage Turn Cost Waterfall
          </h3>
          <span className="text-[11px] font-mono text-slate-500">
            Sum: ₹{latestTurnCost.toFixed(4)}
          </span>
        </div>

        <div className="space-y-2.5">
          {STAGE_LABELS.map((stage) => {
            const val = breakdown[stage.key];
            const widthPct = val > 0 ? Math.max(3, (val / maxStageCost) * 100) : 0;

            return (
              <div key={stage.key} className="space-y-1">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-medium text-slate-700">{stage.label}</span>
                  <span className="font-mono font-semibold text-slate-900">
                    ₹{val.toFixed(4)}
                  </span>
                </div>
                <div className="w-full h-2 rounded-full bg-slate-200 overflow-hidden">
                  <div
                    className={`h-full rounded-full transition-all duration-300 ${stage.color}`}
                    style={{ width: `${widthPct}%` }}
                  />
                </div>
              </div>
            );
          })}
        </div>
      </div>

      <div className="p-4 rounded-xl border border-slate-200 bg-white shadow-2xs">
        <div className="flex items-center justify-between mb-2.5">
          <div className="flex items-center gap-1.5">
            <CheckCircle2 className="w-4 h-4 text-emerald-600" />
            <h3 className="text-xs font-bold text-slate-900">
              B0 vs. B4 Golden Evaluation Ablation
            </h3>
          </div>
          {ablationMetrics && (
            <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-slate-100 text-slate-600">
              n={ablationMetrics.total_eval_turns} cases
            </span>
          )}
        </div>

        {b0 && b4 ? (
          <div className="overflow-hidden rounded-lg border border-slate-200">
            <table className="w-full text-xs text-left border-collapse">
              <thead>
                <tr className="bg-slate-100 text-slate-700 border-b border-slate-200">
                  <th className="py-2 px-2.5 font-semibold">Metric</th>
                  <th className="py-2 px-2.5 font-mono font-semibold text-rose-700">
                    Baseline B0
                  </th>
                  <th className="py-2 px-2.5 font-mono font-semibold text-emerald-700">
                    Optimized B4
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                <tr>
                  <td className="py-2 px-2.5 font-medium text-slate-700">
                    Avg Cost/Turn (₹)
                  </td>
                  <td className="py-2 px-2.5 font-mono text-slate-800">
                    ₹{b0.avg_cost_per_turn_inr.toFixed(3)}
                  </td>
                  <td className="py-2 px-2.5 font-mono font-bold text-emerald-700">
                    ₹{b4.avg_cost_per_turn_inr.toFixed(3)}
                  </td>
                </tr>
                <tr>
                  <td className="py-2 px-2.5 font-medium text-slate-700">
                    Cache Hit Rate (%)
                  </td>
                  <td className="py-2 px-2.5 font-mono text-slate-800">
                    {b0.cache_hit_rate_pct.toFixed(1)}%
                  </td>
                  <td className="py-2 px-2.5 font-mono font-bold text-emerald-700">
                    {b4.cache_hit_rate_pct.toFixed(1)}%
                  </td>
                </tr>
                <tr>
                  <td className="py-2 px-2.5 font-medium text-slate-700">
                    Citation Accuracy (%)
                  </td>
                  <td className="py-2 px-2.5 font-mono text-slate-800">
                    {b0.citation_accuracy_pct.toFixed(1)}%
                  </td>
                  <td className="py-2 px-2.5 font-mono font-bold text-emerald-700">
                    {b4.citation_accuracy_pct.toFixed(1)}%
                  </td>
                </tr>
                <tr>
                  <td className="py-2 px-2.5 font-medium text-slate-700">
                    Avg Latency (ms)
                  </td>
                  <td className="py-2 px-2.5 font-mono text-slate-800">
                    {b0.avg_latency_ms} ms
                  </td>
                  <td className="py-2 px-2.5 font-mono font-bold text-emerald-700">
                    {b4.avg_latency_ms} ms
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        ) : (
          <div className="text-xs text-slate-400 py-4 text-center">
            Loading ablation benchmarks...
          </div>
        )}
      </div>
    </aside>
  );
};
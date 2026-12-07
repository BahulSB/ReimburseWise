import React from 'react';
import {
  ShieldCheck,
  RotateCcw,
  Zap,
  Layers,
  Cpu,
  UserCheck,
} from 'lucide-react';
import { PipelineMode, RoleTier } from '../types/api';

interface TopControlBarProps {
  roleTier: RoleTier;
  onRoleChange: (role: RoleTier) => void;
  pipelineMode: PipelineMode;
  onModeChange: (mode: PipelineMode) => void;
  onNewConversation: () => void;
  demoMockMode: boolean;
  onToggleDemoMock: () => void;
  sessionId: string;
}

const ROLES: RoleTier[] = ['Intern', 'Full-Time', 'Executive'];

export const TopControlBar: React.FC<TopControlBarProps> = ({
  roleTier,
  onRoleChange,
  pipelineMode,
  onModeChange,
  onNewConversation,
  demoMockMode,
  onToggleDemoMock,
  sessionId,
}) => {
  return (
    <header className="bg-slate-950 text-white border-b border-slate-800 px-5 py-3 flex flex-wrap items-center justify-between gap-4 shadow-sm">
      <div className="flex items-center gap-3">
        <div className="h-9 w-9 rounded-lg bg-emerald-500/15 border border-emerald-500/40 flex items-center justify-center text-emerald-400">
          <ShieldCheck className="w-5 h-5" />
        </div>
        <div>
          <div className="flex items-center gap-2.5">
            <h1 className="text-lg font-bold tracking-tight text-white">
              ReimburseWise
            </h1>
            <span className="px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wider rounded-full bg-emerald-500/20 text-emerald-300 border border-emerald-500/30">
              FinOps-Governed HR RAG
            </span>
          </div>
          <p className="text-[11px] text-slate-400 font-mono">
            Session: {sessionId.slice(0, 12)} • Policy Hash: v2026.4-rev2
          </p>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-4">
        <div className="flex items-center gap-2 bg-slate-900 px-2.5 py-1.5 rounded-lg border border-slate-800">
          <UserCheck className="w-4 h-4 text-sky-400" />
          <span className="text-xs font-medium text-slate-400 mr-1">Role:</span>
          <div className="flex rounded-md bg-slate-950 p-0.5 border border-slate-800">
            {ROLES.map((role) => {
              const active = roleTier === role;
              return (
                <button
                  key={role}
                  onClick={() => onRoleChange(role)}
                  className={`px-2.5 py-1 text-xs font-semibold rounded transition-all ${
                    active
                      ? 'bg-sky-600 text-white shadow-sm'
                      : 'text-slate-400 hover:text-slate-200'
                  }`}
                >
                  {role}
                </button>
              );
            })}
          </div>
        </div>

        <div className="flex items-center gap-2 bg-slate-900 px-2.5 py-1.5 rounded-lg border border-slate-800">
          <Cpu className="w-4 h-4 text-amber-400" />
          <span className="text-xs font-medium text-slate-400 mr-1">Pipeline:</span>
          <div className="flex rounded-md bg-slate-950 p-0.5 border border-slate-800">
            <button
              onClick={() => onModeChange('baseline_b0')}
              className={`flex items-center gap-1 px-2.5 py-1 text-xs font-semibold rounded transition-all ${
                pipelineMode === 'baseline_b0'
                  ? 'bg-rose-600 text-white shadow-sm'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              <Layers className="w-3 h-3" />
              Baseline B0
            </button>
            <button
              onClick={() => onModeChange('optimized_b4')}
              className={`flex items-center gap-1 px-2.5 py-1 text-xs font-semibold rounded transition-all ${
                pipelineMode === 'optimized_b4'
                  ? 'bg-emerald-600 text-white shadow-sm'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              <Zap className="w-3 h-3" />
              Optimized B4
            </button>
          </div>
        </div>
      </div>

      <div className="flex items-center gap-2.5">
        <button
          onClick={onToggleDemoMock}
          title="Toggle offline rehearsal simulation vs live FastAPI backend"
          className={`px-2.5 py-1.5 rounded-lg text-xs font-semibold border transition-all flex items-center gap-1.5 ${
            demoMockMode
              ? 'bg-amber-500/15 text-amber-300 border-amber-500/40'
              : 'bg-slate-900 text-slate-300 border-slate-700 hover:border-slate-500'
          }`}
        >
          <span
            className={`w-2 h-2 rounded-full ${
              demoMockMode ? 'bg-amber-400 animate-pulse' : 'bg-emerald-400'
            }`}
          />
          {demoMockMode ? 'DEMO_MOCK_MODE: ON' : 'LIVE API'}
        </button>

        <button
          onClick={onNewConversation}
          className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold bg-slate-800 hover:bg-slate-700 text-white border border-slate-700 transition-colors"
        >
          <RotateCcw className="w-3.5 h-3.5" />
          New Conversation
        </button>
      </div>
    </header>
  );
};
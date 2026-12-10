import React from "react";
import { EscalationTicket } from "../types/api";

interface EscalationDrawerProps {
  isOpen: boolean;
  onClose: () => void;
  tickets: EscalationTicket[];
  onResolveTicket: (ticketId: string, decision: "Approved Exception" | "Rejected") => void;
}

export const EscalationDrawer: React.FC<EscalationDrawerProps> = ({
  isOpen,
  onClose,
  tickets,
  onResolveTicket,
}) => {
  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-slate-950/70 backdrop-blur-sm">
      <div className="h-full w-full max-w-lg overflow-y-auto border-l border-slate-800 bg-slate-900 p-6 text-slate-100 shadow-2xl">
        <div className="flex items-center justify-between border-b border-slate-800 pb-4">
          <div>
            <h2 className="text-base font-semibold">HR Finance Escalation Queue</h2>
            <p className="text-xs text-slate-400">
              Queries halted by the &lt; 0.35 MiniLM confidence gate (Rs. 0.00 LLM spend).
            </p>
          </div>
          <button
            onClick={onClose}
            className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs hover:bg-slate-800"
          >
            Close
          </button>
        </div>

        <div className="mt-4 space-y-3">
          {tickets.length === 0 ? (
            <p className="rounded-xl border border-slate-800 bg-slate-950/50 p-4 text-xs text-slate-400">
              No escalated queries yet. Try asking an out-of-policy question (e.g., Intern relocation movers) to trigger the confidence gate.
            </p>
          ) : (
            tickets.map((t) => (
              <div
                key={t.ticket_id}
                className="rounded-xl border border-slate-800 bg-slate-950/60 p-4"
              >
                <div className="flex items-center justify-between text-xs">
                  <span className="font-mono font-semibold text-amber-400">{t.ticket_id}</span>
                  <span className="rounded-full bg-slate-800 px-2.5 py-0.5 text-[11px]">
                    {t.role_tier} • conf {t.confidence_score.toFixed(2)}
                  </span>
                </div>
                <p className="mt-2 text-xs text-slate-200">"{t.query}"</p>
                <div className="mt-3 flex items-center justify-between">
                  <span className="text-[11px] font-medium text-slate-400">Status: {t.status}</span>
                  {t.status === "Pending HR Review" && (
                    <div className="flex gap-2">
                      <button
                        onClick={() => onResolveTicket(t.ticket_id, "Approved Exception")}
                        className="rounded-md bg-emerald-600/20 px-2.5 py-1 text-[11px] font-medium text-emerald-300 hover:bg-emerald-600/30"
                      >
                        Approve
                      </button>
                      <button
                        onClick={() => onResolveTicket(t.ticket_id, "Rejected")}
                        className="rounded-md bg-rose-600/20 px-2.5 py-1 text-[11px] font-medium text-rose-300 hover:bg-rose-600/30"
                      >
                        Reject
                      </button>
                    </div>
                  )}
                </div>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
};
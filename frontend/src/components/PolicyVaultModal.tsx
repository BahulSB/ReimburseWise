import React, { useState } from "react";
import { PolicyClauseRecord } from "../types/api";

interface PolicyVaultModalProps {
  isOpen: boolean;
  onClose: () => void;
  isLiveApi: boolean;
  apiBaseUrl: string;
  policies: PolicyClauseRecord[];
  onPolicyAdded: (newPolicy: PolicyClauseRecord, newHash: string) => void;
}

export const PolicyVaultModal: React.FC<PolicyVaultModalProps> = ({
  isOpen,
  onClose,
  isLiveApi,
  apiBaseUrl,
  policies,
  onPolicyAdded,
}) => {
  const [clauseId, setClauseId] = useState("TRV-1.9");
  const [policyId, setPolicyId] = useState("POL-TRV-2026");
  const [section, setSection] = useState("Airport Lounge & Transit");
  const [content, setContent] = useState("");
  const [roles, setRoles] = useState<Array<"Intern" | "Full-Time" | "Executive">>([
    "Full-Time",
    "Executive",
  ]);
  const [submitting, setSubmitting] = useState(false);

  if (!isOpen) return null;

  const toggleRole = (role: "Intern" | "Full-Time" | "Executive") => {
    setRoles((prev) =>
      prev.includes(role) ? prev.filter((r) => r !== role) : [...prev, role]
    );
  };

  const handleIngest = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!content.trim() || roles.length === 0) return;
    setSubmitting(true);

    const newHash = `POL-2026.4-REV${policies.length + 1}`;
    const record: PolicyClauseRecord = {
      clause_id: clauseId.trim() || `POL-${policies.length + 1}`,
      policy_id: policyId.trim() || "POL-CUSTOM-2026",
      section: section.trim() || "Custom HR Policy",
      allowed_roles: roles,
      content: content.trim(),
      version_hash: newHash,
    };

    try {
      if (isLiveApi) {
        try {
          await fetch(`${apiBaseUrl}/api/policies/ingest`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(record),
          });
        } catch {
          // Backend not running yet; fall back cleanly to local UI state
        }
      }
      onPolicyAdded(record, newHash);
      setContent("");
      setClauseId(`TRV-1.${policies.length + 3}`);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/75 p-4 backdrop-blur-sm">
      <div className="max-h-[88vh] w-full max-w-4xl overflow-y-auto rounded-2xl border border-slate-800 bg-slate-900 p-6 text-slate-100 shadow-2xl">
        <div className="flex items-center justify-between border-b border-slate-800 pb-4">
          <div>
            <h2 className="text-lg font-semibold">HR Policy Knowledge Vault & Ingestion</h2>
            <p className="text-xs text-slate-400">
              Active clauses indexed for pgvector + tsvector hybrid search. Adding a rule bumps policy_version_hash and invalidates stale semantic cache entries.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs hover:bg-slate-800"
          >
            Close
          </button>
        </div>

        <form onSubmit={handleIngest} className="mt-4 rounded-xl border border-slate-800 bg-slate-950/70 p-4">
          <div className="mb-3 text-xs font-semibold uppercase tracking-wider text-emerald-400">
            Ingest New Policy Clause (Zero Model Retraining)
          </div>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <input
              value={clauseId}
              onChange={(e) => setClauseId(e.target.value)}
              placeholder="Clause ID (e.g. TRV-1.9)"
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-slate-100"
            />
            <input
              value={policyId}
              onChange={(e) => setPolicyId(e.target.value)}
              placeholder="Policy ID (e.g. POL-TRV-2026)"
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-slate-100"
            />
            <input
              value={section}
              onChange={(e) => setSection(e.target.value)}
              placeholder="Section Title"
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-slate-100"
            />
          </div>
          <textarea
            value={content}
            onChange={(e) => setContent(e.target.value)}
            rows={2}
            placeholder="Enter policy rule text (e.g., Full-Time and Executive employees may claim up to Rs. 1,500 for domestic airport lounge access...)"
            className="mt-3 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-slate-100"
          />
          <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2 text-xs">
              <span className="text-slate-400">Allowed Roles:</span>
              {(["Intern", "Full-Time", "Executive"] as const).map((r) => (
                <button
                  type="button"
                  key={r}
                  onClick={() => toggleRole(r)}
                  className={`rounded-md px-2.5 py-1 text-xs font-medium ${
                    roles.includes(r)
                      ? "border border-emerald-500/40 bg-emerald-500/20 text-emerald-300"
                      : "border border-slate-700 bg-slate-800 text-slate-400"
                  }`}
                >
                  {r}
                </button>
              ))}
            </div>
            <button
              type="submit"
              disabled={submitting || !content.trim() || roles.length === 0}
              className="rounded-lg bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-40"
            >
              {submitting ? "Indexing..." : "Ingest & Bump Version Hash"}
            </button>
          </div>
        </form>

        <div className="mt-5 space-y-2.5">
          {policies.map((p) => (
            <div
              key={`${p.clause_id}-${p.version_hash}`}
              className="rounded-xl border border-slate-800 bg-slate-950/50 p-3.5"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="rounded bg-indigo-500/20 px-2 py-0.5 font-mono text-xs font-semibold text-indigo-300">
                    {p.clause_id}
                  </span>
                  <span className="text-xs font-medium text-slate-200">{p.section}</span>
                </div>
                <div className="flex gap-1.5">
                  {p.allowed_roles.map((r) => (
                    <span
                      key={r}
                      className="rounded-full bg-slate-800 px-2 py-0.5 text-[11px] text-slate-300"
                    >
                      {r}
                    </span>
                  ))}
                </div>
              </div>
              <p className="mt-2 text-xs leading-relaxed text-slate-300">{p.content}</p>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};

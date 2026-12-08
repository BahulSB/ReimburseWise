from __future__ import annotations

from dataclasses import dataclass
import json
import os
import re
from typing import Any, Protocol
from google import genai
from google.genai import types


class RewriterCostMeterProtocol(Protocol):
    def log_llm_tokens(
        self,
        model_name: str,
        input_tokens: int,
        output_tokens: int,
        stage: str = "context_processing",
    ) -> None: ...


@dataclass
class RewriteOutput:
    standalone_query: str
    slots_json: dict[str, Any]
    rolling_summary: str


class QueryRewriter:
    MODEL_NAME = "gemini-2.5-flash"

    def __init__(self, api_key: str | None = None) -> None:
        key = api_key or os.getenv("GEMINI_API_KEY", "")
        self.client = genai.Client(api_key=key) if key else None

    def _extract_heuristic_slots(self, query: str, existing_slots: dict[str, Any]) -> dict[str, Any]:
        slots = dict(existing_slots)
        q_lower = query.lower()

        category_map = {
            "cab": "local_travel",
            "taxi": "local_travel",
            "uber": "local_travel",
            "ola": "local_travel",
            "flight": "air_travel",
            "hotel": "lodging",
            "meal": "meals",
            "dinner": "meals",
            "lunch": "meals",
            "relocation": "relocation",
            "movers": "relocation",
            "internet": "telecom_wfh",
            "broadband": "telecom_wfh",
        }
        for kw, cat in category_map.items():
            if kw in q_lower:
                slots["category"] = cat
                break

        amount_match = re.search(r"(?:rs\.?|inr|₹)?\s*(\d[\d,]*(?:\.\d+)?)", q_lower)
        if amount_match:
            raw_num = amount_match.group(1).replace(",", "")
            try:
                slots["amount_inr"] = float(raw_num) if "." in raw_num else int(raw_num)
            except ValueError:
                pass

        for purpose in ["client visit", "airport", "team dinner", "conference", "vacation", "family"]:
            if purpose in q_lower:
                slots["purpose"] = purpose
                break

        return slots

    def _heuristic_rewrite(
        self,
        query: str,
        role_tier: str,
        slots_json: dict[str, Any],
        rolling_summary: str,
    ) -> RewriteOutput:
        updated_slots = self._extract_heuristic_slots(query, slots_json)
        role_label = {
            "Intern": "an intern",
            "Full-Time": "a full-time employee",
            "Executive": "an executive",
        }.get(role_tier, f"a {role_tier} employee")

        cat = updated_slots.get("category")
        amt = updated_slots.get("amount_inr")
        purpose = updated_slots.get("purpose")

        if len(query.split()) <= 6 and (cat or amt or purpose):
            parts = [f"Can {role_label} claim"]
            if amt is not None:
                parts.append(f"Rs. {int(amt):,}" if isinstance(amt, int) else f"Rs. {amt}")
            if cat == "local_travel":
                parts.append("cab fare")
            elif cat:
                parts.append(f"{cat.replace('_', ' ')} expense")
            else:
                parts.append(query.strip().rstrip("?"))
            if purpose:
                parts.append(f"for a {purpose}")
            standalone = " ".join(parts) + "?"
        else:
            clean_q = query.strip()
            if not clean_q.endswith("?"):
                clean_q += "?"
            standalone = f"[{role_tier}] {clean_q}"

        summary_words = f"{rolling_summary} User ({role_tier}) asked: {standalone}".strip().split()
        trimmed_summary = " ".join(summary_words[-55:])

        return RewriteOutput(
            standalone_query=standalone,
            slots_json=updated_slots,
            rolling_summary=trimmed_summary,
        )

    def rewrite(
        self,
        query: str,
        role_tier: str,
        slots_json: dict[str, Any] | None = None,
        rolling_summary: str = "",
        cost_meter: RewriterCostMeterProtocol | None = None,
    ) -> RewriteOutput:
        current_slots = dict(slots_json or {})
        if self.client is None:
            return self._heuristic_rewrite(query, role_tier, current_slots, rolling_summary)

        system_instruction = (
            "You resolve multi-turn HR reimbursement queries into self-contained standalone questions. "
            "Extract structured expense slots and maintain a rolling_summary strictly <= 60 words. "
            "Output valid JSON with keys: standalone_query (string), slots_json (object), rolling_summary (string)."
        )
        prompt = json.dumps(
            {
                "role_tier": role_tier,
                "current_slots": current_slots,
                "rolling_summary": rolling_summary,
                "latest_user_query": query,
            }
        )

        try:
            response = self.client.models.generate_content(
                model=self.MODEL_NAME,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_instruction,
                    response_mime_type="application/json",
                    temperature=0.0,
                ),
            )
            usage = getattr(response, "usage_metadata", None)
            if cost_meter is not None and usage is not None:
                cost_meter.log_llm_tokens(
                    model_name=self.MODEL_NAME,
                    input_tokens=getattr(usage, "prompt_token_count", 0) or 0,
                    output_tokens=getattr(usage, "candidates_token_count", 0) or 0,
                    stage="context_processing",
                )
            parsed = json.loads(response.text or "{}")
            standalone = str(parsed.get("standalone_query") or query).strip()
            merged_slots = {**current_slots, **(parsed.get("slots_json") or {})}
            summary_words = str(parsed.get("rolling_summary") or rolling_summary).split()[:60]
            return RewriteOutput(
                standalone_query=standalone,
                slots_json=merged_slots,
                rolling_summary=" ".join(summary_words),
            )
        except Exception:
            return self._heuristic_rewrite(query, role_tier, current_slots, rolling_summary)

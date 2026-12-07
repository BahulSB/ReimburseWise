"""FinOps cost metering for a single chat request.

Rates are loaded from :class:`backend.config.Settings`. The defaults are
illustrative prototype values, not claims about real provider prices, and can
be overridden with ``REIMBURSEWISE_*`` environment variables.
"""

from typing import Self

from backend.config import Settings, get_settings
from backend.schemas import StageCostBreakdown


class CostMeter:
    """Accumulate request usage and export a :class:`StageCostBreakdown`."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self.reset()

    def reset(self) -> None:
        """Reset all usage counters to zero."""

        self._llm_input_tokens = 0
        self._llm_output_tokens = 0
        self._embedding_tokens = 0
        self._vectordb_queries = 0
        self._candidate_passages = 0
        self._rerank_pairs = 0
        self._context_compression_tokens = 0

    def __enter__(self) -> Self:
        self.reset()
        return self

    def __exit__(
        self,
        exc_type: object,
        exc_value: object,
        traceback: object,
    ) -> None:
        return None

    @staticmethod
    def _validate_units(name: str, value: int) -> int:
        if value < 0:
            raise ValueError(f"{name} cannot be negative.")
        return value

    def record_llm_usage(self, input_tokens: int, output_tokens: int) -> None:
        """Record LLM input and output token usage."""

        self._llm_input_tokens += self._validate_units(
            "LLM input tokens", input_tokens
        )
        self._llm_output_tokens += self._validate_units(
            "LLM output tokens", output_tokens
        )

    def record_embedding_tokens(self, tokens: int) -> None:
        """Record embedding token usage."""

        self._embedding_tokens += self._validate_units(
            "Embedding tokens", tokens
        )

    def record_vectordb_queries(self, queries: int) -> None:
        """Record vector database queries."""

        self._vectordb_queries += self._validate_units(
            "Vector database queries", queries
        )

    def record_candidates_fetched(self, passages: int) -> None:
        """Record candidate passages fetched during retrieval."""

        self._candidate_passages += self._validate_units(
            "Candidate passages", passages
        )

    def record_rerank_pairs(self, pairs: int) -> None:
        """Record rerank pairs scored."""

        self._rerank_pairs += self._validate_units("Rerank pairs", pairs)

    def record_context_compression_tokens(self, tokens: int) -> None:
        """Record context compression token usage."""

        self._context_compression_tokens += self._validate_units(
            "Context compression tokens", tokens
        )

    def to_breakdown(self) -> StageCostBreakdown:
        """Calculate and return the current stage cost breakdown."""

        rates = self._settings

        c_llm = (
            self._llm_input_tokens / 1_000
            * rates.llm_input_cost_per_1k_tokens_inr
            + self._llm_output_tokens / 1_000
            * rates.llm_output_cost_per_1k_tokens_inr
        )
        c_embed = (
            self._embedding_tokens / 1_000
            * rates.embedding_cost_per_1k_tokens_inr
        )
        c_vectordb = self._vectordb_queries * rates.vectordb_cost_per_query_inr
        c_retrieve = (
            self._candidate_passages * rates.retrieval_cost_per_candidate_inr
        )
        c_rerank = self._rerank_pairs * rates.rerank_cost_per_pair_inr
        c_context = (
            self._context_compression_tokens / 1_000
            * rates.context_compression_cost_per_1k_tokens_inr
        )
        c_ingest_alloc = (
            rates.ingestion_cost_inr / rates.expected_policy_lifetime_queries
        )
        c_infra_alloc = (
            rates.monthly_infra_cost_inr / rates.expected_monthly_queries
        )

        total_cost_inr = (
            c_llm
            + c_embed
            + c_vectordb
            + c_retrieve
            + c_rerank
            + c_context
            + c_ingest_alloc
            + c_infra_alloc
        )

        return StageCostBreakdown(
            c_llm=c_llm,
            c_embed=c_embed,
            c_vectordb=c_vectordb,
            c_retrieve=c_retrieve,
            c_rerank=c_rerank,
            c_context=c_context,
            c_ingest_alloc=c_ingest_alloc,
            c_infra_alloc=c_infra_alloc,
            total_cost_inr=total_cost_inr,
        )

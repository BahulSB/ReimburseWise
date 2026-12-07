"""Security utilities for ReimburseWise.

PII masking and session-limit helpers are safe to use in production logic.
Role extraction from ``X-Role-Tier`` is a header-based prototype mechanism and
must not be treated as production authentication.
"""

import re
from dataclasses import dataclass
from typing import Annotated, Final

from fastapi import Header, HTTPException, status

from backend.schemas import RoleTier

PII_MASK: Final[str] = "[MASKED]"
MAX_SESSION_TURNS: Final[int] = 15
MAX_CUMULATIVE_SESSION_COST_INR: Final[float] = 5.00

_EMAIL_RE = re.compile(
    r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}",
    re.IGNORECASE,
)
_PAN_RE = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b", re.IGNORECASE)
_AADHAAR_RE = re.compile(
    r"(?<!\d)\d{4}[\s-]?\d{4}[\s-]?\d{4}(?![\s-]?\d)"
)
_INDIAN_PHONE_RE = re.compile(
    r"(?<!\d)(?:\+?91[\s-]?|0)?[6-9]\d{4}[\s-]?\d{5}(?!\d)"
)
_BANK_ACCOUNT_RE = re.compile(r"(?<!\d)\d(?:[\s-]?\d){8,17}(?!\d)")


def mask_pii(text: str) -> str:
    """Mask common Indian PII values in ``text`` with ``[MASKED]``.

    Detected categories are email addresses, Indian mobile numbers, PAN,
    Aadhaar, and 9-18 digit bank account numbers. Other text is preserved.
    """

    text = _EMAIL_RE.sub(PII_MASK, text)
    text = _PAN_RE.sub(PII_MASK, text)
    text = _INDIAN_PHONE_RE.sub(PII_MASK, text)
    text = _BANK_ACCOUNT_RE.sub(PII_MASK, text)
    return _AADHAAR_RE.sub(PII_MASK, text)


def get_role_tier(
    x_role_tier: Annotated[
        str | None,
        Header(
            alias="X-Role-Tier",
            description="Prototype role assertion; not production authentication.",
        ),
    ] = None,
) -> RoleTier:
    """Resolve the caller's role from the ``X-Role-Tier`` header.

    This is a prototype-only mechanism: a client can forge the header, so it
    must not be used as production authentication. Route handlers must use the
    returned role as authoritative and must never trust a role supplied in the
    request body over it.
    """

    if x_role_tier is None or not x_role_tier.strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing X-Role-Tier header.",
            headers={"WWW-Authenticate": "X-Role-Tier"},
        )

    try:
        return RoleTier(x_role_tier.strip().lower())
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Invalid X-Role-Tier header.",
        ) from None


@dataclass(frozen=True, slots=True)
class SessionLimitStatus:
    """Result of checking a session against its turn and cost limits."""

    turn_limit_exceeded: bool
    cost_limit_exceeded: bool
    should_escalate_to_hr: bool


def check_session_limits(
    turn_number: int,
    cumulative_session_cost_inr: float,
) -> SessionLimitStatus:
    """Check whether the request exceeds the session turn or cost limit.

    A request is within limits through turn 15 and up to and including a
    cumulative cost of ₹5.00. Requests beyond either boundary are escalated.
    """

    turn_limit_exceeded = turn_number > MAX_SESSION_TURNS
    cost_limit_exceeded = (
        cumulative_session_cost_inr > MAX_CUMULATIVE_SESSION_COST_INR
    )

    return SessionLimitStatus(
        turn_limit_exceeded=turn_limit_exceeded,
        cost_limit_exceeded=cost_limit_exceeded,
        should_escalate_to_hr=turn_limit_exceeded or cost_limit_exceeded,
    )

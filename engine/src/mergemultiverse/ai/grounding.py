"""Grounded AI response validation and citation integrity checks (M18)."""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass

_AI_FORBIDDEN_CLASSIFICATIONS = frozenset({
    "DETERMINISTIC_FINDING",
    "EXPERIMENTAL_FINDING",
    "OBSERVED",
})


@dataclass(frozen=True)
class GroundedClaim:
    text: str
    classification: str
    cited_evidence_ids: tuple[str, ...]


@dataclass(frozen=True)
class GroundingValidation:
    valid: bool
    invalid_citations: tuple[str, ...]
    classification_violations: tuple[str, ...]


def validate_grounded_claims(
    claims: Collection[GroundedClaim],
    known_evidence_ids: Collection[str],
) -> GroundingValidation:
    """Reject fabricated citations and prevent AI from upgrading claim epistemic status."""
    known = set(known_evidence_ids)
    invalid_cites: list[str] = []
    violations: list[str] = []

    for claim in claims:
        if not claim.cited_evidence_ids:
            violations.append(f"uncited_claim:{claim.text[:40]}")
        for cid in claim.cited_evidence_ids:
            if cid not in known:
                invalid_cites.append(cid)
        if claim.classification in _AI_FORBIDDEN_CLASSIFICATIONS:
            violations.append(f"forbidden_ai_classification:{claim.classification}")

    return GroundingValidation(
        valid=not invalid_cites and not violations,
        invalid_citations=tuple(dict.fromkeys(invalid_cites)),
        classification_violations=tuple(violations),
    )

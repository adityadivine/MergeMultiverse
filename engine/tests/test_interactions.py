"""Tests for M09 higher-order interaction detection."""

from __future__ import annotations

from mergemultiverse.interactions import detect_higher_order_interactions


def test_detects_three_way_interaction_when_all_pairs_pass() -> None:
    def oracle(combo: tuple[str, ...]) -> tuple[str, str | None]:
        if set(combo) == {"A", "B", "C"}:
            return ("failed", "fp-abc")
        return ("passed", None)

    findings = detect_higher_order_interactions(["A", "B", "C"], oracle, max_order=3)
    assert len(findings) == 1
    assert findings[0].changes == ("A", "B", "C")
    assert findings[0].failure_fingerprint == "fp-abc"
    assert findings[0].minimality_verified is True
    assert findings[0].tested_subsets == 6

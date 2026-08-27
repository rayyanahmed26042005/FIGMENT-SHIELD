"""Focused regression tests for the three hackathon-demo payment outcomes."""

import asyncio

from app.agents.behavior.service import BehaviorAgent
from app.agents.pattern.service import PatternAgent
from app.fusion.risk_engine import RiskFusionEngine
from app.fusion.threshold_engine import ThresholdEngine


def _risk(amount_ratio: float, network=None):
    engine = RiskFusionEngine()
    score, _, rules, _ = engine.calculate_risk(
        agent_scores={"pattern": 0.0, "behavior": 0.0, "network": 0.0, "biometric": 0.0},
        behavioral_features={
            "amount_ratio": amount_ratio,
            "amount_is_high": amount_ratio > 5,
            "confirmation_dwell_time_ms": 13_000,
            "avg_confirmation_time_ms": 13_000,
            "amount_edit_count": 0,
        },
        network_features=network or {},
    )
    return score, rules


def test_normal_contact_sized_payment_is_allowed():
    score, rules = _risk(1000 / 300)
    assert score == 0
    assert not rules
    assert ThresholdEngine().decide(score).value == "ALLOW"


def test_large_new_receiver_payment_is_challenged_not_blocked():
    score, rules = _risk(10_000 / 300)
    assert "HIGH_AMOUNT_RATIO" in rules
    assert score == 45
    assert ThresholdEngine().decide(score).value == "CHALLENGE"


def test_known_scam_network_is_blocked():
    score, rules = _risk(1.0, {"receiver_blacklisted": True})
    assert "BLACKLISTED_MERCHANT" in rules
    assert score >= 80
    assert ThresholdEngine().decide(score).value == "BLOCK"


def test_blank_and_ordinary_notes_are_neutral():
    agent = PatternAgent()
    for message in ("", "milk payment", "Lunch at Swiggy"):
        result = asyncio.run(agent.predict({"message_text": message}))
        assert result.risk_score == 0


def test_behavior_baseline_and_real_edits_are_distinguished():
    normal_score, _ = BehaviorAgent._demo_score({
        "amount_ratio": 1000 / 300,
        "confirmation_dwell_time_ms": 13_000,
        "avg_confirmation_time_ms": 13_000,
        "amount_edit_count": 0,
    })
    hesitant_score, reasons = BehaviorAgent._demo_score({
        "amount_ratio": 1.0,
        "confirmation_dwell_time_ms": 18_000,
        "avg_confirmation_time_ms": 13_000,
        "amount_edit_count": 2,
    })
    assert normal_score == 0
    assert hesitant_score > 0
    assert any("backspaces" in reason for reason in reasons)

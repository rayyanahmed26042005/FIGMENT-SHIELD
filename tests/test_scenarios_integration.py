"""FIGMENT — the twelve reference scenarios, end to end (spec §15).

Runs every scenario from ``tests/scenarios.py`` through ``POST /api/v1/analyze``
and asserts on what comes back.

How to run
----------
Against a live server (the intended path — real MongoDB, Redis and Neo4j)::

    uvicorn app.main:app --host 127.0.0.1 --port 8000
    FIGMENT_BASE_URL=http://127.0.0.1:8000 pytest tests/test_scenarios_integration.py -v -s

In-process, no server, datastores per ``.env`` (works with the in-memory
fallbacks, useful in CI)::

    pytest tests/test_scenarios_integration.py -v -s

``-s`` is worth using: the suite prints a decision table for all twelve, which is
the artefact you actually want to look at.

Why the traffic runs once, up front
-----------------------------------
The twelve payloads are sent in a single module-scoped batch and every test then
asserts against the captured responses. Three reasons. Order matters — an ALLOW
teaches the baseline, so re-sending a scenario after another test has trained the
same user would not be the same request. Repeating the batch per test would also
multiply the run time for no added coverage. And it keeps the async plumbing in
one place instead of needing a session-scoped event loop that every test function
has to agree on.

What is asserted strictly, and what is asserted as a band
---------------------------------------------------------
Rule bonuses are arithmetic on the payload plus the seeded baseline, so
``required_rules``, ``forbidden_rules`` and ``expected_rule_bonus`` are exact and
asserted exactly. Agent scores come from trained models, so the composite score
is not predictable from first principles; those get ``acceptable_decisions``
bands plus the two properties that actually matter — no fraud scenario may be
ALLOWed, and no legitimate scenario may be BLOCKed.

Export ``FIGMENT_STRICT_BANDS=1`` to promote ``expected_decision`` to a hard
assertion once the numbers are confirmed against real infrastructure.
"""

from __future__ import annotations

import asyncio
import os
import statistics
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from tests.scenarios import (  # noqa: E402
    FRAUD_SCENARIOS,
    LEGITIMATE_SCENARIOS,
    SCENARIOS,
    Scenario,
    build_request,
    interaction,
    new_run_id,
    seeded_user,
)

pytestmark = pytest.mark.integration

ANALYZE_PATH = "/api/v1/analyze"
STRICT_BANDS = os.environ.get("FIGMENT_STRICT_BANDS", "").strip().lower() in {"1", "true", "yes"}

# Spec §7. Biometric stays at 0.10 and returns whatever the unimplemented agent
# returns; the other three carry the decision.
SPEC_WEIGHTS = {"pattern": 0.30, "behavior": 0.35, "network": 0.25, "biometric": 0.10}

# Repeats for the determinism probe. Pattern and Network are pure functions of
# the request, so their spread must be exactly zero; Behavior sees velocity
# counters that legitimately advance, and Biometric is unimplemented.
DETERMINISM_REPEATS = 8
DETERMINISM_USER = "USR0027"


# ─────────────────────────────────────────────────────────────────
# Transport
# ─────────────────────────────────────────────────────────────────
class _Client:
    """Thin async wrapper over either a live server or the ASGI app in-process."""

    def __init__(self, http, base_url: str, mode: str):
        self._http = http
        self._base = base_url.rstrip("/")
        self.mode = mode

    async def post(self, path: str, payload: Dict[str, Any]):
        return await self._http.post(f"{self._base}{path}", json=payload, timeout=30.0)

    async def get(self, path: str):
        return await self._http.get(f"{self._base}{path}", timeout=30.0)


async def _open_client():
    """Return ``(client, closer)``.

    Prefers a live server when ``FIGMENT_BASE_URL`` is set, because that is the
    only configuration that exercises real Motor/Redis/Neo4j drivers and the
    actual uvicorn request path. Falls back to the ASGI app in-process, driving
    the lifespan by hand — ``asgi-lifespan`` is not a project dependency, and
    without the lifespan none of the agents or datastore clients exist.
    """
    import httpx

    base_url = os.environ.get("FIGMENT_BASE_URL", "").strip()

    if base_url:
        http = httpx.AsyncClient()
        try:
            response = await http.get(f"{base_url.rstrip('/')}/health", timeout=5.0)
            response.raise_for_status()
        except Exception as exc:  # pragma: no cover - environment dependent
            await http.aclose()
            pytest.skip(f"FIGMENT_BASE_URL={base_url} is not reachable: {exc}")
        return _Client(http, base_url, f"live:{base_url}"), http.aclose

    from app.main import app

    lifespan = app.router.lifespan_context(app)
    await lifespan.__aenter__()
    transport = httpx.ASGITransport(app=app)
    http = httpx.AsyncClient(transport=transport)

    async def _close():
        await http.aclose()
        await lifespan.__aexit__(None, None, None)

    return _Client(http, "http://figment.test", "in-process"), _close


# ─────────────────────────────────────────────────────────────────
# One batch run, cached for the whole module
# ─────────────────────────────────────────────────────────────────
async def _execute() -> Dict[str, Any]:
    client, close = await _open_client()
    try:
        health = None
        try:
            health_response = await client.get("/health")
            if health_response.status_code == 200:
                health = health_response.json()
        except Exception:  # pragma: no cover - health is advisory here
            pass

        reseed = await _reset_seeded_state(client)

        run_id = new_run_id()
        results: Dict[str, Dict[str, Any]] = {}
        failures: Dict[str, str] = {}

        # Baseline snapshot: a live server may already have served traffic (a
        # manual curl, a previous suite), so the metrics assertions compare a
        # delta rather than an absolute total.
        metrics_before = await _fetch_metrics(client)

        for scenario in SCENARIOS:
            payload = scenario.payload(run_id)
            response = await client.post(ANALYZE_PATH, payload)
            if response.status_code != 200:
                failures[scenario.key] = f"HTTP {response.status_code}: {response.text[:400]}"
                continue
            results[scenario.key] = {"request": payload, "response": response.json()}
            # Post-processing is fire-and-forget, and an ALLOW writes to the
            # baseline the next scenario may read. Yielding lets those tasks land
            # so the scenarios stay independent rather than racing each other.
            await asyncio.sleep(0.05)

        determinism = await _probe_determinism(client, run_id)

        # The stored-transaction check needs the async writes to have completed.
        await asyncio.sleep(0.4)
        stored: Dict[str, Optional[Dict[str, Any]]] = {}
        for scenario in SCENARIOS:
            captured = results.get(scenario.key)
            if not captured:
                continue
            txn_id = captured["request"]["transaction_id"]
            stored[scenario.key] = await _fetch_transaction(client, txn_id)

        metrics = await _fetch_metrics(client)

        return {
            "mode": client.mode, "health": health, "run_id": run_id,
            "results": results, "failures": failures,
            "determinism": determinism, "stored": stored,
            "metrics": metrics, "metrics_before": metrics_before,
            "reseed": reseed,
        }
    finally:
        await close()


async def _reset_seeded_state(client: _Client) -> Optional[Dict[str, Any]]:
    """Restore the seeded baselines before the batch, via ``POST /api/v1/bootstrap``.

    Without this the suite passes once and then quietly stops testing what it
    claims. An ALLOW *teaches*: scenario 6 pays from a new city, and if that is
    allowed the city joins the user's trusted locations, so on the next run
    ``LOCATION_CHANGED`` no longer fires. Scenario 4's stranger becomes a saved
    contact the same way. Prior load tests and manual curls contaminate the same
    state.

    Going through the endpoint rather than importing the bootstrap directly is
    deliberate — it runs inside the server process against the server's own
    datastore clients, so it works identically for a live server and for the
    in-memory fallbacks, where a test-side client would be writing to a
    completely different set of dictionaries.

    ``max_transactions=0`` skips the 100k-row historical load, which nothing here
    reads, and turns a minute into under a second.
    """
    try:
        response = await client.post("/api/v1/bootstrap?max_transactions=0", {})
    except Exception as exc:  # pragma: no cover - environment dependent
        pytest.skip(f"could not reset seeded state via /api/v1/bootstrap: {exc}")
    if response.status_code != 200:
        pytest.skip(
            "POST /api/v1/bootstrap did not succeed "
            f"(HTTP {response.status_code}: {response.text[:300]}) — without a reset "
            "the scenario expectations cannot be trusted, since learned state from a "
            "previous run may already have absorbed the signals they assert on."
        )
    # Redis writes in the bootstrap are awaited, but give the event loop a beat
    # before the first analysis reads them back.
    await asyncio.sleep(0.2)
    return response.json().get("summary")


async def _fetch_metrics(client: _Client) -> Optional[Dict[str, Any]]:
    try:
        response = await client.get("/metrics")
        if response.status_code == 200:
            return response.json()
    except Exception:  # pragma: no cover - metrics are advisory for most tests
        pass
    return None


async def _probe_determinism(client: _Client, run_id: str) -> List[Dict[str, Any]]:
    """Send one identical request repeatedly and collect the per-agent scores."""
    user = seeded_user(DETERMINISM_USER)
    scores: List[Dict[str, Any]] = []
    for _ in range(DETERMINISM_REPEATS):
        payload = build_request(
            user, run_id,
            receiver_vpa=user.favorite_vpa,
            amount=505.0,
            merchant_name=user.favorite_merchant,
            merchant_category="SHOPPING",
            hour=11,
            message="Repeat order",
            interaction_block=interaction(dwell_ms=2500, entry_ms=2000, pause_ms=500, verified=True),
            txn_prefix="DET",
        )
        response = await client.post(ANALYZE_PATH, payload)
        if response.status_code != 200:
            break
        body = response.json()
        scores.append({
            "risk_score": body["risk_score"],
            "decision": body["decision"],
            **body.get("agent_scores", {}),
        })
    return scores


async def _fetch_transaction(
    client: _Client, transaction_id: str, attempts: int = 6
) -> Optional[Dict[str, Any]]:
    """Poll ``GET /transaction/{id}`` until the async write lands, or give up.

    Polling rather than a fixed sleep: the write is deliberately off the response
    path (§8), so how long it takes depends on the datastore, and a hard-coded
    wait would either be flaky or slow.
    """
    for attempt in range(attempts):
        response = await client.get(f"/api/v1/transaction/{transaction_id}")
        if response.status_code == 200:
            return response.json()
        await asyncio.sleep(0.15 * (attempt + 1))
    return None


@pytest.fixture(scope="module")
def run() -> Dict[str, Any]:
    """Execute all twelve scenarios once and hand the captured results to the tests."""
    try:
        import httpx  # noqa: F401
    except ImportError:  # pragma: no cover
        pytest.skip("httpx is required for the integration suite (pip install httpx)")

    outcome = asyncio.run(_execute())
    _print_table(outcome)
    return outcome


def _result(run: Dict[str, Any], scenario: Scenario) -> Dict[str, Any]:
    if scenario.key in run["failures"]:
        pytest.fail(f"{scenario.label}: /analyze failed — {run['failures'][scenario.key]}")
    captured = run["results"].get(scenario.key)
    if captured is None:
        pytest.fail(f"{scenario.label}: no response captured")
    return captured["response"]


def _print_table(run: Dict[str, Any]) -> None:
    print("\n" + "=" * 112)
    print(f"FIGMENT — 12 reference scenarios  ({run['mode']}, run {run['run_id']})")
    if run["health"]:
        health = run["health"]
        print(f"  stores: mongodb={health.get('mongodb')}  redis={health.get('redis')}  "
              f"neo4j={health.get('neo4j')}  behavior_model={health.get('behavior_model_version')}")
    if run.get("reseed"):
        reseed = run["reseed"]
        print(f"  reseed: {reseed.get('users_loaded')} users, "
              f"{reseed.get('contacts_loaded')} contacts, "
              f"{reseed.get('merchants_loaded')} merchants, "
              f"{reseed.get('graph_nodes')} graph nodes / {reseed.get('graph_edges')} edges")
    print("=" * 112)
    header = (f"{'#':<3} {'scenario':<34} {'exp':<9} {'got':<9} {'score':>6} "
              f"{'bonus':>6} {'ms':>6}  {'P/B/N/Bio':<26} rules")
    print(header)
    print("-" * 112)
    for scenario in SCENARIOS:
        captured = run["results"].get(scenario.key)
        if not captured:
            print(f"{scenario.number:<3} {scenario.title[:34]:<34} "
                  f"{scenario.expected_decision:<9} {'FAILED':<9}  "
                  f"{run['failures'].get(scenario.key, '')[:60]}")
            continue
        body = captured["response"]
        agents = body.get("agent_scores", {})
        agent_text = (f"{agents.get('pattern', 0):.0f}/{agents.get('behavior', 0):.0f}/"
                      f"{agents.get('network', 0):.0f}/{agents.get('biometric', 0):.0f}")
        match = "OK " if body["decision"] == scenario.expected_decision else "DIFF"
        print(f"{scenario.number:<3} {scenario.title[:34]:<34} "
              f"{scenario.expected_decision:<9} {body['decision']:<9} "
              f"{body['risk_score']:>6.1f} {body.get('rule_bonus', 0):>6.0f} "
              f"{body.get('latency_ms', 0):>6.1f}  {agent_text:<26} "
              f"{','.join(body.get('rules_triggered', [])) or '-'}  [{match}]")
    print("-" * 112)
    if run["determinism"]:
        for agent in ("pattern", "behavior", "network", "biometric"):
            values = [row.get(agent, 0.0) for row in run["determinism"]]
            spread = max(values) - min(values)
            print(f"  determinism {agent:<10} spread={spread:>6.2f}  "
                  f"min={min(values):>6.2f} max={max(values):>6.2f}")
        totals = [row["risk_score"] for row in run["determinism"]]
        print(f"  determinism {'FINAL':<10} spread={max(totals) - min(totals):>6.2f}  "
              f"values={[round(v, 2) for v in totals]}")
    if run["metrics"]:
        metrics = run["metrics"]
        print(f"  metrics: requests={metrics.get('total_requests')} "
              f"avg={metrics.get('average_latency_ms')}ms p95={metrics.get('p95_latency_ms')}ms "
              f"cache_hit_rate={metrics.get('cache_hit_rate')}")
    print("=" * 112 + "\n")


# ─────────────────────────────────────────────────────────────────
# Per-scenario assertions
# ─────────────────────────────────────────────────────────────────
_IDS = [f"{s.number:02d}-{s.key}" for s in SCENARIOS]


@pytest.mark.parametrize("scenario", SCENARIOS, ids=_IDS)
def test_required_rules_fire(run, scenario: Scenario):
    """Every rule the scenario is designed to trigger must actually trigger.

    This is the strictest assertion in the suite, and the most useful: the rule
    set is hand-computable from the payload and the seeded baseline, so a miss
    means either the seeding drifted or a rule regressed — both silent otherwise,
    because the decision can stay the same while the reasoning falls apart.
    """
    body = _result(run, scenario)
    fired = set(body.get("rules_triggered", []))
    missing = scenario.required_rules - fired
    assert not missing, (
        f"{scenario.label}: expected rules did not fire: {sorted(missing)}. "
        f"Actually fired: {sorted(fired) or 'none'}. "
        f"Scenario intent: {scenario.notes}"
    )


@pytest.mark.parametrize("scenario", SCENARIOS, ids=_IDS)
def test_forbidden_rules_silent(run, scenario: Scenario):
    """Rules that must *not* fire — the false-positive guard.

    Scenario 3 is the one to watch: a new shop must not be penalised for not
    being a saved contact. Scenario 7 covers the client-hint override.
    """
    body = _result(run, scenario)
    fired = set(body.get("rules_triggered", []))
    unexpected = scenario.forbidden_rules & fired
    assert not unexpected, (
        f"{scenario.label}: rules fired that must not: {sorted(unexpected)}. "
        f"All fired: {sorted(fired)}. Scenario intent: {scenario.notes}"
    )


@pytest.mark.parametrize("scenario", SCENARIOS, ids=_IDS)
def test_rule_bonus_is_exact(run, scenario: Scenario):
    """The bonus must equal the hand-computed sum for the scenario's rules.

    Separate from the rule-set check because the two fail for different reasons:
    the same rules firing with a different total means a bonus was re-weighted in
    config, which changes every threshold in the system.
    """
    body = _result(run, scenario)
    actual = float(body.get("rule_bonus", 0.0))
    assert actual == pytest.approx(scenario.expected_rule_bonus, abs=0.01), (
        f"{scenario.label}: rule_bonus {actual} != expected "
        f"{scenario.expected_rule_bonus} for rules {sorted(body.get('rules_triggered', []))}"
    )


@pytest.mark.parametrize("scenario", SCENARIOS, ids=_IDS)
def test_decision_within_band(run, scenario: Scenario):
    """The decision must land inside the scenario's acceptable band."""
    body = _result(run, scenario)
    decision = body["decision"]
    assert decision in scenario.acceptable_decisions, (
        f"{scenario.label}: decision {decision} outside acceptable "
        f"{sorted(scenario.acceptable_decisions)} (score {body['risk_score']}, "
        f"agents {body.get('agent_scores')}, rules {body.get('rules_triggered')})"
    )
    if STRICT_BANDS:
        assert decision == scenario.expected_decision, (
            f"{scenario.label}: strict mode — expected {scenario.expected_decision}, "
            f"got {decision} at score {body['risk_score']}"
        )


@pytest.mark.parametrize("scenario", SCENARIOS, ids=_IDS)
def test_explanation_is_populated(run, scenario: Scenario):
    """Spec §14: every decision must arrive with a usable explanation.

    An unexplained BLOCK is not shippable — someone's payment was refused and the
    support desk needs to be able to say why.
    """
    body = _result(run, scenario)
    explanation = body.get("explanation")
    assert explanation, f"{scenario.label}: response carries no explanation block"

    assert explanation.get("summary"), f"{scenario.label}: explanation.summary is empty"
    assert explanation.get("recommended_action"), (
        f"{scenario.label}: explanation.recommended_action is empty"
    )
    assert explanation.get("decision") == body["decision"], (
        f"{scenario.label}: explanation.decision {explanation.get('decision')} "
        f"disagrees with response decision {body['decision']}"
    )
    assert explanation.get("risk_score") == pytest.approx(body["risk_score"], abs=0.01)

    reasons = explanation.get("top_reasons") or []
    for reason in reasons:
        assert reason.get("agent"), f"{scenario.label}: a reason has no agent attribution"
        assert reason.get("reason"), f"{scenario.label}: a reason has empty text"

    # Conditional, because "nothing to report" is a legitimate state: the engine
    # only names a driver when something actually scored. Asserting
    # unconditionally would demand the service invent an attribution for a
    # transaction that raised no signal at all.
    has_signal = bool(body.get("rules_triggered")) or any(
        float(score) > 0 for score in body.get("agent_scores", {}).values()
    )
    if has_signal:
        assert reasons, (
            f"{scenario.label}: agents scored {body.get('agent_scores')} and rules "
            f"{body.get('rules_triggered')} fired, but no reasons were returned"
        )
        assert explanation.get("primary_driver"), (
            f"{scenario.label}: primary_driver missing — the explanation cannot say "
            f"which signal drove a score of {body['risk_score']}"
        )
        kind = str(explanation["primary_driver"]).partition(":")[0]
        assert kind in {"AGENT", "RULE"}, (
            f"{scenario.label}: primary_driver '{explanation['primary_driver']}' is "
            f"not of the form AGENT:<name> or RULE:<name>"
        )
    assert set(explanation.get("rules_triggered") or []) == set(body.get("rules_triggered") or []), (
        f"{scenario.label}: explanation.rules_triggered disagrees with the response"
    )

    contact = explanation.get("contact_context") or {}
    assert "receiver_in_contacts" in contact, (
        f"{scenario.label}: contact_context missing receiver_in_contacts"
    )
    assert contact.get("contact_source") in {"CLIENT_HINT", "INFERRED", "UNKNOWN"}, (
        f"{scenario.label}: unexpected contact_source {contact.get('contact_source')}"
    )


@pytest.mark.parametrize("scenario", SCENARIOS, ids=_IDS)
def test_fusion_arithmetic_reconciles(run, scenario: Scenario):
    """The published breakdown must add up to the published score.

    Spec §7 fixes the weights at 30/35/25/10. This checks the response is
    internally consistent — each agent's contribution equals score × weight, the
    subtotal is their sum, and subtotal + rule_bonus clamps to the final score.
    An explainability panel that does not reconcile is worse than none.
    """
    body = _result(run, scenario)
    contributions = body.get("weighted_contributions")
    assert contributions, f"{scenario.label}: no weighted_contributions returned"

    agents = contributions.get("agents") or {}
    assert set(agents) == set(SPEC_WEIGHTS), (
        f"{scenario.label}: expected agents {sorted(SPEC_WEIGHTS)}, got {sorted(agents)}"
    )

    for name, expected_weight in SPEC_WEIGHTS.items():
        entry = agents[name]
        assert entry["weight"] == pytest.approx(expected_weight, abs=1e-6), (
            f"{scenario.label}: {name} weight {entry['weight']} != spec {expected_weight}"
        )
        assert entry["raw_score"] == pytest.approx(body["agent_scores"][name], abs=0.01), (
            f"{scenario.label}: {name} raw_score disagrees with agent_scores"
        )
        assert entry["contribution"] == pytest.approx(
            entry["raw_score"] * expected_weight, abs=0.02
        ), f"{scenario.label}: {name} contribution is not raw_score x weight"

    subtotal = sum(entry["contribution"] for entry in agents.values())
    assert contributions["weighted_subtotal"] == pytest.approx(subtotal, abs=0.05), (
        f"{scenario.label}: weighted_subtotal {contributions['weighted_subtotal']} "
        f"!= sum of contributions {subtotal:.2f}"
    )
    assert contributions["rule_bonus"] == pytest.approx(body["rule_bonus"], abs=0.01)

    expected_final = min(100.0, max(0.0, subtotal + body["rule_bonus"]))
    assert contributions["final_risk_score"] == pytest.approx(expected_final, abs=0.05), (
        f"{scenario.label}: final_risk_score {contributions['final_risk_score']} "
        f"!= clamp(subtotal + bonus) = {expected_final:.2f}"
    )
    assert body["risk_score"] == pytest.approx(expected_final, abs=0.05)


@pytest.mark.parametrize("scenario", SCENARIOS, ids=_IDS)
def test_decision_matches_thresholds(run, scenario: Scenario):
    """The decision must follow from the score by the §8 thresholds.

    ALLOW ≤ 34, CHALLENGE ≤ 69, BLOCK above. Independent of whether the score
    itself is the one we wanted — this catches the threshold table drifting away
    from the spec.
    """
    body = _result(run, scenario)
    score = body["risk_score"]
    expected = "ALLOW" if score <= 34 else ("CHALLENGE" if score <= 69 else "BLOCK")
    assert body["decision"] == expected, (
        f"{scenario.label}: score {score} should map to {expected}, got {body['decision']}"
    )


@pytest.mark.parametrize("scenario", SCENARIOS, ids=_IDS)
def test_transaction_is_persisted(run, scenario: Scenario):
    """Spec §8: the decision must be retrievable afterwards.

    Also proves the fire-and-forget write actually completed rather than being
    dropped when the response returned — the failure mode of an unawaited task.
    """
    stored = run["stored"].get(scenario.key)
    request = run["results"][scenario.key]["request"]
    assert stored is not None, (
        f"{scenario.label}: GET /api/v1/transaction/{request['transaction_id']} "
        f"never returned the record — the async persistence step did not land"
    )
    assert stored.get("transaction_id") == request["transaction_id"]
    assert stored.get("user_id") == request["user_id"]
    body = _result(run, scenario)
    assert stored.get("decision") == body["decision"], (
        f"{scenario.label}: stored decision {stored.get('decision')} "
        f"differs from the served decision {body['decision']}"
    )


# ─────────────────────────────────────────────────────────────────
# Cross-scenario properties — the ones that matter most
# ─────────────────────────────────────────────────────────────────
def test_no_fraud_scenario_is_allowed(run):
    """The safety property: not one of the five scams may be waved through.

    Asserted across all of them at once, so the failure message names every scam
    that slipped through rather than only the first.
    """
    allowed = []
    for scenario in FRAUD_SCENARIOS:
        body = _result(run, scenario)
        if body["decision"] == "ALLOW":
            allowed.append(
                f"{scenario.label} (score {body['risk_score']}, "
                f"agents {body.get('agent_scores')}, rules {body.get('rules_triggered')})"
            )
    assert not allowed, "Fraud scenarios were ALLOWed:\n  " + "\n  ".join(allowed)


def test_no_legitimate_scenario_is_blocked(run):
    """The availability property: no genuine payment may be refused.

    Friction on a legitimate transaction is a design choice; blocking one is a
    customer whose rent did not go through.
    """
    blocked = []
    for scenario in LEGITIMATE_SCENARIOS:
        body = _result(run, scenario)
        if body["decision"] == "BLOCK":
            blocked.append(
                f"{scenario.label} (score {body['risk_score']}, "
                f"agents {body.get('agent_scores')}, rules {body.get('rules_triggered')})"
            )
    assert not blocked, "Legitimate scenarios were BLOCKed:\n  " + "\n  ".join(blocked)


def test_fraud_separates_from_the_clean_baseline(run):
    """Every scam must score above the clean reference transaction.

    Weaker than a fixed threshold and much more informative: it asks whether the
    model *discriminates*, which is the actual question, and it stays valid if the
    absolute scores shift after a retrain.
    """
    baseline = _result(run, SCENARIOS[0])["risk_score"]
    margins = {}
    for scenario in FRAUD_SCENARIOS:
        score = _result(run, scenario)["risk_score"]
        margins[scenario.label] = round(score - baseline, 2)
    print(f"\n  separation from clean baseline ({baseline:.1f}): {margins}")
    weak = {label: margin for label, margin in margins.items() if margin <= 0}
    assert not weak, (
        f"Fraud scored at or below the clean baseline of {baseline}: {weak}. "
        f"The system is not discriminating fraud from normal traffic."
    )


def test_deterministic_agents_are_deterministic(run):
    """Pattern and Network must return identical scores for identical input.

    Both are pure functions of the request — a TF-IDF classification of the
    message, and a graph lookup. Any spread there is a real bug: caching,
    ordering, or state leaking between requests.

    Behavior and Biometric are reported rather than asserted. Behavior legitimately
    moves because the velocity counters advance with each request. Biometric is
    the unimplemented agent (spec §7 has it contributing 0 until built); it is
    currently backed by an artifact fed partly random input, so at weight 0.10 it
    can move the final score by up to 10 points. That is measured here so the
    number is on the record instead of being discovered as flakiness.
    """
    samples = run["determinism"]
    if len(samples) < 2:
        pytest.skip("determinism probe did not collect enough samples")

    report: Dict[str, float] = {}
    for agent in ("pattern", "behavior", "network", "biometric"):
        values = [float(row.get(agent, 0.0)) for row in samples]
        report[agent] = round(max(values) - min(values), 4)

    finals = [float(row["risk_score"]) for row in samples]
    final_spread = round(max(finals) - min(finals), 4)
    print(f"\n  agent score spread over {len(samples)} identical requests: {report}")
    print(f"  final score spread: {final_spread} "
          f"(stdev {statistics.pstdev(finals):.2f}) values={[round(v, 2) for v in finals]}")

    assert report["pattern"] == 0.0, (
        f"Pattern Agent returned {report['pattern']} points of spread on identical "
        f"input — message classification must be deterministic"
    )
    assert report["network"] == 0.0, (
        f"Network Agent returned {report['network']} points of spread on identical "
        f"input — graph lookups must be deterministic"
    )

    # Biometric is weighted 0.10, so it cannot move the final score by more than
    # 10 points. Anything beyond that means non-determinism from somewhere else.
    biometric_ceiling = 10.0 * 1.05
    assert report["biometric"] <= 100.0, "biometric score left the 0-100 range"
    if final_spread > biometric_ceiling:
        behaviour_headroom = report["behavior"] * 0.35
        assert final_spread <= biometric_ceiling + behaviour_headroom + 0.5, (
            f"Final score varied by {final_spread} points across identical requests, "
            f"more than the {biometric_ceiling:.1f} explainable by the unimplemented "
            f"Biometric Agent plus {behaviour_headroom:.1f} from velocity-driven "
            f"Behavior drift. Something else in the pipeline is non-deterministic."
        )


def test_every_spec_scenario_is_covered(run):
    """All twelve §15 scenarios ran, and none errored."""
    assert len(SCENARIOS) == 12, f"expected 12 scenarios, found {len(SCENARIOS)}"
    assert not run["failures"], (
        "Scenarios failed to execute: "
        + "; ".join(f"{key}: {reason}" for key, reason in run["failures"].items())
    )
    assert len(run["results"]) == 12
    numbers = sorted(s.number for s in SCENARIOS)
    assert numbers == list(range(1, 13)), f"scenario numbering has gaps: {numbers}"
    users = [s.user_id for s in SCENARIOS]
    assert len(set(users)) == len(users), (
        f"scenarios share users, so an ALLOW in one can train the baseline of "
        f"another: {users}"
    )


def test_metrics_reflect_the_run(run):
    """``/metrics`` must account for the traffic just sent, and report latency.

    The endpoint reads in-process counters, so it can only be right if the
    recording hook on the serving path fired for every request. Compared as a
    delta against a snapshot taken before the batch, because a live server may
    have served other traffic first.
    """
    metrics = run["metrics"]
    if metrics is None:
        pytest.skip("/metrics did not respond")
    before = run["metrics_before"] or {}

    sent = len(run["results"]) + len(run["determinism"])
    served = metrics["total_requests"] - int(before.get("total_requests", 0))
    assert served >= sent, (
        f"/metrics recorded {served} new requests but at least {sent} were served — "
        f"the metrics hook is not firing on every request"
    )
    assert metrics["latency_sample_size"] >= min(sent, 10_000)
    assert metrics["average_latency_ms"] > 0, "latency is not being measured"
    assert metrics["p50_latency_ms"] <= metrics["p95_latency_ms"] <= metrics["max_latency_ms"], (
        f"latency percentiles are not ordered: p50={metrics['p50_latency_ms']} "
        f"p95={metrics['p95_latency_ms']} max={metrics['max_latency_ms']}"
    )

    new_errors = metrics["errors"] - int(before.get("errors", 0))
    assert new_errors == 0, f"/analyze raised {new_errors} errors during the run"

    decisions = metrics["decision_distribution"]
    assert sum(decisions.values()) == metrics["total_requests"], (
        f"decision counts {decisions} do not add up to "
        f"{metrics['total_requests']} requests"
    )
    assert metrics["active_weights"] == pytest.approx(SPEC_WEIGHTS), (
        f"active fusion weights {metrics['active_weights']} differ from spec {SPEC_WEIGHTS}"
    )

    print(f"\n  /metrics: avg={metrics['average_latency_ms']}ms "
          f"p50={metrics['p50_latency_ms']}ms p95={metrics['p95_latency_ms']}ms "
          f"p99={metrics['p99_latency_ms']}ms max={metrics['max_latency_ms']}ms "
          f"target_met={metrics['meets_latency_target']} "
          f"(§16 targets: avg<{metrics['target_average_latency_ms']}ms, "
          f"p95<{metrics['target_p95_latency_ms']}ms)")

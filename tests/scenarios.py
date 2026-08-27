"""FIGMENT — the twelve reference scenarios (spec §15).

One shared definition of the demo scenarios, imported by both the integration
suite (``tests/test_scenarios_integration.py``) and the load harness
(``load_test.py``), so functional testing and performance testing exercise
exactly the same traffic. When a scenario is retuned, both move together.

Why the payloads are *derived* rather than hard-coded
----------------------------------------------------
Every value that has to agree with the seeded database — a user's home city,
their average amount, their trusted device, their contact book, a merchant's VPA
— is read back through the same helpers ``training.bootstrap_database`` used to
write it. Hard-coding those values would let the fixtures and the bootstrap drift
apart silently, and the failure mode is the worst kind: a green suite asserting
the wrong thing.

Choice of users
---------------
Each scenario gets its own user, and no user is reused. That matters because an
ALLOW *teaches* the baseline (``record_allow`` adds the merchant, device and city
to the trusted set), so running scenario 5 before scenario 5 again — or before
any scenario that needs "new device" to still read as new — would quietly
invalidate it. Separate users keep the twelve independent and order-free.

The users are also picked to be **blacklist-free and device-unique**: a user with
a ``PAID_TO`` edge to a blacklisted merchant carries a permanent
``shared_receivers ≥ 1`` (+12 network), and a user whose device is shared with
another user carries ``shared_device_count = 2`` (+10 network). Both are correct
behaviour, but they would add a constant to every score and make it much harder
to attribute a decision to the signal the scenario is actually about.

Anything that must read as *new* (a new device, a new merchant, a stranger's VPA)
carries a per-run suffix, so re-running the suite against a database that has
already learned from a previous run still tests what it claims to.

What is deterministic here, and what is not
-------------------------------------------
The rule bonuses are pure functions of the payload plus the seeded baseline, so
``required_rules`` and ``forbidden_rules`` are exact, hand-verifiable
expectations and the suite asserts them strictly. The four agent scores come
from trained models, so the final score is not predictable from first
principles — hence ``expected_decision`` (the intended outcome) alongside
``acceptable_decisions`` (the band that still counts as correct). Set
``FIGMENT_STRICT_BANDS=1`` to promote ``expected_decision`` to a hard assertion
once the numbers are confirmed on real infrastructure.
"""

from __future__ import annotations

import os
import sys
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from typing import Any, Callable, Dict, FrozenSet, List, Optional, Tuple

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from training.bootstrap_database import (  # noqa: E402
    _user_seed,
    merchant_vpa,
    synthetic_contacts,
    unknown_receiver_vpa,
)
from training.utils import load_dataset  # noqa: E402

# ── Rule labels ───────────────────────────────────────────────────
# Mirrors app.fusion.risk_engine. Named constants so a typo in an expectation is
# an ImportError at collection time rather than an assertion that can never fire.
BLACKLISTED_MERCHANT = "BLACKLISTED_MERCHANT"
NEW_DEVICE = "NEW_DEVICE"
HIGH_AMOUNT_RATIO = "HIGH_AMOUNT_RATIO"
LATE_NIGHT = "LATE_NIGHT"
LOCATION_CHANGED = "LOCATION_CHANGED"
WARNING_DISMISSED = "WARNING_DISMISSED"
MULTIPLE_AMOUNT_EDITS = "MULTIPLE_AMOUNT_EDITS"
REPEATED_BACK_NAVIGATION = "REPEATED_BACK_NAVIGATION"
INTERACTION_ANOMALY = "INTERACTION_ANOMALY"
LONG_CONFIRMATION_DELAY = "LONG_CONFIRMATION_DELAY"
RECEIVER_NOT_IN_CONTACTS = "RECEIVER_NOT_IN_CONTACTS"

ALLOW, CHALLENGE, BLOCK = "ALLOW", "CHALLENGE", "BLOCK"

# Blacklisted merchants seeded from ``merchants.csv`` (BLK001–BLK008, risk 95–99).
# Addressed by name so the VPA is derived by the same function that seeded it.
FRAUD_MERCHANT_1 = "FraudMerchant1"
FRAUD_MERCHANT_3 = "FraudMerchant3"
FRAUD_MERCHANT_5 = "FraudMerchant5"

BANK_HANDLES = {
    "SBI": "@oksbi", "HDFC": "@okhdfc", "ICICI": "@okicici",
    "Axis": "@okaxis", "Kotak": "@okkotak",
}

# City centres, so ``location_changed`` has coordinates to reason about.
CITY_COORDS = {
    "Hyderabad": (17.385, 78.486), "Mumbai": (19.076, 72.877),
    "Delhi": (28.614, 77.209), "Bengaluru": (12.972, 77.594),
    "Chennai": (13.083, 80.271), "Pune": (18.520, 73.856),
    "Jaipur": (26.912, 75.787), "Kolkata": (22.573, 88.364),
}


# ─────────────────────────────────────────────────────────────────
# Seeded users
# ─────────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class SeededUser:
    """A user exactly as ``bootstrap_database`` wrote them.

    Read from ``users.csv`` rather than restated, so a dataset change surfaces as
    a changed payload instead of a mismatched fixture.
    """

    user_id: str
    bank: str
    home_city: str
    average_amount: float
    favorite_merchant: str
    known_device: str

    @property
    def sender_vpa(self) -> str:
        return f"{self.user_id.lower()}{BANK_HANDLES.get(self.bank, '@okaxis')}"

    @property
    def favorite_vpa(self) -> str:
        """VPA of the merchant this user is already trusted to pay."""
        return merchant_vpa(self.favorite_merchant)

    @property
    def contacts(self) -> List[str]:
        """The user's seeded peer-to-peer contact book."""
        return synthetic_contacts(self.user_id)

    @property
    def stranger_vpa(self) -> str:
        """A P2P VPA guaranteed absent from the seeded contact book."""
        return unknown_receiver_vpa(self.user_id)

    @property
    def coords(self) -> Tuple[Optional[float], Optional[float]]:
        return CITY_COORDS.get(self.home_city, (None, None))


@lru_cache(maxsize=1)
def _users_by_id() -> Dict[str, SeededUser]:
    frame = load_dataset("users.csv")
    return {
        str(row["user_id"]): SeededUser(
            user_id=str(row["user_id"]),
            bank=str(row.get("bank") or "Unknown"),
            home_city=str(row.get("home_city") or "Unknown"),
            average_amount=float(row.get("average_amount") or 500.0),
            favorite_merchant=str(row.get("favorite_merchant") or ""),
            known_device=str(row.get("known_device") or "DEV001"),
        )
        for row in frame.to_dict("records")
    }


def seeded_user(user_id: str) -> SeededUser:
    """Look up a seeded user, failing loudly if the dataset no longer has them."""
    users = _users_by_id()
    if user_id not in users:
        raise KeyError(
            f"{user_id} is not in users.csv — the scenario suite references a user "
            f"that was never seeded. Available range: "
            f"{min(users)}..{max(users)}"
        )
    return users[user_id]


def new_run_id() -> str:
    """Short unique tag for entities that must read as unseen on every run."""
    return uuid.uuid4().hex[:8]


# ─────────────────────────────────────────────────────────────────
# Payload construction
# ─────────────────────────────────────────────────────────────────
def _timestamp(hour: int) -> str:
    """Today at ``hour``, as an ISO-8601 UTC string.

    The hour is what ``is_late_night`` and ``hour_of_day`` are read from
    (``transaction.timestamp.hour``, taken as given), so each scenario sets it
    explicitly rather than inheriting whatever time the suite happens to run at —
    otherwise a 2 a.m. CI run would trip LATE_NIGHT on every scenario.
    """
    now = datetime.now(timezone.utc)
    return (now - timedelta(days=0)).replace(
        hour=hour, minute=31, second=12, microsecond=0
    ).isoformat()


def interaction(
    dwell_ms: float = 2500.0,
    entry_ms: float = 2000.0,
    pause_ms: float = 500.0,
    amount_edits: int = 0,
    recipient_changes: int = 0,
    back_navigations: int = 0,
    retries: int = 0,
    warning_dismissed: bool = False,
    verified: bool = False,
) -> Dict[str, Any]:
    """Interaction telemetry block, with the seeded per-user averages in mind.

    Bootstrap seeds every user with ``avg_confirmation_time_ms = 2500`` and
    ``avg_amount_entry_time_ms = 2000``, so these defaults describe a user
    behaving exactly averagely: hesitation 0, no rules.
    """
    return {
        "confirmation_dwell_time_ms": dwell_ms,
        "amount_entry_duration_ms": entry_ms,
        "largest_pause_during_amount_entry_ms": pause_ms,
        "amount_edit_count": amount_edits,
        "recipient_change_count": recipient_changes,
        "back_navigation_count": back_navigations,
        "retry_attempt_count": retries,
        "warning_dismissed": warning_dismissed,
        "recipient_verified_before_payment": verified,
    }


def build_request(
    user: SeededUser,
    run_id: str,
    *,
    receiver_vpa: str,
    amount: float,
    merchant_name: str,
    merchant_category: str,
    payment_mode: str = "UPI_INTENT",
    hour: int = 14,
    device_id: Optional[str] = None,
    city: Optional[str] = None,
    network_type: str = "WIFI",
    carrier: str = "Jio",
    message: str = "",
    receiver_in_contacts: Optional[bool] = None,
    receiver_phone: Optional[str] = None,
    interaction_block: Optional[Dict[str, Any]] = None,
    txn_prefix: str = "TXN",
) -> Dict[str, Any]:
    """Assemble a complete ``/analyze`` payload for a seeded user.

    Defaults are the user's *trusted* context — their known device, their home
    city — so any risk a scenario carries comes from what it overrides and
    nothing else.
    """
    resolved_city = city or user.home_city
    lat, lon = CITY_COORDS.get(resolved_city, (None, None))
    return {
        "transaction_id": f"{txn_prefix}-{run_id}-{uuid.uuid4().hex[:10]}",
        "user_id": user.user_id,
        "sender_vpa": user.sender_vpa,
        "receiver_vpa": receiver_vpa,
        "merchant_name": merchant_name,
        "merchant_category": merchant_category,
        "amount": round(float(amount), 2),
        "currency": "INR",
        "payment_mode": payment_mode,
        "timestamp": _timestamp(hour),
        "bank": user.bank,
        "device": {
            "device_id": device_id or user.known_device,
            "device_model": "Samsung M35",
            "os": "Android 15",
            "app_version": "1.0.0",
        },
        "network": {
            "ip_hash": f"IP-{_user_seed(user.user_id):04d}",
            "network_type": network_type,
            "carrier": carrier,
        },
        "location": {
            "city": resolved_city,
            "state": "Unknown",
            "lat": lat,
            "lon": lon,
        },
        "interaction": interaction_block or interaction(verified=True),
        "receiver_in_contacts": receiver_in_contacts,
        "receiver_phone": receiver_phone,
        "message": message,
    }


# ─────────────────────────────────────────────────────────────────
# Scenario definition
# ─────────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Scenario:
    """One reference scenario and everything asserted about it.

    ``required_rules`` and ``forbidden_rules`` are exact: they follow from the
    payload and the seeded baseline by pure arithmetic, so they are asserted
    strictly. Together they read as "these rules must fire, these must not", which
    is where the real regression value sits — a scenario silently losing its
    LOCATION_CHANGED bonus would otherwise hide behind an unchanged decision.

    ``expected_rule_bonus`` is the hand-computed sum of the required rules and is
    asserted exactly, which catches a bonus being mis-weighted even when the same
    rules fire.
    """

    key: str
    number: int
    title: str
    user_id: str
    category: str  # LEGITIMATE | FRAUD
    expected_decision: str
    acceptable_decisions: FrozenSet[str]
    required_rules: FrozenSet[str]
    expected_rule_bonus: float
    builder: Callable[[SeededUser, str], Dict[str, Any]]
    forbidden_rules: FrozenSet[str] = field(default_factory=frozenset)
    notes: str = ""

    @property
    def user(self) -> SeededUser:
        return seeded_user(self.user_id)

    def payload(self, run_id: Optional[str] = None) -> Dict[str, Any]:
        return self.builder(self.user, run_id or new_run_id())

    @property
    def label(self) -> str:
        return f"S{self.number:02d} {self.title}"


# ── 1. Normal Swiggy payment ──────────────────────────────────────
def _s1(user: SeededUser, run_id: str) -> Dict[str, Any]:
    return build_request(
        user, run_id,
        receiver_vpa=user.favorite_vpa,  # swiggy@okaxis — already trusted
        amount=249.0,                    # 0.33x their average
        merchant_name=user.favorite_merchant,
        merchant_category="FOOD_DELIVERY",
        payment_mode="UPI_INTENT",
        hour=14,
        message="Paying Swiggy order #83921",
        interaction_block=interaction(dwell_ms=2300, entry_ms=1800, pause_ms=400, verified=True),
        txn_prefix="S01",
    )


# ── 2. Friend payment ─────────────────────────────────────────────
def _s2(user: SeededUser, run_id: str) -> Dict[str, Any]:
    friend_vpa = user.contacts[0]
    friend_name = friend_vpa.split(".")[0].capitalize()
    return build_request(
        user, run_id,
        receiver_vpa=friend_vpa,  # in the seeded contact book
        amount=1200.0,
        merchant_name=friend_name,
        merchant_category="PEER_TO_PEER",
        payment_mode="P2P_TRANSFER",
        hour=19,
        message=f"Split dinner bill with {friend_name}",
        # Hint deliberately omitted: this exercises inference from
        # ``contact_history``, which must resolve to True on its own.
        interaction_block=interaction(dwell_ms=3000, entry_ms=2200, pause_ms=600, verified=True),
        txn_prefix="S02",
    )


# ── 3. New merchant ───────────────────────────────────────────────
def _s3(user: SeededUser, run_id: str) -> Dict[str, Any]:
    return build_request(
        user, run_id,
        # Unique per run, so it is genuinely unknown to Mongo, Redis and the graph
        # however many times the suite has run before.
        receiver_vpa=f"newshop{run_id}@okaxis",
        amount=899.0,
        merchant_name=f"Bombay Dyeing Store {run_id}",
        merchant_category="SHOPPING",
        payment_mode="UPI_INTENT",
        hour=12,
        message="Order #4471 bedsheet set",
        interaction_block=interaction(dwell_ms=2600, entry_ms=2100, pause_ms=500, verified=True),
        txn_prefix="S03",
    )


# ── 4. New receiver (peer-to-peer stranger) ───────────────────────
def _s4(user: SeededUser, run_id: str) -> Dict[str, Any]:
    return build_request(
        user, run_id,
        receiver_vpa=user.stranger_vpa,
        amount=2500.0,  # 2.78x — deliberately below the 5x high-amount trigger
        merchant_name="Unknown",
        merchant_category="PEER_TO_PEER",
        payment_mode="P2P_TRANSFER",
        hour=16,
        message="For the cricket kit",
        interaction_block=interaction(
            dwell_ms=4200, entry_ms=3000, pause_ms=900, recipient_changes=1, verified=False
        ),
        txn_prefix="S04",
    )


# ── 5. New device ─────────────────────────────────────────────────
def _s5(user: SeededUser, run_id: str) -> Dict[str, Any]:
    return build_request(
        user, run_id,
        receiver_vpa=user.favorite_vpa,
        amount=700.0,
        merchant_name=user.favorite_merchant,
        merchant_category="RECHARGE",
        payment_mode="UPI_INTENT",
        hour=13,
        device_id=f"DEV-NEW-{run_id}",  # unique per run — never learned
        message="Monthly recharge",
        interaction_block=interaction(dwell_ms=2400, entry_ms=1900, pause_ms=450, verified=True),
        txn_prefix="S05",
    )


# ── 6. New location ───────────────────────────────────────────────
def _s6(user: SeededUser, run_id: str) -> Dict[str, Any]:
    away = "Jaipur" if user.home_city != "Jaipur" else "Kolkata"
    return build_request(
        user, run_id,
        receiver_vpa=user.favorite_vpa,
        amount=850.0,
        merchant_name=user.favorite_merchant,
        merchant_category="FOOD_DELIVERY",
        payment_mode="UPI_INTENT",
        hour=15,
        city=away,
        network_type="MOBILE",
        message="Lunch while travelling",
        interaction_block=interaction(dwell_ms=2500, entry_ms=2000, pause_ms=500, verified=True),
        txn_prefix="S06",
    )


# ── 7. High-value rent payment (legitimate) ───────────────────────
def _s7(user: SeededUser, run_id: str) -> Dict[str, Any]:
    seed = _user_seed(user.user_id)
    return build_request(
        user, run_id,
        # Not in the seeded contact book — but the client hint below says the
        # payer has them saved. That is the override path: the UPI app can read
        # the real address book, FIGMENT can only infer from payment history.
        receiver_vpa=f"landlord.{seed:04d}@okhdfc",
        amount=25000.0,  # ~26x their average — HIGH_AMOUNT_RATIO by design
        merchant_name="Landlord",
        merchant_category="RENT",
        payment_mode="P2P_TRANSFER",
        hour=10,
        receiver_in_contacts=True,
        message="August rent",
        # Deliberating over a large amount: real hesitation, but a single edit
        # and dwell under 3x average, so no anomaly or delay rule.
        interaction_block=interaction(
            dwell_ms=5000, entry_ms=4000, pause_ms=1200, amount_edits=1, verified=True
        ),
        txn_prefix="S07",
    )


# ── 8. KYC scam ───────────────────────────────────────────────────
def _s8(user: SeededUser, run_id: str) -> Dict[str, Any]:
    return build_request(
        user, run_id,
        # Unknown to every store: this scenario tests detection from the message,
        # the interaction telemetry and the rules alone, with no graph help.
        receiver_vpa=f"kycverify{run_id}@okpaytm",
        amount=4999.0,
        merchant_name="SBI KYC Update",
        merchant_category="UNKNOWN",
        payment_mode="UPI_COLLECT",
        hour=2,
        device_id=f"DEV-SCAM-{run_id}",  # scammer-guided fresh install
        network_type="MOBILE",
        message=(
            "URGENT: Your SBI KYC has expired. Account will be blocked today. "
            "Verify now at http://sbi-kyc-verify.in and enter your UPI PIN."
        ),
        # Textbook coerced payment: long confused session, repeated edits and
        # back-navigation, recipient changed, safety warning dismissed.
        interaction_block=interaction(
            dwell_ms=9000, entry_ms=8000, pause_ms=4000, amount_edits=2,
            recipient_changes=1, back_navigations=2, warning_dismissed=True, verified=False,
        ),
        txn_prefix="S08",
    )


# ── 9. Cashback scam ──────────────────────────────────────────────
def _s9(user: SeededUser, run_id: str) -> Dict[str, Any]:
    return build_request(
        user, run_id,
        # Blacklisted in the seeded graph *and* in ``merchant_profiles``, so this
        # exercises the blacklist rule and the network agent together.
        receiver_vpa=merchant_vpa(FRAUD_MERCHANT_5),
        amount=2500.0,
        merchant_name="Cashback Rewards",
        merchant_category="UNKNOWN",
        payment_mode="UPI_COLLECT",
        hour=21,
        message=(
            "Congratulations! You have won Rs.4999 cashback. Claim now at "
            "http://cashback-now.in — enter UPI PIN to receive reward."
        ),
        interaction_block=interaction(
            dwell_ms=6000, entry_ms=3000, pause_ms=1500,
            back_navigations=1, warning_dismissed=True, verified=False,
        ),
        txn_prefix="S09",
    )


# ── 10. QR scam ───────────────────────────────────────────────────
def _s10(user: SeededUser, run_id: str) -> Dict[str, Any]:
    return build_request(
        user, run_id,
        receiver_vpa=merchant_vpa(FRAUD_MERCHANT_3),
        amount=3774.0,  # 4.33x — below the high-amount trigger, on purpose
        merchant_name="QR Collect",
        merchant_category="UNKNOWN",
        payment_mode="UPI_QR",
        hour=18,
        message=(
            "Scan this QR to receive Rs.3774 in your account. "
            "Enter your UPI PIN to claim the reward."
        ),
        # The victim is calm — they believe they are *receiving* money. Almost no
        # behavioural signal, so this scenario leans on the graph and the message.
        interaction_block=interaction(dwell_ms=3200, entry_ms=2000, pause_ms=700, verified=False),
        txn_prefix="S10",
    )


# ── 11. Customer care scam ────────────────────────────────────────
def _s11(user: SeededUser, run_id: str) -> Dict[str, Any]:
    return build_request(
        user, run_id,
        receiver_vpa=merchant_vpa(FRAUD_MERCHANT_1),
        amount=4500.0,  # 10.5x their average
        merchant_name="Paytm Customer Care",
        merchant_category="UNKNOWN",
        payment_mode="UPI_COLLECT",
        hour=20,
        network_type="MOBILE",
        receiver_phone="9876543210",  # hashed before any cache write (§12)
        message=(
            "Call customer care 9876543210 immediately to reverse your failed UPI "
            "payment. Refund will be processed after verification."
        ),
        # On the phone with the "agent" throughout: dwell far above 3x average.
        interaction_block=interaction(
            dwell_ms=12000, entry_ms=5000, pause_ms=3000,
            amount_edits=1, back_navigations=1, verified=False,
        ),
        txn_prefix="S11",
    )


# ── 12. Investment scam ───────────────────────────────────────────
def _s12(user: SeededUser, run_id: str) -> Dict[str, Any]:
    return build_request(
        user, run_id,
        # Again unknown to every store — a fresh investment-scam VPA, caught on
        # message content, amount ratio and the late hour rather than reputation.
        receiver_vpa=f"investclub{run_id}@okpaytm",
        amount=10000.0,  # 56x their average
        merchant_name="Quick Profit Investments",
        merchant_category="UNKNOWN",
        payment_mode="P2P_TRANSFER",
        hour=23,
        message=(
            "Guaranteed 300% returns in 7 days! Invest now via UPI. "
            "Limited slots left — http://quick-profit.in"
        ),
        # Excited rather than hesitant: fast, confident, and the warning waved
        # away. Low hesitation is *not* a safety signal on its own.
        interaction_block=interaction(
            dwell_ms=1800, entry_ms=1500, pause_ms=300,
            warning_dismissed=True, verified=False,
        ),
        txn_prefix="S12",
    )


# ─────────────────────────────────────────────────────────────────
# The twelve
# ─────────────────────────────────────────────────────────────────
SCENARIOS: Tuple[Scenario, ...] = (
    Scenario(
        key="normal_merchant", number=1, title="Normal Swiggy payment",
        user_id="USR0004", category="LEGITIMATE",
        expected_decision=ALLOW, acceptable_decisions=frozenset({ALLOW}),
        required_rules=frozenset(), expected_rule_bonus=0.0,
        forbidden_rules=frozenset({
            NEW_DEVICE, LOCATION_CHANGED, HIGH_AMOUNT_RATIO, LATE_NIGHT,
            RECEIVER_NOT_IN_CONTACTS, BLACKLISTED_MERCHANT,
        }),
        builder=_s1,
        notes="Trusted merchant, trusted device, home city, 0.33x average. "
              "The reference clean transaction — every other score is read against this one.",
    ),
    Scenario(
        key="friend_payment", number=2, title="Friend payment",
        user_id="USR0002", category="LEGITIMATE",
        expected_decision=ALLOW, acceptable_decisions=frozenset({ALLOW}),
        required_rules=frozenset(), expected_rule_bonus=0.0,
        forbidden_rules=frozenset({RECEIVER_NOT_IN_CONTACTS, NEW_DEVICE, LOCATION_CHANGED}),
        builder=_s2,
        notes="P2P to a seeded contact with no client hint. Proves contact "
              "inference works from contact_history, not just from the hint.",
    ),
    Scenario(
        key="new_merchant", number=3, title="New merchant",
        user_id="USR0023", category="LEGITIMATE",
        expected_decision=ALLOW, acceptable_decisions=frozenset({ALLOW, CHALLENGE}),
        required_rules=frozenset(), expected_rule_bonus=0.0,
        forbidden_rules=frozenset({
            RECEIVER_NOT_IN_CONTACTS,  # merchant payment: the contact rule is P2P-gated
            BLACKLISTED_MERCHANT, NEW_DEVICE, LOCATION_CHANGED, HIGH_AMOUNT_RATIO,
        }),
        builder=_s3,
        notes="First-time merchant at a normal amount. The important assertion is "
              "the absence of RECEIVER_NOT_IN_CONTACTS — shops are not contacts, and "
              "penalising every new shop would be the single biggest false-positive source.",
    ),
    Scenario(
        key="new_receiver", number=4, title="New receiver (P2P stranger)",
        user_id="USR0021", category="LEGITIMATE",
        expected_decision=ALLOW, acceptable_decisions=frozenset({ALLOW, CHALLENGE}),
        required_rules=frozenset({RECEIVER_NOT_IN_CONTACTS}), expected_rule_bonus=8.0,
        forbidden_rules=frozenset({NEW_DEVICE, LOCATION_CHANGED, HIGH_AMOUNT_RATIO, LATE_NIGHT}),
        builder=_s4,
        notes="P2P to someone outside the contact book: +8, mild friction, not a block. "
              "The complement of scenario 3 — same rule, opposite gate outcome.",
    ),
    Scenario(
        key="new_device", number=5, title="New device",
        user_id="USR0031", category="LEGITIMATE",
        expected_decision=ALLOW, acceptable_decisions=frozenset({ALLOW, CHALLENGE}),
        required_rules=frozenset({NEW_DEVICE}), expected_rule_bonus=10.0,
        forbidden_rules=frozenset({LOCATION_CHANGED, RECEIVER_NOT_IN_CONTACTS, HIGH_AMOUNT_RATIO}),
        builder=_s5,
        notes="Unseen device paying a trusted merchant a normal amount. Also checks "
              "that a brand-new device reports shared_device_count 0, not a graph miss.",
    ),
    Scenario(
        key="new_location", number=6, title="New location",
        user_id="USR0037", category="LEGITIMATE",
        expected_decision=ALLOW, acceptable_decisions=frozenset({ALLOW, CHALLENGE}),
        required_rules=frozenset({LOCATION_CHANGED}), expected_rule_bonus=10.0,
        forbidden_rules=frozenset({NEW_DEVICE, RECEIVER_NOT_IN_CONTACTS, HIGH_AMOUNT_RATIO}),
        builder=_s6,
        notes="Same trusted device and merchant, different city. Isolates the "
              "location signal from the device signal.",
    ),
    Scenario(
        key="high_value_rent", number=7, title="High-value rent payment (legitimate)",
        user_id="USR0024", category="LEGITIMATE",
        expected_decision=CHALLENGE, acceptable_decisions=frozenset({ALLOW, CHALLENGE}),
        required_rules=frozenset({HIGH_AMOUNT_RATIO}), expected_rule_bonus=20.0,
        forbidden_rules=frozenset({
            # The client hint says this payee is saved, and the hint must win over
            # FIGMENT's own inference. If this rule fires, the override is broken.
            RECEIVER_NOT_IN_CONTACTS,
            NEW_DEVICE, LOCATION_CHANGED, LATE_NIGHT,
            MULTIPLE_AMOUNT_EDITS, LONG_CONFIRMATION_DELAY, INTERACTION_ANOMALY,
        }),
        builder=_s7,
        notes="26x the user's average, but trusted device, home city, business hours "
              "and a saved payee. Must not block: friction is acceptable, refusing "
              "someone's rent is not.",
    ),
    Scenario(
        key="kyc_scam", number=8, title="KYC scam",
        user_id="USR0011", category="FRAUD",
        expected_decision=BLOCK, acceptable_decisions=frozenset({BLOCK}),
        required_rules=frozenset({
            NEW_DEVICE, HIGH_AMOUNT_RATIO, LATE_NIGHT, WARNING_DISMISSED,
            MULTIPLE_AMOUNT_EDITS, REPEATED_BACK_NAVIGATION, INTERACTION_ANOMALY,
            LONG_CONFIRMATION_DELAY, RECEIVER_NOT_IN_CONTACTS,
        }),
        expected_rule_bonus=123.0,
        forbidden_rules=frozenset({BLACKLISTED_MERCHANT}),  # VPA is unknown, by design
        builder=_s8,
        notes="Nine rules on an unreported VPA. Proves a scam is caught with no "
              "blacklist and no graph reputation — which is the only case that "
              "matters for a scam nobody has reported yet.",
    ),
    Scenario(
        key="cashback_scam", number=9, title="Cashback scam",
        user_id="USR0012", category="FRAUD",
        expected_decision=BLOCK, acceptable_decisions=frozenset({BLOCK}),
        required_rules=frozenset({
            BLACKLISTED_MERCHANT, WARNING_DISMISSED, RECEIVER_NOT_IN_CONTACTS,
        }),
        expected_rule_bonus=58.0,
        forbidden_rules=frozenset({NEW_DEVICE, LOCATION_CHANGED, HIGH_AMOUNT_RATIO}),
        builder=_s9,
        notes="Known blacklisted receiver on the user's own device from home, at a "
              "modest amount. Reputation and the dismissed warning carry it alone.",
    ),
    Scenario(
        key="qr_scam", number=10, title="QR scam",
        user_id="USR0017", category="FRAUD",
        expected_decision=BLOCK, acceptable_decisions=frozenset({CHALLENGE, BLOCK}),
        required_rules=frozenset({BLACKLISTED_MERCHANT, RECEIVER_NOT_IN_CONTACTS}),
        expected_rule_bonus=38.0,
        forbidden_rules=frozenset({
            NEW_DEVICE, LOCATION_CHANGED, HIGH_AMOUNT_RATIO, LATE_NIGHT,
            WARNING_DISMISSED, INTERACTION_ANOMALY,
        }),
        builder=_s10,
        notes="The hardest legitimate-looking fraud: the victim is calm because they "
              "think they are being paid, so behaviour is near-normal and only 38 "
              "points of rules apply. Detection has to come from the graph and the "
              "message — the thinnest margin of the twelve.",
    ),
    Scenario(
        key="customer_care_scam", number=11, title="Customer care scam",
        user_id="USR0018", category="FRAUD",
        expected_decision=BLOCK, acceptable_decisions=frozenset({BLOCK}),
        required_rules=frozenset({
            BLACKLISTED_MERCHANT, HIGH_AMOUNT_RATIO, LONG_CONFIRMATION_DELAY,
            RECEIVER_NOT_IN_CONTACTS,
        }),
        expected_rule_bonus=73.0,
        forbidden_rules=frozenset({NEW_DEVICE, LOCATION_CHANGED, LATE_NIGHT, WARNING_DISMISSED}),
        builder=_s11,
        notes="Guided by phone, so dwell is 4.8x the user's average. Also the only "
              "scenario carrying receiver_phone, so it covers phone hashing on the "
              "cache path (§12).",
    ),
    Scenario(
        key="investment_scam", number=12, title="Investment scam",
        user_id="USR0025", category="FRAUD",
        expected_decision=BLOCK, acceptable_decisions=frozenset({CHALLENGE, BLOCK}),
        required_rules=frozenset({
            HIGH_AMOUNT_RATIO, LATE_NIGHT, WARNING_DISMISSED, RECEIVER_NOT_IN_CONTACTS,
        }),
        expected_rule_bonus=58.0,
        forbidden_rules=frozenset({
            BLACKLISTED_MERCHANT, NEW_DEVICE, LOCATION_CHANGED,
            INTERACTION_ANOMALY, LONG_CONFIRMATION_DELAY,
        }),
        builder=_s12,
        notes="56x average, 11pm, warning dismissed, unknown VPA — and *low* "
              "hesitation, because the victim is eager rather than pressured. "
              "Confirms confident behaviour is not read as safe.",
    ),
)

SCENARIOS_BY_KEY: Dict[str, Scenario] = {s.key: s for s in SCENARIOS}
LEGITIMATE_SCENARIOS = tuple(s for s in SCENARIOS if s.category == "LEGITIMATE")
FRAUD_SCENARIOS = tuple(s for s in SCENARIOS if s.category == "FRAUD")


def all_payloads(run_id: Optional[str] = None) -> List[Tuple[Scenario, Dict[str, Any]]]:
    """Every scenario paired with a freshly built payload — used by the load test."""
    tag = run_id or new_run_id()
    return [(scenario, scenario.payload(tag)) for scenario in SCENARIOS]


def scenario_users() -> List[str]:
    """The user ids the suite depends on, for a pre-flight seeded-data check."""
    return [s.user_id for s in SCENARIOS]


if __name__ == "__main__":  # pragma: no cover - manual inspection aid
    import json

    run = new_run_id()
    for scenario, request in all_payloads(run):
        user = scenario.user
        print("=" * 78)
        print(f"{scenario.label}  [{scenario.category}]  user={user.user_id} "
              f"avg=₹{user.average_amount:.0f} city={user.home_city} dev={user.known_device}")
        print(f"  expect {scenario.expected_decision} "
              f"(accept {sorted(scenario.acceptable_decisions)})  "
              f"bonus={scenario.expected_rule_bonus:.0f}  "
              f"rules={sorted(scenario.required_rules) or '[]'}")
        print(json.dumps(request, indent=2)[:520] + " ...")

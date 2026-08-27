"""
FIGMENT Constants — Centralized definitions for categories, keywords, and thresholds.
"""

# ── Merchant Categories ────────────────────────────────────────
MERCHANT_CATEGORIES = {
    "FOOD_DELIVERY": 0,
    "GROCERY": 1,
    "ELECTRONICS": 2,
    "FASHION": 3,
    "UTILITY": 4,
    "TRAVEL": 5,
    "ENTERTAINMENT": 6,
    "HEALTH": 7,
    "EDUCATION": 8,
    "RECHARGE": 9,
    "PEER_TO_PEER": 10,
    "UNKNOWN": 11,
}

# ── Bank Names ─────────────────────────────────────────────────
KNOWN_BANKS = [
    "SBI", "HDFC", "ICICI", "AXIS", "KOTAK", "PNB", "BOB",
    "CANARA", "UNION", "IDBI", "YES", "INDUSIND", "FEDERAL",
    "BANDHAN", "RBL", "PAYTM_PAYMENTS", "AIRTEL_PAYMENTS",
]

# ── Scam / Urgency Keywords ───────────────────────────────────
URGENCY_KEYWORDS = [
    "kyc", "verify", "verification", "reward", "cashback", "prize",
    "winner", "blocked", "suspended", "urgent", "immediately",
    "expire", "expiring", "last chance", "hurry", "limited time",
    "free", "claim", "refund", "update", "mandatory", "penalty",
    "deactivate", "deactivated", "link your", "click here",
]

BANK_KEYWORDS = [
    "sbi", "hdfc", "icici", "axis", "kotak", "pnb",
    "rbi", "reserve bank", "central bank", "banking",
]

THREAT_KEYWORDS = [
    "account will be blocked", "legal action", "police complaint",
    "fir", "arrest", "court", "penalty", "fine",
]

# ── Payment Modes ──────────────────────────────────────────────
PAYMENT_MODES = [
    "UPI_INTENT", "UPI_COLLECT", "UPI_QR", "UPI_MANDATE",
    "UPI_LITE", "UPI_P2P", "UPI_P2M",
]

# ── Indian Cities (for simulation) ────────────────────────────
INDIAN_CITIES = [
    {"city": "Mumbai", "state": "Maharashtra", "lat": 19.076, "lon": 72.877},
    {"city": "Delhi", "state": "Delhi", "lat": 28.704, "lon": 77.102},
    {"city": "Bangalore", "state": "Karnataka", "lat": 12.971, "lon": 77.594},
    {"city": "Hyderabad", "state": "Telangana", "lat": 17.385, "lon": 78.486},
    {"city": "Chennai", "state": "Tamil Nadu", "lat": 13.082, "lon": 80.270},
    {"city": "Kolkata", "state": "West Bengal", "lat": 22.572, "lon": 88.363},
    {"city": "Pune", "state": "Maharashtra", "lat": 18.520, "lon": 73.856},
    {"city": "Ahmedabad", "state": "Gujarat", "lat": 23.022, "lon": 72.571},
    {"city": "Jaipur", "state": "Rajasthan", "lat": 26.912, "lon": 75.787},
    {"city": "Lucknow", "state": "Uttar Pradesh", "lat": 26.846, "lon": 80.946},
]

# ── Late Night Hours ───────────────────────────────────────────
LATE_NIGHT_START = 23  # 11 PM
LATE_NIGHT_END = 5     # 5 AM

# ── Amount Thresholds ──────────────────────────────────────────
HIGH_AMOUNT_RATIO = 5.0  # 5x average triggers rule bonus

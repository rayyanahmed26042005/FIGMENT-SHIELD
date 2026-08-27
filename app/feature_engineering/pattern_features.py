"""
FIGMENT Feature Engineering — Pattern features (message/text analysis).
Uses regex-based detection for scam keywords, URLs, UPI IDs, phone numbers.
"""

import re
from typing import Dict, Any

from app.utils.constants import URGENCY_KEYWORDS, BANK_KEYWORDS, THREAT_KEYWORDS


# ── Compiled Regex Patterns (compiled once at module load) ─────
URL_PATTERN = re.compile(
    r'https?://[^\s]+|www\.[^\s]+|[a-zA-Z0-9-]+\.(com|in|org|net|io|co\.in)[/\S]*',
    re.IGNORECASE,
)
UPI_ID_PATTERN = re.compile(
    r'[a-zA-Z0-9._-]+@(ok(?:sbi|icici|axis|hdfc)|upi|paytm|gpay|phonepe|ybl|ibl|apl)',
    re.IGNORECASE,
)
PHONE_PATTERN = re.compile(r'\b(?:\+91[\s-]?)?[6-9]\d{9}\b')
AMOUNT_PATTERN = re.compile(r'₹\s?[\d,]+\.?\d*|\brs\.?\s?[\d,]+\.?\d*|\binr\s?[\d,]+\.?\d*', re.IGNORECASE)


def extract_pattern_features(message: str) -> Dict[str, Any]:
    """
    Extract text/pattern features from the transaction message.

    Features extracted:
        - message_text: raw message
        - message_length: character count
        - contains_url: URL detected in message
        - contains_upi_id: UPI VPA detected in message
        - contains_phone: phone number detected
        - contains_amount: amount reference detected
        - url_count: number of URLs found
        - urgency_keyword_count: count of urgency/scam keywords
        - urgency_keywords_found: list of matched urgency keywords
        - bank_keyword_count: count of bank name mentions
        - bank_keywords_found: list of matched bank keywords
        - threat_keyword_count: count of threat/intimidation keywords
        - threat_keywords_found: list of matched threat keywords
        - has_all_caps_words: message contains words in ALL CAPS (shouting)
        - exclamation_count: number of exclamation marks
        - language: detected language (basic heuristic)

    Args:
        message: The transaction message/note.

    Returns:
        Dictionary of pattern features.
    """
    if not message:
        return _empty_pattern_features()

    msg_lower = message.lower()

    # URL detection
    urls_found = URL_PATTERN.findall(message)
    contains_url = len(urls_found) > 0

    # UPI ID detection
    upi_ids_found = UPI_ID_PATTERN.findall(message)
    contains_upi_id = len(upi_ids_found) > 0

    # Phone number detection
    phones_found = PHONE_PATTERN.findall(message)
    contains_phone = len(phones_found) > 0

    # Amount reference detection
    amounts_found = AMOUNT_PATTERN.findall(message)
    contains_amount = len(amounts_found) > 0

    # Urgency keyword matching
    urgency_found = [kw for kw in URGENCY_KEYWORDS if kw in msg_lower]
    urgency_count = len(urgency_found)

    # Bank keyword matching
    bank_found = [kw for kw in BANK_KEYWORDS if kw in msg_lower]
    bank_count = len(bank_found)

    # Threat keyword matching
    threat_found = [kw for kw in THREAT_KEYWORDS if kw in msg_lower]
    threat_count = len(threat_found)

    # ALL CAPS detection (potential social engineering)
    words = message.split()
    all_caps_words = [w for w in words if len(w) > 2 and w.isupper()]
    has_all_caps = len(all_caps_words) > 0

    # Exclamation marks (urgency indicator)
    exclamation_count = message.count("!")

    # Basic language detection
    language = _detect_language(message)

    return {
        "message_text": message,
        "message_length": len(message),
        "contains_url": contains_url,
        "url_count": len(urls_found),
        "contains_upi_id": contains_upi_id,
        "contains_phone": contains_phone,
        "contains_amount": contains_amount,
        "urgency_keyword_count": urgency_count,
        "urgency_keywords_found": urgency_found,
        "bank_keyword_count": bank_count,
        "bank_keywords_found": bank_found,
        "threat_keyword_count": threat_count,
        "threat_keywords_found": threat_found,
        "has_all_caps_words": has_all_caps,
        "exclamation_count": exclamation_count,
        "language": language,
    }


def _detect_language(text: str) -> str:
    """
    Basic language detection heuristic.
    Checks for Devanagari (Hindi) or Telugu script characters.
    """
    # Check for Hindi (Devanagari script)
    if re.search(r'[\u0900-\u097F]', text):
        return "HINDI"

    # Check for Telugu script
    if re.search(r'[\u0C00-\u0C7F]', text):
        return "TELUGU"

    # Check for Tamil script
    if re.search(r'[\u0B80-\u0BFF]', text):
        return "TAMIL"

    # Check for Kannada script
    if re.search(r'[\u0C80-\u0CFF]', text):
        return "KANNADA"

    return "ENGLISH"


def _empty_pattern_features() -> Dict[str, Any]:
    """Return empty pattern features for missing messages."""
    return {
        "message_text": "",
        "message_length": 0,
        "contains_url": False,
        "url_count": 0,
        "contains_upi_id": False,
        "contains_phone": False,
        "contains_amount": False,
        "urgency_keyword_count": 0,
        "urgency_keywords_found": [],
        "bank_keyword_count": 0,
        "bank_keywords_found": [],
        "threat_keyword_count": 0,
        "threat_keywords_found": [],
        "has_all_caps_words": False,
        "exclamation_count": 0,
        "language": "ENGLISH",
    }

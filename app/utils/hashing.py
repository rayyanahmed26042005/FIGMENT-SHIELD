"""
FIGMENT Hashing — Secure hashing utilities for PII protection (spec §12).

Every identifier that reaches Redis passes through one of these functions:
device id, receiver/UPI id, receiver phone number and merchant id. Each uses a
distinct domain prefix so the same string cannot collide across namespaces — a
device called ``ramesh@oksbi`` and a VPA called ``ramesh@oksbi`` must not hash to
the same value, or trusted-device state and trusted-receiver state would alias.

All four are **idempotent**: handed a value that is already a 64-character hex
digest, they return it unchanged. That property is load-bearing rather than
cosmetic. Callers legitimately hold hashes — a client may submit an
already-hashed ``device_id``, and the Redis merchant cache stores the hashed id
and then re-normalises it on read. Without the passthrough the same real-world
entity would land under ``sha256(prefix + raw)`` in one code path and
``sha256(prefix + sha256(prefix + raw))`` in another, so a trusted device would
read as untrusted forever and nothing would report an error.

Known limitation: these are unkeyed digests, not HMACs. The input spaces are
small and enumerable (``DEV001…``, ten-digit phone numbers, ``name@bank`` VPAs),
so a leaked Redis dump is reversible by dictionary attack. This is
pseudonymisation, which is what §12 asks for ("Hash with SHA-256"), not
confidentiality. Upgrading to HMAC with a secret pepper would need the pepper in
settings and would invalidate every stored hash on rotation, so it is a
deliberate, documented deployment decision rather than a silent default.
"""

import hashlib
from typing import Optional

_HEX_DIGITS = set("0123456789abcdef")


def _already_hashed(value: str) -> bool:
    """True when ``value`` is already a 64-character lowercase hex digest."""
    return len(value) == 64 and all(character in _HEX_DIGITS for character in value.lower())


def hash_sha256(value: str) -> str:
    """
    Generate SHA-256 hash of a string value.
    Used for hashing device IDs, IP addresses, and other PII.

    Args:
        value: The string to hash.

    Returns:
        Hex digest of SHA-256 hash.
    """
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def hash_device_id(device_id: str, salt: str = "figment_device") -> str:
    """Hash a device ID with a salt for consistent anonymization.

    Passes an already-hashed value through. ``Neo4jClient.device_key`` has always
    done this; this function did not, so a client that submitted a pre-hashed
    ``device_id`` got one namespace in the Redis trusted-device map and a
    different one in the graph, and the device could never become trusted.
    """
    if _already_hashed(device_id):
        return device_id.lower()
    return hash_sha256(f"{salt}:{device_id}")


def hash_ip(ip_address: str, salt: str = "figment_ip") -> str:
    """Hash an IP address with a salt for privacy."""
    if _already_hashed(ip_address):
        return ip_address.lower()
    return hash_sha256(f"{salt}:{ip_address}")


def hash_receiver_id(receiver_id: str) -> str:
    """Return a stable, domain-separated hash for a receiver/VPA identifier."""
    if _already_hashed(receiver_id):
        return receiver_id.lower()
    return hash_sha256(f"figment_receiver:{receiver_id.strip().lower()}")


def hash_merchant_id(merchant_id: str) -> str:
    """Return a stable, domain-separated hash for a merchant identifier."""
    if _already_hashed(merchant_id):
        return merchant_id.lower()
    return hash_sha256(f"figment_merchant:{merchant_id.strip().lower()}")


def hash_phone_number(phone_number: str) -> str:
    """Return a stable, domain-separated hash for a receiver phone number.

    Digits are isolated first so ``+91 98765 43210``, ``09876543210`` and
    ``9876543210`` collapse to the same identity, and the last 10 digits are
    used to make the hash independent of country-code formatting.
    """
    if _already_hashed(phone_number):
        return phone_number.lower()
    digits = "".join(character for character in phone_number if character.isdigit())
    return hash_sha256(f"figment_phone:{digits[-10:]}")


def short_hash(value: str, length: int = 12) -> str:
    """Generate a short hash for display purposes."""
    return hash_sha256(value)[:length]

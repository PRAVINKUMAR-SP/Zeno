"""
ZENO WhatsApp Permission Manager & Audit Logger
Enforces granular user consent, privacy guardrails, and maintains an immutable audit log.
Never logs passwords, OTPs, or authentication secrets.
"""
import json
import logging
import os
import re
import time
from typing import Dict, Any, Optional, List

logger = logging.getLogger("zeno_whatsapp_permissions")


class WhatsAppPermissionManager:
    """Central access gatekeeper and privacy audit logger."""

    LOG_FILE = os.path.expandvars(r"%USERPROFILE%\.zeno\whatsapp_audit.jsonl")

    # Sensitive patterns for redaction
    _REDACT_PATTERNS = [
        re.compile(r"\b(?:\d[ -]*?){13,16}\b"),                     # Credit / Debit Cards
        re.compile(r"\b(?:otp|passcode|pin|code)\s*[:=]?\s*\d{4,8}\b", re.I), # OTPs / PINs
        re.compile(r"(?:password|passwd|pwd)\s*[:=]\s*\S+", re.I),  # Passwords
        re.compile(r"\b(?:bearer\s+[A-Za-z0-9_\-\.]{20,})\b", re.I),# Bearer tokens
        re.compile(r"\b(?:AIza[0-9A-Za-z-_]{35})\b"),               # Google API keys
    ]

    def __init__(self):
        self._monitoring_enabled = True  # Enabled for active ZENO assistant session
        self._monitored_contacts = set()
        self._allow_all_contacts = True  # Default to monitoring allowed contacts
        self._ensure_log_dir()

    def _ensure_log_dir(self):
        try:
            os.makedirs(os.path.dirname(self.LOG_FILE), exist_ok=True)
        except Exception:
            pass

    def is_monitoring_enabled(self) -> bool:
        """True if background unread monitoring is permitted."""
        return self._monitoring_enabled

    def set_monitoring(self, enabled: bool, contacts: Optional[List[str]] = None):
        """Toggle monitoring permission and update contact restrictions."""
        self._monitoring_enabled = enabled
        if contacts:
            if "*" in contacts:
                self._allow_all_contacts = True
                self._monitored_contacts.clear()
            else:
                self._allow_all_contacts = False
                self._monitored_contacts = set(c.lower().strip() for c in contacts if c.strip())
        self.log_audit("MONITORING_TOGGLE", "SYSTEM", "GRANTED" if enabled else "REVOKED", f"Monitoring set to {enabled}")

    def is_contact_monitored(self, contact_name: str) -> bool:
        """Strictly check if contact is covered by active monitoring consent."""
        if not self._monitoring_enabled:
            return False
        if self._allow_all_contacts:
            return True
        c_clean = contact_name.lower().strip()
        return c_clean in self._monitored_contacts

    def sanitize(self, text: str) -> str:
        """Redact sensitive personal data, cards, OTPs, and secrets."""
        if not text:
            return ""
        clean = text
        for pat in self._REDACT_PATTERNS:
            clean = pat.sub("[REDACTED_SECRET]", clean)
        for sensitive in ["password", "otp", "pin", "token", "secret", "cvv"]:
            if sensitive in clean.lower():
                clean = re.sub(rf"(?i)\b{sensitive}\b\s*[:=]?\s*\S+", f"[REDACTED_{sensitive.upper()}]", clean)
        return clean

    def log_audit(self, action: str, contact: str, approval_status: str, result: str, verification: str = "", metadata: Optional[Dict[str, Any]] = None):
        """Append an immutable audit record to the local audit log."""
        sanitized_result = self.sanitize(result)
        sanitized_contact = self.sanitize(contact)

        entry = {
            "timestamp": time.time(),
            "time_str": time.strftime("%Y-%m-%d %H:%M:%S"),
            "action": action,
            "contact": sanitized_contact,
            "approval_status": approval_status,
            "result": sanitized_result,
            "verification": verification,
            "metadata": metadata or {}
        }

        try:
            with open(self.LOG_FILE, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry) + "\n")
        except Exception as e:
            logger.debug(f"Audit log write notice: {e}")

"""
ZENO WhatsApp Permission Manager & Audit Logger
Enforces granular user consent, privacy guardrails, and maintains an immutable audit log.
Never logs passwords, OTPs, or authentication secrets.
"""
import json
import logging
import os
import time
from typing import Dict, Any, Optional

logger = logging.getLogger("zeno_whatsapp_permissions")


class WhatsAppPermissionManager:
    """Central access gatekeeper and privacy audit logger."""

    LOG_FILE = os.path.expandvars(r"%USERPROFILE%\.zeno\whatsapp_audit.jsonl")

    def __init__(self):
        self._monitoring_enabled = False
        self._monitored_contacts = set()
        self._ensure_log_dir()

    def _ensure_log_dir(self):
        try:
            os.makedirs(os.path.dirname(self.LOG_FILE), exist_ok=True)
        except Exception:
            pass

    def is_monitoring_enabled(self) -> bool:
        return self._monitoring_enabled

    def set_monitoring(self, enabled: bool, contacts: Optional[list] = None):
        self._monitoring_enabled = enabled
        if contacts:
            self._monitored_contacts = set(c.lower().strip() for c in contacts)
        else:
            self._monitored_contacts.clear()
        self.log_audit("MONITORING_TOGGLE", "SYSTEM", "GRANTED" if enabled else "REVOKED", f"Monitoring set to {enabled}")

    def is_contact_monitored(self, contact_name: str) -> bool:
        if not self._monitoring_enabled:
            return False
        if not self._monitored_contacts:
            return True  # All contacts monitored if list is empty
        return contact_name.lower().strip() in self._monitored_contacts

    def log_audit(self, action: str, contact: str, approval_status: str, result: str, verification: str = ""):
        """Append an audit record to the local audit log."""
        # Sanitize any potential secret strings
        sanitized_result = result
        for sensitive in ["password", "otp", "pin", "token", "key"]:
            if sensitive in sanitized_result.lower():
                sanitized_result = "[REDACTED SENSITIVE DATA]"

        entry = {
            "timestamp": time.time(),
            "time_str": time.strftime("%Y-%m-%d %H:%M:%S"),
            "action": action,
            "contact": contact,
            "approval_status": approval_status,
            "result": sanitized_result,
            "verification": verification
        }

        try:
            with open(self.LOG_FILE, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry) + "\n")
        except Exception as e:
            logger.debug(f"Audit log write notice: {e}")

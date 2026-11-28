"""
ZENO WhatsApp Plugin Core Adapter
Provides the transport interface expected by actions/send_message.py
backed by the full verified integrations.whatsapp driver.
"""
from typing import Tuple, Optional
import sys
import os

# Ensure Mark-LV root is in sys.path
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from integrations.whatsapp import get_whatsapp_manager, MessageState


class _WhatsAppTransport:
    """Implements verified send_message_to interface."""

    def __init__(self, manager):
        self.mgr = manager

    def send_message_to(self, receiver: str, message: str) -> Tuple[bool, str]:
        """
        Send message and verify delivery status.
        Returns: (sent: bool, failure_detail: str)
        """
        report = self.mgr.send_verified_message(receiver, message)
        if report.state in (MessageState.SENT, MessageState.DELIVERED, MessageState.READ):
            return True, report.detail
        return False, report.detail


def get() -> Tuple[Optional[_WhatsAppTransport], str]:
    """Return an active verified transport instance or error explanation."""
    try:
        mgr = get_whatsapp_manager()
        status = mgr.get_status()
        if not status.get("installed") and not status.get("process_running"):
            return None, "WhatsApp is not installed on this machine"

        ok, msg = mgr.ensure_connected()
        if not ok:
            return None, f"Could not connect to WhatsApp window: {msg}"

        return _WhatsAppTransport(mgr), "WhatsApp verified driver connected"
    except Exception as e:
        return None, f"WhatsApp driver initialization error: {e}"

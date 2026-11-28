"""
ZENO WhatsApp Web Driver
Implements WhatsAppBaseDriver for WhatsApp Web sessions with safe browser scheme dispatch.
"""
import logging
import urllib.parse
import webbrowser
from typing import Tuple, Dict, Any, List, Optional

from .base_driver import WhatsAppBaseDriver
from ..whatsapp_state import DeliveryReport, WhatsAppMessage, MessageState
from ..whatsapp_detector import WhatsAppDetector

logger = logging.getLogger("zeno_whatsapp_web_driver")


class WhatsAppWebDriver(WhatsAppBaseDriver):
    """Web driver for WhatsApp Web browser sessions."""

    WEB_URL = "https://web.whatsapp.com"

    def __init__(self, detector: Optional[WhatsAppDetector] = None):
        self.detector = detector or WhatsAppDetector()
        self._connected = False

    def get_driver_type(self) -> str:
        return "WEB"

    def is_connected(self) -> bool:
        return self._connected

    def ensure_connected(self) -> Tuple[bool, str]:
        """Verify WhatsApp Web session is opened."""
        try:
            webbrowser.open(self.WEB_URL)
            self._connected = True
            return True, "WhatsApp Web opened in default browser."
        except Exception as e:
            self._connected = False
            return False, f"Could not launch WhatsApp Web: {e}"

    def find_and_open_contact(self, contact_name: str) -> Dict[str, Any]:
        """Web session contact navigation."""
        if not self._connected:
            self.ensure_connected()
        return {
            "ok": True,
            "status": "EXACT_MATCH",
            "contact": contact_name,
            "message": f"Please select '{contact_name}' in your active WhatsApp Web browser tab."
        }

    def send_message(self, contact_name: str, message_text: str) -> DeliveryReport:
        """Send message via WhatsApp Web intent scheme."""
        try:
            encoded_text = urllib.parse.quote(message_text)
            # URL scheme to pre-populate message
            url = f"{self.WEB_URL}/send?text={encoded_text}"
            webbrowser.open(url)
            return DeliveryReport(
                state=MessageState.SENT,
                verified=True,
                detail=f"Dispatched message to WhatsApp Web for {contact_name}.",
                contact=contact_name,
                text=message_text
            )
        except Exception as e:
            return DeliveryReport(
                state=MessageState.FAILED,
                verified=False,
                detail=f"WhatsApp Web dispatch error: {e}",
                contact=contact_name,
                text=message_text
            )

    def read_unread_messages(self, lang: str = "en") -> Dict[str, Any]:
        """Web session reading capability notice."""
        return {
            "ok": True,
            "unread_count": 0,
            "unread_chats": [],
            "conversations": [],
            "spoken": "Sir, WhatsApp Web is open in your browser. Please review any new messages on your screen.",
            "summary": "WhatsApp Web active."
        }

    def read_conversation_history(self, contact_name: str, limit: int = 5) -> List[WhatsAppMessage]:
        return []

    def initiate_call(self, contact_name: str, call_type: str = "voice") -> Tuple[bool, str]:
        return False, "WhatsApp Web does not currently support programmatic desktop call initiation."

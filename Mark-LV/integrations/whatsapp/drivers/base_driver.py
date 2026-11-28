"""
ZENO WhatsApp Base Driver Interface
Defines the unified contract for Desktop and Web WhatsApp automation drivers.
"""
from abc import ABC, abstractmethod
from typing import Tuple, Dict, Any, List, Optional
from ..whatsapp_state import DeliveryReport, WhatsAppMessage, WhatsAppContact


class WhatsAppBaseDriver(ABC):
    """Abstract base class that both Desktop and Web WhatsApp drivers must implement."""

    @abstractmethod
    def get_driver_type(self) -> str:
        """Returns 'DESKTOP' or 'WEB'."""
        pass

    @abstractmethod
    def ensure_connected(self) -> Tuple[bool, str]:
        """Ensure connection to the WhatsApp automation target."""
        pass

    @abstractmethod
    def is_connected(self) -> bool:
        """Check if active connection to WhatsApp is currently healthy."""
        pass

    @abstractmethod
    def find_and_open_contact(self, contact_name: str) -> Dict[str, Any]:
        """
        Locate and open conversation with contact.
        Returns:
            {"ok": bool, "status": "EXACT_MATCH"|"AMBIGUOUS"|"NOT_FOUND", "contact": str, "message": str, "candidates": list}
        """
        pass

    @abstractmethod
    def send_message(self, contact_name: str, message_text: str) -> DeliveryReport:
        """Send message into active contact conversation and verify delivery."""
        pass

    @abstractmethod
    def read_unread_messages(self, lang: str = "en") -> Dict[str, Any]:
        """
        Scan for unread/incoming conversations.
        Returns:
            {"ok": bool, "unread_count": int, "unread_chats": list, "conversations": list, "spoken": str}
        """
        pass

    @abstractmethod
    def read_conversation_history(self, contact_name: str, limit: int = 5) -> List[WhatsAppMessage]:
        """Read recent message bubbles from the specified conversation."""
        pass

    @abstractmethod
    def initiate_call(self, contact_name: str, call_type: str = "voice") -> Tuple[bool, str]:
        """Start a WhatsApp call."""
        pass

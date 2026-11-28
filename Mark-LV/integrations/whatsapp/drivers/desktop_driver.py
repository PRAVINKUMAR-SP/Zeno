"""
ZENO WhatsApp Desktop Automation Driver
Implements WhatsAppBaseDriver using Windows UI Automation (pywinauto) and fast element queries.
"""
import logging
from typing import Tuple, Dict, Any, List, Optional

from .base_driver import WhatsAppBaseDriver
from ..whatsapp_state import DeliveryReport, WhatsAppMessage, MessageState
from ..whatsapp_detector import WhatsAppDetector, attach_to_input_desktop
from ..whatsapp_contacts import WhatsAppContactManager
from ..whatsapp_message_sender import WhatsAppMessageSender
from ..whatsapp_chat_reader import WhatsAppChatReader
from ..whatsapp_call_manager import WhatsAppCallManager

logger = logging.getLogger("zeno_whatsapp_desktop_driver")


class WhatsAppDesktopDriver(WhatsAppBaseDriver):
    """Full-featured desktop automation driver for WhatsApp Desktop (WinUI/UIA)."""

    def __init__(self, detector: Optional[WhatsAppDetector] = None):
        self.detector = detector or WhatsAppDetector()
        self.contact_mgr = WhatsAppContactManager()
        self.sender = WhatsAppMessageSender()
        self.reader = WhatsAppChatReader()
        self.call_mgr = WhatsAppCallManager()

        self._main_window = None
        self._connected = False

    def get_driver_type(self) -> str:
        return "DESKTOP"

    def is_connected(self) -> bool:
        return self._connected and self._main_window is not None

    def ensure_connected(self) -> Tuple[bool, str]:
        """Verify WhatsApp Desktop is open and attach UIA wrappers."""
        attach_to_input_desktop()

        hwnd = self.detector.find_desktop_window()
        if not hwnd:
            # Try launching (silently in background)
            ok, hwnd, msg = self.detector.launch_desktop(timeout_sec=5, bring_to_front=False)
            if not ok or not hwnd:
                self._connected = False
                return False, f"WhatsApp Desktop window not available: {msg}"

        try:
            from pywinauto import Application, Desktop
            try:
                active_app = Application(backend="uia").connect(handle=hwnd)
                self._main_window = active_app.window(handle=hwnd)
            except Exception:
                self._main_window = Desktop(backend="uia").window(handle=hwnd)

            # Propagate window to sub-managers
            self.contact_mgr.set_window(self._main_window)
            self.sender.set_window(self._main_window)
            self.reader.set_window(self._main_window)
            self.call_mgr.set_window(self._main_window)

            self._connected = True
            return True, "Connected to WhatsApp Desktop window successfully."
        except Exception as e:
            self._connected = False
            logger.error(f"Failed connecting pywinauto to WhatsApp handle {hwnd}: {e}")
            return False, f"Failed attaching UIA: {e}"

    def find_and_open_contact(self, contact_name: str) -> Dict[str, Any]:
        """Locate contact with strict header verification and disambiguation."""
        connected, msg = self.ensure_connected()
        if not connected:
            return {"ok": False, "status": "NOT_CONNECTED", "message": msg}

        # Fast path: Check if conversation is ALREADY active with this contact
        is_active, active_name = self.contact_mgr.verify_active_chat_header(contact_name)
        if is_active:
            clean_name = active_name if (len(active_name) <= 50 and "\n" not in active_name) else contact_name
            return {
                "ok": True,
                "status": "EXACT_MATCH",
                "contact": clean_name,
                "message": f"Conversation with {clean_name} is already open."
            }

        match_status, candidates, wrapper = self.contact_mgr.search_contact(contact_name)

        if match_status == "EXACT_MATCH" and wrapper:
            ok, open_msg = self.contact_mgr.open_conversation(wrapper, candidates[0].name)
            if not ok:
                return {
                    "ok": False,
                    "status": "HEADER_VERIFICATION_FAILED",
                    "contact": candidates[0].name,
                    "message": open_msg
                }
            return {
                "ok": True,
                "status": "EXACT_MATCH",
                "contact": candidates[0].name,
                "message": open_msg
            }

        elif match_status == "AMBIGUOUS":
            names = [c.name for c in candidates]
            return {
                "ok": False,
                "status": "AMBIGUOUS",
                "candidates": names,
                "message": f"I found multiple contacts matching '{contact_name}': {', '.join(names)}. Which one would you like?"
            }

        else:
            return {
                "ok": False,
                "status": "NOT_FOUND",
                "candidates": [],
                "message": f"I could not find any contact matching '{contact_name}' in WhatsApp."
            }

    def send_message(self, contact_name: str, message_text: str) -> DeliveryReport:
        """Open contact conversation, send message, and verify actual delivery."""
        open_res = self.find_and_open_contact(contact_name)
        if not open_res.get("ok"):
            return DeliveryReport(
                state=MessageState.FAILED,
                verified=False,
                detail=open_res.get("message", "Contact could not be opened"),
                contact=contact_name,
                text=message_text
            )

        actual_contact = open_res.get("contact", contact_name)
        if len(actual_contact) > 50 or "\n" in actual_contact:
            actual_contact = contact_name
        return self.sender.send_message(actual_contact, message_text)

    def read_unread_messages(self, lang: str = "en") -> Dict[str, Any]:
        """Scan unread/active conversations and format spoken summary."""
        connected, msg = self.ensure_connected()
        if not connected:
            return {"ok": False, "unread_count": 0, "unread_chats": [], "conversations": [], "summary": msg, "spoken": msg}

        unreads = self.reader.get_unread_conversations()
        spoken = self.reader.format_spoken_summary(unreads, lang=lang)

        return {
            "ok": True,
            "unread_count": len(unreads),
            "unread_chats": unreads,
            "conversations": unreads,
            "spoken": spoken
        }

    def read_conversation_history(self, contact_name: str, limit: int = 5) -> List[WhatsAppMessage]:
        """Read recent message bubbles from the specified conversation."""
        open_res = self.find_and_open_contact(contact_name)
        if not open_res.get("ok"):
            return []
        return self.reader.read_active_conversation_messages(contact_name=contact_name, max_messages=limit)

    def initiate_call(self, contact_name: str, call_type: str = "voice") -> Tuple[bool, str]:
        """Start a WhatsApp call."""
        open_res = self.find_and_open_contact(contact_name)
        if not open_res.get("ok"):
            return False, open_res.get("message", "Could not open contact for calling.")

        actual_contact = open_res.get("contact", contact_name)
        if len(actual_contact) > 50 or "\n" in actual_contact:
            actual_contact = contact_name
        return self.call_mgr.initiate_call(actual_contact, call_type)

"""
ZENO WhatsApp Central Manager
Main coordinator orchestrating detection, window attachment, contact navigation,
verified messaging, intelligent reading, and live call integration.
"""
import logging
from typing import Optional, Dict, Any, List, Tuple

# pywinauto is imported lazily inside methods to prevent COM apartment conflicts during startup
UIAWrapper = Any

from .whatsapp_state import WhatsAppCapability, MessageState, DeliveryReport
from .whatsapp_detector import WhatsAppDetector
from .whatsapp_contacts import WhatsAppContactManager
from .whatsapp_message_sender import WhatsAppMessageSender
from .whatsapp_chat_reader import WhatsAppChatReader
from .whatsapp_ai_responder import WhatsAppAIResponder
from .whatsapp_call_manager import WhatsAppCallManager
from .whatsapp_permissions import WhatsAppPermissionManager
from .drivers import WhatsAppDesktopDriver, WhatsAppWebDriver, WhatsAppBaseDriver

logger = logging.getLogger("zeno_whatsapp_manager")


class WhatsAppManager:
    """Singleton-style coordinator for all WhatsApp automation features."""

    _instance = None

    def __init__(self):
        self.detector = WhatsAppDetector()
        self.contact_mgr = WhatsAppContactManager()
        self.sender = WhatsAppMessageSender()
        self.reader = WhatsAppChatReader()
        self.ai_responder = WhatsAppAIResponder()
        self.call_mgr = WhatsAppCallManager()
        self.permissions = WhatsAppPermissionManager()

        self._desktop_driver = WhatsAppDesktopDriver(detector=self.detector)
        # Shared references
        self._desktop_driver.contact_mgr = self.contact_mgr
        self._desktop_driver.sender = self.sender
        self._desktop_driver.reader = self.reader
        self._desktop_driver.call_mgr = self.call_mgr

        self._web_driver = WhatsAppWebDriver(detector=self.detector)
        self._active_driver: WhatsAppBaseDriver = self._desktop_driver

        self._active_app: Optional[Any] = None
        self._main_window: Optional[UIAWrapper] = None

    @classmethod
    def get_instance(cls) -> "WhatsAppManager":
        if cls._instance is None:
            cls._instance = WhatsAppManager()
        return cls._instance

    def set_driver(self, driver_type: str):
        """Switch between DESKTOP and WEB automation drivers."""
        if driver_type.upper() == "WEB":
            self._active_driver = self._web_driver
        else:
            self._active_driver = self._desktop_driver
        logger.info(f"Active WhatsApp driver switched to: {self._active_driver.get_driver_type()}")

    def get_active_driver_type(self) -> str:
        return self._active_driver.get_driver_type()

    def ensure_connected(self) -> Tuple[bool, str]:
        """Verify WhatsApp target is open and attach automation drivers."""
        ok, msg = self._active_driver.ensure_connected()
        if ok and hasattr(self._active_driver, "_main_window") and self._active_driver._main_window is not None:
            self._main_window = self._active_driver._main_window
            self.contact_mgr.set_window(self._main_window)
            self.sender.set_window(self._main_window)
            self.reader.set_window(self._main_window)
            self.call_mgr.set_window(self._main_window)
        return ok, msg

    # ── Phase 1: Resolver & Launch ───────────────────────────────────────────
    def resolve_and_open(self, prefer_desktop: bool = True) -> Dict[str, Any]:
        """Open WhatsApp using priority resolver (Desktop -> Web fallback)."""
        res = self.detector.resolve_and_open(prefer_desktop=prefer_desktop)
        if res.get("ok"):
            if res.get("target") == "WEB":
                self.set_driver("WEB")
            else:
                self.set_driver("DESKTOP")
                self.ensure_connected()
        self.permissions.log_audit("RESOLVE_AND_OPEN", "SYSTEM", "GRANTED", res.get("message", ""))
        return res

    def get_status(self) -> Dict[str, Any]:
        """Report live WhatsApp capabilities."""
        return self.detector.get_status()

    # ── Phase 2: Contacts & Disambiguation ───────────────────────────────────
    def find_and_open_contact(self, contact_name: str) -> Dict[str, Any]:
        """
        Locate contact with disambiguation handling.
        """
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
            self.permissions.log_audit("OPEN_CONVERSATION", candidates[0].name, "GRANTED", open_msg)
            return {
                "ok": ok,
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

    # ── Phase 3: Message Sending & Verification ──────────────────────────────
    def send_verified_message(self, contact_name: str, message_text: str) -> DeliveryReport:
        """
        Open contact conversation, send message, and verify actual delivery.
        """
        open_res = self.find_and_open_contact(contact_name)
        if not open_res.get("ok"):
            report = DeliveryReport(
                state=MessageState.FAILED,
                verified=False,
                detail=open_res.get("message", "Contact could not be opened"),
                contact=contact_name,
                text=message_text
            )
            self.permissions.log_audit("SEND_MESSAGE", contact_name, "FAILED", report.detail, "FAILED")
            return report

        actual_contact = open_res.get("contact", contact_name)
        if len(actual_contact) > 50 or "\n" in actual_contact:
            actual_contact = contact_name
        report = self.sender.send_message(actual_contact, message_text)
        self.permissions.log_audit("SEND_MESSAGE", actual_contact, "APPROVED", report.detail, report.state.value)
        return report

    # ── Phase 4: Chat Reading & AI Reply Preparation ─────────────────────────
    def read_unread_messages(self, lang: str = "en") -> Dict[str, Any]:
        """Scan unread conversations and format spoken summary."""
        connected, msg = self.ensure_connected()
        if not connected:
            return {"ok": False, "unread_count": 0, "summary": msg, "spoken": msg}

        unreads = self.reader.get_unread_conversations()
        spoken = self.reader.format_spoken_summary(unreads, lang=lang)
        self.permissions.log_audit("READ_UNREAD", "ALL", "GRANTED", f"Found {len(unreads)} unreads")

        return {
            "ok": True,
            "unread_count": len(unreads),
            "unread_chats": unreads,
            "conversations": unreads,
            "spoken": spoken
        }

    def read_conversation_history(self, contact_name: str, limit: int = 5) -> List[Any]:
        """Read recent message bubbles from the conversation."""
        return self._active_driver.read_conversation_history(contact_name, limit=limit)

    def prepare_reply(self, contact_name: str, incoming_message: str, user_intent_hint: str = "", lang: str = "en") -> Dict[str, Any]:
        """Prepare context-aware draft reply with approval requirement."""
        return self.ai_responder.prepare_reply(contact_name, incoming_message, user_intent_hint, lang=lang)

    # ── Phase 5: Calls & Live AI Call Assistant ──────────────────────────────
    def initiate_call(self, contact_name: str, call_type: str = "voice") -> Tuple[bool, str]:
        """Start WhatsApp call to contact."""
        open_res = self.find_and_open_contact(contact_name)
        if not open_res.get("ok"):
            return False, open_res.get("message", "Could not open contact for calling.")

        actual_contact = open_res.get("contact", contact_name)
        if len(actual_contact) > 50 or "\n" in actual_contact:
            actual_contact = contact_name
        ok, msg = self.call_mgr.initiate_call(actual_contact, call_type)
        self.permissions.log_audit("CALL_INITIATED", actual_contact, "APPROVED", msg)
        return ok, msg

    def activate_live_call(self, on_speech=None, tts=None) -> Tuple[bool, str]:
        """Activate ZENO Live Call Assistant mode."""
        ok, msg = self.call_mgr.start_live_call_assistant(on_speech, tts)
        self.permissions.log_audit("LIVE_CALL_ACTIVATE", "CALL_SESSION", "APPROVED", msg)
        return ok, msg

    def stop_live_call(self) -> str:
        """Interrupt and terminate Live Call Mode."""
        msg = self.call_mgr.stop_live_call_assistant()
        self.permissions.log_audit("LIVE_CALL_STOP", "CALL_SESSION", "GRANTED", msg)
        return msg


def get_whatsapp_manager() -> WhatsAppManager:
    return WhatsAppManager.get_instance()

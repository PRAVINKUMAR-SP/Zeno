"""
ZENO WhatsApp Message Sender
Types messages (plain, multiline, emojis) into the active conversation,
initiates send, and delegates to the status verifier.
"""
import logging
import time
from typing import Optional, Tuple

import pyperclip
from pywinauto.controls.uiawrapper import UIAWrapper

from .whatsapp_state import MessageState, DeliveryReport
from .whatsapp_status_verifier import WhatsAppStatusVerifier

logger = logging.getLogger("zeno_whatsapp_sender")


class WhatsAppMessageSender:
    """Manages input box typing, send triggering, and delivery verification."""

    def __init__(self, main_window: Optional[UIAWrapper] = None):
        self.main_window = main_window
        self.status_verifier = WhatsAppStatusVerifier(main_window)

    def set_window(self, window: UIAWrapper):
        self.main_window = window
        self.status_verifier.set_window(window)

    def _find_message_input_box(self) -> Optional[UIAWrapper]:
        """Find the message edit control in the open conversation."""
        if not self.main_window:
            return None

        # Look for edit box with Name 'Type a message'
        try:
            for edit in self.main_window.descendants(control_type="Edit"):
                name = (edit.element_info.name or "").lower()
                aid = (edit.element_info.automation_id or "").lower()
                if "type a message" in name or "message" in name or "textbox" in aid:
                    return edit
        except Exception as e:
            logger.warning(f"Error querying message input box: {e}")

        # Fallback: look for the last Edit control on the right panel
        edits = self.main_window.descendants(control_type="Edit")
        if edits:
            return edits[-1]
        return None

    def _find_send_button(self) -> Optional[UIAWrapper]:
        """Find the Send button (paper plane icon or 'Send' button)."""
        if not self.main_window:
            return None
        try:
            for btn in self.main_window.descendants(control_type="Button"):
                name = (btn.element_info.name or "").lower()
                aid = (btn.element_info.automation_id or "").lower()
                if "send" in name or "send" in aid:
                    return btn
        except Exception as e:
            logger.debug(f"Error finding send button: {e}")
        return None

    def send_message(self, contact_name: str, message_text: str) -> DeliveryReport:
        """
        Send message into the currently open conversation and observe its delivery status.
        """
        if not self.main_window:
            return DeliveryReport(
                state=MessageState.FAILED,
                verified=False,
                detail="WhatsApp window not available.",
                contact=contact_name,
                text=message_text
            )

        input_box = self._find_message_input_box()
        if not input_box:
            return DeliveryReport(
                state=MessageState.FAILED,
                verified=False,
                detail="Could not find 'Type a message' input box in WhatsApp.",
                contact=contact_name,
                text=message_text
            )

        try:
            input_box.click_input()
            time.sleep(0.2)

            # Use clipboard pasting to cleanly support emojis, newlines, and Tamil/Hindi Unicode
            pyperclip.copy(message_text)
            input_box.type_keys("^v", with_spaces=True)
            time.sleep(0.3)

            # Click send button if present, or press Enter
            send_btn = self._find_send_button()
            if send_btn:
                try:
                    send_btn.click_input()
                except Exception:
                    input_box.type_keys("{ENTER}")
            else:
                input_box.type_keys("{ENTER}")

            time.sleep(0.5)

            # Hand off to status verifier to observe the actual bubble & checkmarks
            return self.status_verifier.verify_delivery(contact_name, message_text)

        except Exception as e:
            logger.error(f"Failed sending message to {contact_name}: {e}")
            return DeliveryReport(
                state=MessageState.FAILED,
                verified=False,
                detail=f"Exception during message typing/send: {e}",
                contact=contact_name,
                text=message_text
            )

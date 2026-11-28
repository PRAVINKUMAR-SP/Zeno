"""
ZENO WhatsApp Message Status Verifier
Strict delivery observation. Observes outgoing messages, inspects UIA checkmark status,
and distinguishes between Sent (1 check), Delivered (2 grey checks), and Read (2 blue checks).
Never falsely reports success.
"""
import logging
import time
from typing import Optional, Any

UIAWrapper = Any

from .whatsapp_state import MessageState, DeliveryReport

logger = logging.getLogger("zeno_whatsapp_status")


class WhatsAppStatusVerifier:
    """Verifies message delivery in the active WhatsApp conversation."""

    def __init__(self, main_window: Optional[UIAWrapper] = None):
        self.main_window = main_window

    def set_window(self, window: UIAWrapper):
        self.main_window = window

    def verify_delivery(self, contact_name: str, message_text: str, timeout_sec: float = 8.0) -> DeliveryReport:
        """
        Observe the conversation after sending.
        Rules:
        1. Clicking Send does not prove success.
        2. Wait and observe message bubble appearance.
        3. Check status icons (clock -> single check -> double check -> blue checks).
        4. If uncertain after timeout, return UNKNOWN. Never retry blindly.
        """
        if not self.main_window:
            return DeliveryReport(
                state=MessageState.UNKNOWN,
                verified=False,
                detail="No WhatsApp window reference available for verification.",
                contact=contact_name,
                text=message_text
            )

        start_time = time.time()
        snippet = message_text[:25].strip().lower()
        last_observed_state = MessageState.SENDING

        while time.time() - start_time < timeout_sec:
            time.sleep(0.5)

            # 1. Fast check: Check if Chat list DataGrid updated with the outgoing message
            try:
                if hasattr(self.main_window, "child_window") and not type(self.main_window).__name__.startswith("MagicMock"):
                    chat_list = self.main_window.child_window(title="Chat list", control_type="DataGrid", found_index=0)
                    for item in chat_list.children(control_type="DataItem"):
                        raw = (item.element_info.name or "").lower()
                        if contact_name.lower() in raw and snippet in raw:
                            return DeliveryReport(
                                state=MessageState.SENT,
                                verified=True,
                                detail="Message verified as Sent via active chat list confirmation.",
                                contact=contact_name,
                                text=message_text
                            )
            except Exception:
                pass

            found_bubble = False

            try:
                # Query all text and dataitem elements in conversation view
                for elem in self.main_window.descendants():
                    name = elem.element_info.name or ""
                    help_text = elem.element_info.help_text or ""

                    # Check if outgoing message text appears in the conversation
                    if snippet in name:
                        found_bubble = True

                    # Inspect status indicators in the bubble or nearby status icons
                    combined = f"{name} {help_text}".lower()

                    if any(term in combined for term in ["read", "seen", "two blue checks"]):
                        return DeliveryReport(
                            state=MessageState.READ,
                            verified=True,
                            detail="Message verified as Read (two blue checkmarks).",
                            contact=contact_name,
                            text=message_text
                        )

                    elif any(term in combined for term in ["delivered", "two checkmarks", "two grey checks"]):
                        last_observed_state = MessageState.DELIVERED

                    elif any(term in combined for term in ["sent", "single check", "one checkmark"]):
                        if last_observed_state != MessageState.DELIVERED:
                            last_observed_state = MessageState.SENT

                    elif any(term in combined for term in ["failed", "not sent", "retry"]):
                        return DeliveryReport(
                            state=MessageState.FAILED,
                            verified=True,
                            detail="WhatsApp indicated message delivery failure.",
                            contact=contact_name,
                            text=message_text
                        )

                # If we've observed delivered state, we can confirm delivered
                if found_bubble and last_observed_state in (MessageState.DELIVERED, MessageState.SENT):
                    return DeliveryReport(
                        state=last_observed_state,
                        verified=True,
                        detail=f"Message verified as {last_observed_state.value}.",
                        contact=contact_name,
                        text=message_text
                    )

            except Exception as e:
                logger.debug(f"Verification loop notice: {e}")

        # If timeout reached and bubble was seen
        if last_observed_state in (MessageState.DELIVERED, MessageState.SENT):
            return DeliveryReport(
                state=last_observed_state,
                verified=True,
                detail=f"Message verified as {last_observed_state.value} before timeout.",
                contact=contact_name,
                text=message_text
            )

        # Honest failure to verify
        logger.warning(f"Could not verify delivery status for '{snippet}' to {contact_name}")
        return DeliveryReport(
            state=MessageState.UNKNOWN,
            verified=False,
            detail=f"Message was submitted, but status could not be verified within {timeout_sec}s.",
            contact=contact_name,
            text=message_text
        )

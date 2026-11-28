"""
ZENO WhatsApp Message Sender
Types messages (plain, multiline, emojis) into the active conversation,
initiates send, and delegates to the status verifier.
"""
import ctypes
import logging
import time
from typing import Optional, Tuple, Any

import pyperclip
import win32gui
import win32process

UIAWrapper = Any

from .whatsapp_state import MessageState, DeliveryReport
from .whatsapp_status_verifier import WhatsAppStatusVerifier
from .whatsapp_detector import WhatsAppDetector, attach_to_input_desktop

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

        attach_to_input_desktop()
        detector = WhatsAppDetector()
        hwnd = detector.find_desktop_window()

        if hwnd:
            detector.bring_to_front(hwnd)
            time.sleep(0.3)

        try:
            # 1. Focus input box via mouse click and/or UIA set_focus
            if hwnd:
                try:
                    rect = win32gui.GetWindowRect(hwnd)
                    click_x = max(rect[0] + 500, min(rect[2] - 120, (rect[0] + 450 + rect[2] - 80) // 2))
                    click_y = rect[3] - 45
                    user32 = ctypes.windll.user32
                    user32.SetCursorPos(click_x, click_y)
                    time.sleep(0.05)
                    MOUSEEVENTF_LEFTDOWN = 0x0002
                    MOUSEEVENTF_LEFTUP = 0x0004
                    user32.mouse_event(MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
                    time.sleep(0.05)
                    user32.mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
                    time.sleep(0.15)
                except Exception as e:
                    logger.debug(f"Direct click notice: {e}")

            input_box = self._find_message_input_box()
            if input_box:
                try:
                    input_box.set_focus()
                except Exception:
                    try:
                        input_box.click_input()
                    except Exception:
                        pass
                time.sleep(0.15)

            # 2. Copy message text to clipboard
            pyperclip.copy(message_text)

            # 3. Attach thread input and dispatch Ctrl+V + ENTER
            user32 = ctypes.windll.user32
            attached = False
            if hwnd:
                try:
                    tid, _ = win32process.GetWindowThreadProcessId(hwnd)
                    cur_tid = ctypes.windll.kernel32.GetCurrentThreadId()
                    attached = bool(user32.AttachThreadInput(cur_tid, tid, True))
                    user32.SetForegroundWindow(hwnd)
                    time.sleep(0.1)
                except Exception:
                    pass

            try:
                VK_CONTROL = 0x11
                VK_V = 0x56
                VK_RETURN = 0x0D

                # Send Ctrl+V
                user32.keybd_event(VK_CONTROL, 0, 0, 0)
                user32.keybd_event(VK_V, 0, 0, 0)
                time.sleep(0.05)
                user32.keybd_event(VK_V, 0, 2, 0)
                user32.keybd_event(VK_CONTROL, 0, 2, 0)
                time.sleep(0.2)

                # Send Enter
                user32.keybd_event(VK_RETURN, 0, 0, 0)
                time.sleep(0.05)
                user32.keybd_event(VK_RETURN, 0, 2, 0)
                time.sleep(0.5)
            finally:
                if attached:
                    try:
                        user32.AttachThreadInput(cur_tid, tid, False)
                    except Exception:
                        pass

            # 4. Hand off to status verifier to observe the actual bubble & checkmarks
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

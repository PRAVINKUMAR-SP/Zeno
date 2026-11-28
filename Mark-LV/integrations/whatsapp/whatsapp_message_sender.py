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
import win32con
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
        Preserves background state and returns focus to the user's active window after sending.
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

        user32 = ctypes.windll.user32
        prev_hwnd = user32.GetForegroundWindow()
        was_iconic = bool(win32gui.IsIconic(hwnd)) if hwnd else False

        # Bring WhatsApp to foreground briefly so it can reliably receive the message
        if hwnd:
            detector.bring_to_front(hwnd)
            time.sleep(0.12)

        try:
            input_box = self._find_message_input_box()
            if not input_box and hwnd:
                try:
                    rect = win32gui.GetWindowRect(hwnd)
                    click_x = max(rect[0] + 500, min(rect[2] - 120, (rect[0] + 450 + rect[2] - 80) // 2))
                    click_y = rect[3] - 45
                    user32.SetCursorPos(click_x, click_y)
                    time.sleep(0.04)
                    user32.mouse_event(0x0002, 0, 0, 0, 0)
                    time.sleep(0.04)
                    user32.mouse_event(0x0004, 0, 0, 0, 0)
                    time.sleep(0.08)
                    input_box = self._find_message_input_box()
                except Exception:
                    pass

            if input_box:
                try:
                    rect = input_box.rectangle()
                    if rect.left > 0 and rect.top > 0:
                        cx = (rect.left + rect.right) // 2
                        cy = (rect.top + rect.bottom) // 2
                        user32.SetCursorPos(cx, cy)
                        time.sleep(0.03)
                        user32.mouse_event(0x0002, 0, 0, 0, 0)
                        time.sleep(0.03)
                        user32.mouse_event(0x0004, 0, 0, 0, 0)
                        time.sleep(0.06)
                except Exception:
                    pass
                try:
                    input_box.set_focus()
                except Exception:
                    pass

            pyperclip.copy(message_text)
            time.sleep(0.05)

            pasted = False
            if input_box:
                try:
                    input_box.type_keys('^v{ENTER}')
                    pasted = True
                except Exception as e:
                    logger.debug(f"type_keys fallback notice: {e}")

            if not pasted:
                VK_CONTROL = 0x11
                VK_V = 0x56
                VK_RETURN = 0x0D
                user32.keybd_event(VK_CONTROL, 0, 0, 0)
                user32.keybd_event(VK_V, 0, 0, 0)
                time.sleep(0.04)
                user32.keybd_event(VK_V, 0, 2, 0)
                user32.keybd_event(VK_CONTROL, 0, 2, 0)
                time.sleep(0.06)
                user32.keybd_event(VK_RETURN, 0, 0, 0)
                time.sleep(0.04)
                user32.keybd_event(VK_RETURN, 0, 2, 0)

            time.sleep(0.2)
        except Exception as e:
            logger.error(f"Failed to dispatch message text to WhatsApp: {e}")
            return DeliveryReport(
                state=MessageState.FAILED,
                verified=False,
                detail=f"Failed to type message: {e}",
                contact=contact_name,
                text=message_text
            )
        finally:
            # ── Keep WhatsApp in Background & Restore User Foreground Window ──
            if hwnd:
                try:
                    if was_iconic:
                        win32gui.ShowWindow(hwnd, win32con.SW_MINIMIZE)
                    else:
                        SWP_NOSIZE = 0x0001
                        SWP_NOMOVE = 0x0002
                        SWP_NOACTIVATE = 0x0010
                        HWND_BOTTOM = 1
                        user32.SetWindowPos(hwnd, HWND_BOTTOM, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
                except Exception:
                    pass

            if prev_hwnd and prev_hwnd != hwnd and win32gui.IsWindow(prev_hwnd):
                try:
                    detector.bring_to_front(prev_hwnd)
                except Exception:
                    pass

        # 4. Hand off to status verifier to observe the actual bubble & checkmarks
        return self.status_verifier.verify_delivery(contact_name, message_text)

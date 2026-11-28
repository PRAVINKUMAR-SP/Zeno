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

        # Keep WhatsApp in background: if minimized, show without activation behind other windows
        if hwnd:
            if was_iconic:
                try:
                    win32gui.ShowWindow(hwnd, win32con.SW_SHOWNOACTIVATE)
                    HWND_BOTTOM = 1
                    user32.SetWindowPos(hwnd, HWND_BOTTOM, 0, 0, 0, 0,
                                        win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOACTIVATE)
                    time.sleep(0.15)
                except Exception:
                    pass

        attached = False
        cur_tid = None
        tid = None

        try:
            input_box = self._find_message_input_box()

            # 1. Focus input box via UIA set_focus (pure background, no mouse disruption)
            focused = False
            if input_box:
                try:
                    input_box.set_focus()
                    focused = True
                except Exception:
                    pass

            # Fallback to mouse click only if set_focus failed
            if not focused and hwnd:
                try:
                    if input_box:
                        r = input_box.rectangle()
                        click_x = (r.left + r.right) // 2
                        click_y = (r.top + r.bottom) // 2
                    else:
                        rect = win32gui.GetWindowRect(hwnd)
                        click_x = max(rect[0] + 500, min(rect[2] - 120, (rect[0] + 450 + rect[2] - 80) // 2))
                        click_y = rect[3] - 45

                    user32.SetCursorPos(click_x, click_y)
                    time.sleep(0.05)
                    MOUSEEVENTF_LEFTDOWN = 0x0002
                    MOUSEEVENTF_LEFTUP = 0x0004
                    user32.mouse_event(MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
                    time.sleep(0.05)
                    user32.mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
                    time.sleep(0.1)
                except Exception as e:
                    logger.debug(f"Direct click notice: {e}")
            time.sleep(0.08)

            # 2. Copy message text to clipboard
            pyperclip.copy(message_text)

            # 3. Attach thread input and dispatch Ctrl+V + ENTER in background
            if hwnd:
                try:
                    tid, _ = win32process.GetWindowThreadProcessId(hwnd)
                    cur_tid = ctypes.windll.kernel32.GetCurrentThreadId()
                    attached = bool(user32.AttachThreadInput(cur_tid, tid, True))
                    time.sleep(0.05)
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
                time.sleep(0.15)

                # Send Enter
                user32.keybd_event(VK_RETURN, 0, 0, 0)
                time.sleep(0.05)
                user32.keybd_event(VK_RETURN, 0, 2, 0)
                time.sleep(0.4)
            finally:
                if attached and cur_tid and tid:
                    try:
                        user32.AttachThreadInput(cur_tid, tid, False)
                    except Exception:
                        pass

                # ── Keep WhatsApp in Background & Restore User Foreground Window ──
                if hwnd:
                    try:
                        if was_iconic:
                            # WhatsApp was minimized -> restore minimized state so screen stays clean
                            win32gui.ShowWindow(hwnd, win32con.SW_MINIMIZE)
                        else:
                            # WhatsApp was in background -> push down in z-order
                            SWP_NOSIZE = 0x0001
                            SWP_NOMOVE = 0x0002
                            SWP_NOACTIVATE = 0x0010
                            HWND_BOTTOM = 1
                            user32.SetWindowPos(hwnd, HWND_BOTTOM, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)

                        # Immediately restore user's previous foreground window
                        if prev_hwnd and prev_hwnd != hwnd and win32gui.IsWindow(prev_hwnd):
                            user32.SetForegroundWindow(prev_hwnd)
                            user32.BringWindowToTop(prev_hwnd)
                    except Exception as e:
                        logger.debug(f"Window background restoration notice: {e}")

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

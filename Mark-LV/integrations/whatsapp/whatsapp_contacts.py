"""
ZENO WhatsApp Contact Search & Disambiguation
Handles contact search, fuzzy ranking, ambiguity detection, contact selection,
and active chat header identity verification.
"""
import logging
import re
import time
from typing import List, Optional, Tuple, Dict, Any

UIAWrapper = Any

from .whatsapp_state import WhatsAppContact

logger = logging.getLogger("zeno_whatsapp_contacts")


class WhatsAppContactManager:
    """Finds contacts in WhatsApp Desktop, handles disambiguation, and verifies conversation identity."""

    def __init__(self, main_window: Optional[UIAWrapper] = None):
        self.main_window = main_window

    def set_window(self, window: UIAWrapper):
        self.main_window = window

    def _find_search_box(self) -> Optional[UIAWrapper]:
        """Locate the 'Search or start a new chat' edit control."""
        if not self.main_window:
            return None
        try:
            for edit in self.main_window.descendants(control_type="Edit"):
                name = (edit.element_info.name or "").lower()
                aid = (edit.element_info.automation_id or "").lower()
                if "search" in name or "search" in aid or "_r_d_" in aid:
                    return edit
        except Exception as e:
            logger.warning(f"Error finding search box: {e}")
        return None

    def _get_chat_items(self) -> List[Tuple[str, UIAWrapper]]:
        """Retrieve all DataItem entries in the Chat list."""
        if not self.main_window:
            return []
        items = []
        try:
            for item in self.main_window.descendants(control_type="DataItem"):
                name = item.element_info.name or ""
                if name:
                    items.append((name, item))
        except Exception as e:
            logger.warning(f"Error querying chat items: {e}")
        return items

    def _parse_contact_name_from_item(self, raw_name: str) -> str:
        """
        WhatsApp DataItem names typically look like:
        'Kutty 3:33 pm Hi, I am Zeno...' or
        '10 unread messages Spartan warriors 💥 Thursday ~ajay : 1000' or
        'S. PRAVINKUMAR. PTK 27/10/2026 Tomorrow you are attending...'
        Extract just the clean contact or group name.
        """
        text = raw_name
        # Strip unread messages prefix if present
        text = re.sub(r"^\d+\s+unread\s+messages?\s+", "", text, flags=re.IGNORECASE)
        # Often the contact name is followed by a time/date e.g. " 3:33 pm " or " 27/10/2026 " or " Yesterday "
        match = re.split(
            r"\s+(?:\d{1,2}:\d{2}\s*(?:am|pm)?|\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}|yesterday|today|monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b",
            text,
            flags=re.IGNORECASE
        )
        if match and match[0].strip():
            candidate = match[0].strip()
            if len(candidate) <= 50 and "\n" not in candidate:
                return candidate
            return candidate.split("\n")[0][:40].strip()
        # Fallback to the first chunk
        return text.split("\n")[0][:40].strip()

    def search_contact(self, query: str) -> Tuple[str, List[WhatsAppContact], Optional[UIAWrapper]]:
        """
        Search for a contact name.
        Returns:
            status: "EXACT_MATCH" | "AMBIGUOUS" | "NOT_FOUND"
            candidates: list of WhatsAppContact objects
            selected_item: UIAWrapper to click if exact
        """
        query_clean = query.strip().lower()
        search_box = self._find_search_box()
        if not search_box:
            logger.warning("Could not find WhatsApp search box.")
            # Scan existing visible chat list directly
            return self._scan_visible_chats(query_clean)

        try:
            # Clear and type into search box
            search_box.click_input()
            time.sleep(0.2)
            # Select all and delete
            search_box.type_keys("^a{BACKSPACE}", with_spaces=True)
            time.sleep(0.2)
            search_box.type_keys(query, with_spaces=True)
            time.sleep(0.8)  # Wait for search results to filter
        except Exception as e:
            logger.warning(f"Failed typing in search box: {e}")

        # Scan filtered items
        items = self._get_chat_items()
        matched = []
        exact_matches = []

        seen_names = set()
        for raw, wrapper in items:
            cname = self._parse_contact_name_from_item(raw)
            if not cname or cname in seen_names:
                continue
            seen_names.add(cname)

            contact_obj = WhatsAppContact(
                name=cname,
                raw_dataitem=raw,
                unread_count=self._extract_unread_count(raw)
            )

            c_lower = cname.lower()
            if c_lower == query_clean:
                exact_matches.append((contact_obj, wrapper))
            elif query_clean in c_lower:
                matched.append((contact_obj, wrapper))

        if len(exact_matches) == 1:
            return "EXACT_MATCH", [exact_matches[0][0]], exact_matches[0][1]
        elif len(exact_matches) > 1:
            return "AMBIGUOUS", [x[0] for x in exact_matches], None
        elif len(matched) == 1:
            return "EXACT_MATCH", [matched[0][0]], matched[0][1]
        elif len(matched) > 1:
            return "AMBIGUOUS", [x[0] for x in matched], None
        else:
            return "NOT_FOUND", [], None

    def _scan_visible_chats(self, query_clean: str) -> Tuple[str, List[WhatsAppContact], Optional[UIAWrapper]]:
        """Fallback scan of visible chats when search box is not found."""
        items = self._get_chat_items()
        matched = []
        for raw, wrapper in items:
            cname = self._parse_contact_name_from_item(raw)
            if query_clean in cname.lower():
                matched.append((WhatsAppContact(name=cname, raw_dataitem=raw), wrapper))

        if len(matched) == 1:
            return "EXACT_MATCH", [matched[0][0]], matched[0][1]
        elif len(matched) > 1:
            return "AMBIGUOUS", [x[0] for x in matched], None
        return "NOT_FOUND", [], None

    def _extract_unread_count(self, raw_text: str) -> int:
        """Extract unread count if item says 'X unread messages'."""
        m = re.search(r"(\d+)\s+unread\s+messages?", raw_text, re.IGNORECASE)
        if m:
            try:
                return int(m.group(1))
            except ValueError:
                pass
        return 0

    def open_conversation(self, item_wrapper: UIAWrapper, expected_name: str) -> Tuple[bool, str]:
        """Click the contact in the list and verify the chat header matches."""
        # Fast path: check if conversation is already open & active
        verified, active_name = self.verify_active_chat_header(expected_name)
        if verified:
            return True, f"Opened conversation with {active_name}."

        detector = None
        hwnd = None
        prev_hwnd = None
        was_iconic = False
        try:
            import ctypes, win32gui, win32con
            from .whatsapp_detector import WhatsAppDetector
            detector = WhatsAppDetector()
            hwnd = detector.find_desktop_window()
            user32 = ctypes.windll.user32
            prev_hwnd = user32.GetForegroundWindow()
            was_iconic = bool(win32gui.IsIconic(hwnd)) if hwnd else False

            if hwnd and prev_hwnd != hwnd:
                detector.bring_to_front(hwnd)
                time.sleep(0.12)

            item_wrapper.click_input()
            time.sleep(0.4)
            verified, active_name = self.verify_active_chat_header(expected_name)
            if verified:
                return True, f"Opened conversation with {active_name}."
            # Strict safety enforcement: Never proceed to send if header identity cannot be verified!
            logger.error(f"Header verification failed! Expected '{expected_name}', got '{active_name}'. Aborting.")
            return False, f"Could not verify conversation header for '{expected_name}'. Header displayed: '{active_name}'."
        except Exception as e:
            return False, f"Failed clicking contact item: {e}"
        finally:
            if detector and hwnd:
                try:
                    import ctypes, win32gui, win32con
                    user32 = ctypes.windll.user32
                    if was_iconic:
                        win32gui.ShowWindow(hwnd, win32con.SW_MINIMIZE)
                    else:
                        SWP_NOSIZE = 0x0001
                        SWP_NOMOVE = 0x0002
                        SWP_NOACTIVATE = 0x0010
                        HWND_BOTTOM = 1
                        user32.SetWindowPos(hwnd, HWND_BOTTOM, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
                    if prev_hwnd and prev_hwnd != hwnd and win32gui.IsWindow(prev_hwnd):
                        detector.bring_to_front(prev_hwnd)
                except Exception:
                    pass

    def verify_active_chat_header(self, expected_name: str) -> Tuple[bool, str]:
        """
        Verify that the top header of the active conversation matches the target contact.
        Prevents sending messages into the wrong chat and avoids matching message bubbles or toolbars.
        """
        if not self.main_window:
            return False, "Unknown"

        try:
            expected_lower = expected_name.lower().strip()
            expected_tokens = [t for t in re.split(r"[\s\.,_-]+", expected_lower) if len(t) >= 2]

            def _matches(candidate: str) -> bool:
                c_low = candidate.lower().strip()
                if c_low == expected_lower:
                    return True
                if expected_tokens and all(tok in c_low for tok in expected_tokens):
                    return True
                return False

            # 1. Search Text elements strictly in header area (short text, no newlines)
            for text_elem in self.main_window.descendants(control_type="Text"):
                try:
                    name = (text_elem.element_info.name or "").strip()
                    # Filter out message bubbles, document bodies, long previews
                    if not name or len(name) > 50 or "\n" in name:
                        continue
                    if _matches(name):
                        return True, name
                except Exception:
                    continue

            # 2. Search Button elements strictly in header (contact title button)
            ignored_buttons = {
                "chats", "calls", "search", "back", "video call", "voice call",
                "attach", "more options", "settings", "close", "minimize", "maximize",
                "type a message", "send", "emoji", "menu"
            }
            for btn in self.main_window.descendants(control_type="Button"):
                try:
                    name = (btn.element_info.name or "").strip()
                    if not name or len(name) > 50 or "\n" in name:
                        continue
                    if name.lower() in ignored_buttons:
                        continue
                    if _matches(name):
                        return True, name
                except Exception:
                    continue
        except Exception as e:
            logger.debug(f"Header verification error: {e}")

        return False, "Unverified"

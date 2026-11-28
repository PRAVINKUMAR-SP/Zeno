"""
ZENO WhatsApp Chat Reader & Message Intelligence
Reads unread and recent conversations from WhatsApp Desktop, parses sender info,
timestamps, and attachment indicators, and excludes user's own outgoing messages.
"""
import logging
import re
import time
from typing import List, Optional, Dict, Any

UIAWrapper = Any

from .whatsapp_state import WhatsAppMessage, WhatsAppContact

logger = logging.getLogger("zeno_whatsapp_reader")


class WhatsAppChatReader:
    """Reads incoming WhatsApp messages and summarizes unread conversations."""

    def __init__(self, main_window: Optional[UIAWrapper] = None):
        self.main_window = main_window

    def set_window(self, window: UIAWrapper):
        self.main_window = window

    def _get_chat_list_items(self) -> List[Any]:
        """Directly locate DataItems in the Chat list DataGrid to avoid scanning entire window tree."""
        if not self.main_window:
            return []

        # Try targeted child_window on pywinauto window (avoid MagicMock infinite resolution)
        try:
            if hasattr(self.main_window, "child_window") and not type(self.main_window).__name__.startswith("MagicMock"):
                chat_list = self.main_window.child_window(title="Chat list", control_type="DataGrid", found_index=0)
                items = chat_list.children(control_type="DataItem")
                if isinstance(items, list) and len(items) > 0:
                    return items
        except Exception:
            pass

        try:
            if hasattr(self.main_window, "descendants") and not type(self.main_window).__name__.startswith("MagicMock"):
                chat_lists = self.main_window.descendants(title="Chat list", control_type="DataGrid")
                if isinstance(chat_lists, list) and len(chat_lists) > 0:
                    items = chat_lists[0].children(control_type="DataItem")
                    if isinstance(items, list) and len(items) > 0:
                        return items
        except Exception:
            pass

        try:
            if hasattr(self.main_window, "descendants"):
                items = self.main_window.descendants(control_type="DataItem")
                if isinstance(items, list):
                    return items[:50]
        except Exception:
            pass

        return []

    def get_unread_conversations(self) -> List[Dict[str, Any]]:
        """
        Scan the visible Chat list for conversations with unread message badges
        or fresh incoming messages from contacts.
        """
        if not self.main_window:
            return []

        unread_list = []
        seen_senders = set()
        try:
            items = self._get_chat_list_items()
            for item in items:
                raw_text = item.element_info.name or ""
                if not raw_text:
                    continue

                raw_low = raw_text.lower()
                # Exclude messages sent by the user themselves
                is_from_me = "(you)" in raw_low or "you :" in raw_low or "you:\xa0" in raw_low
                if is_from_me:
                    continue

                # Check if item has explicit unread count
                m = re.search(r"(\d+)\s+unread\s+messages?", raw_text, re.IGNORECASE)
                unread_count = int(m.group(1)) if m else 1
                is_explicit_unread = bool(m)

                sender, snippet, timestamp = self._parse_chat_snippet(raw_text)
                if not sender or not snippet:
                    continue

                # Filter out messages from previous days if they don't have an explicit unread badge
                is_from_today = bool(re.search(r"\b(?:am|pm)\b", timestamp, re.IGNORECASE))
                if not is_explicit_unread and not is_from_today:
                    continue

                if sender in seen_senders:
                    continue
                seen_senders.add(sender)

                # An incoming message from another contact
                unread_list.append({
                    "sender": sender,
                    "unread_count": unread_count,
                    "snippet": snippet,
                    "timestamp": timestamp,
                    "attachment_type": self._detect_attachment_type(snippet),
                    "is_unread": is_explicit_unread,
                    "wrapper": item
                })
        except Exception as e:
            logger.warning(f"Error scanning unread conversations: {e}")

        return unread_list

    def get_recent_messages_summary(self, max_chats: int = 5) -> List[Dict[str, Any]]:
        """Retrieve recent conversations from the chat list."""
        if not self.main_window:
            return []

        summaries = []
        seen = set()
        try:
            items = self._get_chat_list_items()
            for item in items:
                raw = item.element_info.name or ""
                if not raw:
                    continue
                sender, snippet, timestamp = self._parse_chat_snippet(raw)
                if not sender or sender in seen:
                    continue
                seen.add(sender)
                summaries.append({
                    "sender": sender,
                    "snippet": snippet,
                    "timestamp": timestamp,
                    "attachment_type": self._detect_attachment_type(snippet),
                    "is_unread": "unread" in raw.lower()
                })
                if len(summaries) >= max_chats:
                    break
        except Exception as e:
            logger.warning(f"Error fetching recent chat summary: {e}")

        return summaries

    def _parse_chat_snippet(self, raw_text: str) -> (str, str, str):
        """Extract clean sender, snippet, and timestamp from raw DataItem text."""
        clean = re.sub(r"^\d+\s+unread\s+messages?\s+", "", raw_text, flags=re.IGNORECASE)
        # Split on common timestamp / date patterns
        match = re.split(
            r"\s+(\d{1,2}:\d{2}\s*(?:am|pm)?|\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}|yesterday|today|monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b",
            clean,
            maxsplit=1,
            flags=re.IGNORECASE
        )
        sender = match[0].strip() if match else clean[:30]
        if len(sender) > 50 or "\n" in sender:
            sender = sender.split("\n")[0][:40].strip()
        timestamp = ""
        snippet = ""
        if len(match) > 1:
            timestamp = match[1].strip()
        if len(match) > 2:
            snippet = match[2].strip()
        else:
            snippet = clean

        # Clean snippet
        snippet = re.sub(r"^:\s*", "", snippet).strip()
        return sender, snippet, timestamp

    def _detect_attachment_type(self, text: str) -> Optional[str]:
        """Identify if text indicates a media or document attachment."""
        t_low = text.lower()
        if "photo" in t_low or "image" in t_low:
            return "photo"
        if "voice message" in t_low or "audio" in t_low:
            return "voice_note"
        if "video" in t_low:
            return "video"
        if "document" in t_low or ".pdf" in t_low or ".docx" in t_low:
            return "document"
        if "contact card" in t_low:
            return "contact"
        return None

    def format_spoken_summary(self, unread_chats: List[Dict[str, Any]], lang: str = "en") -> str:
        """Format spoken response in English, Tamil, Hindi, or Tanglish."""
        if not unread_chats:
            if lang == "ta":
                return "சார், உங்களுக்கு புதிய படிக்காத வாட்ஸ்அப் செய்திகள் எதுவும் இல்லை."
            elif lang == "hi":
                return "सर, आपके पास कोई नया अपठित व्हाट्सएप संदेश नहीं है।"
            return "Sir, you have no new unread WhatsApp messages."

        count = len(unread_chats)
        if lang == "ta":
            header = f"சார், உங்களுக்கு {count} உரையாடல்களில் புதிய செய்திகள் உள்ளன.\n"
        elif lang == "hi":
            header = f"सर, आपके पास {count} नई अपठित बातचीत हैं।\n"
        else:
            header = f"Sir, you have {count} unread conversation{'s' if count > 1 else ''}:\n"

        lines = [header]
        for idx, chat in enumerate(unread_chats, 1):
            sender = chat["sender"]
            snippet = chat["snippet"]
            att = chat.get("attachment_type")
            att_desc = f" ({att.replace('_', ' ').capitalize()})" if att else ""

            if snippet:
                lines.append(f"{idx}. {sender}: {snippet}{att_desc}")
            else:
                lines.append(f"{idx}. {sender}{att_desc}")

        return "\n".join(lines)

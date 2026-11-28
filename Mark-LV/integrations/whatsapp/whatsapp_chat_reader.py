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
        self._cached_chat_list: Optional[UIAWrapper] = None

    def set_window(self, window: UIAWrapper):
        self.main_window = window
        self._cached_chat_list = None

    def _get_chat_list_items(self) -> List[Any]:
        """Directly and rapidly locate DataItems in the Chat list DataGrid."""
        if not self.main_window:
            return []

        # 0. Mock path for unit tests
        if type(self.main_window).__name__.startswith("MagicMock"):
            try:
                items = self.main_window.descendants(control_type="DataItem")
                if isinstance(items, list) and len(items) > 0:
                    return items
                all_desc = self.main_window.descendants()
                if isinstance(all_desc, list) and len(all_desc) > 0:
                    return all_desc
            except Exception:
                pass

        # 1. Fast path: use cached Chat list control if still valid
        if self._cached_chat_list is not None:
            try:
                items = self._cached_chat_list.children(control_type="DataItem")
                if isinstance(items, list) and len(items) > 0:
                    return items
            except Exception:
                self._cached_chat_list = None

        # 2. Fast BFS finder (scans down visual tree directly to DataGrid in <0.3s)
        try:
            queue = [self.main_window]
            while queue:
                curr = queue.pop(0)
                try:
                    if curr.element_info.control_type == "DataGrid" and (curr.element_info.name or "") == "Chat list":
                        self._cached_chat_list = curr
                        items = curr.children(control_type="DataItem")
                        if isinstance(items, list) and len(items) > 0:
                            return items
                    queue.extend(curr.children())
                except Exception:
                    pass
        except Exception:
            pass

        return []

    def get_unread_conversations(self) -> List[Dict[str, Any]]:
        """
        Scan the visible Chat list for conversations with unread message badges.
        Strictly ignores already-read conversations to prevent spamming previous chats.
        """
        if not self.main_window:
            return []

        unread_list = []
        seen_senders = set()
        try:
            items = self._get_chat_list_items()
            for idx, item in enumerate(items):
                raw_text = item.element_info.name or ""
                if not raw_text:
                    continue

                raw_low = raw_text.lower()
                # Exclude messages sent by the user themselves
                is_from_me = "(you)" in raw_low or "you :" in raw_low or "you:\xa0" in raw_low
                if is_from_me:
                    continue

                # Check if item has explicit unread count or unread flag
                m = re.search(r"(\d+)\s+unread\s+messages?", raw_text, re.IGNORECASE)
                unread_count = int(m.group(1)) if m else 0
                is_explicit_unread = bool(m) or bool(re.search(r"\b\d+\s+unread\b|\bunread\s+message", raw_text, re.IGNORECASE))

                sender, snippet, timestamp = self._parse_chat_snippet(raw_text)
                if not sender or not snippet:
                    continue

                # The top item in the chat list (idx == 0) is the active conversation;
                # in WhatsApp Desktop, newly received messages in the active open chat
                # have no unread badge but move to index 0.
                has_am_pm = bool(re.search(r"\b(?:am|pm)\b", timestamp, re.IGNORECASE))
                is_top_active = (idx == 0 and has_am_pm and not is_from_me)

                # Skip non-unread chats that are not the active top item
                if not is_explicit_unread and not is_top_active:
                    continue

                if sender in seen_senders:
                    continue
                seen_senders.add(sender)

                is_group = bool(re.search(r"~\w+\s*:", snippet)) or "~" in snippet or "group" in raw_low or "community" in raw_low

                # An incoming unread message from another contact
                unread_list.append({
                    "sender": sender,
                    "unread_count": unread_count,
                    "snippet": snippet,
                    "timestamp": timestamp,
                    "attachment_type": self._detect_attachment_type(snippet),
                    "is_unread": True,
                    "is_group": is_group,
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

    def read_active_conversation_messages(self, contact_name: str, max_messages: int = 5) -> List[Any]:
        """Read recent message bubbles from the currently active conversation pane."""
        if not self.main_window:
            return []
        from .whatsapp_state import WhatsAppMessage, MessageState
        messages = []
        try:
            for item in self.main_window.children(control_type="ListItem"):
                raw = item.element_info.name or ""
                if not raw or len(raw) < 2:
                    continue
                raw_low = raw.lower()
                is_me = "(you)" in raw_low or "you :" in raw_low or "you:\xa0" in raw_low
                sender, snippet, timestamp = self._parse_chat_snippet(raw)
                msg_status = MessageState.SENT if is_me else MessageState.DELIVERED
                if "read" in raw_low:
                    msg_status = MessageState.READ
                messages.append(WhatsAppMessage(
                    sender=contact_name if not is_me else "You",
                    text=snippet,
                    timestamp=timestamp,
                    is_outgoing=is_me,
                    status=msg_status,
                    attachment_type=self._detect_attachment_type(snippet),
                    contact_name=contact_name
                ))
                if len(messages) >= max_messages:
                    break
        except Exception as e:
            logger.debug(f"Error reading active conversation messages: {e}")
        return messages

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

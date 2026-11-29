"""
ZENO WhatsApp Autonomous Intelligent Auto-Responder
Combines real-time unread message detection, AI intent classification,
context-aware reply generation, and automated delivery verification.

Modes:
- SUPERVISED: Discovers incoming messages, crafts AI drafts, notifies the user, and waits for approval.
- AUTOPILOT: Automatically evaluates context, generates intelligent replies, and dispatches verified messages.
- BUSY: Automatically informs callers/senders of current busy/meeting status with cooldown protection.
"""
from __future__ import annotations

import json
import logging
import os
import threading
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable, Dict, List, Optional, Set, Any

from .whatsapp_state import MessageState, DeliveryReport

logger = logging.getLogger("zeno_whatsapp_auto_responder")


class AutoReplyMode(str, Enum):
    SUPERVISED = "SUPERVISED"    # Drafts reply & asks user confirmation before sending
    AUTOPILOT = "AUTOPILOT"      # Auto-replies with AI-generated text and verifies delivery
    BUSY = "BUSY"                # Auto-replies with preset or AI-adapted busy status


@dataclass
class AutoResponderConfig:
    mode: AutoReplyMode = AutoReplyMode.SUPERVISED
    allowed_contacts: List[str] = field(default_factory=lambda: ["*"])  # ["*"] = all, or specific names
    poll_interval_sec: float = 3.0
    cooldown_sec: float = 5.0   # Fast 5s cooldown for continuous fast replies
    busy_message: str = "I am currently busy in a meeting. I will get back to you shortly."
    language: str = "en"          # en, ta, hi, tanglish
    max_auto_replies_per_hour: int = 50  # Allow continuous conversations
    approval_ttl_sec: float = 300.0  # 5 minutes pending approval expiry
    baseline_on_startup: bool = False  # When True, records existing chats on startup & only replies to newly arrived messages
    allow_groups: bool = False
    enable_sapi_tts: bool = False  # When False, only ZENO speaks via voice callback, eliminating duplicate audio


class WhatsAppAutoResponder:
    """Autonomous message reader, AI reply preparer, and verified auto-sender."""

    def __init__(
        self,
        manager=None,
        notify_callback: Optional[Callable[[str], None]] = None,
        voice_callback: Optional[Callable[[str], None]] = None,
    ):
        self.manager = manager
        self.notify = notify_callback or (lambda msg: logger.info(f"[AutoResponder] {msg}"))
        self._voice_callback = voice_callback
        self._baseline_done = False

        self.config = AutoResponderConfig()
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._is_active = False

        # State tracking: contact -> last reply timestamp
        self._last_reply_times: Dict[str, float] = {}
        # Track seen/processed message hashes to prevent duplicate responses
        self._processed_messages: Set[str] = set()
        # Rolling hourly send timestamps for rate limiting
        self._sent_timestamps: List[float] = []
        # Pending approvals in supervised mode: approval_id -> packet
        self._pending_approvals: Dict[str, Dict[str, Any]] = {}

        # Telemetry stats
        self.stats = {
            "started_at": 0.0,
            "cycles_run": 0,
            "messages_scanned": 0,
            "replies_sent": 0,
            "approvals_waiting": 0,
        }

        # Cache file to remember handled messages across restarts
        self._cache_file = os.path.expanduser(r"~\.zeno\whatsapp_auto_cache.json")
        self._load_cache()

    def _is_rate_limited(self) -> bool:
        """Enforces rolling 60-minute rate limit for automated replies."""
        now = time.time()
        self._sent_timestamps = [t for t in self._sent_timestamps if now - t < 3600.0]
        return len(self._sent_timestamps) >= self.config.max_auto_replies_per_hour

    def _prune_expired_approvals(self):
        """Prune supervised draft replies that have exceeded TTL (default: 5 mins)."""
        now = time.time()
        expired = [aid for aid, p in self._pending_approvals.items() if now - p.get("created_at", 0) > self.config.approval_ttl_sec]
        for aid in expired:
            popped = self._pending_approvals.pop(aid, None)
            if popped:
                sender = popped.get("sender", "Unknown")
                mgr = self._get_manager()
                if hasattr(mgr, "permissions"):
                    mgr.permissions.log_audit("APPROVAL_EXPIRED", sender, "EXPIRED", f"Draft expired after {self.config.approval_ttl_sec}s")
                self.notify(f"[EXPIRED] Suggested reply for {sender} expired and was discarded.")
        if expired:
            self.stats["approvals_waiting"] = len(self._pending_approvals)

    def set_voice_callback(self, cb: Optional[Callable[[str], None]]):
        """Set or update the speech channel (e.g. jarvis.plugin_say)."""
        self._voice_callback = cb

    def _speak(self, text: str):
        """Announce text asynchronously using voice callback and Windows SAPI SpVoice."""
        if not text:
            return

        # 1. Spoken callback into ZENO live stream (if connected)
        if self._voice_callback:
            try:
                prompt_instruction = (
                    f"[WHATSAPP ALERT — NEW MESSAGE/ACTION]\n"
                    f"{text}\n"
                    f"Speak this announcement to the user now, briefly and naturally in your voice. Do not call any tools."
                )
                self._voice_callback(prompt_instruction)
            except Exception as e:
                logger.debug(f"Voice callback notice: {e}")
            return  # Prevents duplicate audio! When ZENO voice callback is active, ONLY ZENO speaks!

        # 2. Local Windows SAPI SpVoice ONLY when no ZENO voice callback is connected and SAPI is enabled
        if getattr(self.config, "enable_sapi_tts", False):
            def _sapi_worker():
                try:
                    import win32com.client
                    import pythoncom
                    pythoncom.CoInitialize()
                    try:
                        sapi = win32com.client.Dispatch("SAPI.SpVoice")
                        sapi.Speak(text, 0)
                    finally:
                        pythoncom.CoUninitialize()
                except Exception as e:
                    logger.debug(f"Local SAPI SpVoice notice: {e}")
    
            threading.Thread(target=_sapi_worker, daemon=True, name="zeno-wa-tts").start()

    def _format_announcement(self, sender: str, snippet: str, reply: str, is_draft: bool = False) -> str:
        """Format spoken announcement for the user in their preferred language."""
        lang = (self.config.language or "en").lower()
        if is_draft:
            if lang == "ta":
                return f"சார், {sender} kitta irunthu WhatsApp message: '{snippet}'. Suggest panna reply: '{reply}'. Send pannalama?"
            elif lang == "tanglish":
                return f"Sir, {sender} send pannanga: '{snippet}'. Suggested reply: '{reply}'. Send pannalama?"
            elif lang == "hi":
                return f"सर, {sender} se WhatsApp message: '{snippet}'. Suggested reply hai: '{reply}'. Bhej doon?"
            else:
                return f"Sir, new message from {sender}: '{snippet}'. Suggested reply is: '{reply}'. Shall I send this message?"
        else:
            if lang == "ta":
                return f"சார், {sender} kitta irunthu message: '{snippet}'. ZENO '{reply}' nu reply panniruchu. Message வெற்றிகரமாக அனுப்பப்பட்டது."
            elif lang == "tanglish":
                return f"Sir, {sender} send pannanga: '{snippet}'. ZENO replied: '{reply}'. Message successfully sent."
            elif lang == "hi":
                return f"सर, {sender} se message: '{snippet}'. ZENO ne reply bheja: '{reply}'. Message सफलतापूर्वक भेज दिया गया है।"
            else:
                return f"Sir, new WhatsApp message from {sender}: '{snippet}'. I replied: '{reply}'. Message sent successfully to {sender}."

    def _get_manager(self):
        if self.manager is not None:
            return self.manager
        from .whatsapp_manager import get_whatsapp_manager
        self.manager = get_whatsapp_manager()
        return self.manager

    def _load_cache(self):
        try:
            if os.path.isfile(self._cache_file):
                with open(self._cache_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self._processed_messages = set(data.get("processed", []))
                    self._last_reply_times = data.get("last_reply_times", {})
        except Exception as e:
            logger.debug(f"Could not load auto-reply cache: {e}")

    def _save_cache(self):
        try:
            os.makedirs(os.path.dirname(self._cache_file), exist_ok=True)
            # Retain only recent items (last 200)
            recent_processed = list(self._processed_messages)[-200:]
            with open(self._cache_file, "w", encoding="utf-8") as f:
                json.dump({
                    "processed": recent_processed,
                    "last_reply_times": self._last_reply_times,
                    "updated_at": time.time(),
                }, f, indent=2)
        except Exception as e:
            logger.debug(f"Could not save auto-reply cache: {e}")

    @staticmethod
    def _msg_hash(sender: str, snippet: str, timestamp: str = "") -> str:
        clean = f"{sender.strip().lower()}::{timestamp.strip().lower()}::{snippet.strip().lower()}"
        return clean

    def clear_cache(self):
        """Reset cached messages and reply history."""
        self._processed_messages.clear()
        self._last_reply_times.clear()
        self._baseline_done = False
        try:
            if os.path.isfile(self._cache_file):
                os.remove(self._cache_file)
        except Exception:
            pass

    def _is_contact_allowed(self, contact: str) -> bool:
        if "*" in self.config.allowed_contacts:
            return True
        c_low = contact.lower()
        return any(allowed.lower() in c_low or c_low in allowed.lower() for allowed in self.config.allowed_contacts)

    def _is_on_cooldown(self, contact: str) -> bool:
        last = self._last_reply_times.get(contact.lower())
        if last is None:
            return False
        return (time.time() - last) < self.config.cooldown_sec

    def configure(self, **kwargs) -> AutoResponderConfig:
        for k, v in kwargs.items():
            if hasattr(self.config, k):
                setattr(self.config, k, v)
        return self.config

    def start(self, config: Optional[AutoResponderConfig] = None) -> Tuple[bool, str]:
        """Start the autonomous background monitoring and auto-reply service."""
        if self._is_active:
            return True, "Auto-responder is already running."

        if config:
            self.config = config

        self._stop_event.clear()
        self._is_active = True
        self.stats["started_at"] = time.time()

        self._thread = threading.Thread(target=self._worker_loop, daemon=True, name="zeno-wa-auto-responder")
        self._thread.start()

        msg = f"WhatsApp Auto-Responder started in {self.config.mode.value} mode (Polling every {self.config.poll_interval_sec}s)."
        self.notify(msg)
        return True, msg

    def stop(self) -> str:
        """Stop the background auto-responder service."""
        if not self._is_active:
            return "Auto-responder is not currently active."

        self._stop_event.set()
        self._is_active = False
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)

        self._save_cache()
        msg = f"WhatsApp Auto-Responder stopped. Total replies sent: {self.stats['replies_sent']}."
        self.notify(msg)
        return msg

    def is_running(self) -> bool:
        return self._is_active

    def get_stats(self) -> Dict[str, Any]:
        return {
            "active": self._is_active,
            "mode": self.config.mode.value,
            "allowed_contacts": self.config.allowed_contacts,
            "poll_interval_sec": self.config.poll_interval_sec,
            "cooldown_sec": self.config.cooldown_sec,
            "cycles_run": self.stats["cycles_run"],
            "messages_scanned": self.stats["messages_scanned"],
            "replies_sent": self.stats["replies_sent"],
            "pending_approvals": len(self._pending_approvals),
            "pending_list": list(self._pending_approvals.values()),
        }

    def _worker_loop(self):
        """Continuous background polling loop."""
        try:
            from .whatsapp_detector import attach_to_input_desktop
            attach_to_input_desktop()
        except Exception:
            pass

        while not self._stop_event.is_set():
            try:
                self.poll_once()
            except Exception as e:
                logger.error(f"Error in auto-responder cycle: {e}")

            # Sleep in small slices to respond promptly to stop events
            slices = int(max(1.0, self.config.poll_interval_sec) * 10)
            for _ in range(slices):
                if self._stop_event.is_set():
                    break
                time.sleep(0.1)

    def poll_once(self) -> List[Dict[str, Any]]:
        """
        Executes a single scan cycle:
        1. Checks permission and prunes expired approvals.
        2. Reads unread conversations.
        3. Filters out already processed or cooldown contacts.
        4. Drafts replies based on mode (SUPERVISED, AUTOPILOT, BUSY).
        5. Sends verified message or queues approval.
        """
        mgr = self._get_manager()
        self.stats["cycles_run"] += 1

        # Check monitoring permission
        if hasattr(mgr, "permissions") and not mgr.permissions.is_monitoring_enabled():
            logger.debug("WhatsApp background monitoring is disabled in permissions.")
            return []

        # Prune expired supervised approvals
        self._prune_expired_approvals()

        # Check unread messages
        read_res = mgr.read_unread_messages()
        if not read_res.get("ok"):
            return []

        conversations = read_res.get("conversations") or read_res.get("unread_chats") or []
        if not conversations:
            return []

        # ── 1. Startup Baselining ─────────────────────────────────────────────
        # If baseline_on_startup is enabled, record all currently existing messages
        # on cycle 1 so we NEVER auto-reply to historical/past chats.
        if self.config.baseline_on_startup and not self._baseline_done:
            baseline_count = 0
            for conv in conversations:
                s = conv.get("sender", "").strip()
                sn = conv.get("snippet", "").strip()
                ts = conv.get("timestamp", "").strip()
                if s:
                    self._processed_messages.add(self._msg_hash(s, sn, ts))
                    baseline_count += 1
            # Also record recent conversations to be safe against non-unread items
            try:
                recents = mgr.reader.get_recent_messages_summary(max_chats=25)
                for rc in recents:
                    s = rc.get("sender", "").strip()
                    sn = rc.get("snippet", "").strip()
                    ts = rc.get("timestamp", "").strip()
                    if s:
                        self._processed_messages.add(self._msg_hash(s, sn, ts))
                        baseline_count += 1
            except Exception:
                pass
            self._baseline_done = True
            self._save_cache()
            msg = f"WhatsApp baseline established ({baseline_count} existing messages recorded). Now monitoring for fresh incoming messages."
            logger.info(f"[AutoResponder] {msg}")
            self.notify(msg)
            return []

        handled = []
        for conv in conversations:
            sender = conv.get("sender", "").strip()
            snippet = conv.get("snippet", "").strip()
            timestamp = conv.get("timestamp", "").strip()

            if not sender or not snippet:
                continue

            self.stats["messages_scanned"] += 1

            # Check if this exact message has already been processed
            mhash = self._msg_hash(sender, snippet, timestamp)
            if mhash in self._processed_messages:
                continue

            # Check if group chats should be skipped
            is_group = bool(conv.get("is_group")) or "~" in snippet or "group" in sender.lower() or "community" in sender.lower()
            if is_group and not getattr(self.config, "allow_groups", False):
                logger.debug(f"Skipping group chat message from '{sender}'.")
                continue

            # Check if contact is allowed
            if not self._is_contact_allowed(sender):
                logger.debug(f"Contact '{sender}' is not in allowed auto-reply list.")
                continue

            # Check rate-limiting cooldown
            if self._is_on_cooldown(sender):
                remaining = self.config.cooldown_sec - (time.time() - self._last_reply_times.get(sender.lower(), 0))
                if 0 < remaining <= 6.0:
                    logger.info(f"Cooldown active for '{sender}' ({remaining:.1f}s remaining). Waiting for cooldown before replying.")
                    time.sleep(remaining)
                elif remaining > 6.0:
                    logger.info(f"Cooldown active for '{sender}'. Announcing message without auto-replying.")
                    cooldown_alert = f"Sir, new message from {sender}: '{snippet}'."
                    self.notify(f"[INCOMING] {cooldown_alert} (Auto-reply skipped: cooldown active)")
                    self._speak(cooldown_alert)
                    continue

            # Mark seen to prevent duplicate scans
            self._processed_messages.add(mhash)

            # ── Process based on Active Mode ─────────────────────────────────
            item_outcome = self._handle_single_message(sender, snippet, conv)
            handled.append(item_outcome)

        self._save_cache()
        return handled

    def _handle_single_message(self, sender: str, snippet: str, conv_meta: dict) -> Dict[str, Any]:
        """Handles an individual unread conversation according to active mode."""
        mgr = self._get_manager()

        # Mode 1: BUSY MODE (Auto-respond with preset busy/meeting status)
        if self.config.mode == AutoReplyMode.BUSY:
            if self._is_rate_limited():
                logger.warning(f"Hourly rate limit of {self.config.max_auto_replies_per_hour} reached. Skipping busy reply to {sender}.")
                if hasattr(mgr, "permissions"):
                    mgr.permissions.log_audit("AUTO_REPLY_BLOCKED", sender, "RATE_LIMITED", f"Hourly limit of {self.config.max_auto_replies_per_hour} reached.")
                return {"sender": sender, "mode": "BUSY", "state": "RATE_LIMITED"}

            reply_text = self.config.busy_message
            report = mgr.send_verified_message(sender, reply_text)
            self._last_reply_times[sender.lower()] = time.time()
            if report.state in (MessageState.SENT, MessageState.DELIVERED, MessageState.READ):
                self.stats["replies_sent"] += 1
                self._sent_timestamps.append(time.time())

            announcement = self._format_announcement(sender, snippet, reply_text, is_draft=False)
            event_summary = f"[BUSY MODE] Auto-replied to {sender}: '{reply_text}' (Delivery: {report.state.value})"
            self.notify(event_summary)
            self._speak(announcement)
            return {
                "sender": sender,
                "mode": "BUSY",
                "reply": reply_text,
                "state": report.state.value,
                "verified": report.verified,
                "announcement": announcement,
            }

        # Mode 2 & 3: AI-crafted contextual reply
        draft = mgr.prepare_reply(sender, incoming_message=snippet, lang=self.config.language)
        suggested_reply = draft.get("suggested_reply", "Noted, thank you.")
        warning = draft.get("warning")
        approval_id = draft.get("approval_id")

        # In AUTOPILOT mode, send immediately if there is NO sensitive security warning
        if self.config.mode == AutoReplyMode.AUTOPILOT and not warning:
            if self._is_rate_limited():
                logger.warning(f"Hourly rate limit of {self.config.max_auto_replies_per_hour} reached. Skipping autopilot reply to {sender}.")
                if hasattr(mgr, "permissions"):
                    mgr.permissions.log_audit("AUTO_REPLY_BLOCKED", sender, "RATE_LIMITED", f"Hourly limit of {self.config.max_auto_replies_per_hour} reached.")
                return {"sender": sender, "mode": "AUTOPILOT", "state": "RATE_LIMITED"}

            report = mgr.send_verified_message(sender, suggested_reply)
            self._last_reply_times[sender.lower()] = time.time()
            if report.state in (MessageState.SENT, MessageState.DELIVERED, MessageState.READ):
                self.stats["replies_sent"] += 1
                self._sent_timestamps.append(time.time())

            announcement = self._format_announcement(sender, snippet, suggested_reply, is_draft=False)
            event_summary = f"[AUTOPILOT] Sent verified AI reply to {sender}: '{suggested_reply}' (Status: {report.state.value})"
            self.notify(event_summary)
            self._speak(announcement)
            return {
                "sender": sender,
                "mode": "AUTOPILOT",
                "reply": suggested_reply,
                "state": report.state.value,
                "verified": report.verified,
                "announcement": announcement,
            }

        # In SUPERVISED mode (or if security warning was triggered in Autopilot):
        # Hold for explicit user confirmation!
        self._pending_approvals[approval_id] = {
            "approval_id": approval_id,
            "sender": sender,
            "snippet": snippet,
            "suggested_reply": suggested_reply,
            "warning": warning,
            "spoken_prompt": draft.get("spoken_prompt", ""),
            "created_at": time.time(),
        }
        self.stats["approvals_waiting"] = len(self._pending_approvals)

        prompt = self._format_announcement(sender, snippet, suggested_reply, is_draft=True)
        self.notify(f"[APPROVAL REQUIRED] {prompt}")
        self._speak(prompt)

        return {
            "sender": sender,
            "mode": "SUPERVISED",
            "approval_id": approval_id,
            "suggested_reply": suggested_reply,
            "warning": warning,
            "spoken_prompt": prompt,
            "state": "AWAITING_APPROVAL",
        }

    def approve_and_send(self, approval_id: str, custom_text: Optional[str] = None) -> DeliveryReport:
        """Approve a pending supervised reply and send with network verification."""
        packet = self._pending_approvals.pop(approval_id, None)
        if not packet:
            return DeliveryReport(
                state=MessageState.FAILED,
                verified=False,
                detail=f"Approval ID '{approval_id}' not found or already consumed.",
                contact="Unknown",
                text="",
            )

        # Check if draft expired
        now = time.time()
        created_at = packet.get("created_at")
        if created_at is not None and (now - created_at) > self.config.approval_ttl_sec:
            sender = packet["sender"]
            mgr = self._get_manager()
            if hasattr(mgr, "permissions"):
                mgr.permissions.log_audit("APPROVAL_EXPIRED", sender, "EXPIRED", f"Attempted to approve expired draft.")
            return DeliveryReport(
                state=MessageState.FAILED,
                verified=False,
                detail=f"Approval request for '{sender}' has expired ({int(self.config.approval_ttl_sec / 60)}m timeout).",
                contact=sender,
                text="",
            )

        sender = packet["sender"]
        snippet = packet.get("snippet", "")
        message_to_send = custom_text or packet["suggested_reply"]

        mgr = self._get_manager()
        report = mgr.send_verified_message(sender, message_to_send)

        self._last_reply_times[sender.lower()] = time.time()
        if report.state in (MessageState.SENT, MessageState.DELIVERED, MessageState.READ):
            self.stats["replies_sent"] += 1
            self._sent_timestamps.append(time.time())
        self.stats["approvals_waiting"] = len(self._pending_approvals)
        self._save_cache()

        sent_announcement = self._format_announcement(sender, snippet, message_to_send, is_draft=False)
        self.notify(f"Approved message sent to {sender}: '{message_to_send}' (Status: {report.state.value})")
        self._speak(sent_announcement)
        return report

    def reject_pending(self, approval_id: str) -> bool:
        """Reject and discard a pending supervised reply."""
        popped = self._pending_approvals.pop(approval_id, None)
        self.stats["approvals_waiting"] = len(self._pending_approvals)
        if popped:
            self.notify(f"Discarded auto-reply for {popped.get('sender')}.")
            return True
        return False


# Singleton instance
_auto_responder_instance: Optional[WhatsAppAutoResponder] = None


def get_whatsapp_auto_responder(
    notify_callback: Optional[Callable[[str], None]] = None,
    voice_callback: Optional[Callable[[str], None]] = None,
) -> WhatsAppAutoResponder:
    global _auto_responder_instance
    if _auto_responder_instance is None:
        _auto_responder_instance = WhatsAppAutoResponder(
            notify_callback=notify_callback,
            voice_callback=voice_callback,
        )
    else:
        if notify_callback is not None:
            _auto_responder_instance.notify = notify_callback
        if voice_callback is not None:
            _auto_responder_instance._voice_callback = voice_callback
    return _auto_responder_instance

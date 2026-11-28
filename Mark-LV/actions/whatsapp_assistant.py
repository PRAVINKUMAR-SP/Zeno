"""
ZENO WhatsApp Assistant Action
Auto-discovered action exposing complete WhatsApp intelligence to ZENO's Live API:
- Priority resolver (Desktop -> Web)
- Reading unread incoming messages and identifying senders
- Intelligent context-aware reply drafting with mandatory user approval gate
- Verified message delivery observation (Sent, Delivered, Read, Unknown, Failed)
- WhatsApp calling and ZENO Live Call Assistant with participant consent
"""
import logging
from typing import Optional, Dict, Any

from core import outcome

logger = logging.getLogger("action_whatsapp_assistant")


def handle_whatsapp_action(parameters: dict = None, response=None, player=None, session_memory=None, **kwargs) -> str:
    """Dispatches WhatsApp assistant requests."""
    from integrations.whatsapp import get_whatsapp_manager, MessageState

    params = parameters if parameters is not None else (kwargs.get("params") or {})
    action = params.get("action", "").lower().strip()
    contact = params.get("contact", "").strip()
    message = params.get("message", "").strip()
    call_type = params.get("call_type", "voice").lower().strip()
    user_approved = params.get("user_approved", False)

    mgr = get_whatsapp_manager()

    # ── 1. Open / Resolve WhatsApp ───────────────────────────────────────────
    if action == "open":
        res = mgr.resolve_and_open(prefer_desktop=True)
        if res.get("ok"):
            spoken = res.get("spoken", "WhatsApp is open.")
            return outcome.done("whatsapp_assistant", action="open",
                                target=res.get("target"),
                                message=res.get("message"),
                                spoken=spoken)
        return outcome.failed("whatsapp_assistant", res.get("message", "Launch failed"),
                              action="open")

    # ── 2. Read incoming messages ────────────────────────────────────────────
    elif action in ("check_messages", "read_messages", "unread"):
        res = mgr.read_unread_messages()
        if res.get("ok"):
            count = res.get("unread_count", 0)
            spoken = res.get("spoken", "")
            return outcome.done("whatsapp_assistant", action="check_messages",
                                unread_count=count,
                                summary=spoken,
                                spoken=spoken)
        return outcome.failed("whatsapp_assistant", res.get("summary", "Could not read messages"),
                              action="check_messages")

    # ── 3. Prepare AI reply draft ────────────────────────────────────────────
    elif action == "prepare_reply":
        if not contact:
            return outcome.failed("whatsapp_assistant", "Contact name is required to prepare a reply.",
                                  action="prepare_reply")

        draft = mgr.prepare_reply(contact, incoming_message=message or "Are you available?", user_intent_hint=message)
        spoken = draft.get("spoken_prompt", "")
        return outcome.done("whatsapp_assistant", action="prepare_reply",
                            contact=contact,
                            suggested_reply=draft.get("suggested_reply"),
                            requires_approval=True,
                            warning=draft.get("warning"),
                            spoken=spoken)

    # ── 4. Send verified message ─────────────────────────────────────────────
    elif action == "send_message":
        if not contact or not message:
            return outcome.failed("whatsapp_assistant", "Both contact and message text are required.",
                                  action="send_message")

        # Approval gate
        if not user_approved:
            return outcome.unverified("whatsapp_assistant",
                                      contact=contact,
                                      message=message,
                                      status="AWAITING_APPROVAL",
                                      spoken=f"Your message to {contact} is: '{message}'. Shall I send it?")

        report = mgr.send_verified_message(contact, message)
        spoken_response = report.to_user_string()

        if report.state in (MessageState.SENT, MessageState.DELIVERED, MessageState.READ):
            return outcome.done("whatsapp_assistant", action="send_message",
                                contact=contact,
                                status=report.state.value,
                                detail=report.detail,
                                spoken=spoken_response)
        elif report.state == MessageState.FAILED:
            return outcome.failed("whatsapp_assistant", report.detail,
                                  action="send_message",
                                  contact=contact,
                                  spoken=spoken_response)
        else:  # UNKNOWN
            return outcome.unverified("whatsapp_assistant",
                                      action="send_message",
                                      contact=contact,
                                      detail=report.detail,
                                      spoken=spoken_response)

    # ── 5. Initiate Call ─────────────────────────────────────────────────────
    elif action == "call":
        if not contact:
            return outcome.failed("whatsapp_assistant", "Contact name required for call.", action="call")

        if not user_approved:
            return outcome.unverified("whatsapp_assistant",
                                      action="call",
                                      contact=contact,
                                      status="AWAITING_APPROVAL",
                                      spoken=f"Would you like me to call {contact} on WhatsApp?")

        ok, msg = mgr.initiate_call(contact, call_type)
        if ok:
            return outcome.done("whatsapp_assistant", action="call", contact=contact, call_type=call_type, detail=msg,
                                spoken=f"Calling {contact} on WhatsApp now.")
        return outcome.failed("whatsapp_assistant", msg, action="call", contact=contact)

    # ── 6. Live AI Call Assistant ────────────────────────────────────────────
    elif action == "start_live_call":
        ok, msg = mgr.activate_live_call()
        if ok:
            return outcome.done("whatsapp_assistant", action="start_live_call", detail=msg,
                                spoken="ZENO Live Call Mode is active. I have announced participation to the call.")
        return outcome.failed("whatsapp_assistant", msg, action="start_live_call")

    elif action == "stop_live_call":
        msg = mgr.stop_live_call()
        return outcome.done("whatsapp_assistant", action="stop_live_call", detail=msg,
                            spoken="Live call mode stopped.")

    return outcome.failed("whatsapp_assistant", f"Unknown action: {action}")


TOOL = {
    "name": "whatsapp_assistant",
    "description": (
        "Autonomous WhatsApp assistant for Windows with verified execution: "
        "1. 'open': Launches installed WhatsApp Desktop first, falls back to Web if unavailable. "
        "2. 'check_messages': Reads unread incoming messages and explains who sent them. "
        "3. 'prepare_reply': Drafts a context-aware response to an incoming message and asks user for approval. "
        "4. 'send_message': Sends message only after user approval, verifies delivery status (Sent, Delivered, Read, Failed, Unknown). "
        "5. 'call': Initiates WhatsApp audio or video call with confirmed contact. "
        "6. 'start_live_call': Starts ZENO Live Call Assistant with participant consent and real-time audio interaction. "
        "7. 'stop_live_call': Stops Live Call Assistant immediately."
    ),
    "tier": "core",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "enum": ["open", "check_messages", "prepare_reply", "send_message", "call", "start_live_call", "stop_live_call"],
                "description": "WhatsApp operation to perform"
            },
            "contact": {
                "type": "STRING",
                "description": "Recipient or target contact name"
            },
            "message": {
                "type": "STRING",
                "description": "Message text or user reply intent"
            },
            "call_type": {
                "type": "STRING",
                "enum": ["voice", "video"],
                "description": "Call type: voice or video"
            },
            "user_approved": {
                "type": "BOOLEAN",
                "description": "Set to True only when user has explicitly approved sending or calling"
            }
        },
        "required": ["action"]
    },
    "handler": handle_whatsapp_action,
}

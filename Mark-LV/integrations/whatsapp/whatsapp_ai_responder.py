"""
ZENO WhatsApp AI Response Intelligence & Approval Gate
Understands incoming messages, classifies intent, drafts context-aware replies,
detects sensitive commitments, and enforces mandatory user confirmation before sending.
"""
import logging
import re
import time
import uuid
from typing import Dict, Any, Optional

logger = logging.getLogger("zeno_whatsapp_ai")


class WhatsAppAIResponder:
    """Intelligent reply generation and approval management."""

    def __init__(self, llm_client=None):
        self.llm_client = llm_client
        self._pending_approvals: Dict[str, Dict[str, Any]] = {}

    def classify_intent(self, text: str) -> str:
        """Categorize incoming message type."""
        t_low = text.lower()
        if any(w in t_low for w in ["?", "when", "where", "what", "how", "who", "why", "are you", "will you"]):
            return "QUESTION"
        elif any(w in t_low for w in ["please", "can you", "help", "need", "send me"]):
            return "REQUEST"
        elif any(w in t_low for w in ["meet", "come", "dinner", "lunch", "party", "invitation", "tomorrow at"]):
            return "INVITATION"
        elif any(w in t_low for w in ["urgent", "emergency", "asap", "call me now", "fast"]):
            return "URGENT"
        elif any(w in t_low for w in ["otp", "password", "bank", "account", "transfer", "upi", "paytm", "gpay", "rupees", "rs"]):
            return "FINANCIAL_SENSITIVE"
        elif any(w in t_low for w in ["lottery", "win", "claim", "free", "congratulations"]):
            return "POTENTIAL_SPAM"
        return "GENERAL"

    def detect_sensitivity_warning(self, text: str) -> Optional[str]:
        """Flag commitments involving money, passwords, or critical promises."""
        t_low = text.lower()
        if any(w in t_low for w in ["otp", "password", "pin", "cvv", "secret"]):
            return "CRITICAL ALERT: Never share OTPs or passwords over WhatsApp."
        if any(w in t_low for w in ["rs", "rupees", "inr", "transfer", "gpay", "paytm", "phonepe", "bank", "money"]):
            return "FINANCIAL WARNING: This message references monetary transactions. Verify recipient thoroughly."
        if any(w in t_low for w in ["promise", "guarantee", "commit", "sign", "agree to pay"]):
            return "COMMITMENT NOTICE: This reply contains a binding agreement."
        return None

    def _call_gemini_ai(self, contact_name: str, message: str, hint: str = "", lang: str = "en") -> Optional[str]:
        """Generate context-aware AI response using Gemini."""
        try:
            import json, os
            from google import genai

            key = os.environ.get("GEMINI_API_KEY")
            if not key:
                cfg_path = os.path.join(os.path.dirname(__file__), "..", "..", "config", "api_keys.json")
                if os.path.isfile(cfg_path):
                    with open(cfg_path, "r", encoding="utf-8") as f:
                        key = json.load(f).get("gemini_api_key")
            if not key:
                return None

            client = genai.Client(api_key=key)
            lang_desc = "in English"
            if lang == "ta":
                lang_desc = "in Tamil or Tanglish"
            elif lang == "hi":
                lang_desc = "in Hindi"
            elif lang == "tanglish":
                lang_desc = "in Tanglish (Tamil words written in English letters)"

            prompt = (
                f"You are Zeno, Pravinkumar's personal AI assistant. "
                f"A friend/contact named '{contact_name}' sent this WhatsApp message: '{message}'. "
                + (f"Pravinkumar's intent: '{hint}'. " if hint else "")
                + f"Generate a natural, helpful, realistic, short 1-sentence reply on behalf of Pravinkumar {lang_desc}. "
                "Keep it concise and realistic for WhatsApp. Reply ONLY with the message text, without quotes."
            )
            response = client.models.generate_content(
                model="gemini-flash-lite-latest",
                contents=prompt
            )
            text = (response.text or "").strip().strip('"').strip("'")
            return text if text else None
        except Exception as e:
            logger.debug(f"Gemini API reply fallback notice: {e}")
            return None

    def prepare_reply(self, contact_name: str, incoming_message: str, user_intent_hint: str = "", lang: str = "en") -> Dict[str, Any]:
        """
        Draft an intelligent, appropriate reply based on the message.
        Does NOT send! Returns draft with approval prompt.
        """
        intent = self.classify_intent(incoming_message)
        suggested_text = ""
        in_low = incoming_message.lower().strip()

        # 1. If explicit user intent hint is supplied, prioritize it
        if user_intent_hint:
            hint_low = user_intent_hint.lower().strip()
            if hint_low in ("yes", "ok", "sure", "fine", "yeah"):
                if "coming" in in_low:
                    suggested_text = "Yes, I'll be coming tomorrow."
                elif "call" in in_low:
                    suggested_text = "Sure, I'll call you shortly."
                else:
                    suggested_text = "Yes, that sounds good."
            elif hint_low in ("no", "cant", "can't", "busy"):
                suggested_text = "Sorry, I won't be able to make it right now."
            else:
                suggested_text = user_intent_hint
        else:
            # 2. Attempt Gemini AI reply generation
            ai_reply = self._call_gemini_ai(contact_name, incoming_message, user_intent_hint, lang=lang)
            if ai_reply:
                suggested_text = ai_reply
            else:
                # 3. Heuristic fallback if Gemini is offline
                if any(w == in_low or in_low.startswith(w + " ") for w in ["hi", "hello", "hey", "vanakkam"]):
                    suggested_text = "Hi! How are you doing?"
                elif "whare are you" in in_low or "where are you" in in_low or "enga iruka" in in_low:
                    suggested_text = "I am on my way, will be there shortly."
                elif "are you coming" in in_low:
                    suggested_text = "Yes, I will be there."
                elif "call me" in in_low or "please call" in in_low:
                    suggested_text = "I'm in a meeting right now. I will call you in a bit."
                elif "how are you" in in_low:
                    suggested_text = "I'm doing well, thank you! How are you?"
                elif intent == "URGENT":
                    suggested_text = "Got your message. I am looking into this right away."
                else:
                    suggested_text = "Got your message, will get back to you shortly."

        warning = self.detect_sensitivity_warning(suggested_text)

        # Store in pending approvals
        approval_id = f"wa_reply_{contact_name.lower().replace(' ', '_')}_{int(time.time())}_{uuid.uuid4().hex[:6]}"
        reply_packet = {
            "approval_id": approval_id,
            "contact": contact_name,
            "incoming_message": incoming_message,
            "suggested_reply": suggested_text,
            "intent": intent,
            "warning": warning,
            "requires_approval": True,
            "status": "AWAITING_APPROVAL",
            "created_at": time.time()
        }
        self._pending_approvals[approval_id] = reply_packet

        # Spoken prompt asking for approval
        if lang == "ta":
            spoken_prompt = f"சார், {contact_name}-க்கு அனுப்ப வேண்டிய பதில்: '{suggested_text}'. இதை அனுப்பவா?"
        elif lang == "hi":
            spoken_prompt = f"सर, {contact_name} के लिए सुझाया गया जवाब: '{suggested_text}'. क्या मैं इसे भेज दूं?"
        else:
            spoken_prompt = f"Sir, suggested reply to {contact_name} is: '{suggested_text}'. Shall I send this message?"

        if warning:
            spoken_prompt += f" Note: {warning}"

        reply_packet["spoken_prompt"] = spoken_prompt
        return reply_packet

    def get_pending_approval(self, approval_id: str) -> Optional[Dict[str, Any]]:
        return self._pending_approvals.get(approval_id)

    def consume_approval(self, approval_id: str) -> Optional[Dict[str, Any]]:
        """Retrieve and remove approved packet."""
        return self._pending_approvals.pop(approval_id, None)

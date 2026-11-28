"""
ZENO WhatsApp State & Data Models
Defines capability states, message lifecycle, call telemetry, and audit structures.
"""
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional, List, Dict, Any
import time


class WhatsAppCapability(str, Enum):
    """WhatsApp resolution and runtime availability state."""
    DESKTOP_AVAILABLE = "DESKTOP_AVAILABLE"
    DESKTOP_RUNNING = "DESKTOP_RUNNING"
    DESKTOP_LAUNCH_FAILED = "DESKTOP_LAUNCH_FAILED"
    WEB_AVAILABLE = "WEB_AVAILABLE"
    WEB_RUNNING = "WEB_RUNNING"
    NOT_AVAILABLE = "NOT_AVAILABLE"
    AUTHENTICATION_REQUIRED = "AUTHENTICATION_REQUIRED"


class MessageState(str, Enum):
    """Strict message delivery lifecycle. No false success reports."""
    DRAFT = "DRAFT"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    SENDING = "SENDING"
    SENT = "SENT"                  # 1 grey check
    DELIVERED = "DELIVERED"        # 2 grey checks
    READ = "READ"                  # 2 blue checks
    FAILED = "FAILED"
    UNKNOWN = "UNKNOWN"            # Unverified, never retried automatically


class CallState(str, Enum):
    """WhatsApp Voice / Video Call state machine."""
    IDLE = "IDLE"
    CONNECTING = "CONNECTING"
    RINGING = "RINGING"
    CONNECTED = "CONNECTED"
    ACTIVE_AI_CALL = "ACTIVE_AI_CALL"
    DISCONNECTED = "DISCONNECTED"
    FAILED = "FAILED"


@dataclass
class WhatsAppContact:
    name: str
    phone: Optional[str] = None
    is_group: bool = False
    last_message: Optional[str] = None
    last_timestamp: Optional[str] = None
    unread_count: int = 0
    raw_dataitem: Optional[str] = None


@dataclass
class WhatsAppMessage:
    sender: str
    text: str
    timestamp: str = ""
    is_outgoing: bool = False
    status: MessageState = MessageState.UNKNOWN
    attachment_type: Optional[str] = None  # None, "photo", "video", "audio", "document", "voice_note"
    contact_name: str = ""


@dataclass
class DeliveryReport:
    state: MessageState
    verified: bool
    detail: str
    contact: str
    text: str
    timestamp: float = field(default_factory=time.time)

    def to_user_string(self, lang: str = "en") -> str:
        """Format honest user-facing response across English, Tamil, Hindi, Tanglish."""
        if self.state == MessageState.READ:
            if lang == "ta":
                return f"சார், {self.contact}-க்கு உங்கள் செய்தி படிக்கப்பட்டது (Read)."
            elif lang == "hi":
                return f"सर, {self.contact} ने आपका संदेश पढ़ लिया है (Read)."
            elif lang == "tanglish":
                return f"Sir, {self.contact}-ku anupina message read pannitanga."
            return f"Your message to {self.contact} was read."

        elif self.state == MessageState.DELIVERED:
            if lang == "ta":
                return f"சார், {self.contact}-க்கு செய்தி சென்றடைந்தது (Delivered)."
            elif lang == "hi":
                return f"सर, {self.contact} को आपका संदेश डिलीवर हो गया है (Delivered)."
            elif lang == "tanglish":
                return f"Sir, {self.contact}-ku message deliver aagiduchu."
            return f"Message delivered successfully to {self.contact}."

        elif self.state == MessageState.SENT:
            if lang == "ta":
                return f"சார், {self.contact}-க்கு செய்தி வெற்றிகரமாக அனுப்பப்பட்டது (Sent)."
            elif lang == "hi":
                return f"सर, {self.contact} को संदेश सफलतापूर्वक भेज दिया गया है (Sent)."
            elif lang == "tanglish":
                return f"Sir, {self.contact}-ku message successfully send aagiduchu."
            return f"Message sent successfully to {self.contact}."

        elif self.state == MessageState.FAILED:
            if lang == "ta":
                return f"செய்தி அனுப்ப முடியவில்லை: {self.detail}"
            elif lang == "hi":
                return f"संदेश नहीं भेजा जा सका: {self.detail}"
            return f"Your message to {self.contact} was not sent. Reason: {self.detail}"

        else:  # UNKNOWN
            if lang == "ta":
                return f"{self.contact}-க்கு செய்தி அனுப்ப முயற்சித்தேன், ஆனால் நிலையை உறுதிப்படுத்த முடியவில்லை."
            elif lang == "hi":
                return f"{self.contact} को संदेश भेजने का प्रयास किया, लेकिन स्थिति सत्यापित नहीं हो सकी।"
            return f"I attempted to send your message to {self.contact}, but I could not verify its delivery status."


@dataclass
class CallSession:
    contact: str
    call_type: str = "voice"       # voice | video
    state: CallState = CallState.IDLE
    started_at: float = 0.0
    ended_at: float = 0.0
    ai_speaking: bool = False
    other_participant_consented: bool = False
    error: Optional[str] = None


@dataclass
class WhatsAppAuditEntry:
    action: str
    contact: str
    approval_status: str
    execution_result: str
    verification_result: str
    timestamp: float = field(default_factory=time.time)
    metadata: Dict[str, Any] = field(default_factory=dict)

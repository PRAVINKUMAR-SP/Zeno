"""
ZENO WhatsApp Integration Package
Autonomous WhatsApp Desktop and Web automation, status verification,
message reading, AI conversation intelligence, and live call assistant.
"""
from .whatsapp_state import (
    WhatsAppCapability,
    MessageState,
    CallState,
    WhatsAppContact,
    WhatsAppMessage,
    DeliveryReport,
    CallSession,
    WhatsAppAuditEntry,
)
from .whatsapp_manager import WhatsAppManager, get_whatsapp_manager

__all__ = [
    "WhatsAppCapability",
    "MessageState",
    "CallState",
    "WhatsAppContact",
    "WhatsAppMessage",
    "DeliveryReport",
    "CallSession",
    "WhatsAppAuditEntry",
    "WhatsAppManager",
    "get_whatsapp_manager",
]

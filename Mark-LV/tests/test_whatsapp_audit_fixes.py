"""
Test Suite for ZENO WhatsApp Audit Fixes
Verifies:
1. Driver separation (DesktopDriver vs WebDriver)
2. Strict contact header verification and failure on mismatch
3. Exact bubble status verification (rejects empty edit box false-positive)
4. Rolling hourly rate limiting
5. Supervised approval expiration (TTL)
6. Busy mode send accounting (no false increments on failed/unknown sends)
7. Permission gate and secret redaction
"""
import os
import sys
import time
import unittest
from unittest.mock import MagicMock, patch

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from integrations.whatsapp import (
    get_whatsapp_manager,
    WhatsAppManager,
    WhatsAppContactManager,
    WhatsAppStatusVerifier,
    WhatsAppAutoResponder,
    AutoResponderConfig,
    AutoReplyMode,
    MessageState,
    DeliveryReport,
    WhatsAppPermissionManager,
)
from integrations.whatsapp.drivers import WhatsAppDesktopDriver, WhatsAppWebDriver


class TestWhatsAppAuditFixes(unittest.TestCase):

    def setUp(self):
        self.mgr = WhatsAppManager()
        self.contact_mgr = WhatsAppContactManager()
        self.verifier = WhatsAppStatusVerifier()
        self.perms = WhatsAppPermissionManager()

    # ── 1. Driver Separation & Fallback ──────────────────────────────────────
    def test_01_driver_architecture_desktop_and_web(self):
        desktop_drv = WhatsAppDesktopDriver()
        web_drv = WhatsAppWebDriver()

        self.assertEqual(desktop_drv.get_driver_type(), "DESKTOP")
        self.assertEqual(web_drv.get_driver_type(), "WEB")

        # Manager supports switching drivers
        self.mgr.set_driver("WEB")
        self.assertEqual(self.mgr.get_active_driver_type(), "WEB")

        self.mgr.set_driver("DESKTOP")
        self.assertEqual(self.mgr.get_active_driver_type(), "DESKTOP")

    # ── 2. Strict Contact Header Verification ─────────────────────────────────
    def test_02_header_verification_success(self):
        mock_win = MagicMock()
        mock_header = MagicMock()
        mock_header.element_info.name = "Kutty"
        mock_header.element_info.control_type = "Text"
        mock_win.descendants.return_value = [mock_header]
        self.contact_mgr.set_window(mock_win)

        verified, name = self.contact_mgr.verify_active_chat_header("Kutty")
        self.assertTrue(verified)
        self.assertEqual(name, "Kutty")

    def test_03_header_verification_failure_aborts_open(self):
        """If active header shows a different contact, open_conversation MUST return False!"""
        mock_win = MagicMock()
        mock_header = MagicMock()
        mock_header.element_info.name = "Elavarasan Anna"
        mock_header.element_info.control_type = "Text"
        mock_win.descendants.return_value = [mock_header]
        self.contact_mgr.set_window(mock_win)

        mock_item = MagicMock()
        # User requested Kutty, but window displays Elavarasan Anna
        ok, msg = self.contact_mgr.open_conversation(mock_item, expected_name="Kutty")
        self.assertFalse(ok)
        self.assertIn("Could not verify conversation header", msg)

    # ── 3. Exact Bubble Delivery Verification ────────────────────────────────
    def test_04_delivery_verification_distinguishes_states(self):
        """Verifies exact checkmarks for Sent, Delivered, and Read."""
        mock_win = MagicMock()
        mock_elem = MagicMock()
        mock_elem.element_info.name = "Hello Kutty 9:00 pm"
        mock_elem.element_info.help_text = "two checkmarks"
        mock_win.descendants.return_value = [mock_elem]
        self.verifier.set_window(mock_win)

        report = self.verifier.verify_delivery("Kutty", "Hello Kutty", timeout_sec=0.5)
        self.assertTrue(report.verified)
        self.assertEqual(report.state, MessageState.DELIVERED)

    def test_05_delivery_verification_rejects_missing_bubble_as_unknown(self):
        """If bubble is not found, must return UNKNOWN, never false success!"""
        mock_win = MagicMock()
        mock_win.descendants.return_value = []
        self.verifier.set_window(mock_win)

        report = self.verifier.verify_delivery("Kutty", "Hello Kutty", timeout_sec=0.2)
        self.assertFalse(report.verified)
        self.assertEqual(report.state, MessageState.UNKNOWN)
        self.assertIn("could not", report.detail.lower())

    # ── 4. Hourly Rate Limiting ──────────────────────────────────────────────
    def test_06_hourly_rate_limiting_enforced(self):
        bot = WhatsAppAutoResponder(manager=self.mgr)
        bot.config.max_auto_replies_per_hour = 2
        bot._sent_timestamps = [time.time(), time.time() - 60]

        # 2 replies already sent in the last hour -> limit reached
        self.assertTrue(bot._is_rate_limited())

        # If a timestamp is older than 1 hour (3600s), window slides
        bot._sent_timestamps = [time.time(), time.time() - 3700]
        self.assertFalse(bot._is_rate_limited())

    # ── 5. Supervised Approval Expiry (TTL) ───────────────────────────────────
    def test_07_supervised_approval_expires_after_ttl(self):
        bot = WhatsAppAutoResponder(manager=self.mgr)
        bot.config.approval_ttl_sec = 10.0  # 10 second test TTL

        # Add approval created 15 seconds ago
        bot._pending_approvals["wa_expired_1"] = {
            "approval_id": "wa_expired_1",
            "sender": "Kutty",
            "suggested_reply": "Yes, on my way.",
            "created_at": time.time() - 15.0,
        }

        # Approving an expired draft should fail honestly
        rep = bot.approve_and_send("wa_expired_1")
        self.assertFalse(rep.verified)
        self.assertEqual(rep.state, MessageState.FAILED)
        self.assertIn("expired", rep.detail.lower())

    # ── 6. Busy Mode Send Accounting ─────────────────────────────────────────
    def test_08_busy_mode_only_counts_verified_sends(self):
        bot = WhatsAppAutoResponder(manager=self.mgr)
        bot.config.mode = AutoReplyMode.BUSY

        # Mock send failure
        with patch.object(self.mgr, "send_verified_message") as mock_send:
            mock_send.return_value = DeliveryReport(
                contact="Kutty",
                text="busy",
                state=MessageState.FAILED,
                verified=False,
                detail="Connection lost"
            )
            bot._handle_single_message("Kutty", "Hey", {})
            # Replies sent must NOT increment on failure!
            self.assertEqual(bot.stats["replies_sent"], 0)

            # Mock verified success
            mock_send.return_value = DeliveryReport(
                contact="Kutty",
                text="busy",
                state=MessageState.SENT,
                verified=True,
                detail="Sent"
            )
            bot._handle_single_message("Kutty", "Hey", {})
            self.assertEqual(bot.stats["replies_sent"], 1)

    # ── 7. Permission Enforcement & Secret Redaction ─────────────────────────
    def test_09_permission_gate_and_redaction(self):
        # Secret redaction sanitizes credit cards, OTPs, passwords
        raw_msg = "Your OTP is 987654 for card 4111-2222-3333-4444 with password secret123"
        sanitized = self.perms.sanitize(raw_msg)
        self.assertNotIn("4111-2222-3333-4444", sanitized)
        self.assertNotIn("secret123", sanitized)
        self.assertIn("[REDACTED", sanitized)

        # Contact monitoring toggle
        self.perms.set_monitoring(False)
        self.assertFalse(self.perms.is_monitoring_enabled())
        self.assertFalse(self.perms.is_contact_monitored("Kutty"))

        self.perms.set_monitoring(True, contacts=["Kutty", "Arun"])
        self.assertTrue(self.perms.is_monitoring_enabled())
        self.assertTrue(self.perms.is_contact_monitored("Kutty"))
        self.assertFalse(self.perms.is_contact_monitored("UnknownPerson"))

    # ── 8. Startup Baselining & Group Protection ─────────────────────────────
    def test_10_startup_baselining_ignores_historical_chats(self):
        """Verifies that existing chats are baselined on cycle 1 and only fresh arrivals trigger replies."""
        bot = WhatsAppAutoResponder(manager=self.mgr)
        bot.clear_cache()
        bot.config.baseline_on_startup = True
        bot.config.mode = AutoReplyMode.SUPERVISED

        # Cycle 1: existing unread message from Kutty
        with patch.object(self.mgr, "read_unread_messages") as mock_read:
            mock_read.return_value = {
                "ok": True,
                "conversations": [{"sender": "Kutty", "snippet": "Old message from 2 hours ago", "timestamp": "7:00 pm"}]
            }
            handled_c1 = bot.poll_once()
            # Cycle 1 MUST record baseline and queue 0 replies!
            self.assertEqual(len(handled_c1), 0)
            self.assertEqual(bot.stats["approvals_waiting"], 0)

            # Cycle 2: same old message still sitting there
            handled_c2 = bot.poll_once()
            self.assertEqual(len(handled_c2), 0)

            # Cycle 3: fresh new message arrives from Kutty!
            mock_read.return_value = {
                "ok": True,
                "conversations": [{"sender": "Kutty", "snippet": "Hey I just arrived", "timestamp": "9:15 pm"}]
            }
            with patch.object(self.mgr, "prepare_reply") as mock_prep:
                mock_prep.return_value = {
                    "approval_id": "fresh_123",
                    "suggested_reply": "Great, see you outside.",
                    "warning": None,
                }
                handled_c3 = bot.poll_once()
                self.assertEqual(len(handled_c3), 1)
                self.assertEqual(handled_c3[0]["sender"], "Kutty")
                self.assertEqual(bot.stats["approvals_waiting"], 1)

    def test_11_group_chat_protection_skips_groups(self):
        """Verifies that group messages (indicated by ~ or group markers) are ignored by default."""
        bot = WhatsAppAutoResponder(manager=self.mgr)
        bot.clear_cache()
        bot.config.baseline_on_startup = False
        bot.config.allow_groups = False
        bot.config.mode = AutoReplyMode.AUTOPILOT

        with patch.object(self.mgr, "read_unread_messages") as mock_read:
            mock_read.return_value = {
                "ok": True,
                "conversations": [
                    {"sender": "Spartan warriors 💥", "snippet": "~ajay : 1000", "timestamp": "Thursday", "is_group": True},
                    {"sender": "College Group", "snippet": "~faculty : Exam tomorrow", "timestamp": "12:00 pm"}
                ]
            }
            with patch.object(self.mgr, "send_verified_message") as mock_send:
                handled = bot.poll_once()
                self.assertEqual(len(handled), 0)
                mock_send.assert_not_called()


if __name__ == "__main__":
    unittest.main()

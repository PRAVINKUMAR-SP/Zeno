"""
Test Suite for ZENO WhatsApp Autonomous Auto-Responder (Method 2 + Method 3)
Tests unread monitoring, AI contextual drafting, supervised approval workflow,
autopilot delivery verification, busy mode, rate limiting, and deduplication.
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
    AutoReplyMode,
    AutoResponderConfig,
    WhatsAppAutoResponder,
    MessageState,
    DeliveryReport,
)
from actions.whatsapp_assistant import handle_whatsapp_action


class TestWhatsAppAutoResponder(unittest.TestCase):
    def setUp(self):
        self.mock_mgr = MagicMock()
        self.notifications = []
        self.bot = WhatsAppAutoResponder(
            manager=self.mock_mgr,
            notify_callback=lambda msg: self.notifications.append(msg)
        )
        # Clear test state
        self.bot._processed_messages.clear()
        self.bot._last_reply_times.clear()
        self.bot._pending_approvals.clear()

    def tearDown(self):
        self.bot.stop()

    def test_01_start_stop_service(self):
        cfg = AutoResponderConfig(mode=AutoReplyMode.SUPERVISED, poll_interval_sec=5.0)
        ok, msg = self.bot.start(cfg)
        self.assertTrue(ok)
        self.assertTrue(self.bot.is_running())

        stop_msg = self.bot.stop()
        self.assertFalse(self.bot.is_running())
        self.assertIn("stopped", stop_msg.lower())

    def test_02_supervised_mode_queues_approval(self):
        self.bot.config.mode = AutoReplyMode.SUPERVISED
        self.mock_mgr.read_unread_messages.return_value = {
            "ok": True,
            "conversations": [{"sender": "Kutty", "snippet": "Are you coming to office?"}]
        }
        self.mock_mgr.prepare_reply.return_value = {
            "approval_id": "wa_test_1",
            "suggested_reply": "Yes, I am on my way.",
            "warning": None,
            "spoken_prompt": "Suggested reply: Yes, I am on my way. Shall I send it?",
        }

        handled = self.bot.poll_once()
        self.assertEqual(len(handled), 1)
        self.assertEqual(handled[0]["mode"], "SUPERVISED")
        self.assertEqual(handled[0]["state"], "AWAITING_APPROVAL")
        self.assertEqual(self.bot.stats["approvals_waiting"], 1)
        # Nothing sent yet!
        self.mock_mgr.send_verified_message.assert_not_called()

    def test_03_supervised_mode_approve_and_send(self):
        self.bot._pending_approvals["wa_test_1"] = {
            "approval_id": "wa_test_1",
            "sender": "Kutty",
            "suggested_reply": "Yes, I am on my way.",
        }
        self.mock_mgr.send_verified_message.return_value = DeliveryReport(
            contact="Kutty",
            text="Yes, I am on my way.",
            state=MessageState.DELIVERED,
            verified=True,
            detail="Delivered to Kutty",
        )

        rep = self.bot.approve_and_send("wa_test_1")
        self.assertEqual(rep.state, MessageState.DELIVERED)
        self.assertTrue(rep.verified)
        self.assertEqual(self.bot.stats["replies_sent"], 1)
        self.assertEqual(len(self.bot._pending_approvals), 0)

    def test_04_autopilot_mode_auto_dispatches_verified_reply(self):
        self.bot.config.mode = AutoReplyMode.AUTOPILOT
        self.mock_mgr.read_unread_messages.return_value = {
            "ok": True,
            "conversations": [{"sender": "Arun", "snippet": "Where are you?"}]
        }
        self.mock_mgr.prepare_reply.return_value = {
            "approval_id": "wa_test_2",
            "suggested_reply": "I am on my way.",
            "warning": None,
        }
        self.mock_mgr.send_verified_message.return_value = DeliveryReport(
            contact="Arun",
            text="I am on my way.",
            state=MessageState.DELIVERED,
            verified=True,
            detail="Delivered to Arun",
        )

        handled = self.bot.poll_once()
        self.assertEqual(len(handled), 1)
        self.assertEqual(handled[0]["mode"], "AUTOPILOT")
        self.mock_mgr.send_verified_message.assert_called_once_with("Arun", "I am on my way.")
        self.assertEqual(self.bot.stats["replies_sent"], 1)

    def test_05_autopilot_falls_back_to_approval_on_sensitive_warning(self):
        # Even in autopilot, security warnings must require human approval
        self.bot.config.mode = AutoReplyMode.AUTOPILOT
        self.mock_mgr.read_unread_messages.return_value = {
            "ok": True,
            "conversations": [{"sender": "Scammer", "snippet": "Please send 500 rupees via GPay"}]
        }
        self.mock_mgr.prepare_reply.return_value = {
            "approval_id": "wa_test_sec",
            "suggested_reply": "Ok sending now",
            "warning": "FINANCIAL WARNING: Monetary transaction detected",
        }

        handled = self.bot.poll_once()
        self.assertEqual(len(handled), 1)
        self.assertEqual(handled[0]["mode"], "SUPERVISED")  # Fell back to supervised!
        self.mock_mgr.send_verified_message.assert_not_called()
        self.assertIn("wa_test_sec", self.bot._pending_approvals)

    def test_06_busy_mode_sends_custom_status(self):
        self.bot.config.mode = AutoReplyMode.BUSY
        self.bot.config.busy_message = "Driving right now, will call later."
        self.mock_mgr.read_unread_messages.return_value = {
            "ok": True,
            "conversations": [{"sender": "Kutty", "snippet": "Call me ASAP"}]
        }
        self.mock_mgr.send_verified_message.return_value = DeliveryReport(
            contact="Kutty",
            text="Driving right now, will call later.",
            state=MessageState.DELIVERED,
            verified=True,
            detail="Delivered to Kutty",
        )

        handled = self.bot.poll_once()
        self.assertEqual(len(handled), 1)
        self.assertEqual(handled[0]["mode"], "BUSY")
        self.assertEqual(handled[0]["reply"], "Driving right now, will call later.")
        self.mock_mgr.send_verified_message.assert_called_once_with("Kutty", "Driving right now, will call later.")

    def test_07_deduplication_prevents_duplicate_replies(self):
        self.bot.config.mode = AutoReplyMode.AUTOPILOT
        self.mock_mgr.read_unread_messages.return_value = {
            "ok": True,
            "conversations": [{"sender": "Kutty", "snippet": "Hello"}]
        }
        self.mock_mgr.prepare_reply.return_value = {
            "approval_id": "wa_dup",
            "suggested_reply": "Hi!",
            "warning": None,
        }
        self.mock_mgr.send_verified_message.return_value = DeliveryReport(
            contact="Kutty", text="Hi!", state=MessageState.DELIVERED, verified=True, detail="Delivered"
        )

        # First cycle: processes message
        first_handled = self.bot.poll_once()
        self.assertEqual(len(first_handled), 1)

        # Second cycle with exact same message: must be skipped
        second_handled = self.bot.poll_once()
        self.assertEqual(len(second_handled), 0)

    def test_08_cooldown_rate_limit(self):
        self.bot.config.mode = AutoReplyMode.AUTOPILOT
        self.bot.config.cooldown_sec = 100.0  # 100s cooldown
        self.bot._last_reply_times["kutty"] = time.time() - 10.0  # replied 10s ago

        self.mock_mgr.read_unread_messages.return_value = {
            "ok": True,
            "conversations": [{"sender": "Kutty", "snippet": "Another new question"}]
        }

        handled = self.bot.poll_once()
        # Skipped because cooldown is active
        self.assertEqual(len(handled), 0)
        self.mock_mgr.send_verified_message.assert_not_called()

    def test_09_contact_whitelist_filter(self):
        self.bot.config.mode = AutoReplyMode.AUTOPILOT
        self.bot.config.allowed_contacts = ["VIP Boss", "Mom"]  # Only these two

        self.mock_mgr.read_unread_messages.return_value = {
            "ok": True,
            "conversations": [{"sender": "Random Person", "snippet": "Hey check this link"}]
        }

        handled = self.bot.poll_once()
        self.assertEqual(len(handled), 0)
        self.mock_mgr.send_verified_message.assert_not_called()

    def test_10_zeno_action_integration(self):
        with patch("integrations.whatsapp.whatsapp_auto_responder.WhatsAppAutoResponder.start", return_value=(True, "Started")):
            res = handle_whatsapp_action(parameters={"action": "start_auto_reply", "mode": "autopilot", "contact": "Kutty"})
            self.assertIn("status=done", res)
            self.assertIn("start_auto_reply", res)

        with patch("integrations.whatsapp.whatsapp_auto_responder.WhatsAppAutoResponder.get_stats", return_value={"active": True, "mode": "AUTOPILOT", "replies_sent": 3}):
            res_status = handle_whatsapp_action(parameters={"action": "auto_reply_status"})
            self.assertIn("status=done", res_status)
            self.assertIn("active", res_status)

        with patch("integrations.whatsapp.whatsapp_auto_responder.WhatsAppAutoResponder.stop", return_value="Stopped"):
            res_stop = handle_whatsapp_action(parameters={"action": "stop_auto_reply"})
            self.assertIn("status=done", res_stop)
            self.assertIn("stop_auto_reply", res_stop)

    def test_11_startup_baseline_ignores_historical_chats(self):
        """Verify baseline_on_startup ignores all chats on cycle 1 and only replies to fresh incoming chats."""
        spoken_messages = []
        self.bot.set_voice_callback(lambda txt: spoken_messages.append(txt))
        self.bot.config.baseline_on_startup = True
        self.bot.config.mode = AutoReplyMode.AUTOPILOT
        self.bot._baseline_done = False

        # Cycle 1: 3 historical chats are present
        self.mock_mgr.read_unread_messages.return_value = {
            "ok": True,
            "conversations": [
                {"sender": "Kutty", "snippet": "Old message 1", "timestamp": "10:15 am"},
                {"sender": "Hari", "snippet": "Old message 2", "timestamp": "10:03 am"},
                {"sender": "Elavarasan", "snippet": "Old message 3", "timestamp": "Yesterday"},
            ]
        }

        cycle_1_handled = self.bot.poll_once()
        # Zero messages sent on cycle 1 (all baselined)
        self.assertEqual(len(cycle_1_handled), 0)
        self.assertTrue(self.bot._baseline_done)
        self.mock_mgr.send_verified_message.assert_not_called()

        # Cycle 2: Same old messages remain -> still zero sent
        cycle_2_handled = self.bot.poll_once()
        self.assertEqual(len(cycle_2_handled), 0)
        self.mock_mgr.send_verified_message.assert_not_called()

        # Cycle 3: Fresh message arrives from Kutty
        self.mock_mgr.read_unread_messages.return_value = {
            "ok": True,
            "conversations": [
                {"sender": "Kutty", "snippet": "Brand new urgent message", "timestamp": "5:30 pm"},
                {"sender": "Hari", "snippet": "Old message 2", "timestamp": "10:03 am"},
            ]
        }
        self.mock_mgr.prepare_reply.return_value = {
            "approval_id": "wa_fresh_1",
            "suggested_reply": "Got it, looking into it now.",
            "warning": None,
        }
        self.mock_mgr.send_verified_message.return_value = DeliveryReport(
            contact="Kutty",
            text="Got it, looking into it now.",
            state=MessageState.SENT,
            verified=True,
            detail="Sent to Kutty",
        )

        cycle_3_handled = self.bot.poll_once()
        self.assertEqual(len(cycle_3_handled), 1)
        self.assertEqual(cycle_3_handled[0]["sender"], "Kutty")
        self.mock_mgr.send_verified_message.assert_called_once_with("Kutty", "Got it, looking into it now.")
        self.assertEqual(self.bot.stats["replies_sent"], 1)

        # Spoken announcement verified
        self.assertTrue(any("Kutty" in msg and "Got it" in msg for msg in spoken_messages))

    def test_12_voice_announcements_localization(self):
        """Verify format announcements in English, Tamil, Tanglish, and Hindi."""
        # English
        self.bot.config.language = "en"
        en_text = self.bot._format_announcement("Kutty", "Hello", "Noted, thank you.")
        self.assertIn("Kutty", en_text)
        self.assertIn("Noted, thank you.", en_text)

        # Tamil
        self.bot.config.language = "ta"
        ta_text = self.bot._format_announcement("Kutty", "Hello", "Noted, thank you.")
        self.assertIn("Kutty", ta_text)
        self.assertIn("reply", ta_text.lower())

        # Tanglish
        self.bot.config.language = "tanglish"
        tg_text = self.bot._format_announcement("Kutty", "Hello", "Noted, thank you.")
        self.assertIn("Kutty", tg_text)
        self.assertIn("send pannanga", tg_text)

        # Hindi
        self.bot.config.language = "hi"
        hi_text = self.bot._format_announcement("Kutty", "Hello", "Noted, thank you.")
        self.assertIn("Kutty", hi_text)
        self.assertIn("bheja", hi_text)

    def test_14_no_dual_audio_when_voice_callback_present(self):
        """Verify SAPI SpVoice is never invoked when ZENO voice callback is active (prevents dual audio)."""
        spoken = []
        self.bot.set_voice_callback(lambda txt: spoken.append(txt))
        with patch("threading.Thread") as mock_thread:
            self.bot._speak("Test announcement")
            # voice callback was called
            self.assertEqual(len(spoken), 1)
            self.assertIn("Test announcement", spoken[0])
            # SAPI background thread was NOT started
            mock_thread.assert_not_called()

    def test_15_fast_cooldown_replies_without_skipping(self):
        """Verify that when cooldown has expired (or within 5s window), messages are replied to quickly."""
        self.bot.config.mode = AutoReplyMode.AUTOPILOT
        self.bot.config.cooldown_sec = 5.0
        # Last reply was 6s ago -> cooldown already elapsed!
        self.bot._last_reply_times["saranya"] = time.time() - 6.0

        self.mock_mgr.read_unread_messages.return_value = {
            "ok": True,
            "conversations": [{"sender": "Saranya", "snippet": "Yah now I am working how to install react"}]
        }
        self.mock_mgr.prepare_reply.return_value = {
            "approval_id": "wa_test_15",
            "suggested_reply": "All the best!",
            "warning": None,
        }
        self.mock_mgr.send_verified_message.return_value = DeliveryReport(
            contact="Saranya",
            text="All the best!",
            state=MessageState.DELIVERED,
            verified=True,
            detail="Delivered to Saranya",
        )

        handled = self.bot.poll_once()
        self.assertEqual(len(handled), 1)
        self.assertEqual(handled[0]["sender"], "Saranya")
        self.mock_mgr.send_verified_message.assert_called_once_with("Saranya", "All the best!")


if __name__ == "__main__":
    unittest.main()

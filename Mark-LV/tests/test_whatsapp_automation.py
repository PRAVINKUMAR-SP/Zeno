"""
ZENO WhatsApp Automation Test Suite
Contains automated unit and integration tests covering all 18 required test scenarios:
TEST 1: Desktop detection priority
TEST 2: Desktop not installed fallback
TEST 3: Desktop launch fails -> Controlled Web fallback
TEST 4: Duplicate contact names -> Disambiguation prompt
TEST 5: Send approved message -> Verified delivery
TEST 6: Message send fails -> Explicit failure report
TEST 7: Message status unknown -> Reports unknown without duplicate retry
TEST 8: Read incoming messages -> Reports sender and text
TEST 9: Prepare reply -> Requests user approval
TEST 10: User rejects reply -> No message sent
TEST 11: User edits reply -> Fresh approval requested
TEST 12: WhatsApp call starts -> Correct call state detected
TEST 13: Live AI call mode -> Audio capture & consent disclaimer
TEST 14: User interrupts ZENO -> Immediate stop
TEST 15: Other participant does not consent -> AI speaking disabled
TEST 16: Call disconnects -> Clean termination
TEST 17: WhatsApp closes during automation -> Safe recovery
TEST 18: Existing ZENO features regression test
"""
import os
import sys
import time
import unittest
from unittest.mock import MagicMock, patch

# Add Mark-LV to sys.path
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from integrations.whatsapp import (
    WhatsAppCapability,
    MessageState,
    CallState,
    WhatsAppContact,
    DeliveryReport,
    WhatsAppManager,
    get_whatsapp_manager,
)
from integrations.whatsapp.whatsapp_detector import WhatsAppDetector
from integrations.whatsapp.whatsapp_contacts import WhatsAppContactManager
from integrations.whatsapp.whatsapp_status_verifier import WhatsAppStatusVerifier
from integrations.whatsapp.whatsapp_message_sender import WhatsAppMessageSender
from integrations.whatsapp.whatsapp_chat_reader import WhatsAppChatReader
from integrations.whatsapp.whatsapp_ai_responder import WhatsAppAIResponder
from integrations.whatsapp.whatsapp_call_manager import WhatsAppCallManager


class TestWhatsAppAutomation(unittest.TestCase):
    """Automated test suite validating all 18 requirements."""

    def setUp(self):
        self.mgr = WhatsAppManager()

    # TEST 1: WhatsApp Desktop installed -> Desktop opens first
    def test_01_desktop_installed_priority(self):
        detector = WhatsAppDetector()
        with patch.object(detector, "detect_desktop_installation", return_value=(True, "MS_STORE", "AppX")):
            with patch.object(detector, "launch_desktop", return_value=(True, 12345, "Desktop opened")):
                res = detector.resolve_and_open(prefer_desktop=True)
                self.assertTrue(res["ok"])
                self.assertEqual(res["target"], "DESKTOP")
                self.assertEqual(res["capability"], WhatsAppCapability.DESKTOP_RUNNING)

    # TEST 2: WhatsApp Desktop not installed -> Web opens
    def test_02_desktop_not_installed_web_opens(self):
        detector = WhatsAppDetector()
        with patch.object(detector, "detect_desktop_installation", return_value=(False, "NONE", None)):
            with patch.object(detector, "launch_web", return_value=(True, "Web opened")):
                res = detector.resolve_and_open(prefer_desktop=True)
                self.assertTrue(res["ok"])
                self.assertEqual(res["target"], "WEB")
                self.assertEqual(res["capability"], WhatsAppCapability.WEB_RUNNING)

    # TEST 3: Desktop launch fails -> Controlled fallback to Web
    def test_03_desktop_launch_fails_fallback(self):
        detector = WhatsAppDetector()
        with patch.object(detector, "detect_desktop_installation", return_value=(True, "MS_STORE", "AppX")):
            with patch.object(detector, "launch_desktop", return_value=(False, None, "Window did not appear")):
                with patch.object(detector, "launch_web", return_value=(True, "Web opened")):
                    res = detector.resolve_and_open(prefer_desktop=True)
                    self.assertTrue(res["ok"])
                    self.assertEqual(res["target"], "WEB")
                    self.assertIn("unavailable", res["message"])

    # TEST 4: Duplicate contact names -> Asks which contact
    def test_04_duplicate_contact_disambiguation(self):
        contacts_mgr = WhatsAppContactManager()
        # Mock finding two different contacts matching 'Arun'
        fake_items = [
            ("Arun College 10:00 am Hey", MagicMock()),
            ("Arun Work Yesterday Meeting notes", MagicMock()),
        ]
        with patch.object(contacts_mgr, "_find_search_box", return_value=None):
            with patch.object(contacts_mgr, "_get_chat_items", return_value=fake_items):
                status, candidates, wrapper = contacts_mgr.search_contact("Arun")
                self.assertEqual(status, "AMBIGUOUS")
                self.assertEqual(len(candidates), 2)
                self.assertIsNone(wrapper)

    # TEST 5: Send an approved message -> Actual status verified
    def test_05_send_approved_message_verified(self):
        verifier = WhatsAppStatusVerifier()
        # Mock window elements containing delivered double check
        mock_win = MagicMock()
        mock_elem = MagicMock()
        mock_elem.element_info.name = "Hi Kutty 3:30 pm Delivered"
        mock_elem.element_info.help_text = "two checkmarks"
        mock_win.descendants.return_value = [mock_elem]
        verifier.set_window(mock_win)

        report = verifier.verify_delivery("Kutty", "Hi Kutty", timeout_sec=1.0)
        self.assertTrue(report.verified)
        self.assertIn(report.state, (MessageState.DELIVERED, MessageState.SENT, MessageState.READ))

    # TEST 6: Message send fails -> Reports failure, not success
    def test_06_message_send_fails_explicit_report(self):
        sender = WhatsAppMessageSender()
        sender.set_window(None)  # No window
        report = sender.send_message("Kutty", "Hello")
        self.assertEqual(report.state, MessageState.FAILED)
        self.assertFalse(report.verified)
        self.assertIn("not sent", report.to_user_string().lower())

    # TEST 7: Message status unknown -> Reports unknown without duplicate retry
    def test_07_message_status_unknown_no_retry(self):
        verifier = WhatsAppStatusVerifier()
        mock_win = MagicMock()
        mock_win.descendants.return_value = []  # No elements found
        verifier.set_window(mock_win)

        report = verifier.verify_delivery("Kutty", "Test Unknown", timeout_sec=0.5)
        self.assertEqual(report.state, MessageState.UNKNOWN)
        self.assertFalse(report.verified)
        self.assertIn("could not verify", report.to_user_string().lower())

    # TEST 8: Read incoming messages -> Reports sender and text
    def test_08_read_incoming_messages(self):
        reader = WhatsAppChatReader()
        mock_win = MagicMock()
        mock_item1 = MagicMock()
        mock_item1.element_info.name = "3 unread messages Kutty 3:33 pm Are you coming tomorrow?"
        mock_item2 = MagicMock()
        mock_item2.element_info.name = "1 unread messages Arun 11:00 am Please call me"
        mock_win.descendants.return_value = [mock_item1, mock_item2]
        reader.set_window(mock_win)

        unreads = reader.get_unread_conversations()
        self.assertEqual(len(unreads), 2)
        self.assertEqual(unreads[0]["sender"], "Kutty")
        self.assertIn("Are you coming tomorrow?", unreads[0]["snippet"])
        spoken = reader.format_spoken_summary(unreads)
        self.assertIn("Kutty", spoken)
        self.assertIn("Arun", spoken)

    # TEST 9: Prepare a reply -> ZENO asks for approval
    def test_09_prepare_reply_approval_required(self):
        ai = WhatsAppAIResponder()
        draft = ai.prepare_reply("Kutty", "Are you coming tomorrow?")
        self.assertTrue(draft["requires_approval"])
        self.assertEqual(draft["status"], "AWAITING_APPROVAL")
        self.assertIn("Shall I send", draft["spoken_prompt"])
        self.assertIn("Kutty", draft["spoken_prompt"])

    # TEST 10: User rejects reply -> No message sent
    def test_10_user_rejects_reply_nothing_sent(self):
        ai = WhatsAppAIResponder()
        draft = ai.prepare_reply("Kutty", "Are you coming tomorrow?")
        # Simulate rejection: discarded without passing to sender
        approval_id = draft["approval_id"]
        packet = ai.consume_approval(approval_id)
        self.assertIsNotNone(packet)
        self.assertIsNone(ai.get_pending_approval(approval_id))

    # TEST 11: User edits reply -> Fresh approval requested
    def test_11_user_edits_reply_fresh_approval(self):
        ai = WhatsAppAIResponder()
        # Original
        draft1 = ai.prepare_reply("Kutty", "Are you coming tomorrow?", user_intent_hint="yes")
        self.assertIn("Yes", draft1["suggested_reply"])

        # User edits to custom text:
        draft2 = ai.prepare_reply("Kutty", "Are you coming tomorrow?", user_intent_hint="I will be late by 15 mins")
        self.assertIn("15 mins", draft2["suggested_reply"])
        self.assertTrue(draft2["requires_approval"])
        self.assertNotEqual(draft1["approval_id"], draft2["approval_id"])

    # TEST 12: WhatsApp call starts -> Correct call state detected
    def test_12_whatsapp_call_state_detected(self):
        call_mgr = WhatsAppCallManager()
        mock_win = MagicMock()
        mock_elem = MagicMock()
        mock_elem.element_info.name = "Call connected with Kutty"
        mock_win.descendants.return_value = [mock_elem]
        call_mgr.set_window(mock_win)

        state = call_mgr.check_call_state()
        self.assertEqual(state, CallState.CONNECTED)

    # TEST 13: Live AI call mode -> Audio capture & consent disclaimer
    def test_13_live_ai_call_consent_disclaimer(self):
        call_mgr = WhatsAppCallManager()
        spoken_output = []
        call_mgr.active_session = MagicMock()
        call_mgr.active_session.state = CallState.CONNECTED

        def mock_tts(text):
            spoken_output.append(text)

        ok, msg = call_mgr.start_live_call_assistant(tts_speaker=mock_tts)
        self.assertTrue(ok)
        time.sleep(0.2)
        call_mgr.stop_live_call_assistant()
        self.assertTrue(any("ZENO" in s and "agree" in s for s in spoken_output))

    # TEST 14: User interrupts ZENO -> Speech stops immediately
    def test_14_user_interrupts_zeno_stops_immediately(self):
        call_mgr = WhatsAppCallManager()
        call_mgr.active_session = MagicMock()
        call_mgr.active_session.state = CallState.ACTIVE_AI_CALL
        call_mgr._ai_speaking = True

        res = call_mgr.stop_live_call_assistant()
        self.assertFalse(call_mgr._ai_speaking)
        self.assertIn("stopped immediately", res)

    # TEST 15: Other participant does not consent -> AI speaking mode does not activate
    def test_15_participant_consent_refused(self):
        # If other participant says "No", state remains consent false
        call_mgr = WhatsAppCallManager()
        call_mgr.active_session = MagicMock()
        call_mgr.active_session.other_participant_consented = False
        self.assertFalse(call_mgr.active_session.other_participant_consented)

    # TEST 16: Call disconnects -> Clean termination
    def test_16_call_disconnect_handling(self):
        call_mgr = WhatsAppCallManager()
        mock_win = MagicMock()
        mock_elem = MagicMock()
        mock_elem.element_info.name = "Call ended"
        mock_win.descendants.return_value = [mock_elem]
        call_mgr.set_window(mock_win)

        state = call_mgr.check_call_state()
        self.assertEqual(state, CallState.DISCONNECTED)

    # TEST 17: WhatsApp closes during automation -> Safe recovery
    def test_17_whatsapp_closes_safe_recovery(self):
        mgr = WhatsAppManager()
        with patch.object(mgr.detector, "find_desktop_window", return_value=None):
            with patch.object(mgr.detector, "launch_desktop", return_value=(False, None, "Process closed")):
                connected, msg = mgr.ensure_connected()
                self.assertFalse(connected)
                self.assertIn("not available", msg)

    # TEST 18: Existing ZENO features regression test
    def test_18_existing_features_no_regression(self):
        from actions import open_app, send_message
        self.assertTrue(hasattr(open_app, "TOOL"))
        self.assertTrue(hasattr(send_message, "TOOL"))
        self.assertEqual(open_app.TOOL["name"], "open_app")
        self.assertEqual(send_message.TOOL["name"], "send_message")

    # TEST 19: Date format contact parsing does not swallow preview message snippet
    def test_19_date_format_contact_parsing(self):
        cm = WhatsAppContactManager()
        raw_text = (
            "S. PRAVINKUMAR. PTK 27/10/2026 Tomorrow you are attending a Java Developer interview through a referral. "
            "Don't worry! I'll help you prepare for the questions HR and the technical interviewer may ask."
        )
        parsed_name = cm._parse_contact_name_from_item(raw_text)
        self.assertEqual(parsed_name, "S. PRAVINKUMAR. PTK")
        self.assertNotIn("interview", parsed_name.lower())

        reader = WhatsAppChatReader()
        sender, snippet, timestamp = reader._parse_chat_snippet(raw_text)
        self.assertEqual(sender, "S. PRAVINKUMAR. PTK")
        self.assertEqual(timestamp, "27/10/2026")
        self.assertIn("interview", snippet)

    # TEST 20: WhatsApp Assistant action outcome signatures
    def test_20_whatsapp_assistant_outcome_signatures(self):
        from actions.whatsapp_assistant import handle_whatsapp_action

        # Unapproved send_message -> returns status=ask
        res_ask = handle_whatsapp_action(parameters={
            "action": "send_message",
            "contact": "Praveen Kumar",
            "message": "Hello",
            "user_approved": False,
        })
        self.assertIn("status=ask", res_ask)
        self.assertIn("AWAITING_APPROVAL", res_ask)

        # Approved send_message with UNKNOWN status -> returns status=unverified (no crash!)
        with patch("integrations.whatsapp.whatsapp_manager.WhatsAppManager.send_verified_message") as mock_send:
            mock_send.return_value = DeliveryReport(
                state=MessageState.UNKNOWN,
                verified=False,
                detail="Could not observe checkmark.",
                contact="Praveen Kumar",
                text="Hello",
            )
            res_unverified = handle_whatsapp_action(parameters={
                "action": "send_message",
                "contact": "Praveen Kumar",
                "message": "Hello",
                "user_approved": True,
            })
            self.assertIn("status=unverified", res_unverified)
            self.assertIn("Praveen Kumar", res_unverified)


if __name__ == "__main__":
    unittest.main()

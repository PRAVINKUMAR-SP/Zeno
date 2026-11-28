"""
ZENO WhatsApp Intelligent Auto-Responder CLI Bot
Combines Method 2 (AI understanding, intent classification, contextual reply drafting)
and Method 3 (continuous autonomous background polling, verified delivery, cooldown control).

Usage:
  python whatsapp_auto_bot.py
  python whatsapp_auto_bot.py --mode autopilot --contacts "Kutty,Arun"
  python whatsapp_auto_bot.py --mode busy --message "In a meeting, will ping you later."
  python whatsapp_auto_bot.py --interval 10 --language en
"""
import argparse
import os
import sys
import time

# Ensure Mark-LV root is in sys.path
_ROOT = os.path.dirname(os.path.abspath(__file__))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from integrations.whatsapp import (
    AutoReplyMode,
    AutoResponderConfig,
    WhatsAppAutoResponder,
    get_whatsapp_auto_responder,
    get_whatsapp_manager,
    MessageState,
)


def print_banner(config: AutoResponderConfig):
    print("=" * 68)
    print("       ZENO WHATSAPP INTELLIGENT AUTO-RESPONDER BOT")
    print("=" * 68)
    print(f" Mode:             {config.mode.value}")
    print(f" Target Contacts:  {', '.join(config.allowed_contacts)}")
    print(f" Scan Interval:    {config.poll_interval_sec} seconds")
    print(f" Contact Cooldown: {config.cooldown_sec} seconds")
    if config.mode == AutoReplyMode.BUSY:
        print(f" Busy Response:    \"{config.busy_message}\"")
    print("=" * 68)
    print(" Press Ctrl + C at any time to safely stop.")
    print("=" * 68)
    print()


def console_notifier(msg: str):
    timestamp = time.strftime("%H:%M:%S")
    print(f"[{timestamp}] {msg}")


def main():
    from integrations.whatsapp.whatsapp_detector import attach_to_input_desktop
    attach_to_input_desktop()

    parser = argparse.ArgumentParser(description="ZENO WhatsApp Auto-Responder Bot")
    parser.add_argument(
        "--mode",
        choices=["supervised", "autopilot", "busy"],
        default="supervised",
        help="Operation mode: 'supervised' (asks approval), 'autopilot' (auto-sends AI reply), 'busy' (sends busy msg)",
    )
    parser.add_argument(
        "--contacts",
        default="*",
        help="Comma-separated contact names to auto-reply to, or '*' for all contacts (e.g. 'Kutty,Arun')",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=4.0,
        help="Polling interval in seconds (default: 4.0)",
    )
    parser.add_argument(
        "--cooldown",
        type=float,
        default=120.0,
        help="Seconds to wait before replying to the same contact again (default: 120s = 2 mins)",
    )
    parser.add_argument(
        "--message",
        default="I am currently busy in a meeting. I will get back to you shortly.",
        help="Custom response text used in 'busy' mode",
    )
    parser.add_argument(
        "--language",
        choices=["en", "ta", "hi", "tanglish"],
        default="en",
        help="Language for spoken prompts and responses (default: en)",
    )
    parser.add_argument(
        "--clear-cache",
        action="store_true",
        help="Reset and clear previously recorded message history on startup",
    )
    parser.add_argument(
        "--baseline",
        dest="baseline",
        action="store_true",
        default=True,
        help="Enable startup chat baselining (default: True - ignores existing chats and only replies to newly arrived messages)",
    )
    parser.add_argument(
        "--no-baseline",
        dest="baseline",
        action="store_false",
        help="Disable startup baselining (will process existing unread messages)",
    )

    args = parser.parse_args()

    mode_map = {
        "supervised": AutoReplyMode.SUPERVISED,
        "autopilot": AutoReplyMode.AUTOPILOT,
        "busy": AutoReplyMode.BUSY,
    }

    allowed = [c.strip() for c in args.contacts.split(",") if c.strip()]
    if not allowed:
        allowed = ["*"]

    config = AutoResponderConfig(
        mode=mode_map[args.mode],
        allowed_contacts=allowed,
        poll_interval_sec=args.interval,
        cooldown_sec=args.cooldown,
        busy_message=args.message,
        language=args.language,
        baseline_on_startup=args.baseline,
    )

    print_banner(config)

    # 1. Connect to WhatsApp Desktop
    print("[1/2] Connecting to WhatsApp Desktop...")
    mgr = get_whatsapp_manager()
    connected, conn_msg = mgr.ensure_connected()
    if not connected:
        print(f"⚠️  {conn_msg}")
        print("Falling back to detector to open WhatsApp...")
        res = mgr.resolve_and_open(prefer_desktop=True)
        print(f"Status: {res.get('message')}")
        time.sleep(2.0)
        connected, conn_msg = mgr.ensure_connected()

    if connected:
        print("✓ Connected to WhatsApp Desktop window successfully.\n")
    else:
        print(f"⚠️ Warning: Could not attach directly to Desktop window: {conn_msg}")
        print("Bot will continue monitoring via detector...\n")

    # 2. Launch Auto-Responder
    bot = WhatsAppAutoResponder(manager=mgr, notify_callback=console_notifier)
    if args.clear_cache:
        bot.clear_cache()
        print("✓ Previous message history cache cleared.\n")
    bot.start(config)

    print("[2/2] Auto-Responder active and scanning for unread messages...")
    print("-" * 68)

    try:
        while True:
            time.sleep(1.0)
            # In SUPERVISED mode: check if any approval is waiting
            stats = bot.get_stats()
            pending_list = stats.get("pending_list", [])

            if pending_list and config.mode == AutoReplyMode.SUPERVISED:
                for item in list(pending_list):
                    aid = item["approval_id"]
                    sender = item["sender"]
                    snippet = item["snippet"]
                    draft = item["suggested_reply"]
                    warning = item.get("warning")

                    print("\n" + "!" * 60)
                    print(f"  NEW MESSAGE FROM: {sender}")
                    print(f"  Content:         \"{snippet}\"")
                    print(f"  AI Reply Draft:  \"{draft}\"")
                    if warning:
                        print(f"  ⚠️ ALERT:        {warning}")
                    print("!" * 60)

                    choice = input(f"Approve sending to {sender}? [Y=Send / E=Edit / N=Discard]: ").strip().lower()
                    if choice in ("y", "yes"):
                        rep = bot.approve_and_send(aid)
                        print(f"✓ {rep.to_user_string()}\n")
                    elif choice in ("e", "edit"):
                        custom = input("Enter your custom reply: ").strip()
                        if custom:
                            rep = bot.approve_and_send(aid, custom_text=custom)
                            print(f"✓ {rep.to_user_string()}\n")
                        else:
                            bot.reject_pending(aid)
                            print("Discarded empty draft.\n")
                    else:
                        bot.reject_pending(aid)
                        print("Discarded.\n")

    except KeyboardInterrupt:
        print("\nStopping WhatsApp Auto-Responder...")
        stop_msg = bot.stop()
        print(stop_msg)
        print("Goodbye!")


if __name__ == "__main__":
    main()

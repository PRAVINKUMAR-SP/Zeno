"""actions/display_mode.py — Switch between Full HUD and Screen-Top Strip mode.

Auto-discovered by core/action_loader.py as a callable tool for Gemini Live.
Allows the user to say:
  - "Move to the top of the screen"
  - "Switch to top strip"
  - "Compact mode" / "Mini mode"
  - "Dock to top"
  - "Show full window" / "Restore window"
"""
from __future__ import annotations


def display_mode(parameters: dict | None = None, player=None, speak=None, **kwargs) -> str:
    parameters = parameters or {}
    raw = (
        parameters.get("mode")
        or parameters.get("action")
        or parameters.get("view")
        or parameters.get("target")
        or "strip"
    )
    mode = str(raw).strip().lower()

    if player is None:
        return "Display interface not available."

    strip_aliases = (
        "strip", "top_strip", "top strip", "top", "top screen", "compact",
        "mini", "dock", "small", "island", "floating", "bar", "top bar",
        "minimize", "screen_top", "compact mode", "mini mode",
        "top strip mode", "top mode", "screen top", "strip mode"
    )
    full_aliases = (
        "full", "restore", "window", "maximize", "normal", "main", "hud",
        "full window", "full mode", "expand", "open", "default", "full hud"
    )

    if mode in strip_aliases:
        if hasattr(player, "show_top_strip"):
            player.show_top_strip()
            if hasattr(player, "write_log"):
                player.write_log("[Display] Switched to screen-top strip mode")
            return "Moved to the top strip at the top of your screen, sir. I am listening right here."
        return "Top strip mode is not supported on this interface."
    elif mode in full_aliases:
        if hasattr(player, "restore_from_top_strip"):
            player.restore_from_top_strip()
            if hasattr(player, "write_log"):
                player.write_log("[Display] Restored full HUD window")
            return "Restored full HUD window, sir."
        return "Full window restore not supported."
    elif mode in ("toggle", "switch"):
        if hasattr(player, "toggle_top_strip"):
            player.toggle_top_strip()
            if hasattr(player, "write_log"):
                player.write_log("[Display] Toggled display mode")
            return "Toggled display mode."
        return "Toggle not supported."
    else:
        # Default fallback: if user gave an intent to move/dock, show top strip
        if hasattr(player, "show_top_strip"):
            player.show_top_strip()
            return "Moved to top strip mode, sir."
        return f"Unknown display mode: {mode}"


# ── Tool declaration (auto-discovered by core/action_loader.py) ──────────────
TOOL = {
    "name": "display_mode",
    "description": (
        "Controls Zeno's visual window display mode on the screen. "
        "Use this when the user asks to move Zeno to the top of the screen, "
        "switch to 'top strip', 'compact mode', 'mini mode', or 'dock to top' "
        "(especially when watching YouTube, browsing, coding, or performing tasks in other apps), "
        "or when the user asks to return to 'full window' or 'restore window'."
    ),
    "brief": "Switch between full HUD window and compact screen-top strip mode.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "mode": {
                "type": "STRING",
                "enum": ["strip", "full", "toggle"],
                "description": "'strip' for the sleek compact top strip at the top of the screen, 'full' to restore the full HUD window, or 'toggle'."
            }
        },
        "required": ["mode"]
    },
    "handler": display_mode,
}

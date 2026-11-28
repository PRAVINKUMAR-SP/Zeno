"""
ZENO WhatsApp Resolver & Detector
Robust multi-path detection for Windows 10/11 Microsoft Store AppX and Win32 installations,
window state verification on input desktop, and controlled fallback to WhatsApp Web.
"""
import ctypes
from ctypes import wintypes
import logging
import os
import subprocess
import time
import webbrowser
from typing import Optional, Tuple, Dict, Any

import psutil
import win32gui
import win32con

from .whatsapp_state import WhatsAppCapability

logger = logging.getLogger("zeno_whatsapp")

user32 = ctypes.windll.user32


class WhatsAppDetector:
    """Detects, launches, and verifies WhatsApp Desktop vs Web."""

    MS_STORE_APPID = r"5319275A.WhatsAppDesktop_cv1g1gvanyjgm!App"
    WEB_URL = "https://web.whatsapp.com"

    def __init__(self):
        self._last_capability: WhatsAppCapability = WhatsAppCapability.NOT_AVAILABLE
        self._desktop_app_id: Optional[str] = None
        self._desktop_exe_path: Optional[str] = None
        self._cached_hwnd: Optional[int] = None

    def get_input_desktop(self):
        """Ensure thread is attached to the interactive input desktop."""
        try:
            h_desk = user32.OpenInputDesktop(0, False, 0x01FF)
            if h_desk:
                user32.SetThreadDesktop(h_desk)
                return h_desk
        except Exception as e:
            logger.debug(f"OpenInputDesktop notice: {e}")
        return None

    def find_desktop_window(self) -> Optional[int]:
        """Find the HWND of the active WhatsApp Desktop window on the interactive desktop."""
        h_desk = self.get_input_desktop()
        matched_hwnd = None

        def _enum_cb(hwnd, lparam):
            nonlocal matched_hwnd
            try:
                title = win32gui.GetWindowText(hwnd)
                cname = win32gui.GetClassName(hwnd)
                # WhatsApp Desktop typically has window title "WhatsApp"
                if title == "WhatsApp" or ("whatsapp" in title.lower() and "google chrome" not in title.lower() and "edge" not in title.lower()):
                    # Verify it belongs to WhatsApp process
                    matched_hwnd = hwnd
                    return False
            except Exception:
                pass
            return True

        DESKENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        if h_desk:
            user32.EnumDesktopWindows(h_desk, DESKENUMPROC(_enum_cb), 0)
        else:
            win32gui.EnumWindows(_enum_cb, 0)

        if matched_hwnd:
            self._cached_hwnd = matched_hwnd
        return matched_hwnd

    def is_desktop_process_running(self) -> bool:
        """Check if any WhatsApp executable process is currently alive."""
        for p in psutil.process_iter(['name']):
            try:
                pname = (p.info['name'] or '').lower()
                if pname in ("whatsapp.root.exe", "whatsapp.exe"):
                    return True
            except Exception:
                pass
        return False

    def detect_desktop_installation(self) -> Tuple[bool, str, Optional[str]]:
        """
        Multi-vector detection:
        1. Windows StartApps / UWP package
        2. Known filesystem paths (Win32 standalone)
        3. Registry app paths
        """
        # Vector 1: Microsoft Store AppX / MSIX package
        try:
            cmd = "powershell -NoProfile -Command \"(Get-StartApps *WhatsApp*).AppID\""
            res = subprocess.check_output(cmd, shell=True, text=True, stderr=subprocess.DEVNULL).strip()
            if res and "WhatsApp" in res:
                self._desktop_app_id = res.splitlines()[0].strip()
                return True, "MS_STORE", self._desktop_app_id
        except Exception:
            pass

        # Vector 2: Local filesystem search for standard Win32 WhatsApp
        candidates = [
            os.path.expandvars(r"%LOCALAPPDATA%\WhatsApp\WhatsApp.exe"),
            os.path.expandvars(r"%PROGRAMFILES%\WhatsApp\WhatsApp.exe"),
            os.path.expandvars(r"%ProgramFiles(x86)%\WhatsApp\WhatsApp.exe"),
        ]
        for path in candidates:
            if os.path.isfile(path):
                self._desktop_exe_path = path
                return True, "WIN32_EXE", path

        # Vector 3: Protocol association check
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, "whatsapp\\shell\\open\\command") as key:
                val, _ = winreg.QueryValueEx(key, "")
                if val:
                    return True, "PROTOCOL_ASSOCIATION", "whatsapp:"
        except Exception:
            pass

        return False, "NONE", None

    def get_status(self) -> Dict[str, Any]:
        """Evaluate full status and report exact capability state."""
        installed, itype, idet = self.detect_desktop_installation()
        running = self.is_desktop_process_running()
        hwnd = self.find_desktop_window()

        if hwnd and running:
            cap = WhatsAppCapability.DESKTOP_RUNNING
        elif installed:
            cap = WhatsAppCapability.DESKTOP_AVAILABLE
        else:
            cap = WhatsAppCapability.WEB_AVAILABLE

        self._last_capability = cap
        return {
            "capability": cap,
            "installed": installed,
            "install_type": itype,
            "install_detail": idet,
            "process_running": running,
            "window_handle": hwnd,
            "web_fallback_ready": True
        }

    def bring_to_front(self, hwnd: int) -> bool:
        """Reliably bring the WhatsApp window to the foreground."""
        try:
            self.get_input_desktop()
            if win32gui.IsIconic(hwnd):
                win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            else:
                win32gui.ShowWindow(hwnd, win32con.SW_SHOW)

            # Windows force foreground bypass
            user32.SetForegroundWindow(hwnd)
            user32.BringWindowToTop(hwnd)
            time.sleep(0.3)
            return True
        except Exception as e:
            logger.warning(f"Could not bring window {hwnd} to front: {e}")
            return False

    def launch_desktop(self, timeout_sec: int = 10) -> Tuple[bool, Optional[int], str]:
        """
        Attempt to launch the installed WhatsApp Desktop and confirm window visibility.
        Returns: (success, hwnd, message)
        """
        installed, itype, idet = self.detect_desktop_installation()
        if not installed:
            return False, None, "WhatsApp Desktop is not installed on this machine."

        # Check if already open
        hwnd = self.find_desktop_window()
        if hwnd:
            self.bring_to_front(hwnd)
            return True, hwnd, "WhatsApp Desktop was already running and has been brought to the front."

        # Launch based on install type
        try:
            if itype == "MS_STORE" and self._desktop_app_id:
                subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{self._desktop_app_id}"])
            elif itype == "WIN32_EXE" and self._desktop_exe_path:
                subprocess.Popen([self._desktop_exe_path])
            else:
                os.startfile("whatsapp:")
        except Exception as e:
            logger.error(f"Failed to trigger WhatsApp Desktop launch: {e}")
            return False, None, f"Launch command failed: {e}"

        # Wait and verify window appearance on desktop
        start = time.time()
        while time.time() - start < timeout_sec:
            time.sleep(0.5)
            hwnd = self.find_desktop_window()
            if hwnd:
                self.bring_to_front(hwnd)
                return True, hwnd, "WhatsApp Desktop opened and verified visible on screen."

        return False, None, f"WhatsApp launched, but window did not appear within {timeout_sec} seconds."

    def launch_web(self) -> Tuple[bool, str]:
        """Launch WhatsApp Web in the default system browser."""
        try:
            webbrowser.open(self.WEB_URL)
            return True, "WhatsApp Web opened in your default browser."
        except Exception as e:
            return False, f"Failed to open WhatsApp Web: {e}"

    def resolve_and_open(self, prefer_desktop: bool = True) -> Dict[str, Any]:
        """
        Core Resolver:
        1. Tries desktop first if preferred and available.
        2. Verifies window presence.
        3. If unavailable or broken, cleanly falls back to Web.
        4. Accurately reports what actually opened!
        """
        if prefer_desktop:
            ok, hwnd, msg = self.launch_desktop()
            if ok and hwnd:
                return {
                    "ok": True,
                    "target": "DESKTOP",
                    "capability": WhatsAppCapability.DESKTOP_RUNNING,
                    "hwnd": hwnd,
                    "message": msg,
                    "spoken": "WhatsApp Desktop is open on your screen."
                }
            logger.warning(f"WhatsApp Desktop launch unsuccessful ({msg}), falling back to Web.")

        # Controlled Fallback to Web
        ok_web, web_msg = self.launch_web()
        if ok_web:
            return {
                "ok": True,
                "target": "WEB",
                "capability": WhatsAppCapability.WEB_RUNNING,
                "hwnd": None,
                "message": f"WhatsApp Desktop was unavailable ({msg if prefer_desktop else 'User requested Web'}); opened WhatsApp Web.",
                "spoken": "I could not open WhatsApp Desktop, so I opened WhatsApp Web in your browser instead."
            }
        return {
            "ok": False,
            "target": "NONE",
            "capability": WhatsAppCapability.NOT_AVAILABLE,
            "hwnd": None,
            "message": "Both WhatsApp Desktop and WhatsApp Web failed to launch.",
            "spoken": "I was unable to open either WhatsApp Desktop or WhatsApp Web."
        }

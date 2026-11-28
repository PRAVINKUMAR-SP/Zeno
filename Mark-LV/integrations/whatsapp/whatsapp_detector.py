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
import win32process

from .whatsapp_state import WhatsAppCapability

logger = logging.getLogger("zeno_whatsapp")

user32 = ctypes.windll.user32
user32.OpenInputDesktop.restype = wintypes.HANDLE
user32.OpenInputDesktop.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]

user32.CloseDesktop.restype = wintypes.BOOL
user32.CloseDesktop.argtypes = [wintypes.HANDLE]

DESKENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user32.EnumDesktopWindows.restype = wintypes.BOOL
user32.EnumDesktopWindows.argtypes = [wintypes.HANDLE, DESKENUMPROC, wintypes.LPARAM]

user32.SetForegroundWindow.restype = wintypes.BOOL
user32.SetForegroundWindow.argtypes = [wintypes.HWND]

user32.BringWindowToTop.restype = wintypes.BOOL
user32.BringWindowToTop.argtypes = [wintypes.HWND]


def attach_to_input_desktop() -> bool:
    """Attach calling thread to the interactive input desktop if needed."""
    try:
        hdesk = user32.OpenInputDesktop(0, False, 0x01FF)
        if hdesk:
            ret = user32.SetThreadDesktop(hdesk)
            return bool(ret)
    except Exception:
        pass
    return False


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
        """Open input desktop handle for safe window querying."""
        try:
            return user32.OpenInputDesktop(0, False, 0x01FF)
        except Exception as e:
            logger.debug(f"OpenInputDesktop notice: {e}")
        return None

    def find_desktop_window(self) -> Optional[int]:
        """Find the HWND of the active WhatsApp Desktop window on the interactive desktop."""
        matched_hwnd = None

        def _enum_cb(hwnd, lparam):
            nonlocal matched_hwnd
            try:
                if not win32gui.IsWindow(hwnd) or not win32gui.IsWindowVisible(hwnd):
                    return True
                cname = win32gui.GetClassName(hwnd)
                # Ignore system / helper classes
                if cname in ("GDI+ Hook Window Class", "Default IME", "MSCTFIME UI"):
                    return True

                # Check process name to guarantee it belongs to WhatsApp
                try:
                    _, pid = win32process.GetWindowThreadProcessId(hwnd)
                    pname = psutil.Process(pid).name().lower()
                except Exception:
                    pname = ""

                if pname in ("whatsapp.root.exe", "whatsapp.exe"):
                    title = win32gui.GetWindowText(hwnd)
                    # Verify this is the main interactive window
                    if cname == "WinUIDesktopWin32WindowClass" or title == "WhatsApp" or title.endswith("WhatsApp"):
                        matched_hwnd = hwnd
                        return False
            except Exception:
                pass
            return True

        h_desk = self.get_input_desktop()
        try:
            if h_desk:
                user32.EnumDesktopWindows(h_desk, DESKENUMPROC(_enum_cb), 0)
            else:
                win32gui.EnumWindows(_enum_cb, 0)
        except Exception as e:
            logger.debug(f"Desktop enumeration notice: {e}")
        finally:
            if h_desk:
                try:
                    user32.CloseDesktop(h_desk)
                except Exception:
                    pass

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
            attach_to_input_desktop()
            if win32gui.IsIconic(hwnd):
                win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            else:
                win32gui.ShowWindow(hwnd, win32con.SW_SHOW)

            # Thread attachment ensures SetForegroundWindow is granted by Windows OS
            fg_hwnd = user32.GetForegroundWindow()
            fg_thread = win32process.GetWindowThreadProcessId(fg_hwnd)[0] if fg_hwnd else 0
            target_thread = win32process.GetWindowThreadProcessId(hwnd)[0] if hwnd else 0
            if fg_thread and target_thread and fg_thread != target_thread:
                user32.AttachThreadInput(fg_thread, target_thread, True)
            try:
                win32gui.SetForegroundWindow(hwnd)
            except Exception:
                user32.SetForegroundWindow(wintypes.HWND(hwnd))
            user32.BringWindowToTop(wintypes.HWND(hwnd))
            if fg_thread and target_thread and fg_thread != target_thread:
                user32.AttachThreadInput(fg_thread, target_thread, False)

            time.sleep(0.2)
            return True
        except Exception as e:
            logger.warning(f"Could not bring window {hwnd} to front: {e}")
            return False

    def launch_desktop(self, timeout_sec: int = 10, bring_to_front: bool = False) -> Tuple[bool, Optional[int], str]:
        """
        Attempt to launch the installed WhatsApp Desktop and confirm window presence.
        Returns: (success, hwnd, message)
        """
        installed, itype, idet = self.detect_desktop_installation()
        if not installed:
            return False, None, "WhatsApp Desktop is not installed on this machine."

        # Check if already open
        hwnd = self.find_desktop_window()
        if hwnd:
            if bring_to_front:
                self.bring_to_front(hwnd)
            return True, hwnd, "WhatsApp Desktop is running."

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
                if bring_to_front:
                    self.bring_to_front(hwnd)
                return True, hwnd, "WhatsApp Desktop opened and verified."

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
            ok, hwnd, msg = self.launch_desktop(bring_to_front=True)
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

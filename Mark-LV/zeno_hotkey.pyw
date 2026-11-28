"""
ZENO Global Hotkey Background Service
Listens globally for:
  - Alt + P
  - Ctrl + Alt + P

Actions:
  - If ZENO is NOT running: launches run_zeno.bat
  - If ZENO IS running:
      - If ZENO is minimized / background: brings ZENO to foreground & focuses
      - If ZENO is already foreground active: minimizes ZENO
"""
import ctypes
from ctypes import wintypes
import os
import subprocess
import sys
import time

try:
    import psutil
except ImportError:
    psutil = None

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

HOTKEY_ID_ALT_P = 9119
HOTKEY_ID_CTRL_ALT_P = 9120

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_NOREPEAT = 0x4000
VK_P = 0x50

SW_RESTORE = 9
SW_MINIMIZE = 6

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

def get_zeno_process():
    if psutil is None:
        return None
    for proc in psutil.process_iter(['pid', 'name', 'cmdline']):
        try:
            cmd = " ".join(proc.info['cmdline'] or [])
            if "main.py" in cmd and ("Mark-LV" in cmd or "Zera" in cmd):
                return proc.info['pid']
        except Exception:
            pass
    return None

def find_zeno_hwnd(pid):
    found_main = []
    found_other = []
    def enum_cb(hwnd, lparam):
        lpdwProcessId = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(lpdwProcessId))
        if lpdwProcessId.value == pid:
            length = user32.GetWindowTextLengthW(hwnd)
            if length > 0:
                buf = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buf, length + 1)
                title = (buf.value or "").strip().upper()
                if title == "ZENO":
                    found_main.append(hwnd)
                elif title and title != "CMD.EXE":
                    found_other.append(hwnd)
            else:
                found_other.append(hwnd)
        return True

    WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    cb = WNDENUMPROC(enum_cb)
    user32.EnumWindows(cb, 0)
    # Always prioritize the full main window
    if found_main:
        return found_main[0]
    return found_other[0] if found_other else None

def toggle_zeno():
    pid = get_zeno_process()
    if not pid:
        # Launch ZENO
        bat_path = os.path.join(BASE_DIR, "run_zeno.bat")
        if os.path.exists(bat_path):
            subprocess.Popen([bat_path], cwd=BASE_DIR, shell=True)
        else:
            python_exe = os.path.join(BASE_DIR, ".venv", "Scripts", "python.exe")
            subprocess.Popen([python_exe, "main.py"], cwd=BASE_DIR)
        return

    hwnd = find_zeno_hwnd(pid)
    if not hwnd:
        return

    fg_hwnd = user32.GetForegroundWindow()
    if fg_hwnd == hwnd:
        # Already active in foreground -> minimize
        user32.ShowWindow(hwnd, SW_MINIMIZE)
    else:
        # Bring to front & restore
        user32.ShowWindow(hwnd, SW_RESTORE)
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)

def main():
    # Only allow single instance of zeno_hotkey
    mutex_name = "Global\\ZENO_Hotkey_Daemon_Mutex"
    mutex = kernel32.CreateMutexW(None, False, mutex_name)
    if kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
        return

    # Register hotkeys
    user32.RegisterHotKey(None, HOTKEY_ID_ALT_P, MOD_ALT | MOD_NOREPEAT, VK_P)
    user32.RegisterHotKey(None, HOTKEY_ID_CTRL_ALT_P, MOD_ALT | MOD_CONTROL | MOD_NOREPEAT, VK_P)

    msg = wintypes.MSG()
    while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
        if msg.message == 0x0312:  # WM_HOTKEY
            if msg.wParam in (HOTKEY_ID_ALT_P, HOTKEY_ID_CTRL_ALT_P):
                toggle_zeno()
        user32.TranslateMessage(ctypes.byref(msg))
        user32.DispatchMessageW(ctypes.byref(msg))

if __name__ == "__main__":
    main()

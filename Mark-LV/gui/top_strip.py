"""gui/top_strip.py — TopStripWindow: A sleek, always-on-top compact status bar.

Floats at the top of the screen when Zeno is in compact / top strip mode,
allowing the user to see Zeno's status ("Zeno · LISTENING / SPEAKING"),
live audio waveform, and quick controls while other windows (YouTube, browser,
IDE, games) run completely unobstructed.
"""
from __future__ import annotations

import math
import sys
import time

from PyQt6.QtCore import Qt, QPoint, QPointF, QRectF, QLineF, QTimer, pyqtSignal
from PyQt6.QtGui import (
    QPainter, QColor, QPen, QBrush, QFont, QRadialGradient, QLinearGradient, QCursor
)
from PyQt6.QtWidgets import (
    QWidget, QHBoxLayout, QLabel, QApplication, QSizePolicy
)

from gui.theme import C, qcol
from gui.style import px_font, blend, with_alpha
from gui.widgets import IconButton, ZenoLogo


class MiniWaveform(QWidget):
    """5-bar animated audio visualizer for the top strip."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(38, 22)
        self._target_level: float = 0.0
        self._current_level: float = 0.0
        self._color_key: str = "GREEN"
        self._timer = QTimer(self)
        self._timer.setInterval(33)  # ~30 FPS
        self._timer.timeout.connect(self._step)
        self._timer.start()

    def set_level(self, level: float, color_key: str = "GREEN") -> None:
        self._target_level = max(0.0, min(1.0, float(level or 0.0)))
        self._color_key = color_key

    def _step(self) -> None:
        # Smooth lerp towards target level with gentle decay
        if self._target_level > self._current_level:
            self._current_level += (self._target_level - self._current_level) * 0.45
        else:
            self._current_level += (self._target_level - self._current_level) * 0.18
        self._target_level *= 0.88  # decay
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        if not p.isActive():
            return
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        W, H = self.width(), self.height()
        col = qcol(getattr(C, self._color_key, C.PRI))

        n_bars = 5
        bar_w = 3.0
        spacing = 3.5
        total_w = n_bars * bar_w + (n_bars - 1) * spacing
        start_x = (W - total_w) / 2.0
        cy = H / 2.0

        multipliers = [0.55, 0.90, 1.0, 0.80, 0.50]
        min_h = 3.0
        max_h = H - 4.0

        for i in range(n_bars):
            m = multipliers[i]
            val = self._current_level * m
            bar_h = min_h + (max_h - min_h) * val
            bx = start_x + i * (bar_w + spacing)
            by = cy - bar_h / 2.0

            bar_g = QLinearGradient(bx, by, bx, by + bar_h)
            bar_g.setColorAt(0.0, qcol(C.WHITE))
            bar_g.setColorAt(0.35, col)
            bar_g.setColorAt(1.0, blend(col, 0.65))
            p.setBrush(QBrush(bar_g))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(QRectF(bx, by, bar_w, bar_h), 1.5, 1.5)
        p.end()


class MiniArcLogo(QWidget):
    """Compact glowing arc-reactor logo for the strip."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(24, 24)

    def paintEvent(self, _):
        p = QPainter(self)
        if not p.isActive():
            return
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        cx = cy = 12.0
        # Ambient glow
        g = QRadialGradient(cx, cy, 11)
        g.setColorAt(0, with_alpha(C.PRI, 0.45))
        g.setColorAt(1, with_alpha(C.PRI, 0.0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(g))
        p.drawEllipse(QPointF(cx, cy), 11, 11)

        # Outer ring
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(qcol(C.PRI), 1.4))
        p.drawEllipse(QPointF(cx, cy), 8.5, 8.5)

        # Core circle
        p.setBrush(QBrush(qcol(C.WHITE)))
        p.setPen(QPen(qcol(C.PRI), 0.8))
        p.drawEllipse(QPointF(cx, cy), 3.0, 3.0)
        p.end()


class TopStripWindow(QWidget):
    """Floating screen-top status capsule for ZENO."""

    _COLOURS = {
        "LISTENING": "GREEN",
        "SPEAKING": "ACC",
        "THINKING": "ACC2",
        "PROCESSING": "ACC2",
        "MUTED": "MUTED_C",
        "INITIALISING": "PRI_DIM",
    }

    def __init__(self, main_win):
        super().__init__()
        self._main_win = main_win
        self._assistant_name = getattr(main_win, "_assistant_name", "Zeno").upper()
        self._state = "LISTENING"
        self._muted = False
        self._drag_pos: QPoint | None = None

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Window
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setFixedSize(520, 44)
        self.setCursor(Qt.CursorShape.SizeAllCursor)

        self._build_ui()

    def _pin_topmost(self) -> None:
        """Enforce HWND_TOPMOST via Win32 API so the strip stays above all windows (YouTube, browser, etc.)."""
        if sys.platform == "win32":
            try:
                import ctypes
                HWND_TOPMOST = -1
                SWP_NOMOVE = 0x0002
                SWP_NOSIZE = 0x0001
                SWP_NOACTIVATE = 0x0010
                SWP_SHOWWINDOW = 0x0040
                ctypes.windll.user32.SetWindowPos(
                    int(self.winId()), HWND_TOPMOST, 0, 0, 0, 0,
                    SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW
                )
            except Exception:
                pass

    def showEvent(self, event):
        super().showEvent(event)
        self._pin_topmost()

    def _build_ui(self) -> None:
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 4, 12, 4)
        lay.setSpacing(8)

        # Left: Electric neon ZENO logo
        self._logo = ZenoLogo(height=24, parent=self)
        self._logo.setCursor(Qt.CursorShape.PointingHandCursor)
        self._logo.mouseDoubleClickEvent = lambda e: self.expand_to_full()
        self._logo.setToolTip("Double-click to restore full HUD [F10]")
        lay.addWidget(self._logo)

        # Assistant Name (hidden when default ZENO to avoid redundant text next to wordmark)
        self._name_lbl = QLabel(self._assistant_name)
        self._name_lbl.setFont(px_font(12, QFont.Weight.Bold, spacing=1.8))
        self._name_lbl.setStyleSheet(f"color: {C.WHITE}; background: transparent;")
        self._name_lbl.setCursor(Qt.CursorShape.PointingHandCursor)
        self._name_lbl.mouseDoubleClickEvent = lambda e: self.expand_to_full()
        self._name_lbl.setVisible(self._assistant_name != "ZENO")
        lay.addWidget(self._name_lbl)

        # Subtle divider
        div = QLabel("·")
        div.setFont(px_font(14, QFont.Weight.DemiBold))
        div.setStyleSheet(f"color: {C.BORDER_B}; background: transparent;")
        div.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        lay.addWidget(div)

        # State text & glowing indicator
        self._state_lbl = QLabel("LISTENING")
        self._state_lbl.setFont(px_font(10, QFont.Weight.DemiBold, spacing=1.6))
        self._state_lbl.setStyleSheet(f"color: {C.GREEN}; background: transparent;")
        self._state_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        lay.addWidget(self._state_lbl)

        lay.addSpacing(4)

        # Live mini audio visualizer
        self._waveform = MiniWaveform(self)
        lay.addWidget(self._waveform)

        lay.addStretch()

        # Controls
        # Mic Mute button
        self._mic_btn = IconButton("mic", 26)
        self._mic_btn.setToolTip("Mute / Unmute Microphone")
        self._mic_btn.clicked.connect(self._toggle_mute)
        lay.addWidget(self._mic_btn)

        # Expand to full window button
        self._expand_btn = IconButton("expand", 26)
        self._expand_btn.setToolTip("Restore Full HUD Window [F10]")
        self._expand_btn.clicked.connect(self.expand_to_full)
        lay.addWidget(self._expand_btn)

        # Close button
        self._close_btn = IconButton("close", 26)
        self._close_btn.setToolTip("Return to Full Window")
        self._close_btn.clicked.connect(self.expand_to_full)
        lay.addWidget(self._close_btn)

    def set_state(self, state: str) -> None:
        state = str(state or "").upper()
        if self._muted:
            state = "MUTED"
        self._state = state
        col_key = self._COLOURS.get(state, "PRI")
        col_hex = getattr(C, col_key, C.PRI)

        self._state_lbl.setText(f"●  {state}")
        self._state_lbl.setStyleSheet(f"color: {col_hex}; background: transparent;")
        self._waveform.set_level(self._waveform._target_level, col_key)
        self.update()

    def set_muted(self, muted: bool) -> None:
        self._muted = bool(muted)
        if self._muted:
            self._mic_btn.set_look(kind="mic_off", colour="RED")
            self.set_state("MUTED")
        else:
            self._mic_btn.set_look(kind="mic", colour=None)
            self.set_state(getattr(self._main_win.hud, "state", "LISTENING") if hasattr(self._main_win, "hud") else "LISTENING")

    def _toggle_mute(self) -> None:
        if hasattr(self._main_win, "_toggle_mute"):
            self._main_win._toggle_mute()
            self.set_muted(self._main_win._muted)

    def set_audio_level(self, level: float) -> None:
        col_key = self._COLOURS.get(self._state, "PRI")
        self._waveform.set_level(level, col_key)

    def expand_to_full(self) -> None:
        if hasattr(self._main_win, "restore_from_top_strip"):
            self._main_win.restore_from_top_strip()
        else:
            self.hide()
            self._main_win.show()
            self._main_win.raise_()

    def position_at_top(self) -> None:
        """Position horizontally centered at the top of the active or current screen."""
        screen = None
        # 1. First check screen where mouse cursor is located (active screen, multi-monitor)
        try:
            screen = QApplication.screenAt(QCursor.pos())
        except Exception:
            screen = None
        # 2. Main window screen fallback
        if not screen and self._main_win:
            try:
                screen = self._main_win.screen()
            except Exception:
                screen = None
        # 3. Primary screen fallback
        if not screen:
            screen = QApplication.primaryScreen()
        if screen:
            geom = screen.availableGeometry()
            x = geom.x() + (geom.width() - self.width()) // 2
            y = geom.y() + 8  # 8px below top edge
            self.move(x, y)
        self._pin_topmost()

    # ── Dragging & Mouse Events ──────────────────────────────────────────────

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.MouseButton.LeftButton and self._drag_pos is not None:
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()

    def mouseReleaseEvent(self, event):
        self._drag_pos = None

    def mouseDoubleClickEvent(self, event):
        self.expand_to_full()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Escape, Qt.Key.Key_F10):
            self.expand_to_full()
            event.accept()
        else:
            super().keyPressEvent(event)

    def paintEvent(self, _):
        p = QPainter(self)
        if not p.isActive():
            return
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        W, H = self.width(), self.height()
        pill_rect = QRectF(1.0, 1.0, W - 2.0, H - 2.0)
        radius = (H - 2.0) / 2.0

        col_key = self._COLOURS.get(self._state, "PRI")
        accent = getattr(C, col_key, C.PRI)
        accent_col = qcol(accent)

        # Outer soft ambient glow
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(with_alpha(accent_col, 0.22), 3.0))
        p.drawRoundedRect(QRectF(1.5, 1.5, W - 3.0, H - 3.0), radius, radius)

        # Background gradient: deep cyber translucent glass
        bg = QLinearGradient(0, 0, 0, H)
        bg.setColorAt(0.0, QColor(2, 14, 26, 242))
        bg.setColorAt(0.5, QColor(1, 8, 16, 246))
        bg.setColorAt(1.0, QColor(0, 4, 10, 250))
        p.setBrush(QBrush(bg))

        # Neon glowing border matching current state
        p.setPen(QPen(blend(accent, 0.75), 1.4))
        p.drawRoundedRect(pill_rect, radius, radius)

        # Left brand subtle backlight glow under logo
        glow = QRadialGradient(50, H / 2.0, 45)
        glow.setColorAt(0.0, with_alpha(accent_col, 0.16))
        glow.setColorAt(1.0, with_alpha(accent_col, 0.0))
        p.setBrush(QBrush(glow))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QPointF(50, H / 2.0), 45, 18)

        # Crisp inner top rim light reflection
        rim = QLinearGradient(W * 0.15, 2, W * 0.85, 2)
        rim.setColorAt(0.0, with_alpha(C.PRI, 0.0))
        rim.setColorAt(0.3, with_alpha(C.WHITE, 0.55))
        rim.setColorAt(0.7, with_alpha(C.WHITE, 0.55))
        rim.setColorAt(1.0, with_alpha(C.PRI, 0.0))
        p.setPen(QPen(QBrush(rim), 1.0))
        p.drawLine(QPointF(W * 0.18, 2.5), QPointF(W * 0.82, 2.5))

        p.end()

from modules.hotspot_monitor import HotspotDataMonitor
from modules.cursor_magnet import CursorMagnetEngine
from lyrics_view import LiveLyricsWidget
from popover_manager import LiquidPopoverWindow
from pathlib import Path
import json
from PyQt6.QtGui import QPixmap, QPolygonF
from PyQt6.QtCore import QPoint, QPointF
import struct
import wave
import random
import time
import threading
import re
import glob
import os
from PyQt6.QtCore import QFileSystemWatcher
import ctypes
import math
import signal
import sys
import subprocess
from PyQt6.QtCore import (
    QRect,
    QEasingCurve, QPropertyAnimation, QParallelAnimationGroup, QVariantAnimation, QRectF, Qt, QTimer, QEvent, pyqtProperty
)
from PyQt6.QtGui import QColor, QLinearGradient, QRadialGradient, QPainter, QPolygonF, QPainterPath, QAction, QCursor, QPen, QSurfaceFormat, QFont, QFontDatabase
from PyQt6.QtWidgets import (
    QInputDialog,
    QFrame,
    QPushButton,
    QGraphicsOpacityEffect,
    QApplication, QHBoxLayout, QStackedLayout, QLabel, QLineEdit, QMenu,
    QProgressBar, QPushButton, QSlider, QStackedWidget, QSystemTrayIcon,
    QVBoxLayout, QWidget, QStyle, QFileDialog, QListWidget, QListWidgetItem
)

from config_manager import IPCServer, load_config
from modules.ai_assistant import NotchAIAssistant
from modules.audio_visualizer import AudioVisualizer
from modules.media_mpris import MediaController
from modules.system_monitor import SystemMonitor
from modules.wifi_transfer import WiFiTransferManager
from modules.wifi_drop_ui import WiFiDropShelfWidget



class _CuteBlinkingEyesWidget(QWidget):
    """Sepasang mata chibi besar & lucu di kiri atas notch dengan kilau kawaii, blush pipi, dan kedipan alami."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(36, 22)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._blink_prog = 0.0   # 0.0 = terbuka penuh, 1.0 = tertutup penuh
        self._look_x = 0.0
        self._look_y = 0.0
        self._double_blink = False
        self._happy_blink = False
        self._anim_phase = "idle"
        self._elapsed_ms = 0

        self._tick_timer = QTimer(self)
        self._tick_timer.setInterval(16)
        self._tick_timer.timeout.connect(self._step_anim)

        self._schedule_timer = QTimer(self)
        self._schedule_timer.setSingleShot(True)
        self._schedule_timer.timeout.connect(self._start_blink)
        self._schedule_next()

    def setStyleSheet(self, css: str):
        pass

    def _schedule_next(self):
        delay = random.randint(2500, 4800)
        self._schedule_timer.start(delay)

    def _start_blink(self):
        self._double_blink = (random.random() < 0.30)
        self._happy_blink = (random.random() < 0.45)
        if random.random() < 0.55:
            self._look_x = random.choice([-1.1, -0.5, 0.0, 0.5, 1.1])
            self._look_y = random.choice([-0.4, 0.0, 0.4])
        self._anim_phase = "closing_1"
        self._elapsed_ms = 0
        if not self._tick_timer.isActive():
            self._tick_timer.start()

    def _step_anim(self):
        self._elapsed_ms += 16
        if self._anim_phase == "closing_1":
            t = min(1.0, self._elapsed_ms / 80.0)
            self._blink_prog = t * t
            if t >= 1.0:
                self._anim_phase = "opening_1"
                self._elapsed_ms = 0
        elif self._anim_phase == "opening_1":
            t = min(1.0, self._elapsed_ms / 105.0)
            self._blink_prog = 1.0 - (1.0 - (1.0 - t) ** 2)
            if t >= 1.0:
                if self._double_blink:
                    self._anim_phase = "pause_mid"
                    self._elapsed_ms = 0
                else:
                    self._finish_blink()
        elif self._anim_phase == "pause_mid":
            if self._elapsed_ms >= 75:
                self._anim_phase = "closing_2"
                self._elapsed_ms = 0
        elif self._anim_phase == "closing_2":
            t = min(1.0, self._elapsed_ms / 75.0)
            self._blink_prog = t * t
            if t >= 1.0:
                self._anim_phase = "opening_2"
                self._elapsed_ms = 0
        elif self._anim_phase == "opening_2":
            t = min(1.0, self._elapsed_ms / 105.0)
            self._blink_prog = 1.0 - (1.0 - (1.0 - t) ** 2)
            if t >= 1.0:
                self._finish_blink()
        self.update()

    def _finish_blink(self):
        self._blink_prog = 0.0
        self._anim_phase = "idle"
        self._tick_timer.stop()
        self._schedule_next()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w = float(self.width())
        h = float(self.height())
        cy = h * 0.48
        eye_spacing = 13.5
        centers = [w * 0.5 - eye_spacing * 0.5, w * 0.5 + eye_spacing * 0.5]

        openness = max(0.0, 1.0 - self._blink_prog)
        eye_w = 8.4
        max_eye_h = 10.6

        # Pipi merona pink pastel lembut di bawah mata
        p.setPen(Qt.PenStyle.NoPen)
        for cx in centers:
            blush_grad = QRadialGradient(cx, cy + 5.6, 4.2)
            blush_grad.setColorAt(0.0, QColor(255, 115, 175, 130))
            blush_grad.setColorAt(1.0, QColor(255, 115, 175, 0))
            p.setBrush(blush_grad)
            p.drawEllipse(QRectF(cx - 4.4, cy + 3.4, 8.8, 4.4))

        for cx in centers:
            ex = cx + self._look_x
            ey = cy + self._look_y
            if openness > 0.20:
                eh = max(2.0, max_eye_h * openness)
                eye_rect = QRectF(ex - eye_w * 0.5, ey - eh * 0.5, eye_w, eh)

                # Bingkai putih bola mata bulat menggemaskan
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(255, 255, 255, 248))
                p.drawRoundedRect(eye_rect, eye_w * 0.5, min(eye_w * 0.5, eh * 0.5))

                # Pupil besar glossy di dalam mata
                if openness > 0.42:
                    pw = eye_w * 0.66
                    ph = eh * 0.72
                    pupil_rect = QRectF(
                        ex - pw * 0.5 + self._look_x * 0.45,
                        ey - ph * 0.5 + self._look_y * 0.45,
                        pw,
                        ph,
                    )
                    p.setBrush(QColor(24, 20, 34, 245))
                    p.drawRoundedRect(pupil_rect, pw * 0.5, min(pw * 0.5, ph * 0.5))

                # Dua kilau kawaii (catchlight besar & kecil)
                if openness > 0.55:
                    p.setBrush(QColor(255, 255, 255, 252))
                    p.drawEllipse(
                        QPointF(ex - 1.15 + self._look_x * 0.4, ey - eh * 0.18 + self._look_y * 0.3),
                        1.55,
                        1.55,
                    )
                    p.drawEllipse(
                        QPointF(ex + 1.45 + self._look_x * 0.4, ey + eh * 0.16 + self._look_y * 0.3),
                        0.85,
                        0.85,
                    )
            else:
                # Kelopak mata tertutup lucu (^ ^ saat happy blink, atau lengkung lembut)
                pen = QPen(QColor(255, 255, 255, 245), 1.9)
                pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                p.setPen(pen)
                p.setBrush(Qt.BrushStyle.NoBrush)
                arc = QPainterPath()
                if self._happy_blink:
                    arc.moveTo(ex - eye_w * 0.48, ey + 1.2)
                    arc.quadTo(ex, ey - 2.6, ex + eye_w * 0.48, ey + 1.2)
                else:
                    arc.moveTo(ex - eye_w * 0.48, ey - 0.4)
                    arc.quadTo(ex, ey + 2.2, ex + eye_w * 0.48, ey - 0.4)
                p.drawPath(arc)


class _SmoothMarqueeClockLabel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._clock_text = ""
        self._media_text = ""
        self._pomodoro_text = ""
        self._offset_px = 0.0
        self._pause_ticks = 45
        self.setMinimumHeight(20)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(16)
        self._anim_timer.timeout.connect(self._step_scroll)
        self._anim_timer.start()

    def set_state(self, clock_str: str, media_str: str = "", pomodoro_str: str = ""):
        if media_str != self._media_text:
            self._offset_px = 0.0
            self._pause_ticks = 45
        self._clock_text = clock_str or ""
        self._media_text = media_str or ""
        self._pomodoro_text = pomodoro_str or ""
        self.update()

    def setStyleSheet(self, css: str):
        pass

    def setAlignment(self, align):
        pass

    def setWordWrap(self, wrap: bool):
        pass

    def setText(self, text: str):
        self._clock_text = text or ""
        self._media_text = ""
        self._pomodoro_text = ""
        self.update()

    def _step_scroll(self):
        if not self._media_text or self._pomodoro_text or not self.isVisible():
            return
        if self._pause_ticks > 0:
            self._pause_ticks -= 1
            return
        self._offset_px += 0.55
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        w = float(self.width())
        h = float(self.height())
        if w <= 10:
            return

        win = self.window()
        left_w = 18.0
        right_w = 56.0
        if win is not None:
            l_ind = getattr(win, "lbl_left_indicator", None)
            r_ind = getattr(win, "lbl_right_indicator", None)
            if l_ind is not None and l_ind.isVisible():
                left_w = float(max(l_ind.width(), l_ind.sizeHint().width())) + 10.0
            if r_ind is not None and r_ind.isVisible():
                right_w = float(max(r_ind.width(), r_ind.sizeHint().width())) + 12.0

        safe_x = left_w
        safe_w = max(16.0, w - left_w - right_w)

        f = QFont("Sans Serif", 9)
        f.setBold(True)
        p.setFont(f)
        fm = p.fontMetrics()

        if self._pomodoro_text:
            p.setPen(QColor(255, 255, 255, 245))
            p.drawText(QRectF(0, 0, w, h), Qt.AlignmentFlag.AlignCenter, self._pomodoro_text)
            return

        if not self._media_text:
            p.setPen(QColor(255, 255, 255, 245))
            p.drawText(QRectF(0, 0, w, h), Qt.AlignmentFlag.AlignCenter, self._clock_text)
            return

        clock_part = f"{self._clock_text} • " if self._clock_text else ""
        song_label = f"♪ {self._media_text}"
        clock_w = float(fm.horizontalAdvance(clock_part)) if clock_part else 0.0
        song_w = float(fm.horizontalAdvance(song_label))
        total_w = clock_w + song_w

        p.save()
        p.setClipRect(QRectF(safe_x, 0.0, safe_w, h))

        # Jika muat, pusatkan blok (Jam • ♪ Judul) persis di tengah
        if total_w <= safe_w:
            start_x = safe_x + (safe_w - total_w) / 2.0
            if clock_part:
                p.setPen(QColor(200, 205, 218, 220))
                p.drawText(QRectF(start_x, 0, clock_w + 2.0, h), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, clock_part)
            p.setPen(QColor(255, 255, 255, 248))
            p.drawText(QRectF(start_x + clock_w, 0, song_w + 4.0, h), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, song_label)
            p.restore()
            return

        # Jika kepanjangan, kunci Jam di kiri area & jalankan marquee judul tepat di sebelahnya
        marquee_x = safe_x + clock_w
        marquee_w = (safe_x + safe_w) - marquee_x
        if marquee_w <= 16.0:
            p.setPen(QColor(255, 255, 255, 245))
            p.drawText(QRectF(0, 0, w, h), Qt.AlignmentFlag.AlignCenter, self._clock_text)
            p.restore()
            return

        if clock_part:
            p.setPen(QColor(200, 205, 218, 220))
            p.drawText(QRectF(safe_x, 0, clock_w + 2.0, h), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, clock_part)

        p.setClipRect(QRectF(marquee_x, 0.0, marquee_w, h))
        p.setPen(QColor(255, 255, 255, 248))
        gap = 28.0
        cycle = song_w + gap
        if self._offset_px >= cycle:
            self._offset_px = 0.0
            self._pause_ticks = 45
        draw_x = marquee_x - self._offset_px
        p.drawText(QRectF(draw_x, 0, song_w + 10.0, h), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, song_label)
        p.drawText(QRectF(draw_x + cycle, 0, song_w + 10.0, h), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, song_label)
        p.restore()


def _win_read_battery():
    try:
        import psutil
        b = psutil.sensors_battery()
        if b:
            return int(b.percent), bool(b.power_plugged)
    except Exception:
        pass
    return 100, True

def _win_set_brightness(val: int):
    try:
        import screen_brightness_control as sbc
        sbc.set_brightness(max(5, min(100, int(val))))
    except Exception:
        pass

def _win_get_brightness() -> int:
    try:
        import screen_brightness_control as sbc
        vals = sbc.get_brightness()
        if isinstance(vals, list) and vals:
            return int(vals[0])
        if isinstance(vals, (int, float)):
            return int(vals)
    except Exception:
        pass
    return 80

class X11InputShaper:
    """Membatasi area tangkap klik X11 hanya pada kotak pil aktif agar area transparan di sekitarnya tembus klik."""
    def __init__(self):
        self.available = False
        if sys.platform == "win32":
            return
        try:
            self.libX11 = ctypes.cdll.LoadLibrary("libX11.so.6")
            self.libXext = ctypes.cdll.LoadLibrary("libXext.so.6")

            self.libX11.XOpenDisplay.argtypes = [ctypes.c_char_p]
            self.libX11.XOpenDisplay.restype = ctypes.c_void_p
            self.display = self.libX11.XOpenDisplay(None)

            if self.display:
                self.available = True
        except Exception:
            self.available = False

    def set_clickable_rect(self, win_id: int, x: int, y: int, w: int, h: int, extra_rects=None):
        if not self.available or not self.display:
            return
        try:
            class XRectangle(ctypes.Structure):
                _fields_ = [("x", ctypes.c_short), ("y", ctypes.c_short),
                            ("width", ctypes.c_ushort), ("height", ctypes.c_ushort)]

            rects = [(int(x), int(y), int(w), int(h))]
            if extra_rects:
                for rx, ry, rw, rh in extra_rects:
                    if rw > 0 and rh > 0:
                        rects.append((int(rx), int(ry), int(rw), int(rh)))

            arr_type = XRectangle * len(rects)
            arr = arr_type(*[XRectangle(rx, ry, rw, rh) for rx, ry, rw, rh in rects])

            # ShapeInput = 2, ShapeSet = 0, Unsorted = 0
            self.libXext.XShapeCombineRectangles(
                ctypes.c_void_p(self.display),
                ctypes.c_ulong(win_id),
                ctypes.c_int(2),
                ctypes.c_int(0),
                ctypes.c_int(0),
                arr,
                ctypes.c_int(len(rects)),
                ctypes.c_int(0),
                ctypes.c_int(0)
            )
            self.libX11.XFlush(ctypes.c_void_p(self.display))
        except Exception as e:
            print('VIS_ERR:', repr(e), flush=True)


class _WaterdropIndicator(QWidget):
    def __init__(self, count: int = 5, parent=None):
        super().__init__(parent)
        self._count = count
        self._pos = 0.0
        self.setFixedSize(count * 16 + 12, 14)
        self.setStyleSheet("background: transparent;")
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(480)
        self._anim.setEasingCurve(QEasingCurve.Type.OutBack)
        self._anim.valueChanged.connect(self._on_val)

    def _on_val(self, val):
        self._pos = float(val)
        self.update()

    def set_index(self, idx: int):
        self._anim.stop()
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(float(idx))
        self._anim.start()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        cy = self.height() / 2.0
        spacing = 16.0
        start_x = (self.width() - (self._count - 1) * spacing) / 2.0

        p.setPen(Qt.PenStyle.NoPen)
        for i in range(self._count):
            cx = start_x + i * spacing
            p.setBrush(QColor(255, 255, 255, 45))
            p.drawEllipse(QPointF(cx, cy), 2.6, 2.6)

        frac = abs(self._pos - round(self._pos))
        stretch = min(frac * 2.0, 1.0) * 9.0
        active_x = start_x + self._pos * spacing
        drop_w = 13.0 + stretch
        drop_h = 6.2 - (stretch * 0.16)

        p.setBrush(QColor(255, 77, 141, 70))
        p.drawRoundedRect(
            QRectF(active_x - drop_w / 2.0 - 2.0, cy - drop_h / 2.0 - 1.5, drop_w + 4.0, drop_h + 3.0),
            (drop_h + 3.0) / 2.0,
            (drop_h + 3.0) / 2.0,
        )

        p.setBrush(QColor(255, 77, 141, 240))
        p.drawRoundedRect(
            QRectF(active_x - drop_w / 2.0, cy - drop_h / 2.0, drop_w, drop_h),
            drop_h / 2.0,
            drop_h / 2.0,
        )

        p.setBrush(QColor(255, 255, 255, 160))
        p.drawEllipse(QPointF(active_x - drop_w * 0.18, cy - drop_h * 0.18), 1.4, 0.9)


class FloatingMascotBubble(QWidget):
    """Gelembung percakapan mandiri yang mengambang bebas di bawah maskot tanpa terpotong X11 shape mask."""
    def __init__(self):
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.ToolTip
            | Qt.WindowType.WindowTransparentForInput,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self._msg = ""
        self._until = 0.0
        self._acc = QColor("#FF7EB6")
        self._sec = QColor("#C084FC")
        self._bg = QColor("#120710")
        self._tip_offset_x = 60.0

    def show_bubble(self, msg: str, duration: float, acc: QColor, sec: QColor, bg: QColor):
        self._msg = msg.strip()
        self._until = time.monotonic() + duration
        self._acc = acc
        self._sec = sec
        self._bg = bg
        if not self._msg:
            self.hide()
            return
        self._recalc_size()
        self.show()
        self.raise_()
        self.update()

    def _recalc_size(self):
        f = QFont("SF Pro Display", 9)
        f.setWeight(QFont.Weight.Bold)
        self.setFont(f)
        fm = self.fontMetrics()
        max_inner_w = 340
        raw_w = fm.horizontalAdvance(self._msg)
        if raw_w <= max_inner_w:
            inner_w = max(130, raw_w + 14)
            inner_h = fm.height() + 4
        else:
            bound = fm.boundingRect(
                QRect(0, 0, max_inner_w, 160),
                Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                self._msg,
            )
            inner_w = max(180, bound.width() + 16)
            inner_h = bound.height() + 6
        w = int(inner_w + 28)
        h = int(max(34, inner_h + 20))
        self.resize(w, h)

    def sync_position(self, global_cx: float, global_top_y: float, screen_w: int):
        if not self.isVisible():
            return
        if time.monotonic() >= self._until:
            self._msg = ""
            self.hide()
            return
        w = self.width()
        gx = int(max(10.0, min(float(screen_w - w - 10), global_cx - (w * 0.5))))
        gy = int(global_top_y)
        self._tip_offset_x = max(18.0, min(float(w - 18), global_cx - gx))
        if self.x() != gx or self.y() != gy:
            self.move(gx, gy)
        self.update()
    def paintEvent(self, event):
        if not self._msg:
            return
        rem = self._until - time.monotonic()
        if rem <= 0:
            self.hide()
            return
        fade = min(1.0, max(0.15, rem / 0.45))

        painter = QPainter(self)
        painter.setRenderHints(
            QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing,
            True,
        )
        w, h = float(self.width()), float(self.height())
        b_rect = QRectF(1.0, 7.0, w - 2.0, h - 8.0)

        fill_c = QColor(14, 10, 18, int(248 * fade))
        grad = QLinearGradient(b_rect.left(), b_rect.top(), b_rect.right(), b_rect.bottom())
        grad.setColorAt(0.0, QColor(self._acc.red(), self._acc.green(), self._acc.blue(), int(250 * fade)))
        grad.setColorAt(1.0, QColor(self._sec.red(), self._sec.green(), self._sec.blue(), int(250 * fade)))

        path = QPainterPath()
        path.addRoundedRect(b_rect, 15.0, 15.0)

        tx = self._tip_offset_x
        tail = QPainterPath()
        tail.moveTo(tx - 6.0, 8.0)
        tail.lineTo(tx, 1.0)
        tail.lineTo(tx + 6.0, 8.0)
        tail.closeSubpath()
        combined = path.united(tail)

        painter.fillPath(combined, fill_c)
        painter.setPen(QPen(grad, 1.6))
        painter.drawPath(combined)

        f = QFont("SF Pro Display", 9)
        f.setWeight(QFont.Weight.Bold)
        painter.setFont(f)
        painter.setPen(QColor(255, 255, 255, int(255 * fade)))
        painter.drawText(
            b_rect.adjusted(12, 4, -12, -4),
            Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
            self._msg,
        )
        painter.end()




def _paint_3d_mascot_model(
    painter: QPainter,
    char_type: str,
    acc_col: QColor,
    sec_col: QColor,
    bg_col: QColor,
    now: float,
    is_blinking: bool,
    is_happy: bool,
    is_petted: bool,
    look_dx: float = 0.0,
    look_dy: float = 0.0,
    acc_mode: str = "auto",
    hand_acc_mode: str = "auto",
):
    """Render maskot gaya figurin 3D vinyl/clay dengan radial volumetric shading, rim light & parallax."""
    lx = max(-1.0, min(1.0, look_dx))
    ly = max(-1.0, min(1.0, look_dy))

    def _sphere_grad(rect: QRectF, base_c: QColor, hi_c: QColor = None, sh_c: QColor = None) -> QRadialGradient:
        hi = hi_c if hi_c is not None else base_c.lighter(132)
        sh = sh_c if sh_c is not None else base_c.darker(142)
        fx = rect.center().x() - rect.width() * 0.18 + lx * 2.2
        fy = rect.center().y() - rect.height() * 0.22 + ly * 2.2
        g = QRadialGradient(rect.center(), max(rect.width(), rect.height()) * 0.58, QPointF(fx, fy))
        g.setColorAt(0.0, hi)
        g.setColorAt(0.58, base_c)
        g.setColorAt(1.0, sh)
        return g

    def _draw_3d_eyes(ex_l: float, ey_l: float, ex_r: float, ey_r: float, iris_col: QColor):
        px = lx * 2.1
        py = ly * 1.6
        for ex, ey in ((ex_l + px, ey_l + py), (ex_r + px, ey_r + py)):
            if is_blinking:
                painter.setPen(QPen(iris_col.darker(135), 1.9, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                painter.drawLine(QPointF(ex - 2.6, ey), QPointF(ex + 2.6, ey))
            elif is_happy or is_petted:
                painter.setPen(QPen(iris_col.darker(135), 1.9, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                arc = QPainterPath()
                arc.moveTo(ex - 2.6, ey + 0.8)
                arc.quadTo(ex, ey - 2.6, ex + 2.6, ey + 0.8)
                painter.drawPath(arc)
            else:
                # Socket bayangan kelopak 3D
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(0, 0, 0, 45))
                painter.drawEllipse(QRectF(ex - 2.9, ey - 3.1, 5.8, 6.4))
                # Bola mata 3D glossy
                erect = QRectF(ex - 2.5, ey - 2.8, 5.0, 5.6)
                eg = QRadialGradient(erect.center(), 3.2, QPointF(ex - 0.8, ey - 1.0))
                eg.setColorAt(0.0, iris_col.lighter(135))
                eg.setColorAt(0.65, iris_col.darker(120))
                eg.setColorAt(1.0, QColor("#111827"))
                painter.setBrush(eg)
                painter.drawEllipse(erect)
                # Double glossy catchlight
                painter.setBrush(QColor(255, 255, 255, 240))
                painter.drawEllipse(QRectF(ex - 1.4, ey - 1.9, 1.8, 1.8))
                painter.setBrush(QColor(255, 255, 255, 165))
                painter.drawEllipse(QRectF(ex + 0.4, ey + 0.4, 1.0, 1.0))

    # 3D Soft Ground / Contact Shadow
    painter.setPen(Qt.PenStyle.NoPen)
    sh_g = QRadialGradient(QPointF(0.0, 12.2), 14.5)
    sh_g.setColorAt(0.0, QColor(0, 0, 0, 95))
    sh_g.setColorAt(1.0, QColor(0, 0, 0, 0))
    painter.setBrush(sh_g)
    painter.drawEllipse(QRectF(-13.5, 9.2, 27.0, 5.8))

    if char_type == "shiba":
        fur_orange = QColor("#F59E42")
        fur_cream = QColor("#FFF7ED")
        ear_inner = QColor("#FDBA74")
        # Telinga 3D dengan parallax belakang
        for side in (-1.0, 1.0):
            ear_shift = -lx * 1.6
            ear = QPainterPath()
            ear.moveTo(side * 5.6 + ear_shift, -6.5)
            ear.lineTo(side * 14.2 + ear_shift, -17.8)
            ear.lineTo(side * 15.2 + ear_shift, -3.0)
            ear.closeSubpath()
            painter.setPen(QPen(fur_orange.darker(135), 1.0))
            painter.setBrush(_sphere_grad(QRectF(side * 10 - 5 + ear_shift, -18, 11, 15), fur_orange))
            painter.drawPath(ear)
            inner = QPainterPath()
            inner.moveTo(side * 7.4 + ear_shift, -7.2)
            inner.lineTo(side * 12.6 + ear_shift, -14.4)
            inner.lineTo(side * 13.2 + ear_shift, -4.6)
            inner.closeSubpath()
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(ear_inner)
            painter.drawPath(inner)

        # Kepala 3D bulat tebal
        hrect = QRectF(-14.8, -10.8, 29.6, 21.8)
        painter.setPen(QPen(fur_orange.darker(130), 1.05))
        painter.setBrush(_sphere_grad(hrect, fur_orange, QColor("#FCD34D"), QColor("#C2410C")))
        painter.drawEllipse(hrect)

        # Moncong & pipi chubby 3D
        mrect = QRectF(-12.5 + lx * 1.8, -1.2 + ly * 1.2, 25.0, 11.8)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(_sphere_grad(mrect, fur_cream, QColor("#FFFFFF"), QColor("#FED7AA")))
        painter.drawEllipse(mrect)

        # Alis urajiro 3D
        painter.setBrush(fur_cream)
        painter.drawEllipse(QRectF(-7.8 + lx * 2.0, -6.6 + ly * 1.5, 3.6, 2.4))
        painter.drawEllipse(QRectF(4.2 + lx * 2.0, -6.6 + ly * 1.5, 3.6, 2.4))

        # Hidung 3D mengilap
        nrect = QRectF(-2.2 + lx * 2.6, 0.4 + ly * 1.8, 4.4, 3.0)
        painter.setBrush(_sphere_grad(nrect, QColor("#292524"), QColor("#78716C"), QColor("#0C0A09")))
        painter.drawEllipse(nrect)
        _draw_3d_eyes(-5.4, -2.1, 5.4, -2.1, QColor("#292524"))

    elif char_type == "nailong":
        dragon_yellow = QColor("#FACC15")
        belly_cream = QColor("#FEF3C7")
        horn_cream = QColor("#FDE68A")
        outline_col = QColor("#B45309")
        for side in (-1.0, 1.0):
            es = -lx * 1.4
            horn = QPainterPath()
            horn.moveTo(side * 4.2 + es, -8.5)
            horn.quadTo(side * 8.4 + es, -17.5, side * 11.2 + es, -7.4)
            horn.closeSubpath()
            painter.setPen(QPen(outline_col, 1.0))
            painter.setBrush(_sphere_grad(QRectF(side * 7.5 - 4 + es, -17.5, 8, 10), horn_cream, QColor("#FFFFFF"), QColor("#F59E0B")))
            painter.drawPath(horn)

        hrect = QRectF(-14.8, -10.8, 29.6, 21.8)
        painter.setPen(QPen(outline_col, 1.05))
        painter.setBrush(_sphere_grad(hrect, dragon_yellow, QColor("#FEF08A"), QColor("#CA8A04")))
        painter.drawEllipse(hrect)

        mrect = QRectF(-11.2 + lx * 1.9, -1.2 + ly * 1.3, 22.4, 11.6)
        painter.setPen(QPen(QColor("#EAB308"), 0.8))
        painter.setBrush(_sphere_grad(mrect, belly_cream, QColor("#FFFFFF"), QColor("#FDE68A")))
        painter.drawEllipse(mrect)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#92400E"))
        painter.drawEllipse(QRectF(-3.1 + lx * 2.5, 0.5 + ly * 1.7, 2.0, 2.4))
        painter.drawEllipse(QRectF(1.1 + lx * 2.5, 0.5 + ly * 1.7, 2.0, 2.4))
        _draw_3d_eyes(-5.4, -2.2, 5.4, -2.2, QColor("#78350F"))

    elif char_type == "bunny":
        fur_col = QColor("#FFF5F9")
        ear_pink = QColor("#FF8EC7")
        for side in (-1.0, 1.0):
            es = -lx * 1.6
            painter.save()
            painter.translate(side * 5.8 + es, -9.5)
            painter.rotate(side * 5.0 + lx * 4.0)
            er = QRectF(-3.6, -13.8, 7.2, 15.4)
            painter.setPen(QPen(acc_col.darker(115), 1.0))
            painter.setBrush(_sphere_grad(er, fur_col, QColor("#FFFFFF"), QColor("#FBCFE8")))
            painter.drawEllipse(er)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(ear_pink)
            painter.drawEllipse(QRectF(-1.9, -11.6, 3.8, 11.2))
            painter.restore()

        hrect = QRectF(-14.5, -10.5, 29.0, 21.0)
        painter.setPen(QPen(acc_col.darker(115), 1.05))
        painter.setBrush(_sphere_grad(hrect, fur_col, QColor("#FFFFFF"), QColor("#F9A8D4")))
        painter.drawEllipse(hrect)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(ear_pink)
        painter.drawEllipse(QRectF(-1.8 + lx * 2.5, 0.6 + ly * 1.7, 3.6, 2.4))
        _draw_3d_eyes(-5.2, -1.9, 5.2, -1.9, acc_col)

    elif char_type == "ghost":
        body = QPainterPath()
        body.moveTo(-13.8, 8.6)
        body.lineTo(-13.8, -1.0)
        body.arcTo(QRectF(-13.8, -12.6, 27.6, 23.2), 180.0, -180.0)
        body.lineTo(13.8, 8.6)
        body.quadTo(9.2, 12.0, 4.6, 8.6)
        body.quadTo(0.0, 12.0, -4.6, 8.6)
        body.quadTo(-9.2, 12.0, -13.8, 8.6)
        body.closeSubpath()
        painter.setPen(QPen(sec_col, 1.1))
        painter.setBrush(_sphere_grad(QRectF(-14, -12.6, 28, 24), QColor("#F5F3FF"), QColor("#FFFFFF"), QColor("#C4B5FD")))
        painter.drawPath(body)
        _draw_3d_eyes(-5.0, -2.0, 5.0, -2.0, sec_col)

    elif char_type == "jaehyun":
        # --- 🧑‍🎤 JAEHYUN CHIBI 3D FIGURINE ---
        skin_base = QColor("#FFE4D6")
        skin_hi = QColor("#FFF5F0")
        skin_sh = QColor("#F5C2A8")
        hair_dark = QColor("#1F1D2B")
        hair_hi = QColor("#4B4766")
        hair_sh = QColor("#0F0E17")

        # Rambut belakang bervolume 3D
        back_hair = QRectF(-15.6, -13.2, 31.2, 23.0)
        painter.setPen(QPen(hair_sh, 1.05))
        painter.setBrush(_sphere_grad(back_hair, hair_dark, hair_hi, hair_sh))
        painter.drawEllipse(back_hair)

        # Telinga kecil di samping
        for side in (-1.0, 1.0):
            es = -lx * 1.4
            painter.setPen(QPen(skin_sh, 0.9))
            painter.setBrush(skin_base)
            painter.drawEllipse(QRectF(side * 13.2 - 2.3 + es, -2.5, 4.6, 5.4))

        # Kepala chibi chubby 3D
        hrect = QRectF(-13.8, -9.8, 27.6, 20.4)
        painter.setPen(QPen(skin_sh, 1.0))
        painter.setBrush(_sphere_grad(hrect, skin_base, skin_hi, skin_sh))
        painter.drawEllipse(hrect)

        # Poni Comma-Hair khas idol Korea (mengikuti parallax kepala)
        hx_off = lx * 1.6
        hy_off = ly * 1.1
        bangs = QPainterPath()
        bangs.moveTo(-14.6 + hx_off, -2.2 + hy_off)
        bangs.cubicTo(-15.2 + hx_off, -13.8 + hy_off, 15.2 + hx_off, -13.8 + hy_off, 14.6 + hx_off, -2.0 + hy_off)
        bangs.quadTo(10.8 + hx_off, -7.8 + hy_off, 6.2 + hx_off, -3.4 + hy_off)
        bangs.quadTo(2.4 + hx_off, -7.2 + hy_off, -1.2 + hx_off, -2.8 + hy_off)
        bangs.quadTo(-5.4 + hx_off, -7.6 + hy_off, -9.8 + hx_off, -3.2 + hy_off)
        bangs.quadTo(-12.5 + hx_off, -6.4 + hy_off, -14.6 + hx_off, -2.2 + hy_off)
        bangs.closeSubpath()
        painter.setPen(QPen(hair_sh, 1.0))
        painter.setBrush(_sphere_grad(QRectF(-15 + hx_off, -14 + hy_off, 30, 12), hair_dark, hair_hi, hair_sh))
        painter.drawPath(bangs)

        # Mata 3D ekspresif
        _draw_3d_eyes(-5.2, -1.4, 5.2, -1.4, QColor("#2B211E"))

        # Lesung pipi manis (dimples) khas Jaehyun
        px = lx * 2.2
        py = ly * 1.6
        painter.setPen(QPen(QColor("#E08A92"), 1.15, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawPoint(QPointF(-6.2 + px, 3.2 + py))
        painter.drawPoint(QPointF(6.2 + px, 3.2 + py))

        # Senyum chibi mungil
        painter.setPen(QPen(QColor("#D9777F"), 1.35, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        smile = QPainterPath()
        smile.moveTo(-2.2 + px, 3.6 + py)
        smile.quadTo(px, 5.3 + py, 2.2 + px, 3.6 + py)
        painter.drawPath(smile)

    elif char_type == "bot":
        es = -lx * 1.2
        painter.setPen(QPen(acc_col, 1.6))
        painter.drawLine(QPointF(es, -10.5), QPointF(es, -16.2))
        orb_r = QRectF(-2.8 + es, -19.2, 5.6, 5.6)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(_sphere_grad(orb_r, sec_col, QColor("#FFFFFF"), sec_col.darker(150)))
        painter.drawEllipse(orb_r)

        hrect = QRectF(-14.8, -11.0, 29.6, 20.0)
        painter.setPen(QPen(acc_col, 1.15))
        painter.setBrush(_sphere_grad(hrect, bg_col.lighter(135), acc_col.lighter(140), QColor("#05050A")))
        painter.drawRoundedRect(hrect, 7.2, 7.2)
        # Visor kaca 3D
        vrect = QRectF(-11.8 + lx * 1.4, -7.8 + ly * 1.0, 23.6, 13.2)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(10, 14, 26, 220))
        painter.drawRoundedRect(vrect, 5.0, 5.0)
        _draw_3d_eyes(-5.2, -1.8, 5.2, -1.8, acc_col)

    else:  # Cat Mochi 3D
        fur_col = QColor("#FFF7FB")
        ear_pink = QColor("#FF9ECD")
        for side in (-1.0, 1.0):
            es = -lx * 1.5
            ear = QPainterPath()
            ear.moveTo(side * 5.0 + es, -7.0)
            ear.lineTo(side * 13.6 + es, -18.2)
            ear.lineTo(side * 14.6 + es, -3.8)
            ear.closeSubpath()
            painter.setPen(QPen(acc_col.darker(115), 1.0))
            painter.setBrush(_sphere_grad(QRectF(side * 9.5 - 5 + es, -18.2, 11, 15), fur_col, QColor("#FFFFFF"), QColor("#FBCFE8")))
            painter.drawPath(ear)
            inner = QPainterPath()
            inner.moveTo(side * 6.8 + es, -7.6)
            inner.lineTo(side * 12.0 + es, -14.8)
            inner.lineTo(side * 12.6 + es, -5.4)
            inner.closeSubpath()
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(ear_pink)
            painter.drawPath(inner)

        hrect = QRectF(-14.6, -10.6, 29.2, 21.2)
        painter.setPen(QPen(acc_col.darker(115), 1.05))
        painter.setBrush(_sphere_grad(hrect, fur_col, QColor("#FFFFFF"), QColor("#F9A8D4")))
        painter.drawEllipse(hrect)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(ear_pink)
        painter.drawEllipse(QRectF(-1.9 + lx * 2.5, 0.5 + ly * 1.7, 3.8, 2.5))
        _draw_3d_eyes(-5.4, -2.0, 5.4, -2.0, acc_col)

    # 3D Soft Blush & Rim Gloss Highlight
    painter.setPen(Qt.PenStyle.NoPen)
    blush_g_l = QRadialGradient(QPointF(-9.2 + lx * 2.2, 1.6 + ly * 1.5), 3.6)
    blush_g_l.setColorAt(0.0, QColor(255, 95, 155, 175))
    blush_g_l.setColorAt(1.0, QColor(255, 95, 155, 0))
    painter.setBrush(blush_g_l)
    painter.drawEllipse(QRectF(-12.6 + lx * 2.2, -0.6 + ly * 1.5, 6.8, 4.4))

    blush_g_r = QRadialGradient(QPointF(9.2 + lx * 2.2, 1.6 + ly * 1.5), 3.6)
    blush_g_r.setColorAt(0.0, QColor(255, 95, 155, 175))
    blush_g_r.setColorAt(1.0, QColor(255, 95, 155, 0))
    painter.setBrush(blush_g_r)
    painter.drawEllipse(QRectF(5.8 + lx * 2.2, -0.6 + ly * 1.5, 6.8, 4.4))

    # Top-left 3D vinyl specular shine
    shine_g = QRadialGradient(QPointF(-5.5 + lx * 1.2, -6.5 + ly * 1.0), 5.2)
    shine_g.setColorAt(0.0, QColor(255, 255, 255, 130))
    shine_g.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setBrush(shine_g)
    painter.drawEllipse(QRectF(-10.2 + lx * 1.2, -9.6 + ly * 1.0, 9.4, 5.8))

    # --- RENDER AKSESORI KEPALA 3D VOLUMETRIK ---
    resolved_acc = str(acc_mode or "auto").strip().lower()
    if resolved_acc == "auto":
        auto_map = {
            "cat": "bow",
            "shiba": "sprout",
            "bunny": "bow",
            "ghost": "crown",
            "nailong": "sprout",
            "jaehyun": "none",
            "bot": "none",
        }
        resolved_acc = auto_map.get(char_type, "crown")

    if resolved_acc and resolved_acc != "none":
        ax = lx * 2.0
        ay = -10.8 + ly * 1.4
        if char_type == "bot":
            ay -= 4.2  # Geser sedikit ke atas antena bot

        painter.save()
        painter.translate(ax, ay)

        if resolved_acc == "crown":
            # 👑 Mahkota Mini Emas 3D dengan permata rubi
            gold_grad = QRadialGradient(QPointF(-2.0, -5.5), 11.0)
            gold_grad.setColorAt(0.0, QColor("#FEF08A"))
            gold_grad.setColorAt(0.55, QColor("#F59E0B"))
            gold_grad.setColorAt(1.0, QColor("#B45309"))
            crown = QPainterPath()
            crown.moveTo(-6.2, 0.5)
            crown.lineTo(-7.4, -6.5)
            crown.lineTo(-3.2, -3.2)
            crown.lineTo(0.0, -8.2)
            crown.lineTo(3.2, -3.2)
            crown.lineTo(7.4, -6.5)
            crown.lineTo(6.2, 0.5)
            crown.closeSubpath()
            painter.setPen(QPen(QColor("#92400E"), 1.0))
            painter.setBrush(gold_grad)
            painter.drawPath(crown)
            # Permata 3D di tengah mahkota
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#FB7185"))
            painter.drawEllipse(QRectF(-1.5, -3.4, 3.0, 3.0))
            painter.setBrush(QColor(255, 255, 255, 220))
            painter.drawEllipse(QRectF(-0.9, -2.9, 1.1, 1.1))

        elif resolved_acc == "bow":
            # 🎀 Pita Kawaii 3D Volumetrik
            bow_col = QColor("#FF5CA8")
            bow_hi = QColor("#FBCFE8")
            bow_sh = QColor("#BE185D")
            painter.save()
            painter.translate(4.8, 1.2)
            painter.rotate(18.0)
            for side in (-1.0, 1.0):
                wing = QPainterPath()
                wing.moveTo(0.0, 0.0)
                wing.cubicTo(side * 3.5, -5.2, side * 9.2, -4.4, side * 8.4, 0.4)
                wing.cubicTo(side * 7.8, 4.6, side * 3.2, 4.4, 0.0, 0.0)
                wing.closeSubpath()
                bg = QRadialGradient(QPointF(side * 4.2, -1.2), 7.5)
                bg.setColorAt(0.0, bow_hi)
                bg.setColorAt(0.5, bow_col)
                bg.setColorAt(1.0, bow_sh)
                painter.setPen(QPen(bow_sh, 0.9))
                painter.setBrush(bg)
                painter.drawPath(wing)
            # Simpul tengah pita 3D
            knot_r = QRectF(-2.3, -2.3, 4.6, 4.6)
            kg = QRadialGradient(QPointF(-0.6, -0.8), 3.2)
            kg.setColorAt(0.0, bow_hi)
            kg.setColorAt(0.6, bow_col)
            kg.setColorAt(1.0, bow_sh)
            painter.setBrush(kg)
            painter.drawEllipse(knot_r)
            painter.restore()

        elif resolved_acc == "sprout":
            # 🌱 Tunas Daun Imut 3D
            stem_col = QColor("#15803D")
            leaf_col = QColor("#4ADE80")
            leaf_hi = QColor("#DCFCE7")
            painter.setPen(QPen(stem_col, 1.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            stem = QPainterPath()
            stem.moveTo(0.0, 1.0)
            stem.quadTo(0.5, -4.5, 0.0, -7.2)
            painter.drawPath(stem)
            for side, ang in ((-1.0, -28.0), (1.0, 28.0)):
                painter.save()
                painter.translate(0.0, -6.5)
                painter.rotate(ang)
                leaf = QPainterPath()
                leaf.moveTo(0.0, 0.0)
                leaf.quadTo(side * 4.5, -4.2, side * 8.8, -0.6)
                leaf.quadTo(side * 4.5, 3.0, 0.0, 0.0)
                leaf.closeSubpath()
                lg = QRadialGradient(QPointF(side * 3.8, -1.2), 6.5)
                lg.setColorAt(0.0, leaf_hi)
                lg.setColorAt(0.55, leaf_col)
                lg.setColorAt(1.0, stem_col)
                painter.setPen(QPen(stem_col, 0.85))
                painter.setBrush(lg)
                painter.drawPath(leaf)
                painter.restore()

        painter.restore()


    # --- TANGAN CHIBI 3D & AKSESORI TANGAN (KHUSUS KARAKTER MANUSIA) ---
    human_chars = {"jaehyun"}
    if char_type in human_chars:
        resolved_hand = str(hand_acc_mode or "auto").strip().lower()
        if resolved_hand == "auto":
            resolved_hand = "nct"

        skin_base = QColor("#FFE4D6")
        skin_hi = QColor("#FFF5F0")
        skin_sh = QColor("#F5C2A8")

        # Animasi ayunan tangan saat idle vs melambai senang/dielus
        wave_boost = 1.0 if (is_happy or is_petted) else 0.0
        idle_sway = math.sin(now * 3.2) * 1.1
        wave_osc = math.sin(now * 10.5) * 3.4 * wave_boost

        # Posisi tangan kiri (sisi kiri viewer) & tangan kanan (sisi kanan viewer)
        lh_x = -12.6 + lx * 1.3
        lh_y = 8.4 + ly * 0.9 + idle_sway
        rh_x = 12.6 + lx * 1.3
        rh_y = 8.4 + ly * 0.9 - idle_sway - (2.6 * wave_boost) + wave_osc

        # Gambar tangan kiri 3D
        painter.save()
        painter.translate(lh_x, lh_y)
        lh_rect = QRectF(-3.3, -3.1, 6.6, 6.2)
        painter.setPen(QPen(skin_sh, 0.95))
        painter.setBrush(_sphere_grad(lh_rect, skin_base, skin_hi, skin_sh))
        painter.drawEllipse(lh_rect)
        painter.restore()

        # Gambar tangan kanan 3D + Aksesori Tangan yang digenggam
        painter.save()
        painter.translate(rh_x, rh_y)
        if wave_boost > 0.0:
            painter.rotate(-16.0 + math.sin(now * 10.5) * 14.0)
        else:
            painter.rotate(8.0 + math.sin(now * 2.8) * 5.0)

        # Render aksesori yang dipegang tangan terlebih dahulu (gagang berada di genggaman)
        if resolved_hand == "nct":
            # 💚 Lightstick NCT (Meumwonbong) dipegang tangan
            nct_neon = QColor("#A3E635")
            nct_hi = QColor("#ECFCCB")
            nct_sh = QColor("#4D7C0F")

            # Aura glow hijau neon
            glow_g = QRadialGradient(QPointF(1.2, -11.5), 10.0)
            glow_g.setColorAt(0.0, QColor(163, 230, 53, 155))
            glow_g.setColorAt(1.0, QColor(163, 230, 53, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(glow_g)
            painter.drawEllipse(QRectF(-8.2, -20.8, 18.8, 18.8))

            # Gagang putih mutiara 3D
            handle_g = QRadialGradient(QPointF(-0.4, -4.0), 6.0)
            handle_g.setColorAt(0.0, QColor("#FFFFFF"))
            handle_g.setColorAt(1.0, QColor("#CBD5E1"))
            painter.setPen(QPen(QColor("#94A3B8"), 0.85))
            painter.setBrush(handle_g)
            painter.drawRoundedRect(QRectF(-1.4, -8.2, 2.9, 9.6), 1.3, 1.3)

            # Kepala kubus 3D Meumwonbong
            cube_rect = QRectF(-4.8, -16.4, 9.6, 8.6)
            cg = QRadialGradient(QPointF(-1.8, -13.8), 8.2)
            cg.setColorAt(0.0, nct_hi)
            cg.setColorAt(0.55, nct_neon)
            cg.setColorAt(1.0, nct_sh)
            painter.setPen(QPen(nct_sh, 0.95))
            painter.setBrush(cg)
            painter.drawRoundedRect(cube_rect, 1.8, 1.8)

            # Tutup atas kubus 3D
            top_cap = QPainterPath()
            top_cap.moveTo(-4.4, -16.2)
            top_cap.lineTo(-2.5, -18.0)
            top_cap.lineTo(6.0, -18.0)
            top_cap.lineTo(4.6, -16.2)
            top_cap.closeSubpath()
            painter.setBrush(nct_hi)
            painter.drawPath(top_cap)

            f_nct = painter.font()
            f_nct.setPointSize(5)
            f_nct.setBold(True)
            painter.setFont(f_nct)
            painter.setPen(QColor("#1A2E05"))
            painter.drawText(cube_rect, Qt.AlignmentFlag.AlignCenter, "NCT")

        elif resolved_hand == "mic":
            # 🎤 Mic Idol Blink 3D
            painter.setPen(QPen(QColor("#334155"), 0.9))
            painter.setBrush(QColor("#1E293B"))
            painter.drawRoundedRect(QRectF(-1.3, -8.5, 2.6, 9.5), 1.1, 1.1)
            mic_head = QRectF(-3.2, -13.6, 6.4, 6.2)
            mg = QRadialGradient(QPointF(-1.0, -11.6), 4.8)
            mg.setColorAt(0.0, QColor("#F8FAFC"))
            mg.setColorAt(0.55, QColor("#94A3B8"))
            mg.setColorAt(1.0, QColor("#475569"))
            painter.setBrush(mg)
            painter.drawEllipse(mic_head)

        elif resolved_hand == "coffee":
            # ☕ Iced Americano Cup 3D khas Jaehyun
            cup = QPainterPath()
            cup.moveTo(-3.2, -9.2)
            cup.lineTo(3.2, -9.2)
            cup.lineTo(2.4, -1.6)
            cup.lineTo(-2.4, -1.6)
            cup.closeSubpath()
            painter.setPen(QPen(QColor("#78350F"), 0.85))
            painter.setBrush(QColor("#92400E"))
            painter.drawPath(cup)
            # Tutup & sedotan
            painter.setBrush(QColor(255, 255, 255, 220))
            painter.drawRoundedRect(QRectF(-3.6, -10.4, 7.2, 1.5), 0.7, 0.7)
            painter.setPen(QPen(QColor("#10B981"), 1.2))
            painter.drawLine(QPointF(0.6, -10.4), QPointF(1.6, -13.6))

        # Telapak tangan kanan 3D menggenggam di depan gagang
        rh_rect = QRectF(-3.4, -3.2, 6.8, 6.4)
        painter.setPen(QPen(skin_sh, 0.95))
        painter.setBrush(_sphere_grad(rh_rect, skin_base, skin_hi, skin_sh))
        painter.drawEllipse(rh_rect)
        painter.restore()


class FloatingDesktopPet(QWidget):
    """Maskot interaktif yang bisa turun dari Notch untuk mengejar mouse, mengintip di pojok layar, dan dielus."""

    def __init__(self, notch_ref):
        super().__init__(None)
        self.notch = notch_ref
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.NoDropShadowWindowHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)

        self.active = False
        self.mode = "idle"  # cursor_chase | bottom_roam | edge_peek | returning
        self.pos_x = 400.0
        self.pos_y = 60.0
        self.target_x = 400.0
        self.target_y = 60.0
        self.mode_until = 0.0
        self.next_spawn_at = time.monotonic() + 7.0
        self.pet_until = 0.0
        self.hearts: list[dict] = []
        self.bubble_text = ""
        self.bubble_until = 0.0
        self.facing_dir = 1.0

        self.setFixedSize(360, 145)
        self.hide()

        self._tick = QTimer(self)
        self._tick.setInterval(24)
        self._tick.timeout.connect(self._update_ai)
        self._tick.start()

    def _is_enabled(self) -> bool:
        m_cfg = self.notch.cfg.get("mascot", {})
        char_type = str(m_cfg.get("character", "cat")).strip()
        return bool(char_type and char_type != "off" and m_cfg.get("desktop_roam_enabled", True))

    def summon(self, forced_mode: str = ""):
        if not self._is_enabled():
            return
        screen = QApplication.primaryScreen()
        if not screen:
            return
        geo = screen.availableGeometry()
        now = time.monotonic()

        # Mulai dari posisi maskot di Notch atas
        pill = self.notch._pill_rect()
        start_x = getattr(self.notch, "_last_mascot_cx", pill.center().x())
        start_y = pill.bottom() + 12.0
        self.pos_x = float(start_x)
        self.pos_y = float(start_y)

        beh = str(self.notch.cfg.get("mascot", {}).get("pet_behavior", "auto"))
        if beh == "cursor_only":
            modes = ["cursor_chase"]
        elif beh == "roam_only":
            modes = ["bottom_roam", "edge_peek"]
        else:
            modes = ["cursor_chase", "cursor_chase", "cursor_chase", "cursor_chase", "bottom_roam"]
        self.mode = forced_mode if forced_mode in modes else random.choice(modes)
        stay_sec = max(6.0, float(self.notch.cfg.get("mascot", {}).get("pet_stay_duration_sec", 15)))
        self.mode_until = now + stay_sec

        name = str(self.notch.cfg.get("mascot", {}).get("user_nickname", "Snarl") or "Snarl")
        if self.mode == "cursor_chase":
            cur = QCursor.pos()
            safe_off = float(self.notch.cfg.get("mascot", {}).get("pet_cursor_offset", 58))
            offset_x = -safe_off if cur.x() > geo.right() - (safe_off + 70) else safe_off
            offset_y = 18.0 if cur.y() < geo.bottom() - 95 else -28.0
            self.target_x = float(max(geo.left() + 45, min(geo.right() - 45, cur.x() + offset_x)))
            self.target_y = float(max(geo.top() + 45, min(geo.bottom() - 45, cur.y() + offset_y)))
            quotes = [
                f"Nemenin {name} kerja nih~ ✨",
                f"Aku ikutin kursornya ya {name}! 🐾",
                f"Semangat {name}, aku di sampingmu! 💖",
            ]

        elif self.mode == "bottom_roam":
            self.target_x = float(random.randint(geo.left() + 80, max(geo.left() + 120, geo.right() - 80)))
            self.target_y = float(geo.bottom() - 28)
            quotes = [
                f"Jalan-jalan sore di bawah layar ah~ 🎵",
                f"Halo {name}, aku patroli di bawah sini ya! 🫡",
            ]
        else:
            side_left = random.choice([True, False])
            self.target_x = float(geo.left() + 34 if side_left else geo.right() - 34)
            self.target_y = float(random.randint(geo.top() + 140, max(geo.top() + 200, geo.bottom() - 120)))
            quotes = [
                f"Cilukba {name}! Ngintip dikit~ 🫣",
                f"Ketahuan! Lagi fokus banget nih {name} ✨",
            ]

        self.bubble_text = random.choice(quotes)
        self.bubble_until = now + 4.8
        self.active = True
        self.notch._pet_is_roaming_outside = True
        self.notch.update()
        self.notch._play_mascot_sound()
        self._sync_window_pos()
        self.show()
        self.raise_()

    def return_to_notch(self):
        if not self.active:
            return
        self.mode = "returning"
        pill = self.notch._pill_rect()
        self.target_x = float(getattr(self.notch, "_last_mascot_cx", pill.center().x()))
        self.target_y = float(pill.bottom() + 8.0)
        self.bubble_text = "Pulang ke Notch dulu ya~ 🏠"
        self.bubble_until = time.monotonic() + 2.0

    def _sync_window_pos(self):
        wx = int(self.pos_x - self.width() * 0.5)
        wy = int(self.pos_y - self.height() * 0.68)
        self.move(wx, wy)
        # Gunakan X11 ShapeInput saja agar tampilan antena & gelembung teks UTUH, tapi area luar tetap tembus klik
        cx = int(self.width() * 0.5)
        cy = int(self.height() * 0.68)
        shaper = getattr(self.notch, "_x11_shaper", None)
        if shaper is not None and hasattr(shaper, "set_input_rect"):
            shaper.set_input_rect(int(self.winId()), cx - 18, cy - 18, 36, 36)
        else:
            try:
                import ctypes
                x11 = ctypes.cdll.LoadLibrary("libX11.so.6")
                xext = ctypes.cdll.LoadLibrary("libXext.so.6")
                dpy = x11.XOpenDisplay(None)
                if dpy:
                    class XRect(ctypes.Structure):
                        _fields_ = [("x", ctypes.c_short), ("y", ctypes.c_short),
                                    ("width", ctypes.c_ushort), ("height", ctypes.c_ushort)]
                    rect = XRect(cx - 18, cy - 18, 36, 36)
                    # ShapeInput = 2, ShapeSet = 0 -> membatasi area klik tanpa memotong visual
                    xext.XShapeCombineRectangles(dpy, ctypes.c_ulong(int(self.winId())), 2, 0, 0, ctypes.byref(rect), 1, 0, 0)
                    x11.XCloseDisplay(dpy)
            except Exception:
                pass

    def _update_ai(self):
        now = time.monotonic()
        if not self._is_enabled():
            if self.active:
                self.active = False
                self.notch._pet_is_roaming_outside = False
                self.hide()
            return

        if not self.active:
            spawn_sec = int(self.notch.cfg.get("mascot", {}).get("pet_spawn_interval_sec", 18))
            if spawn_sec > 0 and now >= self.next_spawn_at and self.notch.state_mode not in ("expanded", "drop"):
                self.summon()
            return

        screen = QApplication.primaryScreen()
        geo = screen.availableGeometry() if screen else QRect(0, 0, 1366, 768)

        if self.mode == "cursor_chase":
            cur = QCursor.pos()
            safe_off = float(self.notch.cfg.get("mascot", {}).get("pet_cursor_offset", 58))
            offset_x = -safe_off if cur.x() > geo.right() - (safe_off + 70) else safe_off
            self.target_x = float(max(geo.left() + 45, min(geo.right() - 45, cur.x() + offset_x)))
            self.target_y = float(max(geo.top() + 45, min(geo.bottom() - 45, cur.y() - 6.0)))
            if now >= self.mode_until:
                self.return_to_notch()

        elif self.mode == "bottom_roam":
            if abs(self.target_x - self.pos_x) < 12.0:
                self.target_x = float(random.randint(geo.left() + 70, max(geo.left() + 110, geo.right() - 70)))
            self.target_y = float(geo.bottom() - 28)
            if now >= self.mode_until:
                self.return_to_notch()

        elif self.mode == "edge_peek":
            if now >= self.mode_until:
                self.return_to_notch()

        elif self.mode == "returning":
            pill = self.notch._pill_rect()
            self.target_x = float(getattr(self.notch, "_last_mascot_cx", pill.center().x()))
            self.target_y = float(pill.bottom() + 6.0)
            if math.hypot(self.target_x - self.pos_x, self.target_y - self.pos_y) < 16.0:
                self.active = False
                self.notch._pet_is_roaming_outside = False
                base_int = max(6.0, float(self.notch.cfg.get("mascot", {}).get("pet_spawn_interval_sec", 18)))
                self.next_spawn_at = now + random.uniform(base_int * 0.8, base_int * 1.25)
                self.hide()
                self.notch.update()
                return

        dx = self.target_x - self.pos_x
        dy = self.target_y - self.pos_y
        dist = math.hypot(dx, dy)
        if dist > 1.5:
            self.facing_dir = 1.0 if dx >= 0 else -1.0
            speed = 0.14 if self.mode == "returning" else 0.085
            self.pos_x += dx * speed
            self.pos_y += dy * speed

        self._sync_window_pos()
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.RightButton:
            self.return_to_notch()
            event.accept()
            return
        if event.button() == Qt.MouseButton.LeftButton:
            now = time.monotonic()
            self.pet_until = now + 1.4
            self.mode_until = max(self.mode_until, now + 5.0)
            self.notch._play_mascot_sound()
            for _ in range(5):
                self.hearts.append({
                    "dx": random.uniform(-16.0, 16.0),
                    "speed": random.uniform(22.0, 36.0),
                    "born": now,
                })
            replies = [
                "Hehe geli tau dielus~ 💖",
                "Nyaa~ makasih elusannya! ✨",
                "Semangat terus ya ngerjainnya! 🍀",
            ]
            self.bubble_text = random.choice(replies)
            self.bubble_until = now + 3.2
            self.update()
            event.accept()

    def paintEvent(self, event):
        if not self.active:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        m_cfg = self.notch.cfg.get("mascot", {})
        char_type = str(m_cfg.get("character", "cat")).strip()
        scale = max(0.85, min(1.35, float(m_cfg.get("size", 1.0))))
        t_cfg = self.notch.cfg.get("theme", {})
        acc_col = QColor(t_cfg.get("accent_color", "#FF6FA5"))
        if not acc_col.isValid():
            acc_col = QColor("#FF6FA5")
        sec_col = QColor(t_cfg.get("secondary_color", "#C084FC"))
        if not sec_col.isValid():
            sec_col = QColor("#C084FC")
        bg_col = QColor(t_cfg.get("bg_color", "#0D070C"))
        if not bg_col.isValid():
            bg_col = QColor("#0D070C")

        now = time.monotonic()
        is_petted = now < self.pet_until
        is_blinking = (not is_petted) and (3.24 <= (now % 3.4) <= 3.38)
        is_happy = is_petted or (self.mode == "cursor_chase")

        cx = self.width() * 0.5
        cy = self.height() * 0.68 + math.sin(now * 8.5) * 2.2

        # Gelembung dialog dinamis di atas pet (auto-wrap agar tidak kepotong)
        if self.bubble_text and now < self.bubble_until:
            fm = painter.fontMetrics()
            max_text_w = 270
            text_bounds = fm.boundingRect(
                QRect(0, 0, max_text_w, 120),
                int(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap),
                self.bubble_text,
            )
            bw = max(90.0, float(text_bounds.width() + 24))
            bh = max(26.0, float(text_bounds.height() + 12))
            bx = max(8.0, min(self.width() - bw - 8.0, cx - bw * 0.5))
            by = max(6.0, cy - (22.0 * scale) - bh)
            brect = QRectF(bx, by, bw, bh)
            painter.setPen(QPen(acc_col, 1.3))
            painter.setBrush(QColor(18, 12, 24, 236))
            painter.drawRoundedRect(brect, 11.0, 11.0)
            painter.setPen(QColor("#FFF5FA"))
            painter.drawText(
                brect.adjusted(8.0, 4.0, -8.0, -4.0),
                int(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap),
                self.bubble_text,
            )

        # Gambar karakter pet 3D dengan rotasi parallax mengikuti kursor mouse
        cur = QCursor.pos()
        gx = self.x() + cx
        gy = self.y() + cy
        if m_cfg.get("head_tracking_3d", True):
            look_dx = max(-1.0, min(1.0, (cur.x() - gx) / 220.0))
            look_dy = max(-1.0, min(1.0, (cur.y() - gy) / 180.0))
        else:
            look_dx, look_dy = 0.0, 0.0

        painter.save()
        painter.translate(cx, cy)
        painter.scale(scale, scale)
        painter.rotate(math.sin(now * 8.5) * 5.0 + look_dx * 4.5)
        _paint_3d_mascot_model(
            painter, char_type, acc_col, sec_col, bg_col,
            now, is_blinking, is_happy, is_petted, look_dx, look_dy,
            acc_mode=str(m_cfg.get("accessory", "auto")),
            hand_acc_mode=str(m_cfg.get("hand_accessory", "auto")),
        )
        painter.restore()

        # Partikel hati melayang
        alive = []
        for h in self.hearts:
            age = now - h["born"]
            if 0.0 <= age <= 1.2:
                alive.append(h)
                hx = cx + h["dx"] + math.sin(age * 6.0) * 3.0
                hy = cy - 16.0 * scale - age * h["speed"]
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(255, 105, 165, int(255 * (1.0 - age / 1.2))))
                painter.drawEllipse(QRectF(hx - 3.0, hy - 2.0, 6.0, 6.0))
        self.hearts = alive
        painter.end()


class DynamicNotch(QWidget):
    CANVAS_W = 1920
    CANVAS_H = 380

    def __init__(self):
        super().__init__()
        self.cfg = load_config()
        self.state_mode = "idle"  # idle | hover | expanded | drop
        screen_geo = QApplication.primaryScreen().geometry()
        self.CANVAS_W = screen_geo.width()
        self._anim_w = float(max(185, int(self.cfg["theme"]["idle_width"])))
        self._anim_h = float(max(34, int(self.cfg["theme"]["idle_height"])))
        self._bezel_alpha = 0.0
        self._wave_phase = 0.0
        self._mascot_roam_t = 0.0
        self._mascot_dir = 1.0
        self._mascot_wave_until = time.monotonic() + 4.0
        self._mascot_pet_until = 0.0

        _now_mc = time.monotonic()

        if _now_mc - getattr(self, '_last_mascot_click_ts', 0.0) <= 0.45:

            self._last_mascot_click_ts = 0.0

            if hasattr(self, 'desktop_pet'):

                self.desktop_pet.summon('cursor_chase')

                event.accept()

                return

        self._last_mascot_click_ts = _now_mc
        self._mascot_hearts = []
        self._mascot_bubble_text = ""
        self._speech_bubble = FloatingMascotBubble()
        self._mascot_bubble_until = 0.0
        self._mascot_rect = QRectF()
        self._audio_level = 0.0
        self._beat_kick = 0.0
        self._treble_shimmer = 0.0
        self._audio_active = False
        self.pomodoro_seconds = 25 * 60
        self.pomodoro_running = False
        self._media_playing = False
        self._media_short_title = ""
        self._current_time = "00:00"
        self.x11_shaper = X11InputShaper()

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.NoDropShadowWindowHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAcceptDrops(True)

        # Ukuran window X11 TETAP besar agar Mutter GNOME tidak pernah merender kotak hitam/shadow
        self.setFixedSize(self.CANVAS_W, max(240, self.CANVAS_H))

        # Inisialisasi Modul
        self.media = MediaController()
        self.wifi = WiFiTransferManager(self.cfg)
        self.ai = NotchAIAssistant(self.cfg)
        self.sysmon = SystemMonitor()
        self.visualizer = AudioVisualizer()
        self.ipc = IPCServer()

        self._init_ui()
        self._connect_signals()
        for _btn in self.findChildren(QPushButton):
            _btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)

        self._last_ac_plugged = self._read_ac_plugged()
        self._charge_anim_start = 0.0
        self._charge_anim_until = 0.0
        self._charge_anim_mode = "charge"
        self._notch_drop_notif_start = 0.0
        self._notch_drop_notif_until = 0.0
        if hasattr(self, '_notch_drop_anim_timer'): self._notch_drop_anim_timer.stop()
        self._notch_drop_notif_badge = ""
        self._notch_drop_notif_text = ""
        self._notch_drop_notif_is_rx = True
        self._last_staged_names = set()
        self._notch_drop_timer = QTimer(self)
        self._notch_drop_timer.setSingleShot(True)
        self._notch_drop_timer.timeout.connect(self._clear_notch_drop_notif)
        self._notch_drop_anim_timer = QTimer(self)
        self._notch_drop_anim_timer.setInterval(16)
        self._notch_drop_anim_timer.timeout.connect(self.update)
        self._charge_pct = self._read_battery_pct()
        self._charge_poll_timer = QTimer(self)
        self._charge_poll_timer.timeout.connect(self._poll_charger_state)
        self._charge_poll_timer.start(800)
        self._charge_anim_timer = QTimer(self)
        self._charge_anim_timer.timeout.connect(self._tick_charge_anim)
        self._charge_anim_timer.setInterval(16)
        self._hw_mon_timer = QTimer(self)
        self._hw_mon_timer.timeout.connect(self._refresh_temp_and_brightness)
        self._hw_mon_timer.start(3000)
        QTimer.singleShot(400, self._refresh_temp_and_brightness)
        self._setup_tray()

        self.wifi.start()
        self._vis_capture_active = False
        self._cfg_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
        self._merge_local_config()
        self._apply_notch_theme()
        self._cfg_mtime_ns = os.stat(self._cfg_path).st_mtime_ns if os.path.exists(self._cfg_path) else 0
        self._cfg_watcher = QFileSystemWatcher([self._cfg_path], self)
        self._cfg_watcher.fileChanged.connect(self._reload_config_live)
        self._cfg_poll_timer = QTimer(self)
        self._cfg_poll_timer.timeout.connect(self._poll_config_mtime_ns)
        self._cfg_poll_timer.start(250)

        self.ipc.start()
        self._position_canvas()
        self._apply_geometry(animate=False)
        self._apply_notch_theme()
        self._on_maximized_changed(False)

        self.hover_timer = QTimer(self)
        self.hover_timer.timeout.connect(self._check_cursor_hover)
        self.hover_timer.start(70)

        self.pomo_timer = QTimer(self)
        self.pomo_timer.timeout.connect(self._tick_pomodoro)
        self.pomo_timer.start(1000)
        QTimer.singleShot(80, self._apply_modules_state)

        self.wave_timer = QTimer(self)
        self.wave_timer.timeout.connect(self._tick_wave)
        self.wave_timer.start(16)
        self._mascot_greet_timer = QTimer(self)
        self._mascot_greet_timer.timeout.connect(self._on_auto_mascot_greet)
        self._mascot_greet_timer.start(60 * 1000)
        QTimer.singleShot(1200, lambda: self._trigger_mascot_greet(startup=True))
        self.desktop_pet = FloatingDesktopPet(self)

    def _apply_safe_area_strut(self):
        """Mengunci batas atas layar X11 (_NET_WM_STRUT_PARTIAL) setinggi 38px ala macOS Safe Area."""
        if not self.x11_shaper.available or not self.x11_shaper.display:
            return
        try:
            import ctypes
            libX11 = self.x11_shaper.libX11
            disp = ctypes.c_void_p(self.x11_shaper.display)
            win = ctypes.c_ulong(int(self.winId()))

            libX11.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
            libX11.XInternAtom.restype = ctypes.c_ulong

            atom_win_type = libX11.XInternAtom(disp, b"_NET_WM_WINDOW_TYPE", 0)
            atom_dock = libX11.XInternAtom(disp, b"_NET_WM_WINDOW_TYPE_DOCK", 0)
            atom_atom = libX11.XInternAtom(disp, b"ATOM", 0)
            dock_val = (ctypes.c_ulong * 1)(atom_dock)
            libX11.XChangeProperty(
                disp, win, atom_win_type, atom_atom, 32, 0,
                ctypes.cast(dock_val, ctypes.c_char_p), 1
            )

            atom_strut_partial = libX11.XInternAtom(disp, b"_NET_WM_STRUT_PARTIAL", 0)
            atom_strut = libX11.XInternAtom(disp, b"_NET_WM_STRUT", 0)
            atom_cardinal = libX11.XInternAtom(disp, b"CARDINAL", 0)

            screen = QApplication.primaryScreen().geometry()
            top_reserve = 38  # Tinggi safe area sejajar dengan Notch saat idle

            # 12 nilai: left, right, top, bottom, left_start_y, left_end_y, right_start_y, right_end_y, top_start_x, top_end_x, bottom_start_x, bottom_end_x
            strut_partial = (ctypes.c_ulong * 12)(
                0, 0, top_reserve, 0,
                0, 0, 0, 0,
                0, screen.width() - 1, 0, 0
            )
            strut_simple = (ctypes.c_ulong * 4)(0, 0, top_reserve, 0)

            libX11.XChangeProperty(
                disp, win, atom_strut_partial, atom_cardinal, 32, 0,
                ctypes.cast(strut_partial, ctypes.c_char_p), 12
            )
            libX11.XChangeProperty(
                disp, win, atom_strut, atom_cardinal, 32, 0,
                ctypes.cast(strut_simple, ctypes.c_char_p), 4
            )
            libX11.XFlush(disp)
        except Exception as e:
            print('VIS_ERR:', repr(e), flush=True)

    def _position_canvas(self):
        screen = QApplication.primaryScreen().geometry()
        self.CANVAS_W = screen.width()
        self.setFixedSize(self.CANVAS_W, max(240, self.CANVAS_H))
        self.move(0, 0)

    def _pill_rect(self) -> QRectF:
        offset_x = float(self.cfg["theme"].get("offset_x", 0))
        offset_y = float(self.cfg["theme"].get("offset_y", 0))
        w = self._anim_w
        h = self._anim_h
        x = (self.CANVAS_W - w) / 2.0 + offset_x
        _m_cfg = self.cfg.get("mascot", {})
        _m_on = _m_cfg.get("character", "cat") != "off"
        _m_pos = str(_m_cfg.get("position", "right"))
        _m_is_top = _m_on and (not _m_pos.startswith("bottom"))
        y = (11.0 if _m_is_top else 2.0) + offset_y
        return QRectF(x, y, w, h)

    def _init_ui(self):
        # Container UI berada persis di dalam area pil tengah atas
        self.pill_container = QWidget(self)
        self.pill_container.setStyleSheet("background: transparent;")

        self.main_layout = QVBoxLayout(self.pill_container)
        self.main_layout.setContentsMargins(16, 4, 16, 8)
        self.main_layout.setSpacing(6)

        # --- BARIS ATAS ---
        self.top_bar_widget = QWidget()
        self.top_bar_widget.setFixedHeight(26)
        self.top_bar_widget.setStyleSheet("background: transparent;")
        self.top_bar_widget.setCursor(Qt.CursorShape.PointingHandCursor)

        self.top_bar = QStackedLayout(self.top_bar_widget)
        self.top_bar.setStackingMode(QStackedLayout.StackingMode.StackAll)
        self.top_bar.setContentsMargins(0, 0, 0, 0)

        # Layer tengah: jam dikunci penuh tepat di tengah kapsul
        self.lbl_title = _SmoothMarqueeClockLabel(self)
        self.lbl_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_title.setStyleSheet("color: white; font-size: 11px; font-weight: 700; background: transparent;")
        self.top_bar.addWidget(self.lbl_title)

        # Layer indikator kiri & kanan
        side_overlay = QWidget()
        side_overlay.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        side_overlay.setStyleSheet("background: transparent;")
        side_layout = QHBoxLayout(side_overlay)
        side_layout.setContentsMargins(2, 0, 2, 0)
        side_layout.setSpacing(0)

        self.lbl_left_indicator = _CuteBlinkingEyesWidget(self)

        self.lbl_right_indicator = QLabel("⚡ 100%")
        self.lbl_right_indicator.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.lbl_right_indicator.setStyleSheet("color: #A1A1AA; font-size: 10px; font-weight: 600; background: transparent;")
        self._right_ind_opacity = QGraphicsOpacityEffect(self.lbl_right_indicator)
        self._right_ind_opacity.setOpacity(1.0)
        self.lbl_right_indicator.setGraphicsEffect(self._right_ind_opacity)

        side_layout.addWidget(self.lbl_left_indicator)
        side_layout.addStretch()
        side_layout.addWidget(self.lbl_right_indicator)
        self.top_bar.addWidget(side_overlay)

        self.main_layout.addWidget(self.top_bar_widget)

        # --- AREA EXPANDED ---
        self.expanded_container = QWidget()
        self.expanded_container.setStyleSheet("background: transparent;")
        self.expanded_container.setVisible(False)
        exp_layout = QVBoxLayout(self.expanded_container)
        exp_layout.setContentsMargins(0, 2, 0, 0)
        exp_layout.setSpacing(8)

        class _LiquidPillButton(QPushButton):
            def __init__(self, text: str = "", accent: str = "neutral", parent=None):
                super().__init__(text, parent)
                self._accent = accent  # "neutral", "green", "red"
                self._hovered = False
                self._pressed = False
                self._click_prog = 0.0
                self.setCursor(Qt.CursorShape.PointingHandCursor)
                self.setStyleSheet("background: transparent; border: none; color: transparent;")
                self._click_anim = QVariantAnimation(self)
                self._click_anim.setDuration(240)
                self._click_anim.setStartValue(0.0)
                self._click_anim.setEndValue(1.0)
                self._click_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
                self._click_anim.valueChanged.connect(self._on_click_anim)

            def _on_click_anim(self, v):
                self._click_prog = float(v)
                self.update()

            def setStyleSheet(self, ss: str):
                # Deteksi otomatis warna status dinamis (Mic hijau / Cam atau Power merah) dari QSS lama
                s = ss or ""
                if "16, 185, 129" in s or "52, 211, 153" in s or "#10B981" in s or "#34D399" in s:
                    self._accent = "green"
                elif "239, 68, 68" in s or "248, 113, 113" in s or "#EF4444" in s or "#F87171" in s:
                    self._accent = "red"
                elif "56, 189, 248" in s or "255, 77, 141" in s:
                    self._accent = "active"
                else:
                    self._accent = "neutral"
                super().setStyleSheet("background: transparent; border: none; color: transparent;")
                self.update()

            def enterEvent(self, event):
                self._hovered = True
                self.update()
                super().enterEvent(event)

            def leaveEvent(self, event):
                self._hovered = False
                self._pressed = False
                self.update()
                super().leaveEvent(event)

            def mousePressEvent(self, event):
                self._pressed = True
                self._click_anim.stop()
                self._click_anim.start()
                self.update()
                super().mousePressEvent(event)

            def mouseReleaseEvent(self, event):
                self._pressed = False
                self.update()
                super().mouseReleaseEvent(event)

            def paintEvent(self, event):
                p = QPainter(self)
                p.setRenderHint(QPainter.RenderHint.Antialiasing)

                c_pulse = math.sin(min(1.0, max(0.0, self._click_prog)) * math.pi)
                sq = (1.0 if self._pressed else 0.0) + c_pulse * 0.9
                rect = QRectF(self.rect()).adjusted(0.6 + sq, 0.6 + sq, -0.6 - sq, -0.6 - sq)
                if rect.width() <= 2 or rect.height() <= 2:
                    return
                r = rect.height() / 2.0

                bg = QLinearGradient(rect.topLeft(), rect.bottomLeft())
                if self._accent == "green":
                    a1, a2 = (115, 75) if self._hovered else (85, 50)
                    bg.setColorAt(0.0, QColor(16, 185, 129, a1))
                    bg.setColorAt(1.0, QColor(16, 185, 129, a2))
                    rim_top = QColor(110, 231, 183, 150)
                    rim_bot = QColor(16, 185, 129, 75)
                    txt_col = QColor(167, 243, 208)
                elif self._accent == "red":
                    a1, a2 = (115, 75) if self._hovered else (80, 45)
                    bg.setColorAt(0.0, QColor(239, 68, 68, a1))
                    bg.setColorAt(1.0, QColor(239, 68, 68, a2))
                    rim_top = QColor(252, 165, 165, 145)
                    rim_bot = QColor(239, 68, 68, 70)
                    txt_col = QColor(254, 202, 202)
                elif self._accent == "active":
                    bg.setColorAt(0.0, QColor(255, 77, 141, 105 if self._hovered else 80))
                    bg.setColorAt(1.0, QColor(255, 77, 141, 45))
                    rim_top = QColor(255, 180, 212, 160)
                    rim_bot = QColor(255, 77, 141, 80)
                    txt_col = QColor(255, 255, 255)
                else:
                    if self._hovered or self._pressed:
                        bg.setColorAt(0.0, QColor(255, 255, 255, 54))
                        bg.setColorAt(1.0, QColor(255, 255, 255, 28))
                        rim_top = QColor(255, 255, 255, 115)
                        rim_bot = QColor(255, 255, 255, 35)
                    else:
                        bg.setColorAt(0.0, QColor(255, 255, 255, 34))
                        bg.setColorAt(1.0, QColor(255, 255, 255, 16))
                        rim_top = QColor(255, 255, 255, 72)
                        rim_bot = QColor(255, 255, 255, 20)
                    txt_col = QColor(244, 244, 245)

                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(bg)
                p.drawRoundedRect(rect, r, r)

                # Rim kaca halus di tepi kapsul
                rim = QLinearGradient(rect.topLeft(), rect.bottomLeft())
                rim.setColorAt(0.0, rim_top)
                rim.setColorAt(1.0, rim_bot)
                p.setPen(QPen(rim, 1.0))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(rect, r, r)

                # Teks / ikon rata tengah
                font = QFont(self.font())
                font.setPixelSize(11 if len(self.text()) > 2 else 13)
                font.setBold(True)
                p.setFont(font)
                p.setPen(txt_col)
                p.drawText(rect, Qt.AlignmentFlag.AlignCenter, self.text())

        class _GlassArrowButton(QPushButton):
            def __init__(self, direction: int, parent=None):
                super().__init__("", parent)
                self._dir = direction  # -1 kiri, +1 kanan
                self._hovered = False
                self._pressed = False
                self._click_prog = 0.0   # 0 -> 1 saat diklik (squish + ripple)
                self._slide_prog = 0.0   # 0 -> 1 saat kartu sedang bergeser
                self.setFixedSize(30, 88)
                self.setCursor(Qt.CursorShape.PointingHandCursor)
                self.setStyleSheet("background: transparent; border: none;")

                self._click_anim = QVariantAnimation(self)
                self._click_anim.setDuration(480)
                self._click_anim.setEasingCurve(QEasingCurve.Type.OutBack)
                self._click_anim.valueChanged.connect(self._on_click_val)

            def _on_click_val(self, val):
                self._click_prog = float(val)
                self.update()

            def trigger_click_feedback(self):
                self._click_anim.stop()
                self._click_anim.setStartValue(0.01)
                self._click_anim.setEndValue(1.0)
                self._click_anim.start()

            def set_slide_progress(self, prog: float):
                self._slide_prog = float(prog)
                self.update()

            def enterEvent(self, event):
                self._hovered = True
                self.update()
                super().enterEvent(event)

            def leaveEvent(self, event):
                self._hovered = False
                self._pressed = False
                self.update()
                super().leaveEvent(event)

            def mousePressEvent(self, event):
                self._pressed = True
                self.trigger_click_feedback()
                self.update()
                super().mousePressEvent(event)

            def mouseReleaseEvent(self, event):
                self._pressed = False
                self.update()
                super().mouseReleaseEvent(event)

            def paintEvent(self, event):
                p = QPainter(self)
                p.setRenderHint(QPainter.RenderHint.Antialiasing)

                # Efek squish membal saat ditekan/diklik
                c_pulse = math.sin(min(1.0, max(0.0, self._click_prog)) * math.pi)
                s_pulse = math.sin(min(1.0, max(0.0, self._slide_prog)) * math.pi)
                squish_x = (1.6 if self._pressed else 0.0) + c_pulse * 1.4
                squish_y = (2.6 if self._pressed else 0.0) + c_pulse * 2.2

                rect = QRectF(self.rect()).adjusted(
                    0.8 + squish_x,
                    0.8 + squish_y,
                    -0.8 - squish_x,
                    -0.8 - squish_y,
                )
                r = min(14.0, rect.width() / 2.0)

                # Latar kapsul kaca frosted
                bg = QLinearGradient(rect.topLeft(), rect.bottomLeft())
                boost = int(75 * max(c_pulse, s_pulse))
                if self._pressed:
                    bg.setColorAt(0.0, QColor(255, 77, 141, 150))
                    bg.setColorAt(1.0, QColor(255, 77, 141, 85))
                elif self._hovered or boost > 0:
                    bg.setColorAt(0.0, QColor(255, 77, 141, min(180, 65 + boost)))
                    bg.setColorAt(0.5, QColor(255, 77, 141, min(130, 30 + boost // 2)))
                    bg.setColorAt(1.0, QColor(255, 255, 255, 28))
                else:
                    bg.setColorAt(0.0, QColor(255, 255, 255, 28))
                    bg.setColorAt(0.5, QColor(255, 77, 141, 14))
                    bg.setColorAt(1.0, QColor(255, 255, 255, 10))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(bg)
                p.drawRoundedRect(rect, r, r)

                # Gelombang riak pink (liquid ripple) menyebar saat diklik
                if 0.0 < self._click_prog < 1.0:
                    clip_path = QPainterPath()
                    clip_path.addRoundedRect(rect, r, r)
                    p.save()
                    p.setClipPath(clip_path)
                    rip_r = 6.0 + self._click_prog * 44.0
                    rip_alpha = int(140 * (1.0 - self._click_prog))
                    p.setBrush(QColor(255, 110, 165, rip_alpha))
                    p.drawEllipse(rect.center(), rip_r, rip_r)
                    p.restore()

                # Kilau aliran cahaya saat kartu sedang bergeser
                if 0.0 < self._slide_prog < 1.0:
                    clip_path = QPainterPath()
                    clip_path.addRoundedRect(rect, r, r)
                    p.save()
                    p.setClipPath(clip_path)
                    sweep_y = rect.top() + rect.height() * (
                        (1.0 - self._slide_prog) if self._dir > 0 else self._slide_prog
                    )
                    sweep_grad = QLinearGradient(0, sweep_y - 22, 0, sweep_y + 22)
                    sweep_grad.setColorAt(0.0, QColor(255, 255, 255, 0))
                    sweep_grad.setColorAt(0.5, QColor(255, 175, 210, int(115 * s_pulse)))
                    sweep_grad.setColorAt(1.0, QColor(255, 255, 255, 0))
                    p.setBrush(sweep_grad)
                    p.drawRect(rect)
                    p.restore()

                # Rim cahaya tepi kapsul
                rim = QLinearGradient(rect.topLeft(), rect.bottomLeft())
                if self._hovered or self._pressed or boost > 10:
                    rim.setColorAt(0.0, QColor(255, 175, 210, min(255, 175 + boost)))
                    rim.setColorAt(1.0, QColor(255, 77, 141, min(230, 100 + boost)))
                else:
                    rim.setColorAt(0.0, QColor(255, 255, 255, 65))
                    rim.setColorAt(1.0, QColor(255, 255, 255, 18))
                p.setPen(QPen(rim, 1.15))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(rect, r, r)

                # Kurva chevron tumpul ikut berayun sesuai click & slide
                nudge = (
                    (1.4 if self._hovered else 0.0)
                    + c_pulse * 2.6
                    + s_pulse * 2.8
                ) * self._dir
                cx = rect.center().x() + nudge
                cy = rect.center().y()
                dx = (2.8 + c_pulse * 0.4) * self._dir
                dy = 6.2 - c_pulse * 0.5

                chevron = QPainterPath()
                chevron.moveTo(cx - dx, cy - dy)
                chevron.quadTo(cx + dx * 1.25, cy, cx - dx, cy + dy)

                if self._hovered or self._pressed or boost > 10:
                    glow_pen = QPen(QColor(255, 77, 141, min(200, 105 + boost)), 5.4)
                    glow_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                    glow_pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
                    p.setPen(glow_pen)
                    p.drawPath(chevron)

                arrow_color = QColor(255, 255, 255, 250 if (self._hovered or boost > 10) else 195)
                pen = QPen(arrow_color, 2.65)
                pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
                p.setPen(pen)
                p.drawPath(chevron)

        self.btn_prev_page = _GlassArrowButton(-1)
        self.btn_next_page = _GlassArrowButton(1)

        class _LiquidGlassCard(QWidget):
            def __init__(self, inner_widget: QWidget, parent=None):
                super().__init__(parent)
                self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
                inner_widget.setParent(self)
                inner_widget.show()
                lay = QVBoxLayout(self)
                lay.setContentsMargins(44, 8, 44, 8)
                lay.setSpacing(0)
                lay.addWidget(inner_widget)
                if isinstance(inner_widget, WiFiDropShelfWidget):
                    self._no_card_frame = True
                    lay.setContentsMargins(34, 4, 34, 4)
                    return
                if isinstance(inner_widget, WiFiDropShelfWidget):
                    lay.setContentsMargins(34, 4, 34, 4)
                    return
                for btn in self.findChildren(QPushButton):
                    if isinstance(btn, _GlassArrowButton):
                        continue
                    txt = (btn.text() or "").strip()
                    if any(k in txt for k in ("Wi-Fi", "BT", "Mode", "Batas", "Play")):
                        h, r = 30, 15
                    else:
                        h, r = 28, 14
                    btn.setFixedHeight(h)
                    cur_ss = btn.styleSheet() or ""
                    import re as _re
                    # Hapus semua border-radius & border lama agar tidak ada garis kotak outerline
                    cleaned = _re.sub(r"border-radius\s*:\s*\d+px\s*;?", "", cur_ss)
                    cleaned = _re.sub(r"border\s*:\s*[^;{}]+;?", "", cleaned)
                    cleaned = _re.sub(r"outline\s*:\s*[^;{}]+;?", "", cleaned)
                    pill_rule = (
                        f"\nQPushButton {{"
                        f" border: none;"
                        f" outline: none;"
                        f" border-radius: {r}px;"
                        f" min-height: {h}px; max-height: {h}px;"
                        f" padding: 0px 10px;"
                        f"}}"
                    )
                    btn.setStyleSheet(cleaned + pill_rule)

            def paintEvent(self, event):
                if getattr(self, "_no_card_frame", False):
                    return
                p = QPainter(self)
                p.setRenderHint(QPainter.RenderHint.Antialiasing)
                rect = QRectF(self.rect()).adjusted(40.0, 1.0, -40.0, -1.0)
                if rect.width() <= 4 or rect.height() <= 4:
                    return
                r = min(18.0, rect.height() / 2.2)

                # Badan kaca frosted lembut dengan kedalaman vertikal
                body_grad = QLinearGradient(rect.topLeft(), rect.bottomLeft())
                body_grad.setColorAt(0.0, QColor(255, 255, 255, 24))
                body_grad.setColorAt(0.35, QColor(255, 77, 141, 14))
                body_grad.setColorAt(1.0, QColor(255, 255, 255, 8))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(body_grad)
                p.drawRoundedRect(rect, r, r)

                # Rim cahaya kaca halus (specular edge) agar terpisah dari background tanpa garis keras
                rim_grad = QLinearGradient(rect.topLeft(), rect.bottomLeft())
                rim_grad.setColorAt(0.0, QColor(255, 255, 255, 58))
                rim_grad.setColorAt(0.5, QColor(255, 77, 141, 24))
                rim_grad.setColorAt(1.0, QColor(255, 255, 255, 14))
                p.setPen(QPen(rim_grad, 1.1))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(rect, r, r)

        self._LiquidGlassCard = _LiquidGlassCard
        self.stack = QStackedWidget()
        self.stack.setStyleSheet("background: transparent; border: none;")
        self._cards = []
        self._curr_page_idx = 0
        self._slide_anim = QVariantAnimation(self)
        self._slide_anim.setDuration(560)
        self._slide_anim.setEasingCurve(QEasingCurve.Type.OutExpo)
        self._is_sliding = False
        self._anim_fps = 60

        def _set_animation_fps(fps: int):
            val = 120 if int(fps) >= 120 else 60
            self._anim_fps = val
            self._slide_timer.setInterval(8 if val == 120 else 16)

        self.set_animation_fps = _set_animation_fps

        self.btn_prev_page.setParent(self.stack)
        self.btn_next_page.setParent(self.stack)
        body_carousel = QHBoxLayout()
        body_carousel.setContentsMargins(0, 0, 0, 0)
        body_carousel.setSpacing(0)
        body_carousel.addWidget(self.stack, 1)

        # 0. Halaman System
        page_sys = QWidget()
        s_lay = QVBoxLayout(page_sys)
        s_lay.setContentsMargins(0, 2, 0, 4)
        s_lay.setSpacing(4)

        info_row = QHBoxLayout()
        self.lbl_date = QLabel("Sabtu, 05 Des 2026")
        self.lbl_date.setStyleSheet("color: white; font-size: 12px; font-weight: bold;")
        self.lbl_wifi_ssid = QLabel("📶 Wi-Fi")
        self.lbl_wifi_ssid.setStyleSheet("color: #38BDF8; font-size: 11px; font-weight: 600;")
        self.lbl_cpu_temp = QLabel("🌡 --°C")
        self.lbl_cpu_temp.setStyleSheet("color: #34D399; font-size: 11px; font-weight: 700; margin-right: 6px;")
        info_row.addWidget(self.lbl_date)
        info_row.addStretch()
        info_row.addWidget(self.lbl_cpu_temp)
        info_row.addWidget(self.lbl_wifi_ssid)
        self.btn_ai_menu = _LiquidPillButton("✦ AI")
        self.btn_ai_menu.setToolTip("Buka Room Chat AI di Notch Kanan")
        self.btn_ai_menu.setFixedSize(56, 24)
        self.btn_ai_menu.setStyleSheet(
            "QPushButton { color: #FF9EC3; background: rgba(255, 77, 141, 0.24); "
            "border: 1px solid rgba(255, 111, 165, 0.60); "
            "border-radius: 11px; padding: 2px 8px; font-size: 10.5px; font-weight: 700; }"
            "QPushButton:hover { background: rgba(255, 77, 141, 0.42); color: #FFFFFF; }"
        )
        self.btn_ai_menu.clicked.connect(self._toggle_ai_detail_popover)
        info_row.addSpacing(6)
        info_row.addWidget(self.btn_ai_menu)
        s_lay.addLayout(info_row)

        sliders_row = QHBoxLayout()
        sliders_row.setSpacing(10)

        lbl_vol = QLabel("🔊")
        lbl_vol.setStyleSheet("color: white; font-size: 12px;")
        self.slider_vol = QSlider(Qt.Orientation.Horizontal)
        self.slider_vol.setRange(0, 100)
        self.slider_vol.setValue(50)
        self.slider_vol.valueChanged.connect(self.sysmon.set_volume)

        lbl_bright = QLabel("☀️")
        lbl_bright.setStyleSheet("color: #FBBF24; font-size: 12px;")
        self.slider_bright = QSlider(Qt.Orientation.Horizontal)
        self.slider_bright.setRange(5, 100)
        self.slider_bright.setValue(self._read_system_brightness())
        self.lbl_bright_val = QLabel(f"{self.slider_bright.value()}%")
        self.lbl_bright_val.setStyleSheet("color: #D4D4D8; font-size: 10px; font-weight: 700; min-width: 26px;")
        self.slider_bright.valueChanged.connect(self._on_brightness_slider_changed)

        sliders_row.addWidget(lbl_vol)
        sliders_row.addWidget(self.slider_vol, 1)
        sliders_row.addWidget(lbl_bright)
        sliders_row.addWidget(self.slider_bright, 1)
        sliders_row.addWidget(self.lbl_bright_val)
        s_lay.addLayout(sliders_row)
        s_lay.addSpacing(4)

        conn_row = QHBoxLayout()
        conn_row.setSpacing(6)
        self.btn_wifi_menu = _LiquidPillButton("📶 Wi-Fi")
        self.btn_wifi_menu.setFixedHeight(30)
        self.btn_wifi_menu.clicked.connect(self._toggle_wifi_detail_popover)
        self.btn_bt_menu = _LiquidPillButton("ᛒ BT")
        self.btn_bt_menu.setFixedHeight(30)
        self.btn_bt_menu.clicked.connect(self._toggle_bt_detail_popover)
        self.btn_pwrmode_menu = _LiquidPillButton("⚡ Mode")
        self.btn_pwrmode_menu.setFixedHeight(30)
        self.btn_pwrmode_menu.clicked.connect(self._toggle_pwrmode_detail_popover)
        self.btn_batlimit_menu = _LiquidPillButton("🔋 Batas")
        self.btn_batlimit_menu.setFixedHeight(30)
        self.btn_batlimit_menu.clicked.connect(self._toggle_batlimit_detail_popover)
        conn_row.addWidget(self.btn_wifi_menu)
        conn_row.addWidget(self.btn_bt_menu)
        conn_row.addWidget(self.btn_pwrmode_menu)
        conn_row.addWidget(self.btn_batlimit_menu)
        s_lay.addLayout(conn_row)

        pwr_row = QHBoxLayout()
        pwr_row.setSpacing(6)
        self.btn_mic_status = _LiquidPillButton("🎙 Mic", accent="green")
        self.btn_mic_status.setFixedHeight(28)
        self.btn_mic_status.clicked.connect(self._toggle_mic_detail_popover)
        self.btn_cam_status = _LiquidPillButton("📷 Cam")
        self.btn_cam_status.setFixedHeight(28)
        self.btn_cam_status.clicked.connect(self._toggle_cam_detail_popover)

        btn_gnome_set = _LiquidPillButton("🛠")
        btn_gnome_set.setToolTip("System Settings")
        btn_gnome_set.setFixedSize(42, 30)
        btn_gnome_set.setStyleSheet(
            "QPushButton { color: #E4E4E7; background: rgba(255, 255, 255, 0.08); "
            "border: 1px solid rgba(255, 255, 255, 0.14); "
            "border-radius: 12px; padding: 5px 0px; font-size: 13px; font-weight: 700; }"
            "QPushButton:hover { background: rgba(255, 255, 255, 0.16); color: #FFFFFF; }"
        )
        btn_gnome_set.clicked.connect(lambda: subprocess.Popen(["gnome-control-center"]))

        self.btn_power_menu = _LiquidPillButton("⏻", accent="red")
        self.btn_power_menu.setToolTip("Menu Daya (Lock, Sleep, Power)")
        self.btn_power_menu.setFixedSize(44, 30)
        self.btn_power_menu.setStyleSheet(
            "QPushButton { color: #F87171; background: rgba(239, 68, 68, 0.14); "
            "border: 1px solid rgba(239, 68, 68, 0.32); "
            "border-radius: 12px; padding: 5px 0px; font-size: 13px; font-weight: 700; }"
            "QPushButton:hover { background: rgba(239, 68, 68, 0.26); color: #FCA5A5; }"
        )
        self.btn_power_menu.clicked.connect(self._toggle_power_detail_popover)

        pwr_row.addWidget(self.btn_mic_status)
        pwr_row.addWidget(self.btn_cam_status)
        pwr_row.addStretch(1)
        pwr_row.addWidget(btn_gnome_set)
        pwr_row.addWidget(self.btn_power_menu)
        pwr_row.addStretch(1)
        s_lay.addLayout(pwr_row)
        self.stack.addWidget(page_sys)

        # 1. Halaman Lirik Lagu (Live Sync + Kontrol Media)
        page_media = QWidget()
        m_lay = QVBoxLayout(page_media)
        m_lay.setContentsMargins(2, 2, 2, 2)
        self.lyrics_widget = LiveLyricsWidget(page_media)
        self.lyrics_widget.btn_prev.clicked.connect(self.media.prev_track)
        self.lyrics_widget.btn_play.clicked.connect(self.media.play_pause)
        self.lyrics_widget.btn_next.clicked.connect(self.media.next_track)
        m_lay.addWidget(self.lyrics_widget)
        self.stack.addWidget(page_media)

        # 2. Halaman Wi-Fi Drop Shelf
        self.wifi_shelf_widget = WiFiDropShelfWidget(self.wifi, self)
        self.stack.addWidget(self.wifi_shelf_widget)

        # 4. Halaman Tools
        page_tools = QWidget()
        t_lay = QVBoxLayout(page_tools)
        pomo_row = QHBoxLayout()
        self.pomo_container = QWidget()
        pomo_inner = QHBoxLayout(self.pomo_container)
        pomo_inner.setContentsMargins(0, 0, 0, 0)
        pomo_inner.setSpacing(6)
        self.lbl_pomo = QLabel("Pomodoro: 25:00")
        self.lbl_pomo.setStyleSheet("color: white; font-weight: bold; font-size: 12px;")
        btn_pomo_toggle = self._make_pill_btn("Start / Pause")
        btn_pomo_reset = self._make_pill_btn("Reset")
        btn_pomo_toggle.clicked.connect(self._toggle_pomodoro)
        btn_pomo_reset.clicked.connect(self._reset_pomodoro)
        pomo_inner.addWidget(self.lbl_pomo)
        pomo_inner.addWidget(btn_pomo_toggle)
        pomo_inner.addWidget(btn_pomo_reset)
        pomo_row.addWidget(self.pomo_container)

        self.lbl_clip = QLabel("Clipboard terakhir: (kosong)")
        self.lbl_clip.setWordWrap(True)
        self.lbl_clip.setStyleSheet("color: #A1A1AA; font-size: 11px;")
        t_lay.addLayout(pomo_row)
        t_lay.addWidget(self.lbl_clip)
        self.stack.addWidget(page_tools)

        # Bungkus setiap halaman ke dalam kartu Liquid Glass
        raw_pages = []
        while self.stack.count() > 0:
            w_item = self.stack.widget(0)
            self.stack.removeWidget(w_item)
            raw_pages.append(w_item)
        max_h = 122
        for idx_c, p_item in enumerate(raw_pages):
            card = self._LiquidGlassCard(p_item, self.stack)
            max_h = max(max_h, card.sizeHint().height())
            self._cards.append(card)
            if idx_c == 0:
                card.show()
            else:
                card.hide()
        self.stack.setMinimumHeight(max_h)

        def _sync_cards_resize(ev):
            sw, sh = self.stack.width(), self.stack.height()
            if not self._is_sliding and self._cards:
                c = self._cards[self._curr_page_idx]
                c.setGeometry(0, 0, sw, sh)
            cy_btn = max(0, (sh - self.btn_prev_page.height()) // 2)
            self.btn_prev_page.move(2, cy_btn)
            self.btn_next_page.move(max(0, sw - self.btn_next_page.width() - 2), cy_btn)
            self.btn_prev_page.raise_()
            self.btn_next_page.raise_()
            QStackedWidget.resizeEvent(self.stack, ev)

        self.stack.resizeEvent = _sync_cards_resize

        exp_layout.addLayout(body_carousel)

        self.waterdrop_ind = _WaterdropIndicator(count=4)
        bottom_dots_row = QHBoxLayout()
        bottom_dots_row.setContentsMargins(0, 2, 0, 0)
        bottom_dots_row.addStretch()
        bottom_dots_row.addWidget(self.waterdrop_ind)
        bottom_dots_row.addStretch()
        exp_layout.addLayout(bottom_dots_row)

        self.main_layout.addWidget(self.expanded_container)
        self.main_layout.addStretch()

        def _jump_to_card(target_idx: int):
            if not self._cards or not (0 <= target_idx < len(self._cards)):
                return
            w, h = self.stack.width(), self.stack.height()
            self._curr_page_idx = target_idx
            for i_c, c_w in enumerate(self._cards):
                if i_c == target_idx:
                    c_w.setGeometry(0, 0, w, h)
                    c_w.show()
                    c_w.raise_()
                else:
                    c_w.hide()
            if hasattr(self, "waterdrop_ind"):
                self.waterdrop_ind.set_active(target_idx)
            self.btn_prev_page.raise_()
            self.btn_next_page.raise_()

        self._jump_to_card = _jump_to_card

        def _jump_to_card(idx: int):
            if not self._cards or not (0 <= idx < len(self._cards)):
                return
            w, h = self.stack.width(), self.stack.height()
            self._curr_page_idx = idx
            for i_c, c_w in enumerate(self._cards):
                c_w.setGeometry(0, 0, w, h)
                c_w.setVisible(i_c == idx)
            if hasattr(self, "waterdrop_ind"):
                self.waterdrop_ind.set_active(idx)
            self.btn_prev_page.raise_()
            self.btn_next_page.raise_()

        self._jump_to_card = _jump_to_card

        def _switch_page(step: int):
            if not self._cards:
                return
            total = len(self._cards)
            w, h = self.stack.width(), self.stack.height()

            # Jika sedang beranimasi lalu diklik cepat lagi, langsung tuntaskan frame sebelumnya
            if self._is_sliding:
                self._slide_anim.stop()
                for i_c, c_w in enumerate(self._cards):
                    if i_c == self._curr_page_idx:
                        c_w.setGeometry(0, 0, w, h)
                        c_w.show()
                    else:
                        c_w.hide()
                        c_w.setGeometry(0, 0, w, h)
                self._is_sliding = False

            curr_idx = self._curr_page_idx
            next_idx = (curr_idx + step) % total
            if curr_idx == next_idx:
                return

            self._curr_page_idx = next_idx
            old_w = self._cards[curr_idx]
            new_w = self._cards[next_idx]
            self.waterdrop_ind.set_index(next_idx)

            if w <= 10 or h <= 10:
                old_w.hide()
                new_w.show()
                return

            self._is_sliding = True
            direction = 1 if step > 0 else -1
            new_w.setGeometry(int(direction * w * 0.5), int(h * 0.32), int(w * 0.36), int(h * 0.36))
            new_w.show()
            new_w.raise_()
            self.btn_prev_page.raise_()
            self.btn_next_page.raise_()

            self._slide_anim.stop()
            try:
                self._slide_anim.valueChanged.disconnect()
                self._slide_anim.finished.disconnect()
            except Exception:
                pass

            active_arrow = self.btn_next_page if step > 0 else self.btn_prev_page
            idle_arrow = self.btn_prev_page if step > 0 else self.btn_next_page
            idle_arrow.set_slide_progress(0.0)

            def _on_slide_step(val):
                t = float(val)
                active_arrow.set_slide_progress(t)

                # Kartu lama menyusut cair mengecil ke sisi keluar pada 65% durasi awal
                if t < 0.65:
                    p_out = t / 0.65
                    ease_out = p_out * p_out
                    old_scale = 1.0 - 0.74 * ease_out
                    ow = max(18, int(w * old_scale))
                    oh = max(18, int(h * old_scale))
                    ox = int(-direction * w * 0.46 * ease_out + (w - ow) / 2.0)
                    oy = int((h - oh) / 2.0)
                    old_w.setGeometry(ox, oy, ow, oh)
                else:
                    old_w.hide()

                # Kartu baru mulai mengembang lembut dari tetesan kecil setelah t > 0.12
                if t <= 0.12:
                    p_in = 0.0
                else:
                    raw_in = (t - 0.12) / 0.88
                    # Kurva spring-fluid halus tanpa sentakan kasar
                    p_in = 1.0 - pow(1.0 - raw_in, 3)

                new_scale = 0.28 + 0.72 * p_in
                nw = max(20, int(w * new_scale))
                nh = max(20, int(h * new_scale))
                nx = int(direction * w * 0.42 * (1.0 - p_in) + (w - nw) / 2.0)
                ny = int((h - nh) / 2.0)
                new_w.setGeometry(nx, ny, nw, nh)

            def _on_slide_done():
                self.btn_prev_page.set_slide_progress(0.0)
                self.btn_next_page.set_slide_progress(0.0)
                old_w.hide()
                old_w.setGeometry(0, 0, w, h)
                new_w.setGeometry(0, 0, w, h)
                new_w.show()
                self.btn_prev_page.raise_()
                self.btn_next_page.raise_()
                self._curr_page_idx = next_idx
                self._is_sliding = False

            self._slide_anim.setStartValue(0.0)
            self._slide_anim.setEndValue(1.0)
            self._slide_anim.valueChanged.connect(_on_slide_step)
            self._slide_anim.finished.connect(_on_slide_done)
            self._slide_anim.start()

        self._switch_page = _switch_page
        self.btn_prev_page.clicked.connect(lambda: self._switch_page(-1))
        self.btn_next_page.clicked.connect(lambda: self._switch_page(1))

    def _make_pill_btn(self, text: str) -> QPushButton:
        btn = QPushButton(text)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setStyleSheet("""
            QPushButton {
                background-color: rgba(255, 255, 255, 0.12);
                color: #F4F4F5;
                border: 1px solid rgba(255, 255, 255, 0.16);
                border-radius: 13px;
                min-height: 24px;
                padding: 2px 11px;
                font-size: 11px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: rgba(255, 255, 255, 0.22);
                color: #FFFFFF;
            }
            QPushButton:pressed {
                background-color: rgba(255, 255, 255, 0.28);
            }
        """)
        return btn


    def _connect_signals(self):
        self.media.media_updated.connect(self._on_media_updated)
        self.visualizer.energy_updated.connect(self._on_audio_energy)

        self.sysmon.status_updated.connect(self._on_sys_updated)
        self.sysmon.clipboard_updated.connect(self._on_clip_updated)
        self.sysmon.fullscreen_changed.connect(self._on_fullscreen_changed)
        self.sysmon.maximized_changed.connect(self._on_maximized_changed)
        self.ipc.command_received.connect(self._on_ipc_command)
        if hasattr(self.wifi, "files_received"):
            self.wifi.files_received.connect(self._on_wifi_files_received)
        if hasattr(self.wifi, "shelf_updated"):
            self.wifi.shelf_updated.connect(self._on_wifi_files_changed)

    def _setup_tray(self):
        self.tray = QSystemTrayIcon(self)
        self.tray.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon))
        menu = QMenu()
        act_settings = QAction("Buka Notch Control Center", self)
        act_settings.triggered.connect(self._launch_control_center)
        act_quit = QAction("Keluar Notch", self)
        act_quit.triggered.connect(QApplication.quit)
        menu.addAction(act_settings)
        menu.addSeparator()
        menu.addAction(act_quit)
        self.tray.setContextMenu(menu)
        self.tray.show()

    def _launch_control_center(self):
        base_dir = os.path.dirname(os.path.abspath(__file__))
        cc_file = os.path.join(base_dir, "control_center.py")
        if os.path.exists(cc_file):
            subprocess.Popen([sys.executable, "-u", cc_file], cwd=base_dir, start_new_session=True)

    # --- ANIMASI & GEOMETRI PIL DI DALAM KANVAS TETAP ---

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Space and not event.isAutoRepeat():
            fw = QApplication.focusWidget()
            if fw is None or fw.metaObject().className() not in ("QLineEdit", "QTextEdit", "QPlainTextEdit"):
                if hasattr(self, "media") and hasattr(self.media, "play_pause"):
                    self.media.play_pause()
                elif hasattr(self, "media") and hasattr(self.media, "toggle_play_pause"):
                    self.media.toggle_play_pause()
                event.accept()
                return
        super().keyPressEvent(event)



    def _play_notch_drop_sound(self, is_rx: bool = True):
        def _worker():
            try:
                import math, struct, wave, shutil
                player = shutil.which("paplay") or shutil.which("aplay")
                if not player:
                    return
                wav_path = f"/tmp/snorch_drop_taraa_{'rx' if is_rx else 'tx'}.wav"
                if not os.path.exists(wav_path):
                    sr = 44100
                    # ("ta-", akor "raa~!")
                    if is_rx:
                        parts = [
                            ([783.99, 1567.98], 0.085, 0.24, False),           # "ta-" (G5)
                            ([], 0.018, 0.0, False),                           # jeda artikulasi tipis
                            ([1046.50, 1318.51, 1567.98], 0.34, 0.30, True),   # "raa~!" (akor C6 mayor cerah)
                        ]
                    else:
                        parts = [
                            ([698.46, 1396.91], 0.075, 0.22, False),           # "ta-" (F5)
                            ([], 0.015, 0.0, False),
                            ([880.00, 1046.50, 1396.91], 0.28, 0.26, True),    # "raa~!" (akor F5 mayor)
                        ]

                    frames = bytearray()
                    for freqs, dur, amp, vibrato in parts:
                        n = int(sr * dur)
                        for i in range(n):
                            if not freqs:
                                frames += struct.pack("<h", 0)
                                continue
                            t = i / sr
                            u = i / max(1, n)
                            att = min(1.0, t / 0.010)
                            rel = min(1.0, (dur - t) / (0.11 if vibrato else 0.025))
                            env = (att ** 0.8) * (rel ** 1.2)
                            vib = (1.0 + 0.006 * math.sin(2.0 * math.pi * 6.5 * t)) if (vibrato and u > 0.25) else 1.0

                            sig = 0.0
                            w_sum = 0.0
                            for idx, f in enumerate(freqs):
                                w = 1.0 / (1.0 + 0.35 * idx)
                                ph = 2.0 * math.pi * f * vib * t
                                sig += w * (0.75 * math.sin(ph) + 0.20 * math.sin(2.0 * ph) + 0.05 * math.sin(3.0 * ph))
                                w_sum += w
                            val = amp * env * (sig / max(1.0, w_sum))
                            frames += struct.pack("<h", int(max(-32767, min(32767, val * 32767))))

                    with wave.open(wav_path, "wb") as wf:
                        wf.setnchannels(1)
                        wf.setsampwidth(2)
                        wf.setframerate(sr)
                        wf.writeframes(frames)
                subprocess.Popen([player, wav_path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except Exception:
                pass
        threading.Thread(target=_worker, daemon=True).start()

    def _trigger_notch_drop_notif(self, badge: str, text: str, is_rx: bool = True, duration_ms: int = 4200):
        self._notch_drop_notif_badge = badge
        self._notch_drop_notif_text = text
        self._notch_drop_notif_is_rx = is_rx
        now = time.monotonic()
        self._notch_drop_notif_start = now
        self._notch_drop_notif_until = now + (duration_ms / 1000.0)
        if hasattr(self, "pill_container"):
            self.pill_container.setVisible(False)
        self._apply_geometry(animate=True)
        self._notch_drop_timer.start(duration_ms)
        self._notch_drop_anim_timer.start()
        self._play_notch_drop_sound(is_rx=is_rx)
        self.update()

    def _clear_notch_drop_notif(self):
        self._notch_drop_notif_until = 0.0
        if hasattr(self, "pill_container"):
            self.pill_container.setVisible(True)
        self._apply_geometry(animate=True)
        self.update()

    def _on_wifi_files_received(self, paths: list):
        if not paths:
            return
        names = [os.path.basename(p) for p in paths]
        self._last_staged_names.update(names)
        label = names[0] if len(names) == 1 else f"{names[0]} (+{len(names) - 1} file)"
        self._trigger_notch_drop_notif("📥 Dari HP", label, is_rx=True, duration_ms=4500)

    def _on_wifi_files_changed(self, items: list):
        cur_names = {it.get("name", "") for it in items if it.get("name")}
        added = [n for n in cur_names if n not in self._last_staged_names]
        self._last_staged_names = cur_names
        if added and time.monotonic() >= getattr(self, "_notch_drop_notif_until", 0.0):
            label = added[0] if len(added) == 1 else f"{added[0]} (+{len(added) - 1} file)"
            self._trigger_notch_drop_notif("📤 Ke HP", label, is_rx=False, duration_ms=3400)

    def _draw_mini_drop_mascot(self, painter: QPainter, notch_right_x: float, notch_center_y: float, is_rx: bool):
        import math
        now = time.monotonic()
        t_start = getattr(self, "_notch_drop_notif_start", now - 0.5)
        t_end = getattr(self, "_notch_drop_notif_until", now + 3.0)
        elapsed = max(0.0, now - t_start)
        remain = max(0.0, t_end - now)

        # Kurva menyembul ke kanan dari balik tepi kanan kapsul notch
        if elapsed < 0.32:
            u = elapsed / 0.32
            c1, c3 = 1.70158, 2.70158
            pop = 1.0 + c3 * ((u - 1.0) ** 3) + c1 * ((u - 1.0) ** 2)
        elif remain < 0.28:
            u = remain / 0.28
            pop = u * u
        else:
            pop = 1.0

        pop = max(0.0, min(1.15, pop))
        if pop <= 0.02:
            return

        bob = math.sin(now * 8.5) * 1.3 * pop
        wave_ang = math.sin(now * 14.5) * 34.0
        # Pusat kepala menyembul keluar ke kanan dari balik bibir kanan notch
        cx = notch_right_x - 8.0 + (23.0 * pop)
        cy = notch_center_y + bob

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        # Bayangan kontak 3D di sepanjang tepi kanan kapsul notch
        shadow_g = QRadialGradient(notch_right_x + 1.0, cy, 18.0)
        shadow_g.setColorAt(0.0, QColor(0, 0, 0, int(145 * min(1.0, pop))))
        shadow_g.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(shadow_g)
        painter.drawEllipse(QRectF(notch_right_x - 3.0, cy - 16.0, 9.0, 32.0))

        # Klip di sebelah kanan garis tepi kapsul notch supaya badan terlihat keluar dari balik notch
        clip_right = QPainterPath()
        clip_right.addRect(QRectF(notch_right_x - 2.0, cy - 36.0, 56.0, 72.0))
        painter.setClipPath(clip_right)

        painter.translate(cx, cy)

        # Insang 3D kiri-kanan
        c_gill_hi = QColor("#FF85B3") if is_rx else QColor("#D8B4FE")
        c_gill_lo = QColor("#BE185D") if is_rx else QColor("#6D28D9")
        for side in (-1, 1):
            for idx, (oy, ang) in enumerate([(-5.5, -24), (-0.5, -4), (4.5, 16)]):
                wiggle = math.sin(now * 10.5 + side + idx * 0.7) * 4.0
                painter.save()
                painter.translate(side * 10.5, oy)
                painter.rotate(side * (ang + wiggle))
                gr = QRectF(0.0 if side > 0 else -7.5, -2.3, 7.5, 4.6)
                gg = QLinearGradient(gr.left(), gr.top(), gr.left(), gr.bottom())
                gg.setColorAt(0.0, c_gill_hi)
                gg.setColorAt(1.0, c_gill_lo)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(gg)
                painter.drawRoundedRect(gr, 2.3, 2.3)
                painter.restore()

        # Tangan kanan 3D melambai ceria di sisi luar
        painter.save()
        painter.translate(10.5, 4.5)
        painter.rotate(-36.0 + wave_ang)
        arm_g = QLinearGradient(0.0, -2.5, 0.0, 3.0)
        arm_g.setColorAt(0.0, QColor("#FFD6E7"))
        arm_g.setColorAt(1.0, QColor("#E11D74"))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(arm_g)
        painter.drawRoundedRect(QRectF(-1.0, -2.4, 9.5, 4.8), 2.4, 2.4)
        painter.restore()

        # Bahu / badan 3D menyembul dari balik notch
        body_g = QRadialGradient(-6.0, 2.0, 15.0)
        body_g.setColorAt(0.0, QColor("#FFC2DC"))
        body_g.setColorAt(0.7, QColor("#FF6FA8"))
        body_g.setColorAt(1.0, QColor("#9D174D"))
        painter.setBrush(body_g)
        painter.drawEllipse(QRectF(-15.0, -6.5, 16.0, 17.0))

        # Kepala 3D Bulat dengan specular highlight & rim shadow
        head_r = QRectF(-12.5, -10.5, 25.0, 21.0)
        sphere_g = QRadialGradient(-4.5, -5.0, 17.5)
        sphere_g.setColorAt(0.0, QColor("#FFF0F6"))
        sphere_g.setColorAt(0.28, QColor("#FFB3D1"))
        sphere_g.setColorAt(0.78, QColor("#FF4D8D"))
        sphere_g.setColorAt(1.0, QColor("#831843"))
        painter.setPen(QPen(QColor(255, 220, 235, 160), 0.8))
        painter.setBrush(sphere_g)
        painter.drawEllipse(head_r)

        # Kilau glossy 3D di dahi
        gloss_g = QRadialGradient(-4.8, -5.8, 5.5)
        gloss_g.setColorAt(0.0, QColor(255, 255, 255, 185))
        gloss_g.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(gloss_g)
        painter.drawEllipse(QRectF(-8.5, -8.5, 8.0, 5.2))

        # Mata 3D glossy + catchlight putih
        for ex in (-4.6, 4.6):
            eye_r = QRectF(ex - 2.1, -2.0, 4.2, 4.6)
            eye_g = QRadialGradient(ex - 0.5, -0.8, 3.0)
            eye_g.setColorAt(0.0, QColor("#3B0764"))
            eye_g.setColorAt(1.0, QColor("#09040F"))
            painter.setBrush(eye_g)
            painter.drawEllipse(eye_r)
            painter.setBrush(QColor(255, 255, 255, 235))
            painter.drawEllipse(QRectF(ex - 1.1, -1.3, 1.5, 1.5))

        # Pipi 3D merona
        for bx in (-7.8, 4.4):
            blush_g = QRadialGradient(bx + 1.7, 1.8, 2.6)
            blush_g.setColorAt(0.0, QColor(255, 20, 100, 155))
            blush_g.setColorAt(1.0, QColor(255, 20, 100, 0))
            painter.setBrush(blush_g)
            painter.drawEllipse(QRectF(bx, 0.5, 3.4, 2.4))

        # Mulut senyum mungil
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor("#4C0519"), 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        smile = QPainterPath()
        smile.moveTo(-1.8, 2.2)
        smile.quadTo(0.0, 4.2, 1.8, 2.2)
        painter.drawPath(smile)

        painter.restore()

        # Tangan kiri 3D bertumpu di bibir kanan kapsul notch (di luar clip agar terlihat mencengkeram pinggiran notch)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        paw_r = QRectF(notch_right_x - 2.5, cy + 4.0, 5.2, 6.2)
        paw_g = QRadialGradient(paw_r.center().x() - 1.0, paw_r.center().y() - 1.0, 4.0)
        paw_g.setColorAt(0.0, QColor("#FFE4F0"))
        paw_g.setColorAt(0.7, QColor("#FF7EB3"))
        paw_g.setColorAt(1.0, QColor("#9D174D"))
        painter.setPen(QPen(QColor(255, 255, 255, 130), 0.6))
        painter.setBrush(paw_g)
        painter.drawRoundedRect(paw_r, 2.4, 2.4)
        painter.restore()

    def _draw_notch_drop_notif(self, painter: QPainter, rect: QRectF, path: QPainterPath):
        if time.monotonic() >= getattr(self, "_notch_drop_notif_until", 0.0):
            return

        # 1. Gambar isi banner di dalam kapsul notch
        painter.save()
        painter.setClipPath(path)

        c1 = QColor("#FF4D8D") if self._notch_drop_notif_is_rx else QColor("#A855F7")
        c2 = QColor("#C084FC") if self._notch_drop_notif_is_rx else QColor("#38BDF8")
        glow = QLinearGradient(rect.left(), rect.top(), rect.right(), rect.bottom())
        glow.setColorAt(0.0, QColor(c1.red(), c1.green(), c1.blue(), 92))
        glow.setColorAt(0.55, QColor(16, 12, 20, 240))
        glow.setColorAt(1.0, QColor(c2.red(), c2.green(), c2.blue(), 62))
        painter.fillRect(rect, glow)

        # Lencana pil arah transfer di kiri dalam kapsul
        badge_w = 84.0
        badge_h = min(22.0, rect.height() - 14.0)
        badge_r = QRectF(rect.left() + 12.0, rect.center().y() - badge_h / 2.0, badge_w, badge_h)
        badge_grad = QLinearGradient(badge_r.left(), badge_r.top(), badge_r.right(), badge_r.bottom())
        badge_grad.setColorAt(0.0, c1)
        badge_grad.setColorAt(1.0, c2)
        bp = QPainterPath()
        bp.addRoundedRect(badge_r, badge_h / 2.0, badge_h / 2.0)
        painter.fillPath(bp, badge_grad)

        f_badge = painter.font()
        f_badge.setPointSize(8)
        f_badge.setBold(True)
        painter.setFont(f_badge)
        painter.setPen(QColor("#FFFFFF"))
        painter.drawText(badge_r, Qt.AlignmentFlag.AlignCenter, self._notch_drop_notif_badge)

        # Nama file di kanan lencana
        txt_r = QRectF(badge_r.right() + 9.0, rect.top() + 2.0, rect.width() - badge_w - 30.0, rect.height() - 4.0)
        f_txt = painter.font()
        f_txt.setPointSize(9)
        f_txt.setBold(True)
        painter.setFont(f_txt)
        painter.setPen(QColor("#F8FAFC"))
        elided = painter.fontMetrics().elidedText(
            self._notch_drop_notif_text, Qt.TextElideMode.ElideRight, int(txt_r.width())
        )
        painter.drawText(txt_r, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, elided)
        painter.restore()

        # 2. Gambar maskot 3D menyembul dari balik tepi atas kapsul notch!
        self._draw_mini_drop_mascot(painter, rect.right(), rect.center().y(), self._notch_drop_notif_is_rx)

    def _target_dimensions(self):
        t = self.cfg["theme"]
        if self.state_mode == "idle":
            if time.monotonic() < getattr(self, "_notch_drop_notif_until", 0.0):
                return max(345, int(t["idle_width"]) + 155), max(40, int(t["idle_height"]) + 4)
            base_w = max(185, int(t["idle_width"]))
            if getattr(self, "_media_playing", False) and self.cfg.get("modules", {}).get("media_player", True):
                base_w = max(315, base_w + 115)
            return base_w, max(34, int(t["idle_height"]))
        elif self.state_mode == "hover":
            return max(320, int(t["idle_width"]) + 150), 38
        elif self.state_mode == "drop":
            return 450, 185
        else:
            return 460, 205

    def _effective_x11_box(self, rect: QRectF) -> tuple[int, int, int, int]:
        _m_cfg = self.cfg.get("mascot", {})
        _m_on = _m_cfg.get("character", "cat") != "off"
        _m_is_bottom = _m_on and str(_m_cfg.get("position", "right")).startswith("bottom")
        has_bubble = time.monotonic() < getattr(self, "_mascot_bubble_until", 0.0)
        has_drop_notif = time.monotonic() < getattr(self, '_notch_drop_notif_until', 0.0)
        top_pad = 34 if (has_drop_notif or (_m_on and not _m_is_bottom)) else 0
        bot_pad = 135 if has_bubble else (34 if _m_is_bottom else 0)
        has_drop_notif = time.monotonic() < getattr(self, '_notch_drop_notif_until', 0.0)
        side_pad = 175 if has_bubble else (56 if (has_drop_notif or _m_on) else 0)
        cx = max(0, int(rect.x() - side_pad))
        cy = max(0, int(rect.y() - top_pad))
        cw = min(int(self.width()) - cx, int(rect.width() + side_pad * 2))
        ch = min(int(self.height()) - cy, int(rect.height() + top_pad + bot_pad))
        return cx, cy, max(1, cw), max(1, ch)

    def _sync_pill_geometry(self):
        if hasattr(self, '_refresh_right_indicator'):
            self._refresh_right_indicator()
        rect = self._pill_rect()
        self.pill_container.setGeometry(int(rect.x()), int(rect.y()), int(rect.width()), int(rect.height()))
        if self.isVisible():
            _m_on = self.cfg.get("mascot", {}).get("character", "cat") != "off"
            top_pad = 24 if _m_on else 0
            has_drop_notif = time.monotonic() < getattr(self, '_notch_drop_notif_until', 0.0)
            side_pad = 195 if time.monotonic() < getattr(self, "_mascot_bubble_until", 0.0) else (56 if (has_drop_notif or _m_on) else 0)
            cx = max(0, int(rect.x() - side_pad))
            cy = max(0, int(rect.y() - top_pad))
            cw = min(self.CANVAS_W - cx, int(rect.width() + side_pad * 2))
            ch = min(self.CANVAS_H - cy, int(rect.height() + top_pad))
            self._apply_x11_clickable_with_popover(*self._effective_x11_box(self._pill_rect()))
        self.update()

    @pyqtProperty(float)

    def bezelProgress(self):
        return self._bezel_alpha

    @bezelProgress.setter
    def bezelProgress(self, val):
        self._bezel_alpha = val
        self.update()

    def _on_maximized_changed(self, is_max: bool):
        self._last_maximized = bool(is_max)
        bezel_mode = self.cfg.get("theme", {}).get("bezel_mode", "adaptive")
        if bezel_mode == "always_black":
            target_val = 1.0
        elif bezel_mode == "transparent":
            target_val = 0.0
        else:
            target_val = 1.0 if is_max else 0.0

        self.anim_bezel = QPropertyAnimation(self, b"bezelProgress")
        self.anim_bezel.setDuration(380)
        self.anim_bezel.setStartValue(self._bezel_alpha)
        self.anim_bezel.setEndValue(target_val)
        self.anim_bezel.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.anim_bezel.start()

    @pyqtProperty(float)
    def notchWidth(self):
        return self._anim_w

    @notchWidth.setter
    def notchWidth(self, val):
        self._anim_w = val
        self._sync_pill_geometry()
        QTimer.singleShot(250, self._sync_pill_geometry)
        QTimer.singleShot(900, self._sync_pill_geometry)

    @pyqtProperty(float)
    def notchHeight(self):
        return self._anim_h

    @notchHeight.setter
    def notchHeight(self, val):
        self._anim_h = val
        self._sync_pill_geometry()

    def _apply_geometry(self, animate: bool = True):
        target_w, target_h = self._target_dimensions()
        self.expanded_container.setVisible(self.state_mode in ["expanded", "drop"])
        if self.state_mode == "expanded":
            self._expanded_at = time.monotonic()
            self._start_active_window_watcher()
            self._update_mic_apps_ui()
            self._update_cam_apps_ui()
            QTimer.singleShot(260, self._refresh_sys_control_badges_async)
        else:
            self._hide_all_right_popovers()

        if not animate:
            self._anim_w = float(target_w)
            self._anim_h = float(target_h)
            self._sync_pill_geometry()
            return

        speed = int(self.cfg["theme"].get("spring_speed", 260))

        self.anim_w = QPropertyAnimation(self, b"notchWidth")
        self.anim_w.setDuration(speed)
        self.anim_w.setStartValue(self._anim_w)
        self.anim_w.setEndValue(float(target_w))
        self.anim_w.setEasingCurve(QEasingCurve.Type.OutBack)

        self.anim_h = QPropertyAnimation(self, b"notchHeight")
        self.anim_h.setDuration(speed)
        self.anim_h.setStartValue(self._anim_h)
        self.anim_h.setEndValue(float(target_h))
        self.anim_h.setEasingCurve(QEasingCurve.Type.OutBack)

        self.anim_w.start()
        self.anim_h.start()

    def _apply_notch_theme(self):
        t = self.cfg.get("theme", {})
        acc = QColor(t.get("accent_color", "#FF4D8D"))
        if not acc.isValid():
            acc = QColor("#FF4D8D")
        sec = QColor(t.get("secondary_color", "#A855F7"))
        if not sec.isValid():
            sec = QColor("#A855F7")

        r, g, b = acc.red(), acc.green(), acc.blue()
        sr, sg, sb = sec.red(), sec.green(), sec.blue()
        hex_c = acc.name().upper()
        sec_hex = sec.name().upper()

        if hasattr(self, "lbl_left_indicator"):
            self.lbl_left_indicator.setStyleSheet(
                f"color: {hex_c}; font-size: 10px; background: transparent;"
            )
        if hasattr(self, "lbl_wifi_ssid"):
            self.lbl_wifi_ssid.setStyleSheet(
                f"color: {sec_hex}; font-size: 11px; font-weight: 700; background: transparent;"
            )

        qss = f"""
            QWidget#NotchPillContainer QPushButton {{
                background-color: rgba(255, 255, 255, 0.085);
                color: #F4F4F5;
                border: 1px solid rgba(255, 255, 255, 0.14);
                border-radius: 13px;
                padding: 3px 11px;
                font-size: 11px;
                font-weight: 600;
            }}
            QWidget#NotchPillContainer QPushButton:hover {{
                background: qlineargradient(
                    x1:0, y1:0, x2:1, y2:0,
                    stop:0 rgba({r}, {g}, {b}, 0.30),
                    stop:1 rgba({sr}, {sg}, {sb}, 0.28)
                );
                border: 1px solid rgba({r}, {g}, {b}, 0.72);
                color: #FFFFFF;
            }}
            QWidget#NotchPillContainer QPushButton:pressed,
            QWidget#NotchPillContainer QPushButton:checked {{
                background: qlineargradient(
                    x1:0, y1:0, x2:1, y2:0,
                    stop:0 rgba({r}, {g}, {b}, 0.45),
                    stop:1 rgba({sr}, {sg}, {sb}, 0.42)
                );
                border: 1px solid {hex_c};
                color: #FFFFFF;
            }}
            QSlider {{
                min-height: 24px;
                max-height: 24px;
                background: transparent;
            }}
            QSlider::groove:horizontal {{
                subcontrol-origin: content;
                height: 6px;
                background: rgba(255, 255, 255, 0.14);
                border-radius: 3px;
            }}
            QWidget#NotchPillContainer QSlider::sub-page:horizontal {{
                background: qlineargradient(
                    x1:0, y1:0, x2:1, y2:0,
                    stop:0 {hex_c}, stop:1 {sec_hex}
                );
                border-radius: 2px;
            }}
            QSlider::handle:horizontal {{
                background: qradialgradient(cx:0.42, cy:0.30, radius:0.85, fx:0.35, fy:0.22, stop:0 rgba(255, 255, 255, 0.85), stop:0.45 rgba(255, 210, 228, 0.42), stop:1 rgba(255, 77, 141, 0.26));
                border: 1.5px solid rgba(255, 255, 255, 0.68);
                width: 26px;
                height: 18px;
                margin: -6px 0px;
                border-radius: 9px;
            }}
            QSlider::handle:horizontal:hover {{
                background: qradialgradient(cx:0.42, cy:0.30, radius:0.85, fx:0.35, fy:0.22, stop:0 rgba(255, 255, 255, 0.95), stop:0.45 rgba(255, 145, 188, 0.58), stop:1 rgba(255, 77, 141, 0.45));
                border: 1.8px solid rgba(255, 160, 200, 0.95);
            }}
                width: 12px;
                height: 12px;
                margin: -4px 0;
                border-radius: 7px;
            }}
            QWidget#NotchPillContainer QLineEdit {{
                background-color: rgba(255, 255, 255, 0.08);
                color: #F4F4F5;
                border: 1px solid rgba({r}, {g}, {b}, 0.48);
                border-radius: 12px;
                padding: 3px 10px;
                font-size: 11px;
            }}
            QWidget#NotchPillContainer QProgressBar {{
                background-color: rgba(255, 255, 255, 0.12);
                border: none;
                border-radius: 3px;
                height: 6px;
            }}
            QWidget#NotchPillContainer QProgressBar::chunk {{
                background: qlineargradient(
                    x1:0, y1:0, x2:1, y2:0,
                    stop:0 {hex_c}, stop:1 {sec_hex}
                );
                border-radius: 3px;
            }}
        """
        if hasattr(self, "pill_container"):
            self.pill_container.setObjectName("NotchPillContainer")
            self.pill_container.setStyleSheet(qss)

    def _merge_local_config(self):
        try:
            if not os.path.exists(self._cfg_path):
                return
            with open(self._cfg_path, "r", encoding="utf-8") as f:
                new_cfg = json.load(f)
            if not isinstance(new_cfg, dict):
                return
            if not isinstance(getattr(self, "cfg", None), dict):
                self.cfg = {}
            for sec, vals in new_cfg.items():
                if isinstance(vals, dict) and isinstance(self.cfg.get(sec), dict):
                    self.cfg[sec].update(vals)
                else:
                    self.cfg[sec] = vals
        except Exception as e:
            print('VIS_ERR:', repr(e), flush=True)

    def _poll_config_mtime_ns(self):
        try:
            if os.path.exists(self._cfg_path):
                m_ns = os.stat(self._cfg_path).st_mtime_ns
                if m_ns != getattr(self, "_cfg_mtime_ns", 0):
                    self._cfg_mtime_ns = m_ns
                    self._reload_config_live()
        except Exception as e:
            print('VIS_ERR:', repr(e), flush=True)

    def _reload_config_live(self, _changed_path=None, preview_seconds: float = 0.0):
        if os.path.exists(self._cfg_path):
            if hasattr(self, "_cfg_watcher") and self._cfg_path not in self._cfg_watcher.files():
                self._cfg_watcher.addPath(self._cfg_path)
            try:
                self._cfg_mtime_ns = os.stat(self._cfg_path).st_mtime_ns
            except Exception:
                pass

        old_t = copy.deepcopy(self.cfg.get("theme", {})) if "copy" in globals() else dict(self.cfg.get("theme", {}))
        old_m_char = self.cfg.get("mascot", {}).get("character", "cat")
        old_m_pos = str(self.cfg.get("mascot", {}).get("position", "right"))

        try:
            self.cfg = load_config()
        except Exception:
            self._merge_local_config()

        self._apply_notch_theme()

        if hasattr(self, "ai") and hasattr(self.ai, "update_config"):
            try:
                self.ai.update_config(self.cfg)
            except Exception:
                pass

        # Hanya set preview jika pengguna secara eksplisit menekan tombol Tes Preview
        if isinstance(preview_seconds, (int, float)) and preview_seconds > 0:
            self._vis_preview_until = time.monotonic() + float(preview_seconds)

        if hasattr(self, "_sync_visualizer_capture"):
            self._sync_visualizer_capture()

        new_t = self.cfg.get("theme", {})
        if new_t.get("bezel_mode") != old_t.get("bezel_mode") and hasattr(self, "_on_maximized_changed"):
            self._on_maximized_changed(getattr(self, "_last_maximized", False))

        new_m_char = self.cfg.get("mascot", {}).get("character", "cat")
        new_m_pos = str(self.cfg.get("mascot", {}).get("position", "right"))
        geom_changed = (
            new_t.get("idle_width") != old_t.get("idle_width")
            or new_t.get("idle_height") != old_t.get("idle_height")
            or new_t.get("offset_x") != old_t.get("offset_x")
            or new_t.get("offset_y") != old_t.get("offset_y")
            or (new_m_char == "off") != (old_m_char == "off")
            or new_m_pos.startswith("bottom") != old_m_pos.startswith("bottom")
        )
        if geom_changed:
            if hasattr(self, "_apply_geometry"):
                self._apply_geometry(animate=True)
            self._position_canvas()
        else:
            self._sync_pill_geometry()

        self._apply_modules_state()
        self.update()

    def _on_audio_energy(self, level: float, kick: float, treble: float, is_active: bool):
        self._audio_level = level
        self._beat_kick = kick
        self._treble_shimmer = treble
        self._audio_active = is_active

    def _check_config_mtime(self):
        self._poll_config_mtime_ns()

    def _sync_visualizer_capture(self):
        vis_style = self.cfg.get("visualizer", {}).get("style", "halo")
        if vis_style == "off":
            if getattr(self, "_vis_capture_active", False):
                self._vis_capture_active = False
                self.visualizer.stop()
                self._on_audio_energy(0.0, 0.0, 0.0, False)
            return
        if not getattr(self, "_vis_capture_active", False):
            self._vis_capture_active = True
            self.visualizer.start()

    def _get_x11_windows(self):
        wins = []
        try:
            root_out = subprocess.check_output(
                ["xprop", "-root", "_NET_CLIENT_LIST"],
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=0.3,
            )
            wids = re.findall(r"0x[0-9a-fA-F]+", root_out)
            for wid in wids:
                info = subprocess.check_output(
                    ["xprop", "-id", wid, "_NET_WM_PID", "WM_CLASS", "_NET_WM_NAME", "WM_NAME"],
                    stderr=subprocess.DEVNULL,
                    text=True,
                    timeout=0.2,
                )
                m_pid = re.search(r"_NET_WM_PID\(CARDINAL\)\s*=\s*(\d+)", info)
                m_cls = re.search(r'WM_CLASS\(STRING\)\s*=\s*"([^"]+)"(?:,\s*"([^"]+)")?', info)
                m_title = re.search(r'(?:_NET_WM_NAME|WM_NAME)\([^)]+\)\s*=\s*"([^"]+)"', info)
                pid = m_pid.group(1) if m_pid else ""
                cls_str = " ".join([g for g in (m_cls.groups() if m_cls else ()) if g]).lower()
                title = m_title.group(1).strip() if m_title else ""
                if title:
                    wins.append({"pid": pid, "cls": cls_str, "title": title})
        except Exception as e:
            print('VIS_ERR:', repr(e), flush=True)
        return wins

    def _clean_detail_title(self, raw_title: str, app_name: str) -> str:
        t = raw_title.strip()
        for suffix in [
            " - Brave", " - Google Chrome", " - Chromium",
            " — Mozilla Firefox", " - Mozilla Firefox", " - Microsoft Edge",
            " - Opera"
        ]:
            if t.endswith(suffix):
                t = t[:-len(suffix)].strip()
        t = re.sub(r"\s*-\s*(Audio recording|Recording).*$", "", t, flags=re.IGNORECASE).strip()
        if not t or t.lower() == app_name.lower():
            return ""
        return t

    def _resolve_browser_media_details(self, app_name: str, bin_name: str, pid: str, x11_wins: list, cache_key: str) -> list:
        app_low = app_name.lower()
        bin_low = bin_name.lower()
        media_keywords = ["meet", "zoom", "call", "mic", "cam", "discord", "huddle", "voice", "record", "teams", "webex", "jitsi", "omegle", "stream"]
        ignore_keywords = ["gemini", "chatgpt", "claude", "github", "stackoverflow", "new tab", "tab baru", "settings", "pengaturan"]

        matched_titles = []
        for w in x11_wins:
            if (pid and w["pid"] == pid) or (app_low in w["cls"]) or (bin_low in w["cls"]) or (app_low in w["title"].lower()):
                cleaned = self._clean_detail_title(w["title"], app_name)
                if cleaned and cleaned not in matched_titles:
                    matched_titles.append(cleaned)

        if not hasattr(self, "_browser_media_tab_cache"):
            self._browser_media_tab_cache = {}

        # Cari tab yang punya kata kunci panggilan/mic/cam (misal: "Meet - ezb-qjxv-fba")
        media_tabs = [t for t in matched_titles if any(k in t.lower() for k in media_keywords)]
        if media_tabs:
            self._browser_media_tab_cache[cache_key] = media_tabs
            return media_tabs

        # Jika saat ini user pindah ke tab lain (misal Gemini), gunakan tab media terakhir yang masih aktif stream-nya!
        cached = self._browser_media_tab_cache.get(cache_key)
        if cached:
            return cached

        # Jika belum ada di cache, saring judul yang jelas bukan tab panggilan/mic
        filtered = [t for t in matched_titles if not any(ig in t.lower() for ig in ignore_keywords)]
        if filtered:
            self._browser_media_tab_cache[cache_key] = filtered
            return filtered

        return [f"Tab latar belakang aktif ({app_name})"]

    def _get_mic_using_apps(self):
        items = []
        try:
            env = os.environ.copy()
            env["LC_ALL"] = "C"
            so_out = subprocess.check_output(
                ["pactl", "list", "source-outputs"],
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=0.5,
                env=env,
            )
            x11_wins = self._get_x11_windows()

            for blk in so_out.split("Source Output #")[1:]:
                low = blk.lower()
                if any(skip in low for skip in ["org.gnome.shell", "cinnamon"]):
                    continue

                m_app = re.search(r'application\.name\s*=\s*"([^"]+)"', blk)
                m_bin = re.search(r'application\.process\.binary\s*=\s*"([^"]+)"', blk)
                m_media = re.search(r'media\.name\s*=\s*"([^"]+)"', blk)
                m_pid = re.search(r'application\.process\.id\s*=\s*"([^"]+)"', blk)

                raw_name = (m_app.group(1) if m_app else (m_bin.group(1) if m_bin else "Aplikasi Aktif")).strip()
                bin_name = m_bin.group(1).strip() if m_bin else raw_name

                if "parec" in raw_name.lower():
                    app_name = "Notch Beat"
                    category = "Sistem Audio"
                    details = ["Visualizer Beat (@DEFAULT_SINK@.monitor)"]
                else:
                    app_name = raw_name[:-6].strip() if raw_name.lower().endswith(" input") else raw_name
                    category = "Browser / Web" if any(b in app_name.lower() for b in ["brave", "chrome", "chromium", "firefox", "edge", "opera"]) else "Aplikasi"
                    details = []
                    pid = m_pid.group(1).strip() if m_pid else ""
                    app_low = app_name.lower()
                    bin_low = bin_name.lower()

                    if category == "Browser / Web":
                        details.extend(self._resolve_browser_media_details(app_name, bin_name, pid, x11_wins, f"mic:{app_low}"))
                    else:
                        for w in x11_wins:
                            if (pid and w["pid"] == pid) or (app_low in w["cls"]) or (bin_low in w["cls"]) or (app_low in w["title"].lower()):
                                cleaned = self._clean_detail_title(w["title"], app_name)
                                if cleaned and cleaned not in details:
                                    details.append(cleaned)

                    if not details and m_media:
                        m_val = m_media.group(1).strip()
                        if m_val.lower() not in ["recordstream", "audiostream", "input", "capture", app_low]:
                            cleaned = self._clean_detail_title(m_val, app_name)
                            if cleaned:
                                details.append(cleaned)

                    if not details:
                        details.append(f"Proses: {bin_name}")

                if not any(it["name"] == app_name for it in items):
                    items.append({"name": app_name, "category": category, "details": details})
        except Exception as e:
            print("Mic scan err:", e, flush=True)
        return items

    def _get_cam_using_apps(self):
        items = []
        try:
            video_devs = set(glob.glob("/dev/video*"))
            if not video_devs:
                return items

            cam_pids = set()
            for proc_fd in glob.glob("/proc/[0-9]*/fd/*"):
                try:
                    target = os.readlink(proc_fd)
                    if target in video_devs:
                        pid = proc_fd.split("/")[2]
                        cam_pids.add(pid)
                except Exception:
                    continue

            if not cam_pids:
                return items

            x11_wins = self._get_x11_windows()
            for pid in sorted(cam_pids):
                try:
                    comm_path = f"/proc/{pid}/comm"
                    cmdline_path = f"/proc/{pid}/cmdline"
                    comm = open(comm_path).read().strip() if os.path.exists(comm_path) else "Aplikasi"
                    cmdline = open(cmdline_path, "rb").read().replace(b"\x00", b" ").decode("utf-8", "ignore").strip()
                except Exception:
                    comm, cmdline = "Aplikasi", ""

                low_all = f"{comm} {cmdline}".lower()
                if "brave" in low_all:
                    app_name = "Brave"
                elif "chrome" in low_all and "chromium" not in low_all:
                    app_name = "Google Chrome"
                elif "chromium" in low_all:
                    app_name = "Chromium"
                elif "firefox" in low_all:
                    app_name = "Firefox"
                elif "edge" in low_all:
                    app_name = "Microsoft Edge"
                elif "zoom" in low_all:
                    app_name = "Zoom"
                elif "obs" in low_all:
                    app_name = "OBS Studio"
                elif "cheese" in low_all:
                    app_name = "Cheese"
                elif "guvcview" in low_all:
                    app_name = "Guvcview"
                elif "discord" in low_all:
                    app_name = "Discord"
                elif "telegram" in low_all:
                    app_name = "Telegram"
                else:
                    app_name = comm.capitalize()

                category = "Browser / Web" if any(b in app_name.lower() for b in ["brave", "chrome", "chromium", "firefox", "edge", "opera"]) else "Aplikasi"
                details = []
                app_low = app_name.lower()

                if category == "Browser / Web":
                    details.extend(self._resolve_browser_media_details(app_name, comm, pid, x11_wins, f"cam:{app_low}"))
                else:
                    for w in x11_wins:
                        if w["pid"] == pid or app_low in w["cls"] or app_low in w["title"].lower():
                            cleaned = self._clean_detail_title(w["title"], app_name)
                            if cleaned and cleaned not in details:
                                details.append(cleaned)
                if not details:
                    details.append(f"Proses: {comm} (PID {pid})")

                if not any(it["name"] == app_name for it in items):
                    items.append({"name": app_name, "category": category, "details": details})
        except Exception as e:
            print("Cam scan err:", e, flush=True)
        return items

    def _set_popover_content_visible(self, pop: QWidget, visible: bool):
        try:
            card = pop.findChild(QFrame)
            if card is not None:
                for child in card.findChildren(QWidget, options=Qt.FindChildOption.FindDirectChildrenOnly):
                    child.setVisible(visible)
        except Exception as e:
            print('VIS_ERR:', repr(e), flush=True)

    def _smooth_hide_popover(self, pop: QWidget):
        if pop is None or not pop.isVisible():
            return
        if getattr(pop, "_is_hiding", False):
            return
        pop._is_hiding = True

        scr = QApplication.primaryScreen().geometry()
        pill_w = getattr(self, "_anim_w", 460)
        notch_right_edge = int((scr.width() + pill_w) / 2) - 16
        y_anchor = self.y() + 12

        # Sembunyikan teks/tombol saat menyusut jadi tetesan air bulat
        self._set_popover_content_visible(pop, False)

        cur_rect = pop.geometry()
        end_rect = QRect(notch_right_edge, y_anchor, 34, 34)

        anim = QPropertyAnimation(pop, b"geometry", pop)
        anim.setDuration(220)
        anim.setStartValue(cur_rect)
        anim.setEndValue(end_rect)
        anim.setEasingCurve(QEasingCurve.Type.InBack)

        def _done():
            pop._is_hiding = False
            pop.hide()
            self._set_popover_content_visible(pop, True)
            self.update()

        anim.finished.connect(_done)
        pop._pop_anim = anim
        anim.start()


    def _position_right_popover(self, pop: QWidget, width: int):
        pop._is_hiding = False
        self._set_popover_content_visible(pop, True)
        pop.setMinimumWidth(0)
        pop.setMaximumWidth(width)
        pop.adjustSize()

        scr = QApplication.primaryScreen().geometry()
        pill_w = getattr(self, "_anim_w", 460)
        notch_right_edge = int((scr.width() + pill_w) / 2)
        x_pos = notch_right_edge + 14
        if x_pos + width > scr.width() - 10:
            x_pos = scr.width() - (width + 10)
        y_pos = self.y() + 8
        target_h = pop.sizeHint().height()
        target_rect = QRect(x_pos, y_pos, width, target_h)

        if not pop.isVisible():
            # Tahap 1: Tetesan air bulat kecil menyembul keluar dari sisi kanan Notch
            self._set_popover_content_visible(pop, False)
            start_rect = QRect(notch_right_edge - 18, self.y() + 12, 34, 34)
            pop.setGeometry(start_rect)
            pop.show()
            pop.raise_()
            self.update()

            curve = QEasingCurve(QEasingCurve.Type.OutBack)
            curve.setOvershoot(1.12)

            anim = QPropertyAnimation(pop, b"geometry", pop)
            anim.setDuration(310)
            anim.setStartValue(start_rect)
            anim.setEndValue(target_rect)
            anim.setEasingCurve(curve)
    
            # Munculkan isi konten setelah tetesan lepas dari jembatan cairan (~125ms)
            QTimer.singleShot(125, lambda: self._set_popover_content_visible(pop, True) if pop.isVisible() and not getattr(pop, "_is_hiding", False) else None)

            def _lock_width():
                if pop.isVisible() and not getattr(pop, "_is_hiding", False):
                    pop.setFixedWidth(width)
                    self._set_popover_content_visible(pop, True)
                self.update()

            anim.finished.connect(_lock_width)
            pop._pop_anim = anim
            anim.start()
        else:
            pop.setFixedWidth(width)
            self._set_popover_content_visible(pop, True)
            anim = QPropertyAnimation(pop, b"geometry", pop)
            anim.setDuration(180)
            anim.setStartValue(pop.geometry())
            anim.setEndValue(target_rect)
            anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            pop._pop_anim = anim
            anim.start()
            pop.raise_()


    def _get_bat_threshold(self) -> int:
        try:
            with open("/sys/class/power_supply/BAT0/charge_control_end_threshold", "r") as f:
                return int(f.read().strip())
        except Exception:
            return 100

    def _set_bat_threshold(self, val: int):
        val = max(50, min(100, int(val)))
        try:
            subprocess.run(["sudo", "-n", "/usr/local/bin/set-battery-threshold", str(val)], check=False, timeout=2)
        except Exception as e:
            print('VIS_ERR:', repr(e), flush=True)
        self._refresh_sys_control_badges()

    def _apply_x11_clickable_with_popover(self, x: int, y: int, w: int, h: int):
        extra = []
        pw = getattr(self, "_liquid_popover_win", None)
        if pw is not None and pw.isVisible():
            pw.sync_position()
            g = pw.geometry()
            need_h = g.bottom() + 14
            if self.height() < need_h:
                self.setFixedHeight(need_h)
            extra.append((g.x(), g.y(), g.width(), g.height()))
        qw = getattr(self, "_qr_second_notch", None)
        if qw is not None and qw.isVisible():
            qw.sync_position()
            qg = qw.geometry()
            need_qh = qg.bottom() + 14
            if self.height() < need_qh:
                self.setFixedHeight(need_qh)
            extra.append((qg.x(), qg.y(), qg.width(), qg.height()))
        self.x11_shaper.set_clickable_rect(int(self.winId()), x, y, w, h, extra_rects=extra)

    def _update_mask(self):
        try:
            aw = getattr(self, "_ai_second_notch_win", None)
            if aw is not None and aw.isVisible():
                aw.sync_position()
            r = self._pill_rect().toRect()
            self._apply_x11_clickable_with_popover(r.x(), r.y(), r.width(), r.height())
        except Exception:
            pass

    def _get_liquid_popover(self):
        pop = getattr(self, "_liquid_popover_win", None)
        if pop is None:
            pop = LiquidPopoverWindow(self)
            self._liquid_popover_win = pop
        return pop

    def _hide_all_right_popovers(self, except_attr: str = ""):
        pop = getattr(self, "_liquid_popover_win", None)
        if pop is not None and pop.isVisible():
            pop.hide_smooth()
        qw = getattr(self, "_qr_second_notch", None)
        if qw is not None and qw.isVisible():
            qw.hide_notch()
        aw = getattr(self, "_ai_second_notch_win", None)
        if aw is not None and aw.isVisible():
            aw.hide_smooth()

    def _toggle_wifi_detail_popover(self):
        self._get_liquid_popover().toggle("wifi")

    def _toggle_bt_detail_popover(self):
        self._get_liquid_popover().toggle("bt")

    def _toggle_pwrmode_detail_popover(self):
        self._get_liquid_popover().toggle("pwrmode")

    def _toggle_batlimit_detail_popover(self):
        self._get_liquid_popover().toggle("batlimit")

    def _toggle_mic_detail_popover(self):
        self._get_liquid_popover().toggle("mic")

    def _toggle_cam_detail_popover(self):
        self._get_liquid_popover().toggle("cam")

    def _toggle_power_detail_popover(self):
        self._get_liquid_popover().toggle("power")

    def _get_ai_second_notch(self):
        win = getattr(self, "_ai_second_notch_win", None)
        if win is None:
            from modules.ai_chat_ui import AiSecondNotchWindow
            win = AiSecondNotchWindow(self, self.ai)
            self._ai_second_notch_win = win
        return win

    def _toggle_ai_detail_popover(self):
        self._get_ai_second_notch().toggle_notch()

    def _refresh_sys_control_badges_async(self):
        import threading
        if getattr(self, "_refreshing_sys_badges", False):
            return
        self._refreshing_sys_badges = True

        def _worker():
            wifi_ssid = ""
            bt_on = False
            pm = "balanced"
            lim = self._get_bat_threshold()
            try:
                out = subprocess.check_output(["nmcli", "-t", "-f", "ACTIVE,SSID", "dev", "wifi"], stderr=subprocess.DEVNULL, text=True, timeout=0.6)
                for ln in out.splitlines():
                    if ln.startswith("yes:"):
                        wifi_ssid = ln.split(":", 1)[1].strip()
                        break
            except Exception:
                pass
            try:
                bt_out = subprocess.check_output(["bluetoothctl", "show"], stderr=subprocess.DEVNULL, text=True, timeout=0.5)
                bt_on = "Powered: yes" in bt_out
            except Exception:
                pass
            try:
                pm = subprocess.check_output(["powerprofilesctl", "get"], stderr=subprocess.DEVNULL, text=True, timeout=0.5).strip()
            except Exception:
                pass

            def _apply():
                self._refreshing_sys_badges = False
                if hasattr(self, "btn_wifi_menu"):
                    if wifi_ssid:
                        short_ssid = wifi_ssid[:10] + "…" if len(wifi_ssid) > 10 else wifi_ssid
                        self.btn_wifi_menu.setText(f"📶 {short_ssid}")
                    else:
                        self.btn_wifi_menu.setText("📶 Wi-Fi")
                if hasattr(self, "btn_bt_menu"):
                    self.btn_bt_menu.setText("ᛒ On" if bt_on else "ᛒ Off")
                if hasattr(self, "btn_pwrmode_menu"):
                    label_map = {"power-saver": "🌿 Hemat", "balanced": "⚖ Seimbang", "performance": "🚀 Kencang"}
                    self.btn_pwrmode_menu.setText(label_map.get(pm, "⚡ Mode"))
                if hasattr(self, "btn_batlimit_menu"):
                    self.btn_batlimit_menu.setText(f"🔋 {lim}%")

            QTimer.singleShot(0, _apply)

        threading.Thread(target=_worker, daemon=True).start()

    def _refresh_sys_control_badges(self):
        self._refresh_sys_control_badges_async()




    def _toggle_wifi_radio(self):
        try:
            st = subprocess.check_output(["nmcli", "radio", "wifi"], stderr=subprocess.DEVNULL, text=True, timeout=0.5).strip()
            subprocess.run(["nmcli", "radio", "wifi", "off" if st == "enabled" else "on"], check=False, timeout=2)
        except Exception as e:
            print('VIS_ERR:', repr(e), flush=True)
        self._refresh_sys_control_badges()
        self._show_wifi_detail_popover()

    def _connect_wifi_ssid(self, ssid: str, sec: str):
        res = subprocess.run(["nmcli", "dev", "wifi", "connect", ssid], capture_output=True, text=True, timeout=8)
        if res.returncode != 0 and sec:
            pwd, ok = QInputDialog.getText(self, "Kata Sandi Wi-Fi", f"Masukkan kata sandi untuk {ssid}:")
            if ok and pwd:
                subprocess.run(["nmcli", "dev", "wifi", "connect", ssid, "password", pwd], check=False, timeout=10)
        self._refresh_sys_control_badges()
        self._show_wifi_detail_popover()



    def _toggle_bt_power(self):
        try:
            bt_show = subprocess.check_output(["bluetoothctl", "show"], stderr=subprocess.DEVNULL, text=True, timeout=0.5)
            cmd = "off" if "Powered: yes" in bt_show else "on"
            subprocess.run(["bluetoothctl", "power", cmd], check=False, timeout=2)
        except Exception as e:
            print('VIS_ERR:', repr(e), flush=True)
        self._refresh_sys_control_badges()
        self._show_bt_detail_popover()

    def _toggle_bt_device(self, mac: str, is_connected: bool):
        subprocess.Popen(["bluetoothctl", "disconnect" if is_connected else "connect", mac])
        QTimer.singleShot(1200, self._show_bt_detail_popover)



    def _apply_power_profile(self, profile: str):
        subprocess.run(["powerprofilesctl", "set", profile], check=False, timeout=2)
        self._refresh_sys_control_badges()
        self._show_pwrmode_detail_popover()

    def _read_cpu_temp(self) -> float | None:
        temps = []
        for z in sorted(glob.glob("/sys/class/thermal/thermal_zone*/temp")):
            try:
                zdir = os.path.dirname(z)
                ztype = ""
                tpath = os.path.join(zdir, "type")
                if os.path.exists(tpath):
                    ztype = open(tpath, "r", encoding="utf-8").read().strip().lower()
                val = int(open(z, "r", encoding="utf-8").read().strip())
                if val > 1000:
                    val = val / 1000.0
                if 10.0 <= val <= 125.0:
                    if any(k in ztype for k in ("x86_pkg", "cpu", "tctl", "core", "acpitz")):
                        return val
                    temps.append(val)
            except Exception:
                pass
        if temps:
            return max(temps)
        try:
            out = subprocess.check_output(["sensors"], text=True, stderr=subprocess.DEVNULL, timeout=1.0)
            import re as _re
            m = _re.search(r'(?:Package id 0|Tctl|Core 0|temp1):\s*\+?([0-9]+(?:\.[0-9]+)?)°C', out)
            if m:
                return float(m.group(1))
        except Exception:
            pass
        return None

    def _read_system_brightness(self) -> int:
        try:
            bdirs = sorted(glob.glob("/sys/class/backlight/*"))
            for bd in bdirs:
                cur_p = os.path.join(bd, "brightness")
                max_p = os.path.join(bd, "max_brightness")
                if os.path.exists(cur_p) and os.path.exists(max_p):
                    cur_v = float(open(cur_p, "r").read().strip())
                    max_v = float(open(max_p, "r").read().strip())
                    if max_v > 0:
                        return max(5, min(100, int(round((cur_v / max_v) * 100))))
        except Exception:
            pass
        return 80

    def _on_brightness_slider_changed(self, val: int):
        if hasattr(self, "lbl_bright_val"):
            self.lbl_bright_val.setText(f"{val}%")
        if getattr(self, "_syncing_bright", False):
            return
        val = max(1, min(100, int(val)))
        # 1. Jalur D-Bus bawaan GNOME / Cinnamon Power Daemon (hardware backlight + OSD sistem)
        for dest, path in (
            ("org.gnome.SettingsDaemon.Power", "/org/gnome/SettingsDaemon/Power"),
            ("org.cinnamon.SettingsDaemon.Power", "/org/cinnamon/SettingsDaemon/Power"),
        ):
            try:
                res = subprocess.run(
                    [
                        "gdbus", "call", "--session",
                        "--dest", dest,
                        "--object-path", path,
                        "--method", "org.freedesktop.DBus.Properties.Set",
                        f"{dest}.Screen", "Brightness", f"<int32 {val}>"
                    ],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=0.5
                )
                if res.returncode == 0:
                    return
            except Exception:
                pass
        # 2. Jalur hardware backlight langsung via brightnessctl / sysfs
        try:
            subprocess.Popen(["brightnessctl", "-q", "set", f"{val}%"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
        except Exception:
            pass
        for bd in sorted(glob.glob("/sys/class/backlight/*")):
            cur_p = os.path.join(bd, "brightness")
            max_p = os.path.join(bd, "max_brightness")
            if os.path.exists(cur_p) and os.path.exists(max_p) and os.access(cur_p, os.W_OK):
                try:
                    max_v = int(open(max_p, "r").read().strip())
                    target = max(1, int(round((val / 100.0) * max_v)))
                    with open(cur_p, "w") as f:
                        f.write(str(target))
                    return
                except Exception:
                    pass

    def _refresh_temp_and_brightness(self):
        t = self._read_cpu_temp()
        if hasattr(self, "lbl_cpu_temp"):
            if t is not None:
                ti = int(round(t))
                col = "#F87171" if ti >= 80 else ("#FBBF24" if ti >= 65 else "#34D399")
                self.lbl_cpu_temp.setText(f"🌡 {ti}°C")
                self.lbl_cpu_temp.setStyleSheet(f"color: {col}; font-size: 11px; font-weight: 700; margin-right: 6px;")
            else:
                self.lbl_cpu_temp.setText("🌡 N/A")
        if hasattr(self, "slider_bright") and not self.slider_bright.isSliderDown():
            cur_b = self._read_system_brightness()
            if abs(cur_b - self.slider_bright.value()) >= 2:
                self._syncing_bright = True
                self.slider_bright.setValue(cur_b)
                self._syncing_bright = False

    def _read_ac_plugged(self) -> bool:
        if sys.platform == 'win32':
            return _win_read_battery()[1]
        for ps in sorted(glob.glob("/sys/class/power_supply/*")):
            try:
                t_p = os.path.join(ps, "type")
                ptype = open(t_p, "r").read().strip().lower() if os.path.exists(t_p) else ""
                if ptype == "mains":
                    on_p = os.path.join(ps, "online")
                    if os.path.exists(on_p) and open(on_p, "r").read().strip() == "1":
                        return True
                elif ptype == "battery":
                    st_p = os.path.join(ps, "status")
                    if os.path.exists(st_p):
                        st = open(st_p, "r").read().strip().lower()
                        if st in ("charging", "full"):
                            return True
            except Exception:
                pass
        return False

    def _read_battery_pct(self) -> int:
        if sys.platform == 'win32':
            return _win_read_battery()[0]
        for ps in sorted(glob.glob("/sys/class/power_supply/*")):
            try:
                cap_p = os.path.join(ps, "capacity")
                if os.path.exists(cap_p):
                    return max(0, min(100, int(open(cap_p, "r").read().strip())))
            except Exception:
                pass
        return 100

    def _set_right_indicator_opacity(self, val: float):
        eff = getattr(self, "_right_ind_opacity", None)
        if eff is not None:
            eff.setOpacity(max(0.0, min(1.0, float(val))))

    def _play_charging_sound(self, unplug: bool = False, force: bool = False):
        cs = self.cfg.get("charge_sound", {})
        if not force:
            if unplug and not cs.get("unplug_enabled", True):
                return
            if not unplug and not cs.get("plug_enabled", True):
                return

        style = str(cs.get("unplug_style", "warm_down") if unplug else cs.get("plug_style", "fmaj9"))
        vol = max(0.05, min(1.0, float(cs.get("volume", 0.85))))
        fade_ms = max(100, min(800, int(cs.get("fade_out_ms", 420))))

        def _worker():
            try:
                wav_path = f"/tmp/linux_notch_csnd_{'u' if unplug else 'p'}_{style}_{int(vol*100)}_{fade_ms}.wav"
                if not os.path.exists(wav_path):
                    sr = 44100
                    dur = 1.30 if unplug else 1.45
                    n_samples = int(sr * dur)
                    frames = bytearray()

                    if unplug:
                        if style == "soft_down":
                            notes = [(783.99, 0.02, 0.34, 3.8), (587.33, 0.20, 0.38, 2.6)]
                            bass_notes = [(146.83, 0.20, 0.28, 2.8)]
                        elif style == "gentle_bell":
                            notes = [(1046.50, 0.02, 0.32, 4.0), (783.99, 0.18, 0.38, 2.5)]
                            bass_notes = [(196.00, 0.18, 0.26, 2.8)]
                        else:  # warm_down
                            notes = [
                                (1318.51, 0.02, 0.28, 4.5),
                                (1046.50, 0.15, 0.28, 4.2),
                                (880.00,  0.29, 0.40, 2.6),
                            ]
                            bass_notes = [(220.00, 0.29, 0.32, 2.8)]
                    else:
                        if style == "glass":
                            notes = [
                                (1046.50, 0.02, 0.30, 5.2),
                                (1318.51, 0.09, 0.30, 5.0),
                                (1567.98, 0.16, 0.34, 4.4),
                                (2093.00, 0.24, 0.36, 3.0),
                            ]
                            bass_notes = [(130.81, 0.02, 0.34, 4.5)]
                        elif style == "chime":
                            notes = [
                                (659.25, 0.02, 0.36, 4.5),
                                (987.77, 0.13, 0.42, 3.0),
                            ]
                            bass_notes = [(164.81, 0.02, 0.26, 4.0)]
                        elif style == "cyber":
                            notes = [
                                (523.25, 0.02, 0.28, 4.5),
                                (783.99, 0.10, 0.30, 4.2),
                                (1174.66, 0.19, 0.34, 3.6),
                                (1567.98, 0.29, 0.40, 2.5),
                            ]
                            bass_notes = [(130.81, 0.02, 0.36, 3.8), (196.00, 0.29, 0.32, 2.8)]
                        else:  # fmaj9
                            notes = [
                                (698.46,  0.02, 0.30, 4.2),
                                (880.00,  0.14, 0.28, 4.2),
                                (1046.50, 0.26, 0.30, 3.9),
                                (1318.51, 0.40, 0.46, 2.3),
                            ]
                            bass_notes = [(174.61, 0.02, 0.30, 3.5), (261.63, 0.40, 0.38, 2.5)]

                    fade_sec = fade_ms / 1000.0
                    for i in range(n_samples):
                        t = i / sr
                        sample = 0.0
                        for freq, start_t, amp, decay in notes:
                            if t >= start_t:
                                td = t - start_t
                                atk = 0.5 * (1.0 - math.cos(math.pi * min(1.0, td / 0.045)))
                                env = atk * math.exp(-td * decay)
                                mod = 0.16 * math.exp(-td * 12.0) * math.sin(2.0 * math.pi * (freq * 2.0) * td)
                                tone = (
                                    math.sin(2.0 * math.pi * freq * td + mod)
                                    + 0.14 * math.sin(2.0 * math.pi * (freq * 2.0) * td) * math.exp(-td * 8.0)
                                )
                                sample += tone * amp * env
                        for b_freq, b_start, b_amp, b_decay in bass_notes:
                            if t >= b_start:
                                td = t - b_start
                                atk_b = 0.5 * (1.0 - math.cos(math.pi * min(1.0, td / 0.060)))
                                env_b = atk_b * math.exp(-td * b_decay)
                                sample += math.sin(2.0 * math.pi * b_freq * td) * b_amp * env_b

                        m_in = 0.5 * (1.0 - math.cos(math.pi * min(1.0, t / 0.035)))
                        rem = max(0.0, dur - t)
                        m_out = 0.5 * (1.0 - math.cos(math.pi * min(1.0, rem / fade_sec)))
                        sample = math.tanh(sample * 1.1) * (0.88 * vol) * m_in * m_out
                        frames.extend(struct.pack("<h", int(sample * 32767)))

                    with wave.open(wav_path, "wb") as wf:
                        wf.setnchannels(1)
                        wf.setsampwidth(2)
                        wf.setframerate(sr)
                        wf.writeframes(frames)

                for cmd in (
                    ["pw-play", wav_path],
                    ["paplay", wav_path],
                    ["aplay", "-q", wav_path],
                ):
                    if subprocess.run(["which", cmd[0]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0:
                        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                        return
            except Exception:
                pass
        import threading
        threading.Thread(target=_worker, daemon=True).start()

    def _trigger_charging_lightning(self, play_sound: bool = True):
        ca = self.cfg.get("charge_anim", {})
        if play_sound:
            self._play_charging_sound(unplug=False, force=False)
        if not ca.get("enabled", True):
            return
        now = time.monotonic()
        dur = max(0.8, min(6.0, float(ca.get("plug_duration", 2.6))))
        self._charge_anim_mode = "charge"
        self._charge_pct = self._read_battery_pct()
        self._charge_anim_start = now
        self._charge_anim_until = now + dur
        self._set_right_indicator_opacity(0.0)
        if not self._charge_anim_timer.isActive():
            self._charge_anim_timer.start()
        self.update()

    def _trigger_unplug_anim(self, play_sound: bool = True):
        ca = self.cfg.get("charge_anim", {})
        if play_sound:
            self._play_charging_sound(unplug=True, force=False)
        if not ca.get("enabled", True):
            return
        now = time.monotonic()
        dur = max(0.8, min(6.0, float(ca.get("unplug_duration", 2.2))))
        self._charge_anim_mode = "unplug"
        self._charge_pct = self._read_battery_pct()
        self._charge_anim_start = now
        self._charge_anim_until = now + dur
        self._set_right_indicator_opacity(0.0)
        if not self._charge_anim_timer.isActive():
            self._charge_anim_timer.start()
        self.update()

    def _poll_charger_state(self):
        plugged = self._read_ac_plugged()
        last = getattr(self, "_last_ac_plugged", False)
        if plugged and not last:
            self._trigger_charging_lightning(play_sound=True)
        elif not plugged and last:
            self._trigger_unplug_anim(play_sound=True)
        self._last_ac_plugged = plugged

    def _tick_charge_anim(self):
        now = time.monotonic()
        until = getattr(self, "_charge_anim_until", 0.0)
        if now >= until:
            self._charge_anim_timer.stop()
            self._set_right_indicator_opacity(1.0)
        self.update()

    def _draw_charging_lightning(self, painter: QPainter, rect: QRectF, path: QPainterPath):
        now = time.monotonic()
        until = getattr(self, "_charge_anim_until", 0.0)
        if now >= until:
            self._set_right_indicator_opacity(1.0)
            return

        start = getattr(self, "_charge_anim_start", now)
        dur = max(0.1, until - start)
        t = max(0.0, min(1.0, (now - start) / dur))
        is_unplug = getattr(self, "_charge_anim_mode", "charge") == "unplug"
        ca = self.cfg.get("charge_anim", {})
        glow_mult = max(0.2, min(1.5, float(ca.get("glow_intensity", 1.0))))
        show_sweep = bool(ca.get("show_sweep", True))
        show_sparks = bool(ca.get("show_sparks", True))

        # Palet warna dinamis dari setting CC
        if is_unplug:
            pal = str(ca.get("unplug_palette", "amber_rose"))
            if pal == "cool_slate":
                c1, c2, c_txt = QColor(148, 163, 184), QColor(56, 189, 248), QColor(224, 242, 254)
            elif pal == "theme":
                c1 = QColor(self.cfg["theme"].get("secondary_color", "#A855F7"))
                c2 = QColor(self.cfg["theme"].get("accent_color", "#FF4D8D"))
                c_txt = QColor(243, 232, 255)
            else:  # amber_rose
                c1, c2, c_txt = QColor(251, 146, 60), QColor(244, 63, 94), QColor(254, 215, 170)
        else:
            pal = str(ca.get("plug_palette", "emerald_gold"))
            if pal == "cyber_cyan":
                c1, c2, c_txt = QColor(34, 211, 238), QColor(59, 130, 246), QColor(207, 250, 254)
            elif pal == "theme":
                c1 = QColor(self.cfg["theme"].get("accent_color", "#FF4D8D"))
                c2 = QColor(self.cfg["theme"].get("secondary_color", "#A855F7"))
                c_txt = QColor(255, 228, 230)
            elif pal == "royal_violet":
                c1, c2, c_txt = QColor(192, 132, 252), QColor(244, 114, 182), QColor(243, 232, 255)
            else:  # emerald_gold
                c1, c2, c_txt = QColor(250, 204, 21), QColor(16, 185, 129), QColor(167, 243, 208)

        def _smoothstep(edge0, edge1, x):
            u = max(0.0, min(1.0, (x - edge0) / max(1e-6, edge1 - edge0)))
            return u * u * (3.0 - 2.0 * u)

        fade_in = _smoothstep(0.0, 0.14, t)
        fade_out = 1.0 - _smoothstep(0.72, 1.0, t)
        alpha = fade_in * fade_out

        self._set_right_indicator_opacity(1.0 - alpha)
        if alpha <= 0.005:
            return

        painter.save()
        painter.setClipPath(path)

        if show_sweep:
            wave_p = (t * 1.2) % 1.0
            wave_eased = wave_p * wave_p * (3.0 - 2.0 * wave_p)
            sweep_x = (rect.right() + 50.0 - (rect.width() + 100.0) * wave_eased) if is_unplug else (rect.left() - 50.0 + (rect.width() + 100.0) * wave_eased)
            surge = QLinearGradient(sweep_x - 55.0, rect.top(), sweep_x + 55.0, rect.bottom())
            surge.setColorAt(0.0, QColor(c2.red(), c2.green(), c2.blue(), 0))
            surge.setColorAt(0.45, QColor(c2.red(), c2.green(), c2.blue(), min(255, int(85 * alpha * glow_mult))))
            surge.setColorAt(0.55, QColor(c1.red(), c1.green(), c1.blue(), min(255, int(115 * alpha * glow_mult))))
            surge.setColorAt(1.0, QColor(c2.red(), c2.green(), c2.blue(), 0))
            painter.fillRect(rect, surge)

        bolt_cx = rect.right() - (22.0 if self.state_mode in ("idle", "hover") else 30.0)
        bolt_cy = rect.center().y() if self.state_mode in ("idle", "hover") else (rect.top() + 20.0)

        glow_r = (30.0 - 8.0 * t) if is_unplug else (32.0 + 4.5 * math.sin(t * 10.0))
        rg = QRadialGradient(bolt_cx, bolt_cy, max(8.0, glow_r))
        rg.setColorAt(0.0, QColor(c1.red(), c1.green(), c1.blue(), min(255, int(155 * alpha * glow_mult))))
        rg.setColorAt(0.48, QColor(c2.red(), c2.green(), c2.blue(), min(255, int(95 * alpha * glow_mult))))
        rg.setColorAt(1.0, QColor(c2.red(), c2.green(), c2.blue(), 0))
        painter.setBrush(rg)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QPointF(bolt_cx, bolt_cy), max(8.0, glow_r), max(8.0, glow_r))

        if show_sparks:
            for i in range(6):
                ang = (i * 1.047) + (t * -4.0 if is_unplug else t * 5.5)
                cycle = (t * 1.4 + i * 0.16) % 1.0
                eased_c = 1.0 - (1.0 - cycle) ** 3
                dist = (22.0 - eased_c * 15.0) if is_unplug else (7.0 + eased_c * 16.0)
                sx = bolt_cx + math.cos(ang) * dist
                sy = bolt_cy + math.sin(ang) * (dist * 0.65)
                sp_alpha = min(255, int(205 * alpha * glow_mult * (1.0 - cycle) * math.sin(cycle * math.pi)))
                if sp_alpha > 6:
                    painter.setBrush(QColor(c1.red(), c1.green(), c1.blue(), sp_alpha))
                    painter.drawEllipse(QPointF(sx, sy), 1.5, 1.5)

        if is_unplug:
            scale_val = 1.08 - 0.32 * (t * t)
        else:
            pop_t = min(1.0, t / 0.25)
            scale_val = 0.72 + 0.28 * (1.0 - (1.0 - pop_t) ** 3) + 0.14 * math.sin(pop_t * math.pi)

        painter.save()
        painter.translate(bolt_cx, bolt_cy)
        painter.scale(scale_val, scale_val)

        bolt = QPainterPath()
        bolt.moveTo(2.0, -9.5)
        bolt.lineTo(-5.5, 1.0)
        bolt.lineTo(-0.5, 1.0)
        bolt.lineTo(-2.5, 9.5)
        bolt.lineTo(5.5, -1.0)
        bolt.lineTo(0.5, -1.0)
        bolt.closeSubpath()

        bolt_grad = QLinearGradient(0.0, -9.5, 0.0, 9.5)
        bolt_grad.setColorAt(0.0, QColor(255, 255, 255, int(255 * alpha)))
        bolt_grad.setColorAt(0.45, QColor(c1.red(), c1.green(), c1.blue(), int(255 * alpha)))
        bolt_grad.setColorAt(1.0, QColor(c2.red(), c2.green(), c2.blue(), int(255 * alpha)))

        painter.setPen(QPen(QColor(255, 255, 255, int(185 * alpha)), 0.85))
        painter.setBrush(bolt_grad)
        painter.drawPath(bolt)

        if is_unplug:
            slash_pen = QPen(QColor(255, 255, 255, int(230 * alpha)), 1.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            painter.setPen(slash_pen)
            painter.drawLine(QPointF(-7.5, -7.5), QPointF(7.5, 7.5))

        painter.restore()

        pct = getattr(self, "_charge_pct", 100)
        slide_offset = (-fade_out * 6.0 + 6.0) if is_unplug else ((1.0 - fade_in) * 8.0)
        f = painter.font()
        f.setPointSize(9)
        f.setBold(True)
        painter.setFont(f)
        painter.setPen(QColor(c_txt.red(), c_txt.green(), c_txt.blue(), int(245 * alpha)))
        txt_rect = QRectF(bolt_cx - 56.0 + slide_offset, bolt_cy - 10.0, 42.0, 20.0)
        painter.drawText(txt_rect, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, f"{pct}%")

        painter.restore()

        painter.save()
        painter.setPen(QPen(QColor(c2.red(), c2.green(), c2.blue(), min(255, int(190 * alpha * glow_mult))), 1.6))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)
        painter.restore()



    def _update_bat_limit_label(self, val: int):
        if hasattr(self, "_lbl_bat_lim_info"):
            status_txt = "Aman untuk dicolok listrik terus-menerus." if val <= 85 else "Mengisi hingga penuh (cocok sebelum bepergian)."
            self._lbl_bat_lim_info.setText(f"Batas saat ini: <b>{val}%</b> — {status_txt}")



    def _update_cam_apps_ui(self):
        if not hasattr(self, "btn_cam_status"):
            return
        items = self._get_cam_using_apps()
        self._last_cam_items = items

        if not items:
            if hasattr(self, "_browser_media_tab_cache"):
                for k in list(self._browser_media_tab_cache.keys()):
                    if k.startswith("cam:"):
                        del self._browser_media_tab_cache[k]
            self.btn_cam_status.setText("📷 Cam")
            self.btn_cam_status.setStyleSheet(
                "QPushButton { color: #A1A1AA; background: rgba(255, 255, 255, 0.06); "
                "border: 1px solid rgba(255, 255, 255, 0.10); "
                "border-radius: 12px; padding: 4px 12px; font-size: 11px; font-weight: 700; }"
                "QPushButton:hover { background: rgba(255, 255, 255, 0.12); }"
            )
        else:
            self.btn_cam_status.setText(f"📷 Cam ({len(items)})")
            self.btn_cam_status.setStyleSheet(
                "QPushButton { color: #38BDF8; background: rgba(56, 189, 248, 0.16); "
                "border: 1px solid rgba(56, 189, 248, 0.38); "
                "border-radius: 12px; padding: 4px 12px; font-size: 11px; font-weight: 700; }"
                "QPushButton:hover { background: rgba(56, 189, 248, 0.26); }"
            )

        if getattr(self, "_cam_popover", None) and self._cam_popover.isVisible():
            self._show_cam_detail_popover()



    def _update_mic_apps_ui(self):
        if not hasattr(self, "btn_mic_status"):
            return
        items = self._get_mic_using_apps()
        self._last_mic_items = items

        if not items:
            if hasattr(self, "_browser_media_tab_cache"):
                for k in list(self._browser_media_tab_cache.keys()):
                    if k.startswith("mic:"):
                        del self._browser_media_tab_cache[k]
            self.btn_mic_status.setText("🎙 Mic")
            self.btn_mic_status.setStyleSheet(
                "QPushButton { color: #A1A1AA; background: rgba(255, 255, 255, 0.06); "
                "border: 1px solid rgba(255, 255, 255, 0.10); "
                "border-radius: 12px; padding: 4px 12px; font-size: 11px; font-weight: 700; }"
                "QPushButton:hover { background: rgba(255, 255, 255, 0.12); }"
            )
        else:
            self.btn_mic_status.setText(f"🎙 Mic ({len(items)})")
            self.btn_mic_status.setStyleSheet(
                "QPushButton { color: #4ADE80; background: rgba(34, 197, 94, 0.16); "
                "border: 1px solid rgba(34, 197, 94, 0.38); "
                "border-radius: 12px; padding: 4px 12px; font-size: 11px; font-weight: 700; }"
                "QPushButton:hover { background: rgba(34, 197, 94, 0.26); }"
            )

        if getattr(self, "_mic_popover", None) and self._mic_popover.isVisible():
            self._show_mic_detail_popover()





    def _start_active_window_watcher(self):
        if getattr(self, "_outside_click_timer", None) is None:
            import ctypes
            self._x11_lib = ctypes.cdll.LoadLibrary("libX11.so.6")
            self._x11_lib.XOpenDisplay.restype = ctypes.c_void_p
            self._x11_lib.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
            self._x11_lib.XDefaultRootWindow.restype = ctypes.c_ulong
            self._x11_lib.XQueryPointer.argtypes = [
                ctypes.c_void_p, ctypes.c_ulong,
                ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_ulong),
                ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int),
                ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int),
                ctypes.POINTER(ctypes.c_uint),
            ]
            self._x11_dpy = self._x11_lib.XOpenDisplay(None)
            self._x11_root = self._x11_lib.XDefaultRootWindow(self._x11_dpy)

            self._outside_click_timer = QTimer(self)
            self._outside_click_timer.setInterval(65)
            self._outside_click_timer.timeout.connect(self._poll_outside_click_x11)
        self._prev_mouse_down = self._query_x11_mouse_down()
        if not self._outside_click_timer.isActive():
            self._outside_click_timer.start()

    def _query_x11_mouse_down(self) -> bool:
        import ctypes
        if not getattr(self, "_x11_dpy", None):
            return False
        r_ret, c_ret = ctypes.c_ulong(), ctypes.c_ulong()
        rx, ry, wx, wy = ctypes.c_int(), ctypes.c_int(), ctypes.c_int(), ctypes.c_int()
        mask = ctypes.c_uint()
        self._x11_lib.XQueryPointer(
            self._x11_dpy, self._x11_root,
            ctypes.byref(r_ret), ctypes.byref(c_ret),
            ctypes.byref(rx), ctypes.byref(ry),
            ctypes.byref(wx), ctypes.byref(wy),
            ctypes.byref(mask),
        )
        # Button1Mask (256) | Button2Mask (512) | Button3Mask (1024)
        return bool(mask.value & (256 | 512 | 1024))

    def _poll_outside_click_x11(self):
        if getattr(self, "state_mode", "collapsed") != "expanded":
            if getattr(self, "_outside_click_timer", None):
                self._outside_click_timer.stop()
            return
        down = self._query_x11_mouse_down()
        was_down = getattr(self, "_prev_mouse_down", False)
        self._prev_mouse_down = down
        if down and not was_down:
            if time.monotonic() - getattr(self, "_expanded_at", 0.0) < 0.25:
                return
            self._collapse_on_external_app_click()

    def _collapse_on_external_app_click(self):
        if getattr(self, "state_mode", "collapsed") != "expanded":
            return
        try:
            from PyQt6.QtGui import QCursor
            local_pos = self.mapFromGlobal(QCursor.pos())
            pw = getattr(self, "_liquid_popover_win", None)
            if pw is not None and pw.isVisible() and pw.geometry().adjusted(-4, -4, 4, 4).contains(local_pos):
                return
            qw = getattr(self, "_qr_second_notch", None)
            if qw is not None and qw.isVisible() and qw.geometry().adjusted(-4, -4, 4, 4).contains(local_pos):
                return
            aw = getattr(self, "_ai_second_notch_win", None)
            if aw is not None and aw.isVisible() and aw.geometry().adjusted(-6, -6, 6, 6).contains(QCursor.pos()):
                return
            if self._pill_rect().adjusted(-4, -4, 4, 4).contains(local_pos):
                return
        except Exception:
            pass
        global_pos = QCursor.pos()
        local_pos = self.mapFromGlobal(global_pos)
        rect = self._pill_rect()
        if rect.adjusted(-14, -14, 14, 14).contains(float(local_pos.x()), float(local_pos.y())):
            return
        aw = getattr(self, "_ai_second_notch_win", None)
        if aw is not None and aw.isVisible():
            aw.hide_smooth()
        for attr in ("_mic_popover", "_cam_popover", "_power_popover", "_wifi_popover", "_bt_popover", "_pwrmode_popover", "_batlimit_popover"):
            pop = getattr(self, attr, None)
            if pop is not None and pop.isVisible() and pop.geometry().contains(global_pos):
                return
        if hasattr(self, "_expanded"):
            self._expanded = False
        self.state_mode = "idle"
        self._apply_geometry(animate=True)


    def _update_floating_bubble_pos(self):
        if not hasattr(self, "_speech_bubble"):
            return
        pill = self._pill_rect()
        _m_cfg = self.cfg.get("mascot", {})
        _m_pos = str(_m_cfg.get("position", "right"))
        _m_is_bot = _m_pos.startswith("bottom")
        _m_scale = max(0.75, min(1.35, float(_m_cfg.get("size", 1.0))))

        # Ambil posisi X maskot terkini secara presisi
        if hasattr(self, "_last_mascot_cx"):
            local_cx = float(self._last_mascot_cx)
        elif _m_pos in ("left", "bottom_left"):
            local_cx = float(pill.left() + 30.0 * _m_scale)
        elif _m_pos in ("center", "bottom_center"):
            local_cx = float(pill.center().x())
        else:
            local_cx = float(pill.right() - 30.0 * _m_scale)

        # Tempelkan gelembung tepat di bawah bibir kapsul (atau tepat di bawah wajah maskot jika posisi bawah)
        local_y = (pill.bottom() + (22.0 * _m_scale) + 2.0) if _m_is_bot else (pill.bottom() + 2.0)

        # Hitung koordinat layar absolut langsung dari posisi jendela DynamicNotch (tanpa mapToGlobal)
        win_geo = self.geometry()
        global_cx = float(win_geo.x()) + local_cx
        global_top_y = float(win_geo.y()) + local_y

        scr = QApplication.primaryScreen()
        sw = scr.geometry().width() if scr else 1366
        self._speech_bubble.sync_position(global_cx, global_top_y, sw)

    def _get_magnet_engine(self):
        if not hasattr(self, '_magnet_engine'):
            self._magnet_engine = CursorMagnetEngine(activation_radius=105.0, max_bulge=8.5)
        return self._magnet_engine

    def _tick_wave(self):
        try:
            _pr = self._pill_rect()
            _gp = QRectF(float(self.x()) + _pr.x(), float(self.y()) + _pr.y(), _pr.width(), _pr.height())
            self._get_magnet_engine().step(1.0 / 120.0, _gp, is_compact=(self.state_mode in ["idle", "hover"]))
        except Exception:
            pass
        self._update_floating_bubble_pos()
        _b_now = time.monotonic() < getattr(self, '_mascot_bubble_until', 0.0)
        if _b_now != getattr(self, '_bubble_was_active', False):
            self._bubble_was_active = _b_now
            self._sync_pill_geometry()
        self._check_config_mtime()
        self._mic_ui_cnt = getattr(self, "_mic_ui_cnt", 0) + 1
        if self._mic_ui_cnt >= 50:
            self._mic_ui_cnt = 0
            self._update_mic_apps_ui()
            self._update_cam_apps_ui()
        self._sync_visualizer_capture()
        vis_cfg = self.cfg.get("visualizer", {})
        if vis_cfg.get("style", "halo") == "off":
            if self.cfg.get("mascot", {}).get("character", "cat") != "off":
                self.update()
            return
        idle_speed = float(vis_cfg.get("idle_speed", 1.0))
        _previewing = time.monotonic() < getattr(self, '_vis_preview_until', 0.0)
        if self._audio_active and not _previewing:
            speed = 0.022 + (self._audio_level * 0.038) + (self._beat_kick * 0.042)
        else:
            speed = 0.018 * idle_speed
        self._wave_phase = (self._wave_phase + speed) % (math.pi * 400.0)
        m_cfg = self.cfg.get("mascot", {})
        if m_cfg.get("character", "cat") != "off" and m_cfg.get("roam_enabled", True):
            if self.state_mode == "idle" and time.monotonic() > getattr(self, "_mascot_wave_until", 0.0):
                r_spd = float(m_cfg.get("roam_speed", 1.0)) * 0.0055
                self._mascot_roam_t += r_spd * self._mascot_dir
                if self._mascot_roam_t >= 1.0:
                    self._mascot_roam_t = 1.0
                    self._mascot_dir = -1.0
                elif self._mascot_roam_t <= 0.0:
                    self._mascot_roam_t = 0.0
                    self._mascot_dir = 1.0
        self.update()

    def _format_greeting_text(self, template: str) -> str:
        m_cfg = self.cfg.get("mascot", {})
        nick = str(m_cfg.get("user_nickname", "Snarl")).strip() or "Teman"
        hour = time.localtime().tm_hour
        if 4 <= hour < 11:
            waktu = "Pagi"
        elif 11 <= hour < 15:
            waktu = "Siang"
        elif 15 <= hour < 18:
            waktu = "Sore"
        else:
            waktu = "Malam"
        return (
            template.replace("{name}", nick)
            .replace("{nama}", nick)
            .replace("{time}", waktu)
            .replace("{waktu}", waktu)
        )

    def _on_auto_mascot_greet(self):
        m_cfg = self.cfg.get("mascot", {})
        if m_cfg.get("character", "cat") == "off" or not m_cfg.get("greet_enabled", True):
            return
        interval = max(1, int(m_cfg.get("greet_interval_min", 15)))
        self._greet_min_counter = getattr(self, "_greet_min_counter", 0) + 1
        if self._greet_min_counter >= interval:
            self._greet_min_counter = 0
            self._trigger_mascot_greet()

    def _pick_random_line(self, pool: list[str]) -> str:
        clean_pool = [str(x).strip() for x in pool if str(x).strip()]
        if not clean_pool:
            return "Hai {name}! Selamat {waktu} ✨"
        if len(clean_pool) == 1:
            return clean_pool[0]
        last_msg = getattr(self, "_last_raw_greet", "")
        candidates = [m for m in clean_pool if m != last_msg] or clean_pool
        chosen = random.choice(candidates)
        self._last_raw_greet = chosen
        return chosen

    def _trigger_mascot_greet(self, custom_text: str = "", startup: bool = False, force: bool = False, play_sound: bool = False):
        m_cfg = self.cfg.get("mascot", {})
        if m_cfg.get("character", "cat") == "off":
            return
        if not force and not startup and not m_cfg.get("greet_enabled", True):
            return
        if play_sound:
            self._play_mascot_sound()

        if custom_text:
            raw_msg = custom_text
        elif startup:
            startup_pool = [
                "Selamat {waktu}, {name}! Aku udah siap nemenin kamu 👋✨",
                "Taraaa~ Aku nongol lagi nih {name}! Selamat {waktu} 🐱💫",
                "Halo {name}! Sistem aman, saatnya produktif (dan santai dikit) 🐾",
                "Selamat {waktu} {name}! Kalau bosen klik kepalaku aja ya~ 💖",
            ]
            raw_msg = self._pick_random_line(startup_pool)
        else:
            pool = m_cfg.get("custom_greetings") or [
                "Hai {name}! Semangat hari ini ✨",
                "Jangan lupa minum air putih ya, {name}! 💧",
            ]
            raw_msg = self._pick_random_line(pool)

        formatted = self._format_greeting_text(raw_msg)
        self._mascot_bubble_text = formatted
        self._mascot_bubble_until = time.monotonic() + 6.5
        self._mascot_wave_until = time.monotonic() + 3.2
        _tcfg = self.cfg.get("theme", {})
        if hasattr(self, "_speech_bubble"):
            self._speech_bubble.show_bubble(
                formatted,
                6.5,
                QColor(_tcfg.get("accent_color", "#FF7EB6")),
                QColor(_tcfg.get("secondary_color", "#C084FC")),
                QColor(_tcfg.get("bg_color", "#120710")),
            )
            self._update_floating_bubble_pos()
        self.update()

    def _play_mascot_sound(self, kind: str = "greet"):
        if kind not in ("pet", "test"):
            return
        m_cfg = self.cfg.get("mascot", {})
        if not m_cfg.get("sound_enabled", True):
            return
        char_type = str(m_cfg.get("character", "cat")).strip().lower()
        if not char_type or char_type == "off":
            return

        try:
            import base64, os, random, subprocess, threading

            v_lang = str(m_cfg.get("voice_lang", "auto")).strip().lower()
            custom_pitch = int(m_cfg.get("voice_pitch", 56))
            custom_rate = int(m_cfg.get("voice_rate", 8))

            char_profiles = {
                "jaehyun": [
                    ("jh_jp1", "jpn", "ja-JP-NanamiNeural",   "44Op44Op44Op44Cc", 0, 0),
                    ("jh_cn1", "cn",  "zh-CN-XiaoxiaoNeural", "5ZWm5ZWm5ZWm772e", -2, 0),
                    ("jh_jp2", "jpn", "ja-JP-NanamiNeural",   "44G144KH44KT44Cc", 2, 2),
                ],
                "nailong": [
                    ("nl_cn1", "cn",  "zh-CN-XiaoxiaoNeural", "5Zi75Zi7772e",     4, 2),
                    ("nl_cn2", "cn",  "zh-CN-XiaoxiaoNeural", "5ZWm5ZWm5ZWm772e", 6, 4),
                    ("nl_jp1", "jpn", "ja-JP-NanamiNeural",   "44G144KH44KT44Cc", 4, 2),
                ],
                "cat": [
                    ("ct_jp1", "jpn", "ja-JP-NanamiNeural",   "44Gr44KD44GC44Cc", 4, 0),
                    ("ct_cn1", "cn",  "zh-CN-XiaoxiaoNeural", "5Za15Za1772e",     2, 0),
                ],
                "bunny": [
                    ("bn_jp1", "jpn", "ja-JP-NanamiNeural",   "44G144KH44KT44Cc", 6, 2),
                    ("bn_cn1", "cn",  "zh-CN-XiaoxiaoNeural", "5Zi75Zi7772e",     4, 2),
                ],
                "dog": [
                    ("dg_jp1", "jpn", "ja-JP-NanamiNeural",   "44KP44KT44Cc",     0, 2),
                    ("dg_cn1", "cn",  "zh-CN-XiaoxiaoNeural", "5rGq5rGq772e",     -1, 2),
                ],
                "bot": [
                    ("bt_jp1", "jpn", "ja-JP-NanamiNeural",   "44OU44Od44OR44Cc", 8, 4),
                    ("bt_cn1", "cn",  "zh-CN-XiaoxiaoNeural", "5Zi75Zi7772e",     7, 4),
                ],
            }
            all_clips = char_profiles.get(char_type, char_profiles["cat"])
            if v_lang in ("jpn", "cn"):
                filtered = [c for c in all_clips if c[1] == v_lang]
                if filtered:
                    all_clips = filtered

            clip_id, _, voice_name, b64_txt, p_off, r_off = random.choice(all_clips)
            final_pitch = max(10, min(90, custom_pitch + p_off))
            final_rate = max(-20, min(50, custom_rate + r_off))
            pitch_str = f"{final_pitch:+d}Hz"
            rate_str = f"{final_rate:+d}%"

            vocal_text = base64.b64decode(b64_txt).decode("utf-8")
            mp3_path = f"/tmp/notch_chibi_{clip_id}_p{final_pitch}_r{final_rate}.mp3"

            def _gen_and_play():
                if not os.path.exists(mp3_path) or os.path.getsize(mp3_path) < 512:
                    cmd_gen = [
                        "edge-tts",
                        "--voice", voice_name,
                        f"--pitch={pitch_str}",
                        f"--rate={rate_str}",
                        "--text", vocal_text,
                        "--write-media", mp3_path,
                    ]
                    subprocess.run(cmd_gen, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=8)

                if os.path.exists(mp3_path) and os.path.getsize(mp3_path) >= 512:
                    for player in (
                        ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", mp3_path],
                        ["mpg123", "-q", mp3_path],
                        ["cvlc", "--play-and-exit", "--quiet", mp3_path],
                        ["paplay", mp3_path],
                    ):
                        try:
                            res = subprocess.run(player, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=8)
                            if res.returncode == 0:
                                return
                        except Exception:
                            continue

            threading.Thread(target=_gen_and_play, daemon=True).start()
        except Exception as e:
            print('VIS_ERR:', repr(e), flush=True)

    def _draw_notch_mascot(self, painter: QPainter, pill: QRectF):
        m_cfg = self.cfg.get("mascot", {})
        char_type = str(m_cfg.get("character", "cat")).strip().lower()
        if not char_type or char_type == "off":
            self._mascot_rect = QRectF()
            return

        if getattr(self, "_pet_is_roaming_outside", False):
            self._mascot_rect = QRectF()
            return

        acc_mode = str(m_cfg.get("accessory", "auto"))
        hand_acc_mode = str(m_cfg.get("hand_accessory", "auto"))
        pos_mode = str(m_cfg.get("position", "right"))
        roam_on = bool(m_cfg.get("roam_enabled", True))
        scale = max(0.75, min(1.35, float(m_cfg.get("size", 1.0))))

        t_cfg = self.cfg.get("theme", {})
        bg_col = QColor(t_cfg.get("bg_color", "#0D070C"))
        if not bg_col.isValid():
            bg_col = QColor("#0D070C")
        acc_col = QColor(t_cfg.get("accent_color", "#FF6FA5"))
        if not acc_col.isValid():
            acc_col = QColor("#FF6FA5")
        sec_col = QColor(t_cfg.get("secondary_color", "#C084FC"))
        if not sec_col.isValid():
            sec_col = QColor("#C084FC")

        now = time.monotonic()
        is_waving = now < getattr(self, "_mascot_wave_until", 0.0)
        is_petted = now < getattr(self, "_mascot_pet_until", 0.0)
        blink_cycle = now % 3.4
        is_blinking = (not is_petted) and (3.24 <= blink_cycle <= 3.38)
        is_happy = is_waving or (self.state_mode in ["hover", "expanded", "drop"])

        is_bottom = pos_mode.startswith("bottom")
        margin_x = 30.0 * scale
        min_x = pill.left() + margin_x
        max_x = max(min_x + 4.0, pill.right() - margin_x)

        is_walking = False
        if roam_on:
            spd = max(0.4, min(2.5, float(m_cfg.get("roam_speed", 1.0))))
            span = max(1.0, max_x - min_x)
            last_t = getattr(self, "_mascot_last_roam_ts", now)
            dt = max(0.0, min(0.05, now - last_t))
            self._mascot_last_roam_ts = now
            phase = (getattr(self, "_mascot_roam_phase", 0.0) + (dt * 24.0 * spd / span)) % 2.0
            self._mascot_roam_phase = phase
            t_pos = phase if phase <= 1.0 else (2.0 - phase)
            cx = min_x + t_pos * span
            is_walking = True
        else:
            if "left" in pos_mode:
                cx = min_x + 6.0
            elif "center" in pos_mode:
                cx = pill.center().x()
            else:
                cx = max_x - 6.0

        target_cx = cx
        cur_cx = getattr(self, "_mascot_render_cx", None)
        if cur_cx is None or abs(target_cx - cur_cx) > 260.0:
            cur_cx = target_cx
        else:
            # Interpolasi halus agar maskot meluncur mulus saat beralih mode hover/roam
            lerp_alpha = 0.28 if is_walking else 0.16
            cur_cx = cur_cx + (target_cx - cur_cx) * lerp_alpha
        self._mascot_render_cx = cur_cx
        cx = cur_cx
        self._last_mascot_cx = cx
        cy = (pill.bottom() + 9.0 * scale) if is_bottom else (pill.top() - 8.5 * scale)

        self._mascot_rect = QRectF(
            cx - 18.0 * scale,
            cy - 18.0 * scale,
            36.0 * scale,
            36.0 * scale,
        )

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.translate(cx, cy)
        painter.scale(scale, scale)

        if is_walking:
            waddle = math.sin(now * 9.0) * 4.5
            painter.rotate(waddle)

        cur_p = QCursor.pos()
        gl_x = self.x() + cx
        gl_y = self.y() + cy
        if m_cfg.get("head_tracking_3d", True):
            l_dx = max(-1.0, min(1.0, (cur_p.x() - gl_x) / 260.0))
            l_dy = max(-1.0, min(1.0, (cur_p.y() - gl_y) / 200.0))
        else:
            l_dx, l_dy = 0.0, 0.0

        _paint_3d_mascot_model(
            painter, char_type, acc_col, sec_col, bg_col,
            now, is_blinking, is_happy, is_petted, l_dx, l_dy,
            acc_mode=acc_mode,
            hand_acc_mode=hand_acc_mode,
        )
        painter.restore()

        if getattr(self, "_mascot_hearts", None):
            alive = []
            for h in self._mascot_hearts:
                age = now - h["born"]
                if 0.0 <= age <= 1.25:
                    alive.append(h)
                    hx = cx + h["dx"] + math.sin(age * 6.0) * 3.0
                    hy = cy - 16.0 * scale - age * h["speed"]
                    alpha = int(255 * (1.0 - age / 1.25))
                    painter.save()
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(QColor(255, 105, 165, max(0, alpha)))
                    painter.drawEllipse(QRectF(hx - 3.2, hy - 2.2, 3.8, 3.8))
                    painter.drawEllipse(QRectF(hx - 0.4, hy - 2.2, 3.8, 3.8))
                    tri = QPainterPath()
                    tri.moveTo(hx - 3.3, hy - 0.2)
                    tri.lineTo(hx + 3.5, hy - 0.2)
                    tri.lineTo(hx + 0.1, hy + 3.6)
                    tri.closeSubpath()
                    painter.drawPath(tri)
                    painter.restore()
            self._mascot_hearts = alive

    def mouseDoubleClickEvent(self, event):
        pos = event.position()
        if getattr(self, "_mascot_rect", None) and self._mascot_rect.adjusted(-4, -4, 4, 4).contains(pos):
            if hasattr(self, "desktop_pet"):
                self.desktop_pet.summon("cursor_chase")
            event.accept()
            return
        if getattr(self, "_mascot_rect", QRectF()).contains(event.position()):
            if hasattr(self, "desktop_pet"):
                self.desktop_pet.summon("cursor_chase")
                event.accept()
                return
        super().mouseDoubleClickEvent(event)

    def _draw_breathing_waves(self, painter: QPainter, pill: QRectF):
        """Menggambar visualizer pilihan (halo, bars, nebula) dengan pengaturan idle speed & idle beat."""
        vis_cfg = self.cfg.get("visualizer", {})
        style = vis_cfg.get("style", "halo")
        if style == "off":
            return

        idle_beat = max(0.0, min(1.0, float(vis_cfg.get("idle_beat", 0.35))))
        accent = QColor(self.cfg["theme"].get("accent_color", "#FF4D8D"))
        sec_cfg = self.cfg["theme"].get("secondary_color")
        if sec_cfg and QColor(sec_cfg).isValid():
            secondary = QColor(sec_cfg)
            h, s, v, _ = secondary.getHsvF()
            cyan_tip = QColor("#38BDF8") if accent.name().upper() == "#FF4D8D" else QColor.fromHsvF(
                (h + 0.10) % 1.0, min(1.0, max(0.45, s * 0.9)), 1.0
            )
        else:
            h, s, v, _ = accent.getHsvF()
            if h < 0:
                h = 0.94
            secondary = QColor.fromHsvF((h + 0.08) % 1.0, min(1.0, max(0.55, s)), min(1.0, max(0.75, v)))
            cyan_tip = QColor.fromHsvF((h + 0.16) % 1.0, min(1.0, max(0.50, s * 0.9)), 1.0)
        core_tint = QColor("#FFF5FA")

        if style == "bars":
            self._draw_wave_bars(painter, pill, accent, secondary, cyan_tip, core_tint, idle_beat)
        elif style == "nebula":
            self._draw_wave_nebula(painter, pill, accent, secondary, idle_beat)
        elif style == "aurora":
            self._draw_wave_aurora(painter, pill, accent, secondary, cyan_tip, idle_beat)
        elif style == "heartbeat":
            self._draw_wave_heartbeat(painter, pill, accent, secondary, idle_beat)
        elif style == "orbit":
            self._draw_wave_orbit(painter, pill, accent, secondary, cyan_tip, idle_beat)
        elif style == "plasma":
            self._draw_wave_plasma(painter, pill, accent, secondary, cyan_tip, idle_beat)
        elif style == "pixel":
            self._draw_wave_pixel(painter, pill, accent, secondary, cyan_tip, idle_beat)
        elif style == "sparkle":
            self._draw_wave_sparkle(painter, pill, accent, secondary, cyan_tip, idle_beat)
        elif style == "ecg":
            self._draw_wave_ecg(painter, pill, accent, secondary, cyan_tip, idle_beat)
        elif style == "brackets":
            self._draw_wave_brackets(painter, pill, accent, secondary, cyan_tip, idle_beat)
        elif style == "sonar":
            self._draw_wave_sonar(painter, pill, accent, secondary, cyan_tip, idle_beat)
        elif style == "sakura":
            self._draw_wave_sakura(painter, pill, accent, secondary, cyan_tip, idle_beat)
        elif style == "fireworks":
            self._draw_wave_fireworks(painter, pill, accent, secondary, cyan_tip, idle_beat)
        elif style == "stardust":
            self._draw_wave_stardust(painter, pill, accent, secondary, cyan_tip, idle_beat)
        elif style == "helix":
            self._draw_wave_helix(painter, pill, accent, secondary, cyan_tip, idle_beat)
        elif style == "prism":
            self._draw_wave_prism(painter, pill, accent, secondary, cyan_tip, idle_beat)
        elif style == "confetti":
            self._draw_wave_confetti(painter, pill, accent, secondary, cyan_tip, idle_beat)
        else:
            self._draw_wave_halo(painter, pill, accent, secondary, cyan_tip, core_tint, idle_beat)

    def _draw_wave_halo(self, painter: QPainter, pill: QRectF, accent: QColor, secondary: QColor, cyan_tip: QColor, core_tint: QColor, idle_beat: float):
        """Gaya 1 (Default): Liquid Prism Halo Ring (responsif penuh 0%..100%)."""
        _previewing = time.monotonic() < getattr(self, "_vis_preview_until", 0.0)
        audio_on = self._audio_active and not _previewing
        if not audio_on and idle_beat <= 0.01:
            return

        painter.save()

        s_breath = 0.5 + 0.5 * math.sin(self._wave_phase * 0.9)
        smooth_b = s_breath * s_breath * (3.0 - 2.0 * s_breath)

        if audio_on:
            bloom_pad_x = 14.0 + self._audio_level * 18.0 + self._beat_kick * 14.0
            bloom_pad_y = 3.0 + self._audio_level * 3.5 + self._beat_kick * 2.5
            bloom_alpha = min(0.60, 0.24 + self._audio_level * 0.24 + self._beat_kick * 0.18)
        else:
            bloom_pad_x = 4.0 + (idle_beat * 20.0) + (smooth_b * idle_beat * 14.0)
            bloom_pad_y = 1.0 + (idle_beat * 4.5) + (smooth_b * idle_beat * 3.0)
            bloom_alpha = min(0.65, idle_beat * (0.28 + smooth_b * 0.34))

        bloom_rect = pill.adjusted(-bloom_pad_x, -bloom_pad_y * 0.25, bloom_pad_x, bloom_pad_y)
        bloom_r = min(bloom_rect.height() / 2.0, 20.0)
        bloom_grad = QLinearGradient(bloom_rect.left(), bloom_rect.center().y(), bloom_rect.right(), bloom_rect.center().y())
        bloom_grad.setColorAt(0.0, QColor(accent.red(), accent.green(), accent.blue(), int(165 * bloom_alpha)))
        bloom_grad.setColorAt(0.25, QColor(secondary.red(), secondary.green(), secondary.blue(), int(85 * bloom_alpha)))
        bloom_grad.setColorAt(0.50, QColor(accent.red(), accent.green(), accent.blue(), int(35 * bloom_alpha)))
        bloom_grad.setColorAt(0.75, QColor(secondary.red(), secondary.green(), secondary.blue(), int(85 * bloom_alpha)))
        bloom_grad.setColorAt(1.0, QColor(cyan_tip.red(), cyan_tip.green(), cyan_tip.blue(), int(165 * bloom_alpha)))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(bloom_grad)
        painter.drawRoundedRect(bloom_rect, bloom_r, bloom_r)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        num_rings = 4
        cycle = (self._wave_phase * 0.24) % 1.0
        shimmer_shift = 0.08 * math.sin(self._wave_phase * 0.85)

        for i in range(num_rings):
            raw_prog = (cycle + (i / num_rings)) % 1.0
            eased_prog = 1.0 - ((1.0 - raw_prog) ** 2.15)
            fade_in = min(1.0, raw_prog / 0.08)
            fade_out = (1.0 - raw_prog) ** 1.45
            fade = fade_in * fade_out

            if audio_on:
                energy = self._audio_level
                kick = self._beat_kick
                shimmer = self._treble_shimmer
                max_spread_x = 46.0 + (energy * 72.0) + (kick * 52.0)
                max_spread_y = 6.5 + (energy * 7.5) + (kick * 5.5)
                proximity_boost = (1.0 - raw_prog) * kick * 0.35
                alpha = min(1.0, (0.68 + energy * 0.32 + proximity_boost) * fade)
                stroke_w = (2.3 + kick * 1.8 * (1.0 - raw_prog) + shimmer * 0.6) * (1.0 - eased_prog * 0.38)
            else:
                max_spread_x = 8.0 + (idle_beat * 62.0)
                max_spread_y = 1.5 + (idle_beat * 8.5)
                alpha = min(1.0, (idle_beat * 0.95) * fade)
                stroke_w = (1.0 + idle_beat * 2.2) * (1.0 - eased_prog * 0.32)

            if alpha <= 0.015:
                continue

            dx = eased_prog * max_spread_x
            dy = eased_prog * max_spread_y
            ring_rect = pill.adjusted(-dx, -dy * 0.28, dx, dy)
            radius = min(ring_rect.height() / 2.0, 18.0 + dy * 0.55)

            p_left = max(0.05, min(0.30, 0.16 + shimmer_shift))
            p_right = max(0.70, min(0.95, 0.84 - shimmer_shift))

            grad = QLinearGradient(ring_rect.left(), ring_rect.center().y(), ring_rect.right(), ring_rect.center().y())
            grad.setColorAt(0.0, QColor(core_tint.red(), core_tint.green(), core_tint.blue(), int(250 * alpha)))
            grad.setColorAt(p_left, QColor(accent.red(), accent.green(), accent.blue(), int(235 * alpha)))
            grad.setColorAt(0.50, QColor(secondary.red(), secondary.green(), secondary.blue(), int(95 * alpha)))
            grad.setColorAt(p_right, QColor(accent.red(), accent.green(), accent.blue(), int(235 * alpha)))
            grad.setColorAt(1.0, QColor(cyan_tip.red(), cyan_tip.green(), cyan_tip.blue(), int(250 * alpha)))

            painter.setPen(QPen(QColor(accent.red(), accent.green(), accent.blue(), int(85 * alpha)), stroke_w + 6.5))
            painter.drawRoundedRect(ring_rect, radius, radius)

            painter.setPen(QPen(grad, stroke_w + 2.4))
            painter.drawRoundedRect(ring_rect, radius, radius)

            painter.setPen(QPen(grad, max(1.1, stroke_w * 0.85)))
            painter.drawRoundedRect(ring_rect, radius, radius)

        painter.restore()

    def _draw_wave_bars(self, painter: QPainter, pill: QRectF, accent: QColor, secondary: QColor, cyan_tip: QColor, core_tint: QColor, idle_beat: float):
        """Gaya 2: Extended 8-Bar Wave."""
        cy = pill.center().y()
        max_bar_h = pill.height() - 7.0
        bar_w = 3.0
        gap = 4.0
        num_bars = 8

        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)

        for direction in (-1.0, 1.0):
            base_x = (pill.left() - 9.0) if direction < 0 else (pill.right() + 9.0)
            for i in range(num_bars):
                t = i / (num_bars - 1)
                bx = base_x + direction * (i * (bar_w + gap)) - (bar_w / 2.0)
                outer_taper = 1.0 - (t ** 1.65) * 0.42

                if self._audio_active:
                    wave_ripple = 0.5 + 0.5 * math.sin(self._wave_phase * 1.45 - i * 0.58)
                    if i <= 1:
                        band_val = self._beat_kick * 0.90 + self._audio_level * 0.30
                    elif i <= 4:
                        band_val = self._audio_level * 0.92 + self._beat_kick * 0.22
                    else:
                        band_val = self._treble_shimmer * 0.88 + self._audio_level * 0.25
                    level = min(1.0, band_val * (0.72 + 0.28 * wave_ripple))
                    bh = max(4.5, min(max_bar_h, (5.5 + level * (max_bar_h - 5.5)) * outer_taper))
                    alpha = min(1.0, (0.50 + level * 0.50) * (1.0 - t * 0.35))
                else:
                    phase_i = 0.5 + 0.5 * math.sin(self._wave_phase - i * 0.42)
                    smooth_i = phase_i * phase_i * (3.0 - 2.0 * phase_i)
                    amp_scale = 0.25 + idle_beat * 1.45
                    bh = max(4.5, min(max_bar_h, (4.8 + smooth_i * 11.5 * amp_scale) * outer_taper))
                    alpha = min(1.0, (0.32 + smooth_i * (0.25 + idle_beat * 0.42)) * (1.0 - t * 0.38))

                glow_rect = QRectF(bx - 2.8, cy - (bh / 2.0) - 2.8, bar_w + 5.6, bh + 5.6)
                glow_base = accent if t < 0.6 else secondary
                painter.setBrush(QColor(glow_base.red(), glow_base.green(), glow_base.blue(), int(92 * alpha)))
                painter.drawRoundedRect(glow_rect, (bar_w + 5.6) / 2.0, (bar_w + 5.6) / 2.0)

                bar_rect = QRectF(bx, cy - (bh / 2.0), bar_w, bh)
                grad = QLinearGradient(bx, bar_rect.top(), bx, bar_rect.bottom())
                grad.setColorAt(0.0, QColor(core_tint.red(), core_tint.green(), core_tint.blue(), int(248 * alpha)))
                if t < 0.65:
                    grad.setColorAt(0.5, QColor(accent.red(), accent.green(), accent.blue(), int(238 * alpha)))
                    grad.setColorAt(1.0, QColor(secondary.red(), secondary.green(), secondary.blue(), int(220 * alpha)))
                else:
                    grad.setColorAt(0.5, QColor(secondary.red(), secondary.green(), secondary.blue(), int(235 * alpha)))
                    grad.setColorAt(1.0, QColor(cyan_tip.red(), cyan_tip.green(), cyan_tip.blue(), int(215 * alpha)))

                painter.setBrush(grad)
                painter.drawRoundedRect(bar_rect, bar_w / 2.0, bar_w / 2.0)

        painter.restore()

    def _draw_wave_aurora(self, painter: QPainter, pill: QRectF, accent: QColor, secondary: QColor, cyan_tip: QColor, idle_beat: float):
        energy = (0.55 + self._audio_level * 0.65 + self._beat_kick * 0.50) if self._audio_active else (min(1.0, 0.45 + idle_beat * 0.85) if idle_beat > 0.01 else 0.0)
        if energy <= 0.01:
            return
        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)
        spread_x = 18.0 + energy * 28.0
        spread_y = 6.0 + energy * 10.0
        for layer, (c1, c2, phase_mul, y_off) in enumerate([
            (accent, secondary, 1.0, 2.0),
            (secondary, cyan_tip, -1.35, 4.5),
        ]):
            wave = math.sin(self._wave_phase * phase_mul + layer * 1.4)
            shift = wave * (8.0 + energy * 12.0)
            r = pill.adjusted(-spread_x + shift, -1.0, spread_x + shift, spread_y + y_off)
            grad = QLinearGradient(r.left(), r.center().y(), r.right(), r.bottom())
            alpha = min(0.75, energy * (0.42 if layer == 0 else 0.30))
            grad.setColorAt(0.0, QColor(c1.red(), c1.green(), c1.blue(), 0))
            grad.setColorAt(0.28, QColor(c1.red(), c1.green(), c1.blue(), int(200 * alpha)))
            grad.setColorAt(0.55, QColor(c2.red(), c2.green(), c2.blue(), int(220 * alpha)))
            grad.setColorAt(0.82, QColor(cyan_tip.red(), cyan_tip.green(), cyan_tip.blue(), int(150 * alpha)))
            grad.setColorAt(1.0, QColor(c2.red(), c2.green(), c2.blue(), 0))
            painter.setBrush(grad)
            rad = min(r.height() / 2.0, 22.0)
            painter.drawRoundedRect(r, rad, rad)
        painter.restore()

    def _draw_wave_heartbeat(self, painter: QPainter, pill: QRectF, accent: QColor, secondary: QColor, idle_beat: float):
        energy = (0.55 + self._audio_level * 0.65 + self._beat_kick * 0.50) if self._audio_active else (min(1.0, 0.45 + idle_beat * 0.85) if idle_beat > 0.01 else 0.0)
        if energy <= 0.01:
            return
        cycle = (self._wave_phase * 0.42) % 1.0
        p1 = math.exp(-((cycle - 0.16) / 0.055) ** 2)
        p2 = 0.72 * math.exp(-((cycle - 0.33) / 0.065) ** 2)
        pulse = min(1.25, p1 + p2 + (self._beat_kick * 0.65 if self._audio_active else 0.0))
        painter.save()
        for ring_idx, expand in enumerate((1.0, 1.85)):
            pad_x = 4.0 + (6.0 + pulse * 16.0 * energy) * expand
            pad_y = 2.0 + (2.5 + pulse * 6.5 * energy) * expand
            ring_rect = pill.adjusted(-pad_x, -pad_y * 0.35, pad_x, pad_y)
            rad = min(ring_rect.height() / 2.0, 24.0)
            alpha = min(0.85, energy * (0.25 + pulse * 0.65) * (1.0 if ring_idx == 0 else 0.45))
            c = accent if ring_idx == 0 else secondary
            pen = QPen(QColor(c.red(), c.green(), c.blue(), int(235 * alpha)), 2.0 if ring_idx == 0 else 1.3)
            painter.setPen(pen)
            painter.setBrush(QColor(c.red(), c.green(), c.blue(), int(45 * alpha)))
            painter.drawRoundedRect(ring_rect, rad, rad)
        painter.restore()

    def _draw_wave_orbit(self, painter: QPainter, pill: QRectF, accent: QColor, secondary: QColor, cyan_tip: QColor, idle_beat: float):
        energy = (0.55 + self._audio_level * 0.65 + self._beat_kick * 0.50) if self._audio_active else (min(1.0, 0.45 + idle_beat * 0.85) if idle_beat > 0.01 else 0.0)
        if energy <= 0.01:
            return
        painter.save()
        orbit_rect = pill.adjusted(-3.5, -1.5, 3.5, 3.5)
        rad = min(orbit_rect.height() / 2.0, 22.0)
        path = QPainterPath()
        path.addRoundedRect(orbit_rect, rad, rad)
        painter.setPen(QPen(QColor(accent.red(), accent.green(), accent.blue(), int(55 * min(1.0, energy))), 1.2))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)
        base_t = (self._wave_phase * 0.14) % 1.0
        trail_steps = 14
        for offset_t, col in ((0.0, accent), (0.5, cyan_tip)):
            for s in range(trail_steps):
                frac = 1.0 - (s / trail_steps)
                t = (base_t + offset_t - s * 0.0085) % 1.0
                pt = path.pointAtPercent(t)
                r_dot = (1.4 + 2.8 * frac) * (0.75 + 0.35 * min(1.2, energy))
                alpha = int(235 * (frac ** 1.7) * min(1.0, energy + 0.15))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(col.red(), col.green(), col.blue(), alpha))
                painter.drawEllipse(pt, r_dot, r_dot)
        painter.restore()

    def _draw_wave_plasma(self, painter: QPainter, pill: QRectF, accent: QColor, secondary: QColor, cyan_tip: QColor, idle_beat: float):
        energy = (0.55 + self._audio_level * 0.65 + self._beat_kick * 0.50) if self._audio_active else (min(1.0, 0.45 + idle_beat * 0.85) if idle_beat > 0.01 else 0.0)
        if energy <= 0.01:
            return
        painter.save()
        painter.setBrush(Qt.BrushStyle.NoBrush)
        cy = pill.center().y()
        for side in (-1.0, 1.0):
            base_x = pill.left() if side < 0 else pill.right()
            for arc_i in range(3):
                osc = 0.5 + 0.5 * math.sin(self._wave_phase * 1.4 - arc_i * 0.85)
                dist = (5.0 + arc_i * 6.5) * (0.65 + energy * 0.85) + osc * 3.5
                arc_h = pill.height() * (0.52 + arc_i * 0.16)
                arc_w = 12.0 + arc_i * 5.0
                cx = base_x + side * (dist - arc_w * 0.35)
                rect = QRectF(cx - arc_w / 2.0, cy - arc_h / 2.0, arc_w, arc_h)
                col = accent if arc_i == 0 else (secondary if arc_i == 1 else cyan_tip)
                alpha = int(225 * min(1.0, energy) * (1.0 - arc_i * 0.25) * (0.55 + 0.45 * osc))
                pen = QPen(QColor(col.red(), col.green(), col.blue(), alpha), 2.1 - arc_i * 0.4)
                pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                painter.setPen(pen)
                start_deg = 115 if side < 0 else -65
                painter.drawArc(rect, int(start_deg * 16), int(130 * 16))
        painter.restore()

    def _draw_wave_sparkle(self, painter: QPainter, pill: QRectF, accent: QColor, secondary: QColor, cyan_tip: QColor, idle_beat: float):
        energy = (0.55 + self._audio_level * 0.65 + self._beat_kick * 0.50) if self._audio_active else (min(1.0, 0.45 + idle_beat * 0.85) if idle_beat > 0.01 else 0.0)
        if energy <= 0.01:
            return
        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)
        cy = pill.center().y()
        for side in (-1.0, 1.0):
            base_x = pill.left() - 6.0 if side < 0 else pill.right() + 6.0
            for i in range(7):
                seed = i * 1.73 + (0.0 if side < 0 else 2.1)
                life = (self._wave_phase * (0.32 + (i % 3) * 0.09) + i * 0.143) % 1.0
                twinkle = math.sin(life * math.pi)
                dist = (6.0 + life * 48.0) * (0.65 + 0.65 * min(1.2, energy))
                sx = base_x + side * dist
                sy = cy + math.sin(seed * 3.1) * (pill.height() * 0.42) - life * 7.0
                r = (1.5 + (i % 3) * 0.85) * (0.55 + 0.75 * twinkle) * (0.75 + 0.35 * min(1.2, energy))
                col = accent if i % 3 == 0 else (secondary if i % 3 == 1 else cyan_tip)
                painter.setBrush(QColor(col.red(), col.green(), col.blue(), int(240 * twinkle * min(1.0, energy + 0.15))))
                star = QPainterPath()
                star.moveTo(sx, sy - r * 1.6)
                star.lineTo(sx + r * 0.45, sy - r * 0.45)
                star.lineTo(sx + r * 1.6, sy)
                star.lineTo(sx + r * 0.45, sy + r * 0.45)
                star.lineTo(sx, sy + r * 1.6)
                star.lineTo(sx - r * 0.45, sy + r * 0.45)
                star.lineTo(sx - r * 1.6, sy)
                star.lineTo(sx - r * 0.45, sy - r * 0.45)
                star.closeSubpath()
                painter.drawPath(star)
        painter.restore()

    def _draw_wave_ecg(self, painter: QPainter, pill: QRectF, accent: QColor, secondary: QColor, cyan_tip: QColor, idle_beat: float):
        energy = (0.55 + self._audio_level * 0.65 + self._beat_kick * 0.50) if self._audio_active else (min(1.0, 0.45 + idle_beat * 0.85) if idle_beat > 0.01 else 0.0)
        if energy <= 0.01:
            return
        painter.save()
        painter.setBrush(Qt.BrushStyle.NoBrush)
        cy = pill.center().y()
        span = 46.0 + energy * 24.0
        for side in (-1.0, 1.0):
            base_x = pill.left() - 4.0 if side < 0 else pill.right() + 4.0
            path = QPainterPath()
            for s in range(29):
                u = s / 28.0
                x = base_x + side * (u * span)
                phase = u * 9.0 - self._wave_phase * 2.2
                y = cy - (math.sin(phase) * (math.cos(phase * 0.5) ** 2)) * math.sin(u * math.pi) * (11.0 * min(1.3, energy))
                path.moveTo(x, y) if s == 0 else path.lineTo(x, y)
            grad = QLinearGradient(base_x, cy, base_x + side * span, cy)
            alpha = int(235 * min(1.0, energy + 0.15))
            grad.setColorAt(0.0, QColor(accent.red(), accent.green(), accent.blue(), alpha))
            grad.setColorAt(0.55, QColor(secondary.red(), secondary.green(), secondary.blue(), int(alpha * 0.85)))
            grad.setColorAt(1.0, QColor(cyan_tip.red(), cyan_tip.green(), cyan_tip.blue(), 0))
            pen = QPen(grad, 1.9)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.drawPath(path)
        painter.restore()

    def _draw_wave_brackets(self, painter: QPainter, pill: QRectF, accent: QColor, secondary: QColor, cyan_tip: QColor, idle_beat: float):
        energy = (0.55 + self._audio_level * 0.65 + self._beat_kick * 0.50) if self._audio_active else (min(1.0, 0.45 + idle_beat * 0.85) if idle_beat > 0.01 else 0.0)
        if energy <= 0.01:
            return
        painter.save()
        painter.setBrush(Qt.BrushStyle.NoBrush)
        breath = 0.5 + 0.5 * math.sin(self._wave_phase * 1.1)
        offset = 5.0 + energy * 14.0 + breath * energy * 6.0
        h = pill.height() * (0.64 + 0.14 * min(1.2, energy))
        top_y, bot_y = pill.center().y() - h / 2.0, pill.center().y() + h / 2.0
        for side, col in ((-1.0, accent), (1.0, cyan_tip)):
            x_edge = (pill.left() - offset) if side < 0 else (pill.right() + offset)
            x_in = x_edge - side * 7.0
            path = QPainterPath()
            path.moveTo(x_in, top_y); path.lineTo(x_edge, top_y); path.lineTo(x_edge, bot_y); path.lineTo(x_in, bot_y)
            pen = QPen(QColor(col.red(), col.green(), col.blue(), int(235 * min(1.0, energy + 0.15))), 2.2)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.drawPath(path)
        painter.restore()

    def _draw_wave_sonar(self, painter: QPainter, pill: QRectF, accent: QColor, secondary: QColor, cyan_tip: QColor, idle_beat: float):
        energy = (0.55 + self._audio_level * 0.65 + self._beat_kick * 0.50) if self._audio_active else (min(1.0, 0.45 + idle_beat * 0.85) if idle_beat > 0.01 else 0.0)
        if energy <= 0.01:
            return
        painter.save()
        painter.setBrush(Qt.BrushStyle.NoBrush)
        cy = pill.center().y()
        for side in (-1.0, 1.0):
            ox = pill.left() + 4.0 if side < 0 else pill.right() - 4.0
            for ring in range(3):
                t = (self._wave_phase * 0.35 + ring / 3.0) % 1.0
                r = 6.0 + t * (28.0 + energy * 24.0)
                col = accent if ring == 0 else (secondary if ring == 1 else cyan_tip)
                pen = QPen(QColor(col.red(), col.green(), col.blue(), int(220 * ((1.0 - t) ** 1.4) * min(1.0, energy + 0.15))), 1.8)
                painter.setPen(pen)
                painter.drawArc(QRectF(ox - r, cy - r * 0.65, r * 2.0, r * 1.3), int((120 if side < 0 else -60) * 16), int(120 * 16))
        painter.restore()

    def _draw_wave_fireworks(self, painter: QPainter, pill: QRectF, accent: QColor, secondary: QColor, cyan_tip: QColor, idle_beat: float):
        e = (0.55 + self._audio_level * 0.65 + self._beat_kick * 0.5) if self._audio_active else (min(1.0, 0.45 + idle_beat * 0.85) if idle_beat > 0.01 else 0.0)
        if e <= 0.01: return
        painter.save(); gold = QColor(255, 215, 100); cy = pill.center().y()
        for side in (-1.0, 1.0):
            for b in range(2):
                t = (self._wave_phase * 0.38 + b * 0.5 + (0.0 if side < 0 else 0.25)) % 1.0
                fade = math.sin(t * 3.14159) ** 0.8
                cx = (pill.left() - 26.0 - b * 18.0) if side < 0 else (pill.right() + 26.0 + b * 18.0)
                mr = (16.0 + e * 18.0) * (t ** 0.65)
                for ray in range(12):
                    ang = (ray / 12.0) * 6.28318 + b * 0.4
                    px, py = cx + math.cos(ang) * mr, cy + math.sin(ang) * mr * 0.72 + (t * t) * 4.0
                    tx, ty = cx + math.cos(ang) * mr * 0.45, cy + math.sin(ang) * mr * 0.72 * 0.45
                    col = gold if ray % 3 == 0 else (accent if ray % 3 == 1 else cyan_tip)
                    al = int(245 * fade * min(1.0, e + 0.15))
                    painter.setPen(QPen(QColor(col.red(), col.green(), col.blue(), al), 1.5))
                    painter.drawLine(int(tx), int(ty), int(px), int(py))
                    painter.setPen(Qt.PenStyle.NoPen); painter.setBrush(QColor(255, 255, 255, al))
                    painter.drawEllipse(QRectF(px - 1.6, py - 1.6, 3.2, 3.2))
        painter.restore()

    def _draw_wave_stardust(self, painter: QPainter, pill: QRectF, accent: QColor, secondary: QColor, cyan_tip: QColor, idle_beat: float):
        e = (0.55 + self._audio_level * 0.65 + self._beat_kick * 0.5) if self._audio_active else (min(1.0, 0.45 + idle_beat * 0.85) if idle_beat > 0.01 else 0.0)
        if e <= 0.01: return
        painter.save(); painter.setPen(Qt.PenStyle.NoPen); gold = QColor(255, 215, 110); cy = pill.center().y()
        for i in range(26):
            ang = ((self._wave_phase * 0.18 + i / 26.0) % 1.0) * 6.28318
            rx, ry = (pill.width() / 2.0) + 14.0 + e * 24.0 + (i % 4) * 5.5, (pill.height() / 2.0) + 4.5 + e * 5.5 + (i % 3) * 2.2
            px, py = pill.center().x() + math.cos(ang) * rx, cy + math.sin(ang) * ry
            tw = 0.35 + 0.65 * (0.5 + 0.5 * math.sin(self._wave_phase * 3.0 + i * 1.3))
            col = gold if i % 2 == 0 else (accent if i % 4 == 1 else secondary)
            r = 1.4 + (i % 3) * 0.75 * tw
            painter.setBrush(QColor(col.red(), col.green(), col.blue(), int(240 * tw * min(1.0, e + 0.2))))
            painter.drawEllipse(QRectF(px - r, py - r, r * 2.0, r * 2.0))
        painter.restore()

    def _draw_wave_helix(self, painter: QPainter, pill: QRectF, accent: QColor, secondary: QColor, cyan_tip: QColor, idle_beat: float):
        e = (0.55 + self._audio_level * 0.65 + self._beat_kick * 0.5) if self._audio_active else (min(1.0, 0.45 + idle_beat * 0.85) if idle_beat > 0.01 else 0.0)
        if e <= 0.01: return
        painter.save(); cy = pill.center().y(); span, amp = 54.0 + e * 26.0, 8.5 + e * 6.5
        for side in (-1.0, 1.0):
            bx = pill.left() - 4.0 if side < 0 else pill.right() + 4.0
            for n in range(11):
                u = n / 10.0; x = bx + side * (u * span); ph = u * 7.0 - self._wave_phase * 1.8; env = math.sin(u * 3.14159)
                y1, y2 = cy + math.sin(ph) * amp * env, cy - math.sin(ph) * amp * env
                al = int(235 * env * min(1.0, e + 0.15))
                painter.setPen(QPen(QColor(255, 255, 255, int(al * 0.45)), 1.1)); painter.drawLine(int(x), int(y1), int(x), int(y2))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(accent.red(), accent.green(), accent.blue(), al)); painter.drawEllipse(QRectF(x - 2.3, y1 - 2.3, 4.6, 4.6))
                painter.setBrush(QColor(cyan_tip.red(), cyan_tip.green(), cyan_tip.blue(), al)); painter.drawEllipse(QRectF(x - 2.3, y2 - 2.3, 4.6, 4.6))
        painter.restore()

    def _draw_wave_prism(self, painter: QPainter, pill: QRectF, accent: QColor, secondary: QColor, cyan_tip: QColor, idle_beat: float):
        e = (0.55 + self._audio_level * 0.65 + self._beat_kick * 0.5) if self._audio_active else (min(1.0, 0.45 + idle_beat * 0.85) if idle_beat > 0.01 else 0.0)
        if e <= 0.01: return
        painter.save(); painter.setPen(Qt.PenStyle.NoPen); cy = pill.center().y()
        for side in (-1.0, 1.0):
            ox = pill.left() + 8.0 if side < 0 else pill.right() - 8.0
            for b in range(5):
                osc = math.sin(self._wave_phase * 1.2 + b * 0.9)
                ang = (b - 2.0) * 0.22 + osc * 0.08
                ln, sp = 36.0 + e * 32.0 + abs(osc) * 10.0, 7.0 + e * 5.0
                ex, ey = ox + side * math.cos(ang) * ln, cy + math.sin(ang) * ln * 0.75
                col = accent if b % 3 == 0 else (secondary if b % 3 == 1 else cyan_tip)
                g = QLinearGradient(ox, cy, ex, ey)
                g.setColorAt(0.0, QColor(col.red(), col.green(), col.blue(), int(180 * min(1.0, e + 0.15))))
                g.setColorAt(1.0, QColor(col.red(), col.green(), col.blue(), 0))
                rp = QPainterPath(); rp.moveTo(ox, cy); rp.lineTo(ex, ey - sp); rp.lineTo(ex, ey + sp); rp.closeSubpath()
                painter.fillPath(rp, g)
        painter.restore()

    def _draw_wave_confetti(self, painter: QPainter, pill: QRectF, accent: QColor, secondary: QColor, cyan_tip: QColor, idle_beat: float):
        e = (0.55 + self._audio_level * 0.65 + self._beat_kick * 0.5) if self._audio_active else (min(1.0, 0.45 + idle_beat * 0.85) if idle_beat > 0.01 else 0.0)
        if e <= 0.01: return
        painter.save(); painter.setPen(Qt.PenStyle.NoPen); gold = QColor(255, 215, 90); cy = pill.center().y()
        for side in (-1.0, 1.0):
            bx = pill.left() - 6.0 if side < 0 else pill.right() + 6.0
            for i in range(10):
                t = (self._wave_phase * 0.32 + i * 0.10 + (0.0 if side < 0 else 0.05)) % 1.0
                px, py = bx + side * (4.0 + t * (42.0 + e * 24.0)), cy - 10.0 + t * 22.0 + math.sin(t * 9.0 + i) * 3.0
                col = gold if i % 4 == 0 else (accent if i % 4 == 1 else (secondary if i % 4 == 2 else cyan_tip))
                painter.save(); painter.translate(px, py); painter.rotate((self._wave_phase * 140.0 + i * 47.0) % 360.0)
                painter.setBrush(QColor(col.red(), col.green(), col.blue(), int(240 * math.sin(t * 3.14159) * min(1.0, e + 0.15))))
                painter.drawRect(QRectF(-2.8, -1.5, 5.6, 3.0)); painter.restore()
        painter.restore()

    def _draw_wave_sakura(self, painter: QPainter, pill: QRectF, accent: QColor, secondary: QColor, cyan_tip: QColor, idle_beat: float):
        energy = (0.55 + self._audio_level * 0.65 + self._beat_kick * 0.50) if self._audio_active else (min(1.0, 0.45 + idle_beat * 0.85) if idle_beat > 0.01 else 0.0)
        if energy <= 0.01:
            return
        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)
        cy = pill.center().y()
        for side in (-1.0, 1.0):
            base_x = pill.left() - 6.0 if side < 0 else pill.right() + 6.0
            for i in range(5):
                t = (self._wave_phase * 0.24 + i * 0.20 + (0.0 if side < 0 else 0.1)) % 1.0
                px = base_x + side * (5.0 + t * (34.0 + energy * 18.0))
                py = cy - 8.0 + t * 18.0 + math.sin(t * 6.28 + i) * 3.5
                col = accent if i % 2 == 0 else secondary
                painter.save()
                painter.translate(px, py)
                painter.rotate((self._wave_phase * 95.0 + i * 72.0) % 360.0)
                painter.setBrush(QColor(col.red(), col.green(), col.blue(), int(225 * math.sin(t * math.pi) * min(1.0, energy + 0.15))))
                petal = QPainterPath()
                petal.moveTo(0.0, -4.2); petal.quadTo(3.4, -1.0, 0.0, 4.2); petal.quadTo(-3.4, -1.0, 0.0, -4.2)
                painter.drawPath(petal)
                painter.restore()
        painter.restore()

    def _draw_wave_pixel(self, painter: QPainter, pill: QRectF, accent: QColor, secondary: QColor, cyan_tip: QColor, idle_beat: float):
        energy = (0.55 + self._audio_level * 0.65 + self._beat_kick * 0.50) if self._audio_active else (min(1.0, 0.45 + idle_beat * 0.85) if idle_beat > 0.01 else 0.0)
        if energy <= 0.01:
            return
        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)
        cols = 5
        max_rows = 6
        px = 4.0
        py = 3.2
        gap_x = 2.0
        gap_y = 1.6
        total_h = max_rows * py + (max_rows - 1) * gap_y
        base_y = pill.center().y() + total_h / 2.0
        for side in (-1.0, 1.0):
            for c in range(cols):
                falloff = 1.0 - (c / (cols + 1.2))
                wave = 0.5 + 0.5 * math.sin(self._wave_phase * 1.65 - c * 0.75 + (0.0 if side < 0 else 0.9))
                level_f = min(1.0, energy * falloff * (0.45 + 0.75 * wave))
                lit_rows = max(1 if energy > 0.08 else 0, int(round(level_f * max_rows)))
                peak_row = min(max_rows - 1, lit_rows)
                if side < 0:
                    x = pill.left() - 8.0 - (c + 1) * px - c * gap_x
                else:
                    x = pill.right() + 8.0 + c * (px + gap_x)
                for r in range(lit_rows):
                    y = base_y - (r + 1) * py - r * gap_y
                    col = accent if r < 2 else (secondary if r < 4 else cyan_tip)
                    alpha = int(235 * min(1.0, energy + 0.20))
                    painter.setBrush(QColor(col.red(), col.green(), col.blue(), alpha))
                    painter.drawRect(QRectF(round(x), round(y), px, py))
                if lit_rows > 0:
                    peak_y = base_y - (peak_row + 1) * py - peak_row * gap_y - 1.5
                    painter.setBrush(QColor(255, 255, 255, int(210 * min(1.0, energy + 0.15))))
                    painter.drawRect(QRectF(round(x), round(peak_y), px, 2.0))
        painter.restore()

    def _draw_wave_nebula(self, painter: QPainter, pill: QRectF, accent: QColor, secondary: QColor, idle_beat: float):
        """Gaya 3: Nebula Radial Bloom."""
        s = 0.5 + 0.5 * math.sin(self._wave_phase)
        breath = s * s * (3.0 - 2.0 * s)

        if self._audio_active:
            energy = self._audio_level
            kick = self._beat_kick
            alpha = min(0.92, 0.35 + energy * 0.45 + kick * 0.30)
            rx = 52.0 + (energy * 75.0) + (kick * 45.0)
            ry = 15.0 + (energy * 6.0) + (kick * 5.0)
        else:
            alpha = min(0.92, idle_beat * (0.35 + breath * 0.55))
            rx = 16.0 + idle_beat * (24.0 + breath * 54.0)
            ry = 8.0 + idle_beat * (4.0 + breath * 6.0)

        cy = pill.center().y()
        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)

        for direction in (-1.0, 1.0):
            cx = pill.left() + 14.0 if direction < 0 else pill.right() - 14.0
            painter.save()
            painter.translate(cx, cy)
            painter.scale(rx / ry, 1.0)
            grad = QRadialGradient(0.0, 0.0, ry)
            grad.setColorAt(0.0, QColor(accent.red(), accent.green(), accent.blue(), int(185 * alpha)))
            grad.setColorAt(0.45, QColor(secondary.red(), secondary.green(), secondary.blue(), int(95 * alpha)))
            grad.setColorAt(0.80, QColor(secondary.red(), secondary.green(), secondary.blue(), int(25 * alpha)))
            grad.setColorAt(1.0, QColor(secondary.red(), secondary.green(), secondary.blue(), 0))
            painter.setBrush(grad)
            painter.drawEllipse(QRectF(-ry, -ry, ry * 2.0, ry * 2.0))
            painter.restore()

        painter.restore()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        painter.fillRect(self.rect(), Qt.GlobalColor.transparent)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        painter.setRenderHints(
            QPainter.RenderHint.Antialiasing
            | QPainter.RenderHint.TextAntialiasing
            | QPainter.RenderHint.SmoothPixmapTransform,
            True,
        )

        bg = QColor(self.cfg["theme"].get("bg_color", "#050507"))
        bg.setAlphaF(float(self.cfg["theme"].get("opacity", 0.96)))

        # Gambar Adaptive Bezel yang melebar keluar dari tepi kiri & kanan pil Notch
        if self._bezel_alpha > 0.005:
            pill_ref = self._pill_rect()
            center_x = pill_ref.center().x()
            # Lebar total bezel tumbuh dari lebar pil menuju lebar layar penuh
            min_span = pill_ref.width()
            max_span = float(self.CANVAS_W)
            cur_span = min_span + (max_span - min_span) * self._bezel_alpha
            left_x = max(0.0, center_x - (cur_span / 2.0))
            right_x = min(float(self.CANVAS_W), center_x + (cur_span / 2.0))
            bezel_w = right_x - left_x

            bezel_color = QColor(bg.red(), bg.green(), bg.blue())
            bezel_color.setAlphaF(min(0.96, 0.45 + 0.51 * self._bezel_alpha))

            bezel_path = QPainterPath()
            # Sudut ujung luar bezel sedikit melengkung saat masih bergerak dan menyatu penuh saat ujung layar
            edge_r = 18.0 * (1.0 - self._bezel_alpha)
            bezel_path.addRoundedRect(QRectF(left_x, 0.0, bezel_w, 38.0), edge_r, edge_r)
            painter.fillPath(bezel_path, bezel_color)

            # Garis batas bawah bezel halus yang ikut melebar dari tengah
            bezel_line = QColor(255, 255, 255, int(22 * self._bezel_alpha))
            painter.fillRect(QRectF(left_x, 37.0, bezel_w, 1.0), bezel_line)

        _raw_r = self._pill_rect()
        rect = QRectF(
            round(_raw_r.x()) + 0.5,
            round(_raw_r.y()) + 0.5,
            round(_raw_r.width()) - 1.0,
            round(_raw_r.height()) - 1.0,
        )
        try:
            self._draw_breathing_waves(painter, rect)
        except Exception as e:
            print('VIS_ERR:', repr(e), flush=True)
        radius = (rect.height() / 2.0) if self.state_mode in ["idle", "hover"] else 24.0

        try:
            path = self._get_magnet_engine().build_liquid_path(rect, radius)
        except Exception:
            path = QPainterPath()
            path.addRoundedRect(rect, radius, radius)


        painter.fillPath(path, bg)

        _acc_c = QColor(self.cfg["theme"].get("accent_color", "#FF4D8D"))
        _sec_c = QColor(self.cfg["theme"].get("secondary_color", "#A855F7"))
        if not _sec_c.isValid():
            _sec_c = _acc_c

        # Ambient glass sheen halus di bagian atas kapsul
        painter.save()
        painter.setClipPath(path)
        sheen = QLinearGradient(rect.left(), rect.top(), rect.right(), rect.bottom())
        sheen.setColorAt(0.0, QColor(_acc_c.red(), _acc_c.green(), _acc_c.blue(), 34))
        sheen.setColorAt(0.5, QColor(255, 255, 255, 8))
        sheen.setColorAt(1.0, QColor(_sec_c.red(), _sec_c.green(), _sec_c.blue(), 30))
        painter.fillRect(rect, sheen)
        painter.restore()

        # Border gradasi dua warna mengikuti tema aktif
        border_grad = QLinearGradient(rect.left(), rect.top(), rect.right(), rect.bottom())
        border_grad.setColorAt(0.0, QColor(_acc_c.red(), _acc_c.green(), _acc_c.blue(), 135))
        border_grad.setColorAt(0.5, QColor(255, 255, 255, 48))
        border_grad.setColorAt(1.0, QColor(_sec_c.red(), _sec_c.green(), _sec_c.blue(), 135))
        pen = QPen(border_grad, 1.2)
        painter.setPen(pen)
        painter.drawPath(path)
        self._draw_notch_drop_notif(painter, rect, path)
        self._draw_charging_lightning(painter, rect, path)
        self._draw_notch_mascot(painter, rect)
        painter.end()

    def _check_cursor_hover(self):
        if not self.isVisible():
            return
        local_pos = self.mapFromGlobal(QCursor.pos())
        px, py = float(local_pos.x()), float(local_pos.y())
        pill = self._pill_rect()
        m_rect = getattr(self, "_mascot_rect", QRectF())
        if self.state_mode == "idle":
            inside = pill.contains(px, py) or (not m_rect.isNull() and m_rect.adjusted(-4, -4, 4, 4).contains(px, py))
            if inside:
                self.state_mode = "hover"
                self._apply_geometry(True)
        elif self.state_mode == "hover":
            # Beri margin hysteresis 12px agar tidak berkedip saat kursor di tepi pil/maskot
            still_inside = pill.adjusted(-12, -8, 12, 14).contains(px, py) or (
                not m_rect.isNull() and m_rect.adjusted(-10, -10, 10, 10).contains(px, py)
            )
            if not still_inside:
                self.state_mode = "idle"
                self._apply_geometry(True)

    def mousePressEvent(self, event):
        pos = event.position()
        if getattr(self, "_mascot_rect", None) and self._mascot_rect.adjusted(-4, -4, 4, 4).contains(pos):
            now = time.monotonic()
            self._mascot_pet_until = now + 1.8
            self._mascot_wave_until = now + 2.2
            hearts = getattr(self, "_mascot_hearts", [])
            import random
            for _ in range(3):
                hearts.append({
                    "born": now,
                    "dx": random.uniform(-10.0, 10.0),
                    "speed": random.uniform(22.0, 34.0),
                })
            self._mascot_hearts = hearts
            self._play_mascot_sound("pet"); self._trigger_mascot_greet(force=True)
            self.update()
            event.accept()
            return
        pos = event.position()
        m_cfg = self.cfg.get("mascot", {})
        m_char = m_cfg.get("character", "cat")
        m_rect = getattr(self, "_mascot_rect", QRectF())

        # Hitung hit-box cadangan jika _mascot_rect belum terisi atau maskot sedang bergerak
        pill = self._pill_rect()
        if m_char != "off" and m_rect.isNull():
            cx = getattr(self, "_last_mascot_cx", pill.center().x())
            is_bot = str(m_cfg.get("position", "right")).startswith("bottom")
            m_rect = QRectF(cx - 26.0, (pill.bottom() - 4.0) if is_bot else (pill.top() - 26.0), 52.0, 34.0)

        hit_mascot = (m_char != "off") and (not m_rect.isNull()) and m_rect.adjusted(-12.0, -12.0, 12.0, 12.0).contains(pos)
        if hit_mascot:
            print(f"[MASCOT CLICK] button={event.button()} pos=({pos.x():.1f},{pos.y():.1f}) rect={m_rect}", flush=True)
            if event.button() == Qt.MouseButton.LeftButton:
                _now_mc = time.monotonic()
                if _now_mc - getattr(self, "_notch_mascot_dbl_ts", 0.0) <= 0.45:
                    self._notch_mascot_dbl_ts = 0.0
                    if hasattr(self, "desktop_pet"):
                        self.desktop_pet.summon("cursor_chase")
                    event.accept()
                    return
                self._notch_mascot_dbl_ts = _now_mc
                self._interact_with_mascot()
            elif event.button() == Qt.MouseButton.RightButton:
                self._trigger_mascot_greet(force=True, play_sound=True)
            event.accept()
            return

        if not pill.contains(pos):
            return
        if event.button() == Qt.MouseButton.LeftButton:
            if self.state_mode in ["idle", "hover"]:
                self.state_mode = "expanded"
                self.activateWindow()
                self._apply_geometry(True)
            elif self.state_mode == "expanded" and pos.y() <= 34:
                self.state_mode = "idle"
                self._apply_geometry(True)
        elif event.button() == Qt.MouseButton.RightButton:
            self.state_mode = "idle"
            self._apply_geometry(True)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls() and self.cfg["modules"].get("wifi_drop", True):
            event.acceptProposedAction()
            self.state_mode = "drop"
            self._apply_geometry(True)
            if hasattr(self, "_jump_to_card"):
                self._jump_to_card(2)
                QTimer.singleShot(60, lambda: self._jump_to_card(2))
            if hasattr(self, "wifi_shelf_widget"):
                self.wifi_shelf_widget.set_drag_hover(True)

    def dragLeaveEvent(self, event):
        if hasattr(self, "wifi_shelf_widget"):
            self.wifi_shelf_widget.set_drag_hover(False)
        if self.state_mode == "drop":
            self.state_mode = "expanded" if self.wifi.staged_files else "idle"
            self._apply_geometry(True)

    def dropEvent(self, event):
        if hasattr(self, "wifi_shelf_widget"):
            self.wifi_shelf_widget.set_drag_hover(False)
        files = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        if files:
            self.wifi.add_paths(files)
            self.state_mode = "expanded"
            self._apply_geometry(True)
            if hasattr(self, "_jump_to_card"):
                self._jump_to_card(2)
                QTimer.singleShot(60, lambda: self._jump_to_card(2))
        event.acceptProposedAction()

    # --- CALLBACK MODUL ---
    def _update_top_center_label(self):
        if self.pomodoro_running:
            mins, secs = divmod(self.pomodoro_seconds, 60)
            self.lbl_title.set_state(self._current_time, "", f"⏱ {mins:02d}:{secs:02d}")
        elif self._media_playing and self.cfg["modules"].get("media_player", True):
            full_t = getattr(self, "_media_full_title", "") or self._media_short_title
            self.lbl_title.set_state(self._current_time, full_t, "")
        else:
            self.lbl_title.set_state(self._current_time, "", "")

    def _on_media_updated(self, data: dict):
        if hasattr(self, "lyrics_widget"):
            self.lyrics_widget.update_track(data["title"], data["artist"] or "", data["playing"])
        prev_playing = getattr(self, "_media_playing", False)
        self._media_playing = data["playing"]
        raw_t = (data["title"] or "").strip()
        self._media_full_title = raw_t
        self._media_short_title = raw_t
        self._update_top_center_label()
        if prev_playing != self._media_playing:
            if hasattr(self, "_animate_to_state"):
                self._animate_to_state(self.state_mode)
            elif hasattr(self, "_apply_geometry"):
                self._apply_geometry(animate=True)
            else:
                self._sync_pill_geometry()

    def _on_devices_updated(self, devices: list):
        if not devices:
            self.lbl_devices.setText("🔍 Belum ada HP terdeteksi di Wi-Fi...")
        else:
            names = ", ".join([f"{d['name']} ({d['ip']})" for d in devices])
            self.lbl_devices.setText(f"✅ Terhubung: {names}")

    def _on_transfer_progress(self, fname: str, pct: int):
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(pct)
        pass

    def _on_transfer_finished(self, success: bool, msg: str):
        pass
        QTimer.singleShot(2500, lambda: self.progress_bar.setVisible(False))

    def _read_charger_power_info(self) -> str:
        """Membaca daya masuk (Watt) & tegangan (Volt) dari sysfs power_supply."""
        try:
            import glob
            ac_online = False
            for on_f in glob.glob("/sys/class/power_supply/*/online"):
                if "/BAT" in on_f:
                    continue
                try:
                    if Path(on_f).read_text().strip() == "1":
                        ac_online = True
                        break
                except Exception:
                    pass

            watt_val = None
            volt_val = None
            status_val = ""
            for bat_dir in sorted(glob.glob("/sys/class/power_supply/BAT*")):
                st_f = Path(bat_dir) / "status"
                p_now = Path(bat_dir) / "power_now"
                c_now = Path(bat_dir) / "current_now"
                v_now = Path(bat_dir) / "voltage_now"
                if st_f.exists():
                    status_val = st_f.read_text().strip()
                if v_now.exists():
                    v = float(v_now.read_text().strip()) / 1e6
                    if v > 1.0:
                        volt_val = v
                if p_now.exists():
                    w = float(p_now.read_text().strip()) / 1e6
                    if w > 0.1:
                        watt_val = w
                elif c_now.exists() and volt_val is not None:
                    c = float(c_now.read_text().strip()) / 1e6
                    w = abs(c * volt_val)
                    if w > 0.1:
                        watt_val = w
                if watt_val is not None or volt_val is not None:
                    break

            if not ac_online and status_val == "Discharging":
                return ""

            parts = []
            if watt_val is not None:
                parts.append(f"{watt_val:.1f}W")
            if volt_val is not None:
                parts.append(f"{volt_val:.1f}V")
            return f" • {' / '.join(parts)}" if parts else ""
        except Exception:
            return ""

    def _refresh_right_indicator(self):
        st = getattr(self, "_last_sys_state", None)
        if not st:
            return
        icon = "⚡" if st.get("charging") else "🔋"
        idle_w = float(self.cfg.get("theme", {}).get("idle_width", 205))
        pill_w = float(self.top_bar_widget.width()) if hasattr(self, "top_bar_widget") else idle_w
        is_elongated = (
            getattr(self, "state_mode", "idle") != "idle"
            or (hasattr(self, "expanded_container") and self.expanded_container.isVisible())
        )
        pwr_info = self._read_charger_power_info() if is_elongated else ""
        self.lbl_right_indicator.setText(f"{icon} {st.get('battery_percent', 100)}%{pwr_info}")

    def _on_sys_updated(self, st: dict):
        self._current_time = st["time_str"]
        self.lbl_date.setText(st["date_str"])
        if not hasattr(self, "_hotspot_mon"):
            self._hotspot_mon = HotspotDataMonitor(alert_mb=500.0)
        _hs = self._hotspot_mon.update(st.get("wifi_ssid", ""))
        if _hs["is_hotspot"]:
            self.lbl_wifi_ssid.setText(f"📱 {st['wifi_ssid']} · {_hs['text']}")
            self.lbl_wifi_ssid.setStyleSheet("color: #FBBF24; font-size: 11px; font-weight: 700;")
            if _hs["trigger_alert"] and hasattr(self, "show_toast"):
                self.show_toast(f"📱 Kuota Hotspot mencapai {_hs['text']}!", duration=4.0)
        else:
            self.lbl_wifi_ssid.setText(f"📶 {st['wifi_ssid']}")
            self.lbl_wifi_ssid.setStyleSheet("color: #38BDF8; font-size: 11px; font-weight: 600;")
        if not self.slider_vol.isSliderDown():
            self.slider_vol.setValue(st["volume"])

        self._last_sys_state = st
        self._refresh_right_indicator()
        if st["mic_active"] and self.cfg["modules"].get("privacy_guard", True):
            self.lbl_left_indicator.setStyleSheet("color: #FF4D8D; font-size: 10px; background: transparent;")
        else:
            self.lbl_left_indicator.setStyleSheet("color: #FF4D8D; font-size: 10px; background: transparent;")
        self._update_top_center_label()

    def _on_clip_updated(self, items: list):
        if not self.cfg.get("modules", {}).get("clipboard_history", True):
            return
        if items:
            preview = items[0][:65] + ("..." if len(items[0]) > 65 else "")
            self.lbl_clip.setText(f"📋 Clipboard: {preview}")

    def _toggle_pomodoro(self):
        self.pomodoro_running = not self.pomodoro_running
        self._update_top_center_label()

    def _reset_pomodoro(self):
        self.pomodoro_running = False
        self.pomodoro_seconds = 25 * 60
        self.lbl_pomo.setText("Pomodoro: 25:00")
        self._update_top_center_label()

    def _tick_pomodoro(self):
        if not self.pomodoro_running:
            return
        if self.pomodoro_seconds > 0:
            self.pomodoro_seconds -= 1
            mins, secs = divmod(self.pomodoro_seconds, 60)
            self.lbl_pomo.setText(f"Pomodoro: {mins:02d}:{secs:02d}")
            self._update_top_center_label()
        else:
            self.pomodoro_running = False
            self.lbl_title.setText("🎉 Waktu Selesai!")

    def _on_fullscreen_changed(self, is_fs: bool):
        if self.cfg["modules"].get("auto_hide_fullscreen", True):
            self.setVisible(not is_fs)

    def _apply_modules_state(self):
        mods = self.cfg.get("modules", {})
        en_fs = bool(mods.get("auto_hide_fullscreen", True))
        en_media = bool(mods.get("media_player", True))
        en_wdrop = bool(mods.get("wifi_drop", True))
        en_ai = bool(mods.get("ai_assistant", True))
        en_pomo = bool(mods.get("pomodoro", True))
        en_clip = bool(mods.get("clipboard_history", True))
        en_priv = bool(mods.get("privacy_guard", True))

        if not en_fs and not self.isVisible():
            self.setVisible(True)

        if hasattr(self, "btn_ai_menu"):
            self.btn_ai_menu.setVisible(en_ai)
        if not en_ai:
            aw = getattr(self, "_ai_second_notch_win", None)
            if aw is not None and aw.isVisible():
                aw.hide_smooth()

        if hasattr(self, "pomo_container"):
            self.pomo_container.setVisible(en_pomo)
        if not en_pomo and getattr(self, "pomodoro_running", False):
            self.pomodoro_running = False

        if hasattr(self, "lbl_clip"):
            self.lbl_clip.setVisible(en_clip)

        if hasattr(self, "btn_mic_status"):
            self.btn_mic_status.setVisible(en_priv)
        if hasattr(self, "btn_cam_status"):
            self.btn_cam_status.setVisible(en_priv)

        if hasattr(self, "wifi_shelf_widget"):
            self.wifi_shelf_widget.setEnabled(en_wdrop)

        self._get_magnet_engine().set_enabled(bool(mods.get("cursor_magnet", True)))

        en_pet = bool(mods.get("snorch_pet_interactive", True))
        if hasattr(self, "desktop_pet") and not en_pet:
            try:
                self.desktop_pet.return_to_notch()
            except Exception:
                pass

        if not en_media:
            self._media_playing = False
        self._update_top_center_label()
        self._sync_pill_geometry()

    def _on_ipc_command(self, cmd: dict):
        action = cmd.get("action")
        if action == "reload_config":
            prev_s = float(cmd.get("preview_seconds", 0.0))
            self._reload_config_live(preview_seconds=prev_s)
        elif action == "summon_pet":
            if hasattr(self, "desktop_pet"):
                self.desktop_pet.summon("cursor_chase")
        elif action == "return_pet":
            if hasattr(self, "desktop_pet"):
                self.desktop_pet.return_to_notch()
        elif action == "test_mascot_sound":
            self._play_mascot_sound("test")
        elif action == "test_charge_anim":
            self._trigger_charging_lightning(play_sound=False)
        elif action == "test_unplug_anim":
            self._trigger_unplug_anim(play_sound=False)
        elif action == "test_charge_sound":
            self._play_charging_sound(unplug=False, force=True)
        elif action == "test_unplug_sound":
            self._play_charging_sound(unplug=True, force=True)
        elif action == "greet_mascot":
            self._play_mascot_sound("greet")
            self._trigger_mascot_greet(custom_text=str(cmd.get("text", "")), force=True)
        elif action == "preview_visualizer":
            prev_s = float(cmd.get("preview_seconds", 3.5))
            self._vis_preview_until = time.monotonic() + prev_s
            self.update()


if __name__ == "__main__":
    fmt = QSurfaceFormat()
    fmt.setAlphaBufferSize(8)
    QSurfaceFormat.setDefaultFormat(fmt)

    signal.signal(signal.SIGINT, signal.SIG_DFL)
    os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "1")
    try:
        QApplication.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
        )
    except Exception:
        pass
    app = QApplication(sys.argv)
    _inter_ttf = os.path.expanduser("~/.local/share/fonts/Inter.ttf")
    if os.path.exists(_inter_ttf):
        QFontDatabase.addApplicationFont(_inter_ttf)
    _inter_f = QFont("SF Pro Display")
    _inter_f.setHintingPreference(QFont.HintingPreference.PreferFullHinting)
    _inter_f.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    app.setFont(_inter_f)
    for _cls in ("QWidget", "QLabel", "QPushButton", "QToolButton", "QFrame", "QLineEdit"):
        QApplication.setFont(_inter_f, _cls)
    app.setStyleSheet('* , QWidget, QLabel, QPushButton, QToolButton, QFrame, QLineEdit { font-family: "SF Pro Text", "SF Pro Display", "Noto Color Emoji", "SF Pro Display", sans-serif; }')
    _crisp_font = app.font()
    _crisp_font.setFamilies(["SF Pro Display", "SF Pro Text", "SF Pro Display", "Noto Color Emoji", "Noto Sans"])
    _crisp_font.setHintingPreference(QFont.HintingPreference.PreferFullHinting)
    _crisp_font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    app.setFont(_crisp_font)
    app.setQuitOnLastWindowClosed(False)
    notch = DynamicNotch()
    notch.show()
    notch._sync_pill_geometry()
    notch._apply_safe_area_strut()
    notch._position_canvas()
    sys.exit(app.exec())

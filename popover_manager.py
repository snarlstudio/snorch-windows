import sys
import time
from modules.cursor_magnet import LiquidWavePopupFilter
import math
import subprocess
from PyQt6.QtCore import (
    Qt, QRect, QRectF, QPropertyAnimation, QEasingCurve,
    QTimer, pyqtProperty, QThread, pyqtSignal
)
from PyQt6.QtGui import (
    QPainter, QPainterPath, QColor, QLinearGradient,
    QPen, QBrush
)
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QFrame, QStackedWidget
)


class _ScanningSpinnerWidget(QWidget):
    """Ikon pemindaian berputar & berdenyut halus selama mencari jaringan Wi-Fi / perangkat Bluetooth."""
    def __init__(self, accent_hex="#FF4D8D", parent=None):
        super().__init__(parent)
        self.setFixedSize(20, 20)
        self._accent = QColor(accent_hex) if QColor(accent_hex).isValid() else QColor("#FF4D8D")
        self._angle = 0
        self._pulse = 0.0
        self._dir = 1
        self._active = False
        self._timer = QTimer(self)
        self._timer.setInterval(28)
        self._timer.timeout.connect(self._tick)

    def set_accent(self, accent_hex: str):
        if QColor(accent_hex).isValid():
            self._accent = QColor(accent_hex)
        self.update()

    def set_scanning(self, active: bool):
        self._active = bool(active)
        if self._active:
            if not self._timer.isActive():
                self._timer.start()
            self.show()
        else:
            self._timer.stop()
            self.hide()
        self.update()

    def _tick(self):
        self._angle = (self._angle + 12) % 360
        self._pulse += 0.08 * self._dir
        if self._pulse >= 1.0:
            self._pulse = 1.0
            self._dir = -1
        elif self._pulse <= 0.0:
            self._pulse = 0.0
            self._dir = 1
        self.update()

    def _build_ai(self, lay, accent):
        from modules.ai_chat_ui import NotchAIWidget
        if getattr(self, "_persistent_ai_widget", None) is None:
            self._persistent_ai_widget = NotchAIWidget(self._notch.ai)
        w = self._persistent_ai_widget
        w.setParent(self._pages["ai"][0])
        w.show()
        lay.addWidget(w)
        QTimer.singleShot(80, lambda: w.input_edit.setFocus())

    def paintEvent(self, event):
        if not self._active:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        cx, cy = self.width() / 2.0, self.height() / 2.0

        pulse_r = 3.2 + 2.2 * self._pulse
        halo = QColor(self._accent)
        halo.setAlpha(int(75 + 110 * self._pulse))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(halo)
        p.drawEllipse(QRectF(cx - pulse_r, cy - pulse_r, pulse_r * 2, pulse_r * 2))

        pen = QPen(self._accent, 2.2)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        arc_rect = QRectF(3.0, 3.0, self.width() - 6.0, self.height() - 6.0)
        p.drawArc(arc_rect, int(-self._angle * 16), int(250 * 16))


class _DeviceScanWorker(QThread):
    finished_scan = pyqtSignal(str, bool, list)

    def __init__(self, kind: str, trigger_rescan: bool = False, parent=None):
        super().__init__(parent)
        self.kind = kind
        self.trigger_rescan = trigger_rescan

    def run(self):
        if self.kind == "wifi":
            try:
                st = subprocess.check_output(
                    ["nmcli", "radio", "wifi"],
                    stderr=subprocess.DEVNULL, text=True, timeout=1.5
                ).strip().lower()
            except Exception:
                st = "disabled"
            wifi_on = (st == "enabled")
            if not wifi_on:
                self.finished_scan.emit("wifi", False, [])
                return

            if self.trigger_rescan:
                try:
                    subprocess.run(
                        ["nmcli", "dev", "wifi", "rescan"],
                        stderr=subprocess.DEVNULL, stdout=subprocess.DEVNULL, timeout=3.0
                    )
                except Exception:
                    pass

            out = ""
            for cmd in (
                ["nmcli", "-t", "-f", "ACTIVE,SSID,SIGNAL", "dev", "wifi"],
                ["/usr/bin/nmcli", "-t", "-f", "ACTIVE,SSID,SIGNAL", "dev", "wifi"],
            ):
                try:
                    out = subprocess.check_output(cmd, stderr=subprocess.DEVNULL, text=True, timeout=2.5)
                    if out.strip():
                        break
                except Exception:
                    pass

            seen = set()
            rows = []
            for ln in out.splitlines():
                parts = ln.rsplit(":", 2)
                if len(parts) < 3:
                    continue
                act = parts[0].strip() in ("yes", "*")
                ssid = parts[1].replace("\\:", ":").strip()
                sig = parts[2].strip()
                if not ssid or ssid in seen:
                    continue
                seen.add(ssid)
                rows.append((act, ssid, sig))

            try:
                cur_ssid = subprocess.check_output(
                    ["iwgetid", "-r"], stderr=subprocess.DEVNULL, text=True, timeout=1.0
                ).strip()
            except Exception:
                cur_ssid = ""
            if cur_ssid and cur_ssid not in seen:
                rows.insert(0, (True, cur_ssid, "100"))
            rows.sort(key=lambda r: (not r[0], -int(r[2]) if r[2].isdigit() else 0))
            self.finished_scan.emit("wifi", True, rows[:6])

        elif self.kind == "bt":
            try:
                info = subprocess.check_output(
                    ["bluetoothctl", "show"], stderr=subprocess.DEVNULL, text=True, timeout=1.5
                )
            except Exception:
                info = ""
            bt_on = "Powered: yes" in info
            if not bt_on:
                self.finished_scan.emit("bt", False, [])
                return

            devs_raw = ""
            for bt_cmd in (["bluetoothctl", "devices"], ["bluetoothctl", "paired-devices"]):
                try:
                    devs_raw = subprocess.check_output(bt_cmd, stderr=subprocess.DEVNULL, text=True, timeout=1.5)
                    if devs_raw.strip():
                        break
                except Exception:
                    pass

            rows = []
            for ln in devs_raw.splitlines():
                parts = ln.strip().split(" ", 2)
                if len(parts) < 3 or parts[0] != "Device":
                    continue
                mac, name = parts[1], parts[2].strip()
                try:
                    dinfo = subprocess.check_output(
                        ["bluetoothctl", "info", mac], stderr=subprocess.DEVNULL, text=True, timeout=1.0
                    )
                    conn = "Connected: yes" in dinfo
                except Exception:
                    conn = False
                rows.append((conn, mac, name))
                if len(rows) >= 6:
                    break
            rows.sort(key=lambda r: not r[0])
            self.finished_scan.emit("bt", True, rows)


class _LiquidToggleSwitch(QWidget):
    def __init__(self, checked: bool, accent: str, on_toggle, parent=None):
        super().__init__(parent)
        self._checked = bool(checked)
        self._pos = 1.0 if self._checked else 0.0
        self._on_toggle = on_toggle
        self._hovered = False
        self.setFixedSize(58, 26)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.setStyleSheet("background: transparent; border: none;")

        self._anim = QPropertyAnimation(self, b"knobPos", self)
        self._anim.setDuration(220)
        self._anim.setEasingCurve(QEasingCurve.Type.OutBack)

    @pyqtProperty(float)
    def knobPos(self):
        return self._pos

    @knobPos.setter
    def knobPos(self, val):
        self._pos = float(val)
        self.update()

    def isChecked(self) -> bool:
        return self._checked

    def setChecked(self, val: bool):
        self._checked = bool(val)
        self._anim.stop()
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(1.0 if self._checked else 0.0)
        self._anim.start()

    def enterEvent(self, event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            event.accept()
            self._checked = not self._checked
            self._anim.stop()
            self._anim.setStartValue(self._pos)
            self._anim.setEndValue(1.0 if self._checked else 0.0)
            self._anim.start()
            if callable(self._on_toggle):
                self._on_toggle(self._checked)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)

        t = max(0.0, min(1.0, self._pos))
        r = QRectF(1.5, 1.5, self.width() - 3.0, self.height() - 3.0)
        rad = r.height() / 2.0

        # OFF: Abu-abu gelap (#262633) | ON: Hijau Emerald menyala (#16A34A -> #22C55E)
        off_bg = QColor(38, 38, 51, 255)
        on_bg = QColor(22, 185, 92, 255)

        track_col = QColor(
            int(off_bg.red() + (on_bg.red() - off_bg.red()) * t),
            int(off_bg.green() + (on_bg.green() - off_bg.green()) * t),
            int(off_bg.blue() + (on_bg.blue() - off_bg.blue()) * t),
            255,
        )

        # Glow hijau saat ON
        if t > 0.05:
            p.setPen(QPen(QColor(34, 197, 94, int(90 * t)), 2.5))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(0.8, 0.8, self.width() - 1.6, self.height() - 1.6), rad + 0.7, rad + 0.7)

        # Kapsul utama
        border_col = QColor(
            int(110 + 70 * t),
            int(110 + 145 * t),
            int(125 + 50 * t),
            210 if self._hovered else 160,
        )
        p.setPen(QPen(border_col, 1.3))
        p.setBrush(QBrush(track_col))
        p.drawRoundedRect(r, rad, rad)

        # Tulisan ON (hijau/putih terang di kiri) & OFF (abu terang di kanan)
        f = p.font()
        f.setFamily("Sans Serif")
        f.setPixelSize(10)
        f.setBold(True)
        p.setFont(f)

        if t > 0.35:
            p.setPen(QColor(255, 255, 255, int(245 * t)))
            p.drawText(QRectF(8.0, 1.5, 24.0, self.height() - 3.0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, "ON")
        if t < 0.65:
            p.setPen(QColor(195, 198, 212, int(210 * (1.0 - t))))
            p.drawText(QRectF(self.width() - 33.0, 1.5, 25.0, self.height() - 3.0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, "OFF")

        # Knob geser dengan efek liquid stretch
        stretch = math.sin(t * math.pi) * 4.5
        knob_d = self.height() - 7.0
        knob_w = knob_d + stretch
        travel = self.width() - knob_w - 7.0
        kx = 3.5 + max(0.0, min(1.0, self._pos)) * travel
        ky = 3.5

        # Bayangan knob
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 95))
        p.drawRoundedRect(QRectF(kx, ky + 1.0, knob_w, knob_d), knob_d / 2.0, knob_d / 2.0)

        # Lingkaran knob
        p.setBrush(QColor(255, 255, 255, 255))
        p.drawRoundedRect(QRectF(kx, ky, knob_w, knob_d), knob_d / 2.0, knob_d / 2.0)

        # Titik hijau kecil di tengah knob saat ON
        if t > 0.2:
            p.setBrush(QColor(22, 185, 92, int(230 * t)))
            p.drawEllipse(QPointF(kx + knob_w / 2.0, ky + knob_d / 2.0), 2.8 * t, 2.8 * t)


class LiquidPopoverWindow(QWidget):
    def __init__(self, notch_win):
        super().__init__(notch_win)
        self._notch = notch_win
        self._active_key = ""
        self._is_hiding = False
        self._scan_worker = None
        self._anim = None
        self._geom_anim = None

        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.setMouseTracking(True)
        self.hide()

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(0)

        self._stack = QStackedWidget(self)
        self._stack.setStyleSheet("background: transparent;")
        root.addWidget(self._stack)

        self._pages = {}
        for key in ("wifi", "bt", "pwrmode", "batlimit", "mic", "cam", "power", "ai"):
            page = QWidget(self._stack)
            page.setStyleSheet("background: transparent;")
            lay = QVBoxLayout(page)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setSpacing(6)
            self._stack.addWidget(page)
            self._pages[key] = (page, lay)

    def _clear_layout(self, lay):
        while lay.count():
            it = lay.takeAt(0)
            if it.widget() is not None:
                if it.widget() is getattr(self, "_persistent_ai_widget", None):
                    it.widget().hide()
                else:
                    it.widget()._pending_delete = True
                    it.widget().hide()
                    it.widget().deleteLater()
            elif it.layout() is not None:
                self._clear_layout(it.layout())

    def _add_header(self, lay, title_txt: str):
        lbl = QLabel(title_txt)
        lbl.setStyleSheet("color: #ffffff; font-size: 12px; font-weight: 700; background: transparent;")
        lay.addWidget(lbl)

    def _pill_btn(self, text: str, active: bool = False, accent: str = "#FF4D8D") -> QPushButton:
        b = QPushButton(text)
        b.setMinimumHeight(28)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        c = QColor(accent) if QColor(accent).isValid() else QColor("#FF4D8D")
        if active:
            b.setStyleSheet(
                f"QPushButton {{ color: #ffffff; background: rgba({c.red()},{c.green()},{c.blue()},0.26); "
                f"border: 1px solid rgba({c.red()},{c.green()},{c.blue()},0.62); "
                f"border-radius: 12px; padding: 6px 11px; text-align: left; font-size: 11px; font-weight: 600; }}"
                f"QPushButton:hover {{ background: rgba({c.red()},{c.green()},{c.blue()},0.36); }}"
            )
        else:
            b.setStyleSheet(
                "QPushButton { color: rgba(255,255,255,0.88); background: rgba(255,255,255,0.07); "
                "border: 1px solid rgba(255,255,255,0.12); "
                "border-radius: 12px; padding: 6px 11px; text-align: left; font-size: 11px; font-weight: 500; }"
                "QPushButton:hover { background: rgba(255,255,255,0.14); }"
            )
        return b

    def toggle(self, key: str):
        if self.isVisible() and not self._is_hiding and self._active_key == key:
            self.hide_smooth()
        else:
            self.open_panel(key)

    def hide_smooth(self):
        if not self.isVisible() or self._is_hiding:
            return
        self._is_hiding = True
        self._wave_t0 = time.monotonic()
        self._wave_dur = 0.20
        self._active_key = ""
        if self._anim is not None:
            self._anim.stop()
        cur = self.geometry()
        end_r = QRect(cur.x(), cur.y(), max(40, cur.width() - 28), max(24, cur.height() - 18))
        anim = QPropertyAnimation(self, b"geometry", self)
        anim.setDuration(165)
        anim.setEasingCurve(QEasingCurve.Type.InCubic)
        anim.setStartValue(cur)
        anim.setEndValue(end_r)
        anim.finished.connect(self._finish_hide)
        anim.valueChanged.connect(lambda _v: self._notch._update_mask() if hasattr(self._notch, '_update_mask') else None)
        anim.finished.connect(lambda: self._notch._update_mask() if hasattr(self._notch, '_update_mask') else None)
        self._anim = anim
        anim.start()
        if hasattr(self._notch, '_update_mask'):
            self._notch._update_mask()

    def sync_position(self):
        if not self._active_key or not self.isVisible():
            return
        pill_r = self._notch._pill_rect()
        w = self.width()
        h = self.height()
        x_pos = min(int(pill_r.right()) + 10, self._notch.width() - w - 10)
        y_pos = int(pill_r.top()) + 4
        if (self._anim is None or self._anim.state() == 0) and (self._geom_anim is None or self._geom_anim.state() == 0):
            if self.x() != x_pos or self.y() != y_pos:
                self.move(x_pos, y_pos)

    def _finish_hide(self):
        self._is_hiding = False
        self.hide()
        if hasattr(self._notch, '_update_mask'):
            self._notch._update_mask()

    def _calc_layout_height(self, lay) -> int:
        total = 0
        for i in range(lay.count()):
            it = lay.itemAt(i)
            if it.widget() is not None:
                w_item = it.widget()
                if getattr(w_item, "_pending_delete", False):
                    continue
                w_item.adjustSize()
                total += max(w_item.sizeHint().height(), w_item.minimumSizeHint().height(), 28) + 6
            elif it.layout() is not None:
                total += max(self._calc_layout_height(it.layout()), 26) + 6
        return total

    def _animate_resize_to_fit(self):
        if not self._active_key or self._active_key not in self._pages:
            return
        page, lay = self._pages[self._active_key]
        width = getattr(self, '_target_width', 285)
        lay.invalidate()
        lay.activate()
        self._stack.updateGeometry()
        target_h = 258 if key == 'ai' else max(24 + self._calc_layout_height(lay), 78)
        cur = self.geometry()
        if abs(cur.height() - target_h) < 3:
            return
        if self._geom_anim is not None:
            self._geom_anim.stop()
        ga = QPropertyAnimation(self, b"geometry", self)
        ga.setDuration(190)
        ga.setEasingCurve(QEasingCurve.Type.OutCubic)
        ga.setStartValue(cur)
        ga.setEndValue(QRect(cur.x(), cur.y(), width, target_h))
        ga.valueChanged.connect(lambda _v: self._notch._update_mask() if hasattr(self._notch, '_update_mask') else None)
        ga.finished.connect(lambda: self._notch._update_mask() if hasattr(self._notch, '_update_mask') else None)
        self._geom_anim = ga
        ga.start()
        if hasattr(self._notch, '_update_mask'):
            self._notch._update_mask()

    def open_panel(self, key: str, override_state=None):
        if self._anim is not None:
            self._anim.stop()
        self._is_hiding = False
        self._wave_t0 = time.monotonic()
        self._wave_dur = 0.30
        self._active_key = key
        self._target_width = 285
        self._target_width = 285

        page, lay = self._pages[key]
        self._clear_layout(lay)

        t = self._notch.cfg.get("theme", {}) if isinstance(getattr(self._notch, "cfg", None), dict) else {}
        accent = str(t.get("accent_color", "#FF4D8D"))

        width = 285
        self._target_width = width
        self._target_width = width
        if key == "wifi":
            self._build_wifi(lay, accent, override_state)
        elif key == "bt":
            self._build_bt(lay, accent, override_state)
        elif key == "pwrmode":
            width = 255
            self._target_width = width
            self._target_width = width
            self._build_pwrmode(lay, accent)
        elif key == "batlimit":
            width = 255
            self._target_width = width
            self._target_width = width
            self._build_batlimit(lay, accent)
        elif key == "mic":
            width = 305
            self._target_width = width
            self._target_width = width
            self._build_mic(lay, accent)
        elif key == "cam":
            width = 305
            self._target_width = width
            self._target_width = width
            self._build_cam(lay, accent)
        elif key == "power":
            width = 260
            self._target_width = width
            self._target_width = width
            self._build_power(lay, accent)
        elif key == "ai":
            width = 365
            self._target_width = width
            self._build_ai(lay, accent)

        self._stack.setCurrentWidget(page)
        page.setFixedWidth(width - 28)
        for lbl in page.findChildren(QLabel):
            if lbl.wordWrap():
                lbl.setFixedWidth(width - 32)
                lbl.adjustSize()
        lay.invalidate()
        lay.activate()
        self._stack.updateGeometry()
        target_h = max(24 + self._calc_layout_height(lay), 78)

        pill_r = self._notch._pill_rect()
        x_pos = min(int(pill_r.right()) + 10, self._notch.width() - width - 10)
        y_pos = int(pill_r.top()) + 4

        start_r = QRect(x_pos - 14, y_pos, max(60, width - 28), max(34, target_h - 14))
        end_r = QRect(x_pos, y_pos, width, target_h)
        self.setGeometry(end_r)
        self.show()
        self.raise_()
        if hasattr(self._notch, '_update_mask'):
            self._notch._update_mask()
        self.setGeometry(start_r)

        anim = QPropertyAnimation(self, b"geometry", self)
        anim.setDuration(210)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.setStartValue(start_r)
        anim.setEndValue(end_r)
        self._anim = anim
        anim.start()

    def _start_async_scan(self, kind: str, trigger_rescan: bool = False):
        if getattr(self, "_scan_worker", None) is not None and self._scan_worker.isRunning():
            try:
                self._scan_worker.finished_scan.disconnect()
            except Exception:
                pass
        worker = _DeviceScanWorker(kind, trigger_rescan=trigger_rescan, parent=self)
        worker.finished_scan.connect(self._on_async_scan_done)
        self._scan_worker = worker
        worker.start()

    def _on_async_scan_done(self, kind: str, is_on: bool, rows: list):
        if getattr(self, "_active_key", "") != kind:
            return
        t = self._notch.cfg.get("theme", {}) if isinstance(getattr(self._notch, "cfg", None), dict) else {}
        accent = str(t.get("accent_color", "#FF4D8D"))

        if kind == "wifi":
            spinner = getattr(self, "_wifi_spinner", None)
            if spinner is not None:
                spinner.set_scanning(False)
            sw = getattr(self, "_wifi_switch", None)
            if sw is not None and sw.isChecked() != is_on:
                sw.setChecked(is_on)
            list_box = getattr(self, "_wifi_list_box", None)
            if list_box is None:
                return
            self._clear_layout(list_box)
            if not is_on:
                lbl = QLabel("Wi-Fi dinonaktifkan.")
                lbl.setStyleSheet("color: rgba(255,255,255,0.55); font-size: 11px; background: transparent;")
                list_box.addWidget(lbl)
            elif not rows:
                lbl = QLabel("Tidak ada jaringan Wi-Fi ditemukan.")
                lbl.setStyleSheet("color: rgba(255,255,255,0.55); font-size: 11px; background: transparent;")
                list_box.addWidget(lbl)
            else:
                for act, ssid, sig in rows:
                    prefix = "✓ " if act else "📶 "
                    b = self._pill_btn(f"{prefix}{ssid} ({sig}%)", active=act, accent=accent)
                    if not act:
                        b.clicked.connect(lambda checked=False, s_name=ssid: (
                            subprocess.Popen(["nmcli", "dev", "wifi", "connect", s_name]),
                            QTimer.singleShot(1400, self._notch._refresh_sys_control_badges_async),
                            QTimer.singleShot(1600, lambda: self.open_panel("wifi") if self._active_key == "wifi" and self.isVisible() else None)
                        ))
                    list_box.addWidget(b)
            self._animate_resize_to_fit()

        elif kind == "bt":
            spinner = getattr(self, "_bt_spinner", None)
            if spinner is not None:
                spinner.set_scanning(False)
            sw = getattr(self, "_bt_switch", None)
            if sw is not None and sw.isChecked() != is_on:
                sw.setChecked(is_on)
            list_box = getattr(self, "_bt_list_box", None)
            if list_box is None:
                return
            self._clear_layout(list_box)
            if not is_on:
                lbl = QLabel("Bluetooth dinonaktifkan.")
                lbl.setStyleSheet("color: rgba(255,255,255,0.55); font-size: 11px; background: transparent;")
                list_box.addWidget(lbl)
            elif not rows:
                lbl = QLabel("Tidak ada perangkat tersimpan.")
                lbl.setStyleSheet("color: rgba(255,255,255,0.55); font-size: 11px; background: transparent;")
                list_box.addWidget(lbl)
            else:
                for conn, mac, name in rows:
                    b = self._pill_btn(f"{'✓ ' if conn else '🎧 '}{name}", active=conn, accent=accent)
                    action = "disconnect" if conn else "connect"
                    b.clicked.connect(lambda checked=False, m=mac, a=action: (
                        subprocess.Popen(["bluetoothctl", a, m]),
                        QTimer.singleShot(1200, self._notch._refresh_sys_control_badges_async),
                        QTimer.singleShot(1400, lambda: self.open_panel("bt") if self._active_key == "bt" and self.isVisible() else None)
                    ))
                    list_box.addWidget(b)
            self._animate_resize_to_fit()

    def _build_wifi(self, lay, accent, override_state=None):
        if override_state is not None:
            wifi_on = bool(override_state)
        else:
            try:
                st = subprocess.check_output(["nmcli", "radio", "wifi"], stderr=subprocess.DEVNULL, text=True, timeout=0.8).strip().lower()
                wifi_on = (st == "enabled")
            except Exception:
                wifi_on = False

        hdr = QHBoxLayout()
        hdr.setSpacing(6)
        title = QLabel("📶 Wi-Fi")
        title.setStyleSheet("color: #ffffff; font-size: 12px; font-weight: 700; background: transparent;")
        hdr.addWidget(title)

        spinner = _ScanningSpinnerWidget(accent_hex=accent, parent=self)
        self._wifi_spinner = spinner
        hdr.addWidget(spinner)
        hdr.addStretch(1)

        list_box = QVBoxLayout()
        list_box.setSpacing(6)
        self._wifi_list_box = list_box

        def _on_wifi_switch(new_state: bool):
            subprocess.Popen(["nmcli", "radio", "wifi", "on" if new_state else "off"])
            QTimer.singleShot(700, self._notch._refresh_sys_control_badges_async)
            if new_state:
                self._clear_layout(self._wifi_list_box)
                scan_lbl = QLabel("Menyalakan & memindai jaringan...")
                scan_lbl.setStyleSheet("color: rgba(255,255,255,0.68); font-size: 11px; background: transparent;")
                self._wifi_list_box.addWidget(scan_lbl)
                self._wifi_spinner.set_scanning(True)
                self._animate_resize_to_fit()
                QTimer.singleShot(900, lambda: self._start_async_scan("wifi", trigger_rescan=True))
            else:
                self._wifi_spinner.set_scanning(False)
                self._clear_layout(self._wifi_list_box)
                off_lbl = QLabel("Wi-Fi dinonaktifkan.")
                off_lbl.setStyleSheet("color: rgba(255,255,255,0.55); font-size: 11px; background: transparent;")
                self._wifi_list_box.addWidget(off_lbl)
                self._animate_resize_to_fit()

        sw = _LiquidToggleSwitch(wifi_on, accent, _on_wifi_switch)
        self._wifi_switch = sw
        hdr.addWidget(sw)
        lay.addLayout(hdr)
        lay.addLayout(list_box)

        if not wifi_on:
            spinner.set_scanning(False)
            lbl = QLabel("Wi-Fi dinonaktifkan.")
            lbl.setStyleSheet("color: rgba(255,255,255,0.55); font-size: 11px; background: transparent;")
            list_box.addWidget(lbl)
        else:
            spinner.set_scanning(True)
            lbl = QLabel("Mencari jaringan Wi-Fi...")
            lbl.setStyleSheet("color: rgba(255,255,255,0.65); font-size: 11px; background: transparent;")
            list_box.addWidget(lbl)
            QTimer.singleShot(40, lambda: self._start_async_scan("wifi", trigger_rescan=False))

    def _build_bt(self, lay, accent, override_state=None):
        if override_state is not None:
            bt_on = bool(override_state)
        else:
            try:
                info = subprocess.check_output(["bluetoothctl", "show"], stderr=subprocess.DEVNULL, text=True, timeout=0.8)
                bt_on = "Powered: yes" in info
            except Exception:
                bt_on = False

        hdr = QHBoxLayout()
        hdr.setSpacing(6)
        title = QLabel("ᛒ Bluetooth")
        title.setStyleSheet("color: #ffffff; font-size: 12px; font-weight: 700; background: transparent;")
        hdr.addWidget(title)

        spinner = _ScanningSpinnerWidget(accent_hex=accent, parent=self)
        self._bt_spinner = spinner
        hdr.addWidget(spinner)
        hdr.addStretch(1)

        list_box = QVBoxLayout()
        list_box.setSpacing(6)
        self._bt_list_box = list_box

        def _on_bt_switch(new_state: bool):
            subprocess.Popen(["sh", "-c", "rfkill unblock bluetooth; bluetoothctl power on" if new_state else "bluetoothctl power off"])
            QTimer.singleShot(600, self._notch._refresh_sys_control_badges_async)
            if new_state:
                self._clear_layout(self._bt_list_box)
                scan_lbl = QLabel("Menyalakan & mencari perangkat...")
                scan_lbl.setStyleSheet("color: rgba(255,255,255,0.68); font-size: 11px; background: transparent;")
                self._bt_list_box.addWidget(scan_lbl)
                self._bt_spinner.set_scanning(True)
                self._animate_resize_to_fit()
                QTimer.singleShot(800, lambda: self._start_async_scan("bt", trigger_rescan=True))
            else:
                self._bt_spinner.set_scanning(False)
                self._clear_layout(self._bt_list_box)
                off_lbl = QLabel("Bluetooth dinonaktifkan.")
                off_lbl.setStyleSheet("color: rgba(255,255,255,0.55); font-size: 11px; background: transparent;")
                self._bt_list_box.addWidget(off_lbl)
                self._animate_resize_to_fit()

        sw = _LiquidToggleSwitch(bt_on, accent, _on_bt_switch)
        self._bt_switch = sw
        hdr.addWidget(sw)
        lay.addLayout(hdr)
        lay.addLayout(list_box)

        if not bt_on:
            spinner.set_scanning(False)
            lbl = QLabel("Bluetooth dinonaktifkan.")
            lbl.setStyleSheet("color: rgba(255,255,255,0.55); font-size: 11px; background: transparent;")
            list_box.addWidget(lbl)
        else:
            spinner.set_scanning(True)
            lbl = QLabel("Mencari perangkat Bluetooth...")
            lbl.setStyleSheet("color: rgba(255,255,255,0.65); font-size: 11px; background: transparent;")
            list_box.addWidget(lbl)
            QTimer.singleShot(40, lambda: self._start_async_scan("bt", trigger_rescan=False))

    def _build_pwrmode(self, lay, accent):
        self._add_header(lay, "⚡ Mode Performa")
        cur = ""
        try:
            cur = subprocess.check_output(
                ["powerprofilesctl", "get"], stderr=subprocess.DEVNULL, text=True, timeout=1.0
            ).strip().lower()
        except Exception:
            pass
        for mode_id, label in [
            ("power-saver", "🍃 Hemat Daya (Power Saver)"),
            ("balanced", "⚖️ Seimbang (Balanced)"),
            ("performance", "🚀 Performa Tinggi (Performance)"),
        ]:
            b = self._pill_btn(f"{'✓ ' if cur == mode_id else ''}{label}", active=(cur == mode_id), accent=accent)
            b.clicked.connect(lambda checked=False, m=mode_id: (
                subprocess.Popen(["powerprofilesctl", "set", m]),
                QTimer.singleShot(350, self._notch._refresh_sys_control_badges_async),
                QTimer.singleShot(400, lambda: self.open_panel("pwrmode") if self._active_key == "pwrmode" and self.isVisible() else None),
            ))
            lay.addWidget(b)

    def _build_batlimit(self, lay, accent):
        self._add_header(lay, "🔋 Batas Pengisian Baterai")
        cur_limit = None
        for path in (
            "/sys/class/power_supply/BAT0/charge_control_end_threshold",
            "/sys/class/power_supply/BAT1/charge_control_end_threshold",
        ):
            try:
                with open(path) as f:
                    cur_limit = int(f.read().strip())
                break
            except Exception:
                pass
        for pct, desc in [
            (80, "🛡️ 80% — Awetkan Umur Baterai"),
            (100, "⚡ 100% — Isi Penuh Maksimal"),
        ]:
            act = (cur_limit == pct)
            b = self._pill_btn(f"{'✓ ' if act else ''}{desc}", active=act, accent=accent)
            b.clicked.connect(lambda checked=False, val=pct: (
                subprocess.Popen([
                    "pkexec", "sh", "-c",
                    f"for f in /sys/class/power_supply/BAT*/charge_control_end_threshold; do [ -w \"$f\" ] && echo {val} > \"$f\"; done"
                ]),
                QTimer.singleShot(600, self._notch._refresh_sys_control_badges_async),
                QTimer.singleShot(700, lambda: self.open_panel("batlimit") if self._active_key == "batlimit" and self.isVisible() else None),
            ))
            lay.addWidget(b)

    def _build_mic(self, lay, accent):
        muted = False
        try:
            out = subprocess.check_output(
                ["pactl", "get-source-mute", "@DEFAULT_SOURCE@"], stderr=subprocess.DEVNULL, text=True, timeout=1.0
            )
            muted = "yes" in out.lower()
        except Exception:
            pass

        hdr = QHBoxLayout()
        hdr.setSpacing(6)
        title = QLabel("🎙️ Mikrofon Sistem")
        title.setStyleSheet("color: #ffffff; font-size: 12px; font-weight: 700; background: transparent;")
        hdr.addWidget(title)
        hdr.addStretch(1)

        def _on_mic_switch(new_state: bool):
            subprocess.Popen(["pactl", "set-source-mute", "@DEFAULT_SOURCE@", "0" if new_state else "1"])
            QTimer.singleShot(250, self._notch._refresh_sys_control_badges_async)
            QTimer.singleShot(300, lambda: self.open_panel("mic") if self._active_key == "mic" and self.isVisible() else None)

        sw = _LiquidToggleSwitch(not muted, accent, _on_mic_switch)
        hdr.addWidget(sw)
        lay.addLayout(hdr)

        try:
            apps = self._notch._get_mic_using_apps() if hasattr(self._notch, "_get_mic_using_apps") else (getattr(self._notch, "_last_mic_items", []) or [])
        except Exception:
            apps = getattr(self._notch, "_last_mic_items", []) or []

        if not apps:
            lbl = QLabel("Tidak ada aplikasi yang memakai mikrofon.")
            lbl.setStyleSheet("color: rgba(255,255,255,0.58); font-size: 11px; background: transparent;")
            lay.addWidget(lbl)
        else:
            for item in apps[:6]:
                if isinstance(item, dict):
                    base_name = item.get("name") or item.get("app") or ""
                    details = item.get("details") or []
                    if isinstance(details, list) and details:
                        label_txt = f"{base_name} — {', '.join(str(d) for d in details[:2])}" if base_name else ", ".join(str(d) for d in details[:2])
                    else:
                        label_txt = base_name or item.get("label") or item.get("title") or str(item)
                elif isinstance(item, (tuple, list)):
                    label_txt = " — ".join(str(x) for x in item if x)
                else:
                    label_txt = str(item)
                b = self._pill_btn(f"🟢 {label_txt}", active=True, accent=accent)
                lay.addWidget(b)

    def _build_cam(self, lay, accent):
        self._add_header(lay, "📷 Kamera Web")
        try:
            apps = self._notch._get_cam_using_apps() if hasattr(self._notch, "_get_cam_using_apps") else (getattr(self._notch, "_last_cam_items", []) or [])
        except Exception:
            apps = getattr(self._notch, "_last_cam_items", []) or []

        if not apps:
            lbl = QLabel("Tidak ada aplikasi yang memakai kamera saat ini.")
            lbl.setWordWrap(True)
            lbl.setStyleSheet("color: rgba(255,255,255,0.58); font-size: 11px; background: transparent;")
            lay.addWidget(lbl)
        else:
            for item in apps[:6]:
                if isinstance(item, dict):
                    base_name = item.get("name") or item.get("app") or ""
                    details = item.get("details") or []
                    if isinstance(details, list) and details:
                        label_txt = f"{base_name} — {', '.join(str(d) for d in details[:2])}" if base_name else ", ".join(str(d) for d in details[:2])
                    else:
                        label_txt = base_name or item.get("label") or item.get("title") or str(item)
                elif isinstance(item, (tuple, list)):
                    label_txt = " — ".join(str(x) for x in item if x)
                else:
                    label_txt = str(item)
                b = self._pill_btn(f"🟢 {label_txt}", active=True, accent=accent)
                lay.addWidget(b)

    def _build_power(self, lay, accent):
        self._add_header(lay, "⏻ Opsi Daya Sistem")
        for label, cmd in [
            ("🔒 Lock — Kunci Layar", ["sh", "-c", "cinnamon-screensaver-command -l || xdg-screensaver lock"]),
            ("🌙 Sleep — Tidurkan Perangkat", ["systemctl", "suspend"]),
            ("🔄 Restart — Mulai Ulang", ["sh", "-c", "cinnamon-session-quit --reboot || systemctl reboot"]),
            ("⏻ Power — Matikan Perangkat", ["sh", "-c", "cinnamon-session-quit --power-off || systemctl poweroff"]),
        ]:
            b = self._pill_btn(label, active=False, accent=accent)
            b.clicked.connect(lambda checked=False, c=cmd: (self.hide_smooth(), subprocess.Popen(c)))
            lay.addWidget(b)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        t = self._notch.cfg.get("theme", {}) if isinstance(getattr(self._notch, "cfg", None), dict) else {}
        accent = QColor(str(t.get("accent_color", "#FF4D8D")))
        if not accent.isValid():
            accent = QColor("#FF4D8D")

        r = QRectF(1.0, 1.0, self.width() - 2.0, self.height() - 2.0)
        path = QPainterPath()
        path.addRoundedRect(r, 20.0, 20.0)

        bg = QLinearGradient(0.0, 0.0, 0.0, float(self.height()))
        bg.setColorAt(0.0, QColor(18, 16, 24, 242))
        bg.setColorAt(1.0, QColor(10, 9, 15, 248))
        p.setBrush(QBrush(bg))
        p.setPen(QPen(QColor(accent.red(), accent.green(), accent.blue(), 135), 1.35))
        p.drawPath(path)

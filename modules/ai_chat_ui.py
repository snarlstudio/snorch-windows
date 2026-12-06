import time
from modules.cursor_magnet import LiquidWavePopupFilter
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QScrollArea, QSizePolicy, QVBoxLayout, QWidget
)


class _ChatBubble(QFrame):
    def __init__(self, text: str, is_user: bool, parent=None):
        super().__init__(parent)
        self.raw_text = text
        self.setObjectName("AiUserBubble" if is_user else "AiBotBubble")
        if is_user:
            self.setStyleSheet("""
                QFrame#AiUserBubble {
                    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                        stop:0 rgba(255, 77, 141, 0.34),
                        stop:1 rgba(192, 132, 252, 0.24));
                    border: 1px solid rgba(255, 111, 165, 0.48);
                    border-radius: 13px;
                }
            """)
        else:
            self.setStyleSheet("""
                QFrame#AiBotBubble {
                    background: rgba(255, 255, 255, 0.055);
                    border: 1px solid rgba(255, 255, 255, 0.11);
                    border-radius: 13px;
                }
            """)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 7, 10, 7)
        lay.setSpacing(4)

        lbl = QLabel(text)
        lbl.setWordWrap(True)
        lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lbl.setStyleSheet(
            f"color: {'#FFF5F8' if is_user else '#F4F4F5'}; "
            "font-size: 11px; background: transparent; border: none;"
        )
        lay.addWidget(lbl)

        if not is_user:
            foot = QHBoxLayout()
            foot.setContentsMargins(0, 0, 0, 0)
            foot.addStretch()
            btn_copy = QPushButton("Salin")
            btn_copy.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_copy.setStyleSheet("""
                QPushButton {
                    background: rgba(255, 255, 255, 0.07);
                    color: #D4D4D8;
                    border: 1px solid rgba(255, 255, 255, 0.12);
                    border-radius: 7px;
                    padding: 1px 7px;
                    font-size: 9px;
                    font-weight: 600;
                }
                QPushButton:hover {
                    background: rgba(255, 111, 165, 0.25);
                    color: #FFFFFF;
                    border-color: rgba(255, 111, 165, 0.5);
                }
            """)
            btn_copy.clicked.connect(lambda: self._copy_text(btn_copy))
            foot.addWidget(btn_copy)
            lay.addLayout(foot)

    def _copy_text(self, btn: QPushButton):
        cb = QGuiApplication.clipboard()
        if cb:
            cb.setText(self.raw_text)
        btn.setText("✓ Tersalin")
        QTimer.singleShot(1400, lambda: btn.setText("Salin"))


class NotchAIWidget(QWidget):
    def __init__(self, ai_engine, parent=None):
        super().__init__(parent)
        self.ai = ai_engine
        self._thinking = False
        self._dot_step = 0
        self._typing_row = None
        self._typing_lbl = None

        self._dot_timer = QTimer(self)
        self._dot_timer.setInterval(320)
        self._dot_timer.timeout.connect(self._tick_typing)

        self._build_ui()
        self.ai.response_ready.connect(self._on_ai_response)

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(4, 2, 4, 2)
        root.setSpacing(6)

        # Header bar: status badge + quick chips + clear button
        top_bar = QHBoxLayout()
        top_bar.setContentsMargins(2, 0, 2, 0)
        top_bar.setSpacing(5)

        provider = (self.ai.cfg.get("provider") or "gemini").capitalize()
        model_name = self.ai.cfg.get("model") or "gemini-2.5-flash"
        badge = QLabel(f"✦ Snorch AI · {provider}")
        badge.setToolTip(f"Model: {model_name}")
        badge.setStyleSheet("""
            color: #FF9EC3;
            background: rgba(255, 77, 141, 0.14);
            border: 1px solid rgba(255, 111, 165, 0.35);
            border-radius: 9px;
            padding: 2px 8px;
            font-size: 10px;
            font-weight: 700;
        """)
        top_bar.addWidget(badge)

        for label, prompt_txt in [
            ("Terminal", "Berikan perintah terminal Linux singkat untuk: "),
            ("Ringkas", "Ringkas teks ini secara padat dan jelas: "),
        ]:
            chip = QPushButton(label)
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            chip.setStyleSheet("""
                QPushButton {
                    background: rgba(255, 255, 255, 0.05);
                    color: #D4D4D8;
                    border: 1px solid rgba(255, 255, 255, 0.10);
                    border-radius: 8px;
                    padding: 2px 7px;
                    font-size: 9.5px;
                }
                QPushButton:hover {
                    background: rgba(255, 111, 165, 0.18);
                    color: #FFFFFF;
                    border-color: rgba(255, 111, 165, 0.45);
                }
            """)
            chip.clicked.connect(lambda _, p=prompt_txt: self._fill_prompt(p))
            top_bar.addWidget(chip)

        top_bar.addStretch()

        btn_clear = QPushButton("Bersihkan")
        btn_clear.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_clear.setStyleSheet("""
            QPushButton {
                background: rgba(255, 255, 255, 0.04);
                color: #A1A1AA;
                border: 1px solid rgba(255, 255, 255, 0.09);
                border-radius: 8px;
                padding: 2px 7px;
                font-size: 9.5px;
            }
            QPushButton:hover {
                background: rgba(239, 68, 68, 0.22);
                color: #FCA5A5;
                border-color: rgba(239, 68, 68, 0.45);
            }
        """)
        btn_clear.clicked.connect(self.clear_chat)
        top_bar.addWidget(btn_clear)
        root.addLayout(top_bar)

        # Scrollable chat feed
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setMinimumHeight(92)
        self.scroll.setStyleSheet("""
            QScrollArea { background: transparent; border: none; }
            QScrollBar:vertical {
                background: transparent;
                width: 4px;
                margin: 2px 0;
            }
            QScrollBar::handle:vertical {
                background: rgba(255, 111, 165, 0.38);
                border-radius: 2px;
                min-height: 18px;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
        """)

        self.feed_host = QWidget()
        self.feed_host.setStyleSheet("background: transparent;")
        self.feed_lay = QVBoxLayout(self.feed_host)
        self.feed_lay.setContentsMargins(2, 2, 4, 2)
        self.feed_lay.setSpacing(6)
        self.feed_lay.addStretch()

        self.scroll.setWidget(self.feed_host)
        root.addWidget(self.scroll, 1)

        # Input composer bar
        composer = QFrame()
        composer.setObjectName("AiComposer")
        composer.setStyleSheet("""
            QFrame#AiComposer {
                background: rgba(255, 255, 255, 0.055);
                border: 1px solid rgba(255, 111, 165, 0.30);
                border-radius: 13px;
            }
        """)
        comp_lay = QHBoxLayout(composer)
        comp_lay.setContentsMargins(8, 4, 5, 4)
        comp_lay.setSpacing(6)

        self.input_edit = QLineEdit()
        self.input_edit.setPlaceholderText("Tanya apa saja atau minta perintah Linux...")
        self.input_edit.setStyleSheet("""
            QLineEdit {
                background: transparent;
                color: #FAFAFA;
                border: none;
                font-size: 11px;
                padding: 2px 2px;
            }
        """)
        self.input_edit.returnPressed.connect(self.send_prompt)

        self.btn_send = QPushButton("Kirim")
        self.btn_send.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_send.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.btn_send.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                    stop:0 #FF4D8D, stop:1 #C084FC);
                color: #FFFFFF;
                border: none;
                border-radius: 9px;
                padding: 4px 12px;
                font-size: 10.5px;
                font-weight: 700;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                    stop:0 #FF6FA5, stop:1 #D8B4FE);
            }
            QPushButton:disabled {
                background: rgba(255, 255, 255, 0.12);
                color: #71717A;
            }
        """)
        self.btn_send.clicked.connect(self.send_prompt)

        comp_lay.addWidget(self.input_edit, 1)
        comp_lay.addWidget(self.btn_send)
        root.addWidget(composer)

        self._add_welcome_hint()

    def _add_welcome_hint(self):
        hint = QLabel("Halo! Ketik pertanyaanmu di bawah atau pilih shortcut di atas.")
        hint.setObjectName("AiWelcomeHint")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #A1A1AA; font-size: 10.5px; padding: 14px 8px; background: transparent;")
        self.feed_lay.insertWidget(self.feed_lay.count() - 1, hint)

    def _clear_welcome_hint(self):
        for i in range(self.feed_lay.count()):
            w = self.feed_lay.itemAt(i).widget()
            if w and w.objectName() == "AiWelcomeHint":
                w.deleteLater()

    def _fill_prompt(self, prefix: str):
        self.input_edit.setText(prefix)
        self.input_edit.setFocus()
        self.input_edit.setCursorPosition(len(prefix))

    def _append_bubble(self, text: str, is_user: bool):
        self._clear_welcome_hint()
        row = QWidget()
        row.setStyleSheet("background: transparent;")
        r_lay = QHBoxLayout(row)
        r_lay.setContentsMargins(0, 0, 0, 0)
        bubble = _ChatBubble(text, is_user=is_user)
        if is_user:
            r_lay.addStretch(1)
            r_lay.addWidget(bubble, 5)
        else:
            r_lay.addWidget(bubble, 6)
            r_lay.addStretch(0)
        self.feed_lay.insertWidget(self.feed_lay.count() - 1, row)
        self._scroll_bottom()

    def _show_typing(self):
        self._remove_typing()
        row = QWidget()
        row.setStyleSheet("background: transparent;")
        r_lay = QHBoxLayout(row)
        r_lay.setContentsMargins(2, 0, 0, 0)
        lbl = QLabel("✦ Snorch AI sedang mengetik •")
        lbl.setStyleSheet("""
            color: #FF9EC3;
            background: rgba(255, 255, 255, 0.05);
            border: 1px solid rgba(255, 111, 165, 0.25);
            border-radius: 10px;
            padding: 4px 10px;
            font-size: 10px;
        """)
        r_lay.addWidget(lbl)
        r_lay.addStretch()
        self.feed_lay.insertWidget(self.feed_lay.count() - 1, row)
        self._typing_row = row
        self._typing_lbl = lbl
        self._dot_step = 0
        self._dot_timer.start()
        self._scroll_bottom()

    def _tick_typing(self):
        if not self._typing_lbl:
            return
        dots = ["•", "• •", "• • •"][self._dot_step % 3]
        self._dot_step += 1
        self._typing_lbl.setText(f"✦ Snorch AI sedang mengetik {dots}")

    def _remove_typing(self):
        self._dot_timer.stop()
        if self._typing_row is not None:
            self._typing_row.deleteLater()
            self._typing_row = None
            self._typing_lbl = None

    def _scroll_bottom(self):
        QTimer.singleShot(30, lambda: self.scroll.verticalScrollBar().setValue(
            self.scroll.verticalScrollBar().maximum()
        ))

    def send_prompt(self):
        if self._thinking:
            return
        q = self.input_edit.text().strip()
        if not q:
            return
        self.input_edit.clear()
        self._append_bubble(q, is_user=True)
        self._thinking = True
        self.btn_send.setEnabled(False)
        self._show_typing()
        self.ai.ask(q)

    def _on_ai_response(self, text: str):
        self._remove_typing()
        self._thinking = False
        self.btn_send.setEnabled(True)
        self._append_bubble(text, is_user=False)

    def clear_chat(self):
        self._remove_typing()
        self._thinking = False
        self.btn_send.setEnabled(True)
        while self.feed_lay.count() > 1:
            item = self.feed_lay.takeAt(0)
            if item and item.widget():
                item.widget().deleteLater()
        self._add_welcome_hint()


from PyQt6.QtGui import QPainter, QPainterPath, QColor, QLinearGradient, QPen, QBrush
from PyQt6.QtCore import QRectF, QPropertyAnimation, QEasingCurve, QRect, QEvent
from PyQt6.QtGui import QCursor


class AiSecondNotchWindow(QWidget):
    """Notch kedua mengambang di sebelah kanan notch utama khusus untuk Room Chat AI."""
    def __init__(self, notch_win, ai_engine):
        super().__init__(None)
        self._notch = notch_win
        self._anim = None
        self._is_hiding = False

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Dialog
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, False)

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(6)

        # Header notch kedua dengan tombol tutup
        hdr = QHBoxLayout()
        hdr.setContentsMargins(2, 0, 2, 0)
        title = QLabel("✦ Snorch AI Room")
        title.setStyleSheet("color: #FFFFFF; font-size: 12px; font-weight: 700; background: transparent;")
        hdr.addWidget(title)
        hdr.addStretch(1)

        btn_close = QPushButton("✕")
        btn_close.setFixedSize(22, 22)
        btn_close.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_close.setStyleSheet(
            "QPushButton { background: rgba(255,255,255,0.08); color: #D4D4D8; "
            "border: 1px solid rgba(255,255,255,0.14); border-radius: 11px; font-size: 10px; font-weight: 700; }"
            "QPushButton:hover { background: rgba(239,68,68,0.28); color: #FFFFFF; }"
        )
        btn_close.clicked.connect(self.hide_smooth)
        hdr.addWidget(btn_close)
        root.addLayout(hdr)

        self.chat_widget = NotchAIWidget(ai_engine, self)
        root.addWidget(self.chat_widget, 1)

    def _target_rect(self) -> QRect:
        w, h = 365, 295
        try:
            pill_r = self._notch._pill_rect().toRect()
            top_left = self._notch.mapToGlobal(pill_r.topRight())
            scr = self._notch.screen().availableGeometry() if self._notch.screen() else QRect(0, 0, 1366, 768)
            x = min(top_left.x() + 12, scr.right() - w - 10)
            y = max(scr.top() + 6, top_left.y())
            return QRect(x, y, w, h)
        except Exception:
            return QRect(860, 12, w, h)

    def sync_position(self):
        if not self.isVisible() or self._is_hiding:
            return
        if self._anim is not None and self._anim.state() != 0:
            return
        tr = self._target_rect()
        if self.x() != tr.x() or self.y() != tr.y():
            self.move(tr.x(), tr.y())

    def toggle_notch(self):
        if self.isVisible() and not self._is_hiding:
            self.hide_smooth()
        else:
            self.show_notch()

    def show_notch(self):
        try:
            prov_name = (self.chat_widget.ai.cfg.get("provider") or "gemini").upper()
            if hasattr(self.chat_widget, "lbl_badge"):
                self.chat_widget.lbl_badge.setText(f"✦ Snorch AI · {prov_name}")
        except Exception:
            pass
        if self._anim is not None:
            self._anim.stop()
        self._is_hiding = False
        self._wave_t0 = time.monotonic()
        self._wave_dur = 0.30
        end_r = self._target_rect()
        start_r = QRect(end_r.x() - 16, end_r.y(), max(120, end_r.width() - 40), max(80, end_r.height() - 30))
        self.setGeometry(start_r)
        self.show()
        self.raise_()
        self.activateWindow()

        anim = QPropertyAnimation(self, b"geometry", self)
        anim.setDuration(210)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.setStartValue(start_r)
        anim.setEndValue(end_r)
        anim.finished.connect(lambda: (self.activateWindow(), self.chat_widget.input_edit.setFocus()))
        self._anim = anim
        anim.start()

    def hide_smooth(self):
        if not self.isVisible() or self._is_hiding:
            return
        self._is_hiding = True
        self._wave_t0 = time.monotonic()
        self._wave_dur = 0.20
        if self._anim is not None:
            self._anim.stop()
        cur = self.geometry()
        end_r = QRect(cur.x() - 12, cur.y(), max(80, cur.width() - 36), max(50, cur.height() - 24))
        anim = QPropertyAnimation(self, b"geometry", self)
        anim.setDuration(165)
        anim.setEasingCurve(QEasingCurve.Type.InCubic)
        anim.setStartValue(cur)
        anim.setEndValue(end_r)
        anim.finished.connect(self._finish_hide)
        self._anim = anim
        anim.start()

    def _finish_hide(self):
        self._is_hiding = False
        self.hide()

    def changeEvent(self, event):
        if event.type() == QEvent.Type.WindowDeactivate and self.isVisible() and not self._is_hiding:
            QTimer.singleShot(90, self._check_hide_on_deactivate)
        super().changeEvent(event)

    def _check_hide_on_deactivate(self):
        if not self.isVisible() or self._is_hiding or self.isActiveWindow():
            return
        try:
            gpos = QCursor.pos()
            if self.geometry().adjusted(-6, -6, 6, 6).contains(gpos):
                return
            local_n = self._notch.mapFromGlobal(gpos)
            if self._notch._pill_rect().adjusted(-8, -8, 8, 8).contains(local_n):
                return
        except Exception:
            pass
        self.hide_smooth()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        t = self._notch.cfg.get("theme", {}) if isinstance(getattr(self._notch, "cfg", None), dict) else {}
        accent = QColor(str(t.get("accent_color", "#FF4D8D")))
        if not accent.isValid():
            accent = QColor("#FF4D8D")

        r = QRectF(6.0, 1.0, self.width() - 8.0, self.height() - 8.0)
        _el = time.monotonic() - getattr(self, "_wave_t0", 0.0)
        _dur = getattr(self, "_wave_dur", 0.30)
        if 0.0 <= _el < _dur:
            path = LiquidWavePopupFilter.build_wave_box_path(r, 22.0, _el / _dur, bool(getattr(self, "_is_hiding", False)))
            QTimer.singleShot(8, self.update)
        else:
            path = QPainterPath()
            path.addRoundedRect(r, 22.0, 22.0)

        bg = QLinearGradient(0.0, 0.0, 0.0, float(self.height()))
        bg.setColorAt(0.0, QColor(18, 16, 25, 244))
        bg.setColorAt(1.0, QColor(10, 9, 15, 250))
        p.setBrush(QBrush(bg))
        p.setPen(QPen(QColor(accent.red(), accent.green(), accent.blue(), 145), 1.4))
        p.drawPath(path)

from PyQt6.QtWidgets import QTabBar, QStackedWidget, QScrollBar, QButtonGroup
import json
import copy
import os
import signal
import subprocess
import sys
from pathlib import Path
from PyQt6.QtCore import pyqtSignal, QEvent, QObject, Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPlainTextEdit,
    QPushButton,     QScrollArea,
    QSlider,
    QStyleFactory,
    QTabWidget,
    QVBoxLayout,
    QWidget,
    QInputDialog, QDialog, QListWidget, QListWidgetItem)

from config_manager import (
    BASE_DIR,
    load_config,
    save_config,
    send_ipc_command,
)

PID_FILE = Path("/tmp/linux_notch_cc.pid")
AUTOSTART_DIR = Path.home() / ".config" / "autostart"
AUTOSTART_FILE = AUTOSTART_DIR / "linux-notch.desktop"
APP_MENU_DIR = Path.home() / ".local" / "share" / "applications"
APP_MENU_FILE = APP_MENU_DIR / "linux-notch-settings.desktop"

# (Nama, Accent Primer, Accent Sekunder, Background Kapsul)
NOTCH_PRESETS = [
    ("Strawberry Milk", "#FF7EB6", "#C084FC", "#120710"),
    ("Cotton Candy", "#F472B6", "#60A5FA", "#090814"),
    ("Peach Mochi", "#FDA4AF", "#FDBA74", "#13080A"),
    ("Lavender Dream", "#C084FC", "#E879F9", "#0D0716"),
    ("Matcha Boba", "#6EE7B7", "#A7F3D0", "#06110D"),
    ("Lemon Pudding", "#FDE047", "#FB923C", "#120E05"),
    ("Bubblegum Pop", "#FB7185", "#38BDF8", "#10060E"),
    ("Starlight Berry", "#A78BFA", "#F472B6", "#080614"),
]

# (Nama, Accent Primer, Accent Sekunder, Window BG, Card BG)
CC_PRESETS = [
    ("Strawberry Milk", "#FF7EB6", "#C084FC", "#0E080D", "#191018"),
    ("Cotton Candy", "#F472B6", "#60A5FA", "#080912", "#111322"),
    ("Peach Mochi", "#FDA4AF", "#FDBA74", "#0F090A", "#1B1214"),
    ("Lavender Dream", "#C084FC", "#E879F9", "#0B0712", "#160F24"),
    ("Matcha Boba", "#6EE7B7", "#5EEAD4", "#070E0B", "#0F1C17"),
    ("Lemon Pudding", "#FDE047", "#FDBA74", "#0E0C07", "#19160D"),
    ("Bubblegum Pop", "#FB7185", "#38BDF8", "#0D070C", "#180F17"),
    ("Starlight Berry", "#A78BFA", "#F472B6", "#080711", "#121022"),
]


def _ensure_single_instance():
    if PID_FILE.exists():
        try:
            old_pid = int(PID_FILE.read_text().strip())
            if old_pid != os.getpid():
                os.kill(old_pid, signal.SIGTERM)
        except Exception:
            pass
    try:
        PID_FILE.write_text(str(os.getpid()))
    except Exception:
        pass


class NoWheelFilter(QObject):
    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Wheel:
            event.ignore()
            return True
        return super().eventFilter(obj, event)


class ScrollableTabWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)

        self.btn_group = QButtonGroup(self)
        self.btn_group.setExclusive(True)
        self._buttons = []

        self.nav_container = QWidget()
        self.nav_container.setStyleSheet("background: transparent;")
        self.nav_layout = QHBoxLayout(self.nav_container)
        self.nav_layout.setContentsMargins(2, 2, 2, 2)
        self.nav_layout.setSpacing(6)
        self.nav_layout.addStretch()

        self.nav_scroll = QScrollArea()
        self.nav_scroll.setWidget(self.nav_container)
        self.nav_scroll.setWidgetResizable(True)
        self.nav_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.nav_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.nav_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.nav_scroll.setFixedHeight(44)
        self.nav_scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")

        self.h_scroll = QScrollBar(Qt.Orientation.Horizontal)
        self.h_scroll.setFixedHeight(6)
        self.h_scroll.setStyleSheet("""
            QScrollBar:horizontal {
                height: 6px;
                background: rgba(255, 255, 255, 0.06);
                border-radius: 3px;
                margin: 0px 4px;
            }
            QScrollBar::handle:horizontal {
                background: rgba(255, 111, 165, 0.60);
                border-radius: 3px;
                min-width: 40px;
            }
            QScrollBar::handle:horizontal:hover {
                background: rgba(255, 111, 165, 0.90);
            }
            QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal,
            QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {
                background: none;
                border: none;
                width: 0px;
            }
        """)

        internal_hbar = self.nav_scroll.horizontalScrollBar()
        internal_hbar.rangeChanged.connect(self._sync_range)
        internal_hbar.valueChanged.connect(self.h_scroll.setValue)
        self.h_scroll.valueChanged.connect(internal_hbar.setValue)

        self.stack = QStackedWidget()
        self.btn_group.idClicked.connect(self._on_tab_changed)

        lay.addWidget(self.nav_scroll)
        lay.addWidget(self.h_scroll)
        lay.addWidget(self.stack, 1)

    def _sync_range(self, min_val: int, max_val: int):
        self.h_scroll.setRange(min_val, max_val)
        self.h_scroll.setPageStep(self.nav_scroll.horizontalScrollBar().pageStep())
        self.h_scroll.setVisible(max_val > min_val)

    def _on_tab_changed(self, idx: int):
        self.stack.setCurrentIndex(idx)
        if 0 <= idx < len(self._buttons):
            self.nav_scroll.ensureWidgetVisible(self._buttons[idx], 40, 0)

    def addTab(self, widget: QWidget, label: str):
        idx = len(self._buttons)
        btn = QPushButton(label)
        btn.setObjectName("NavTabPill")
        btn.setCheckable(True)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        if idx == 0:
            btn.setChecked(True)
        self.btn_group.addButton(btn, idx)
        self.nav_layout.insertWidget(idx, btn)
        self._buttons.append(btn)
        self.stack.addWidget(widget)

    def setCurrentIndex(self, idx: int):
        if 0 <= idx < len(self._buttons):
            self._buttons[idx].setChecked(True)
            self._on_tab_changed(idx)

    def currentIndex(self) -> int:
        return self.stack.currentIndex()

class _ModuleToggleRow(QWidget):
    toggled = pyqtSignal(bool)

    def __init__(self, label_text: str, parent=None):
        super().__init__(parent)
        self._checked = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 9, 12, 9)
        lay.setSpacing(12)

        self.lbl = QLabel(label_text)
        self.lbl.setStyleSheet("color: #F4F4F5; font-size: 12px; font-weight: 500; background: transparent;")
        self.lbl.setWordWrap(True)
        lay.addWidget(self.lbl, 1)

        self.pill = QPushButton("OFF")
        self.pill.setFixedSize(56, 24)
        self.pill.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pill.clicked.connect(self.toggle)
        lay.addWidget(self.pill)
        self._refresh_style()

    def isChecked(self) -> bool:
        return self._checked

    def setChecked(self, val: bool):
        val = bool(val)
        if self._checked == val:
            self._refresh_style()
            return
        self._checked = val
        self._refresh_style()
        if not self.signalsBlocked():
            self.toggled.emit(self._checked)

    def toggle(self):
        self.setChecked(not self._checked)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.toggle()
            event.accept()
            return
        super().mousePressEvent(event)

    def _refresh_style(self):
        if self._checked:
            self.pill.setText("ON")
            self.pill.setStyleSheet(
                "QPushButton { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #10B981, stop:1 #34D399); "
                "color: #052E16; border: 1px solid #6EE7B7; border-radius: 12px; font-size: 10.5px; font-weight: 800; padding: 0px; }"
            )
            self.lbl.setStyleSheet("color: #FFFFFF; font-size: 12px; font-weight: 600; background: transparent;")
        else:
            self.pill.setText("OFF")
            self.pill.setStyleSheet(
                "QPushButton { background: rgba(255, 255, 255, 0.08); "
                "color: #A1A1AA; border: 1px solid rgba(255, 255, 255, 0.16); border-radius: 12px; font-size: 10.5px; font-weight: 700; padding: 0px; }"
            )
            self.lbl.setStyleSheet("color: #A1A1AA; font-size: 12px; font-weight: 500; background: transparent;")



class NotchControlCenter(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Linux Notch — Control Center")
        self.resize(550, 720)
        self.setMinimumSize(500, 600)
        self.cfg = load_config()
        self.notch_preset_btns: dict[str, QPushButton] = {}
        self.cc_preset_btns: dict[str, QPushButton] = {}
        self._init_ui()
        self._no_wheel_filter = NoWheelFilter(self)
        for _w in self.findChildren((QComboBox, QSlider)):
            _w.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            _w.installEventFilter(self._no_wheel_filter)
        self._apply_cc_stylesheet()
        self._sync_ui_from_cfg()
        QTimer.singleShot(120, self._check_ipc_alive)

    def _check_ipc_alive(self):
        alive = os.path.exists("/tmp/linux_notch_ipc.sock")
        self._set_status_badge(alive, "● Live Terhubung"if alive else"● Notch Offline")

    def _set_status_badge(self, ok: bool, text: str):
        self.lbl_status.setText(text)
        if ok:
            self.lbl_status.setStyleSheet(
                "background-color: rgba(16, 185, 129, 0.16); color: #34D399; "
                "border: 1px solid rgba(52, 211, 153, 0.35); border-radius: 12px; "
                "padding: 3px 10px; font-size: 11px; font-weight: 700;"
            )
        else:
            self.lbl_status.setStyleSheet(
                "background-color: rgba(245, 158, 11, 0.16); color: #FBBF24; "
                "border: 1px solid rgba(251, 191, 36, 0.35); border-radius: 12px; "
                "padding: 3px 10px; font-size: 11px; font-weight: 700;"
            )

    def _profiles_file(self) -> str:
        return os.path.expanduser("~/linux-notch/.cc_profiles.json")

    def _read_profiles(self) -> dict:
        fp = self._profiles_file()
        if os.path.exists(fp):
            try:
                with open(fp, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    return data
            except Exception:
                pass
        legacy = os.path.expanduser("~/linux-notch/.cc_saved_profile.json")
        if os.path.exists(legacy):
            try:
                with open(legacy, "r", encoding="utf-8") as f:
                    old_cfg = json.load(f)
                if isinstance(old_cfg, dict):
                    return {"Profil Tersimpan 1": old_cfg}
            except Exception:
                pass
        return {}

    def _write_profiles(self, profiles: dict) -> bool:
        try:
            with open(self._profiles_file(), "w", encoding="utf-8") as f:
                json.dump(profiles, f, indent=2, ensure_ascii=False)
            return True
        except Exception:
            return False

    def _save_local_now(self):
        profiles = self._read_profiles()
        default_name = getattr(self, "_active_profile_name", f"Setelan {len(profiles) + 1}")
        name, ok_dlg = QInputDialog.getText(
            self,
            "Simpan Profil di CC",
            "Nama profil setelan (isi nama baru untuk slot baru, atau nama lama untuk menimpa):",
            text=default_name,
        )
        if not ok_dlg:
            return
        name = name.strip() or default_name
        profiles[name] = copy.deepcopy(self.cfg)
        saved_ok = self._write_profiles(profiles)
        cfg_ok = save_config(self.cfg, notify=True, preview_seconds=0.0)
        if saved_ok:
            self._active_profile_name = name
            self._set_status_badge(cfg_ok, f"● Tersimpan: {name}")
        else:
            self._set_status_badge(False, "● Gagal Menyimpan Profil")

    def _load_local_now(self):
        profiles = self._read_profiles()
        if not profiles:
            self._set_status_badge(False, "● Belum Ada Profil Tersimpan")
            return

        dlg = QDialog(self)
        dlg.setWindowTitle("Muat Profil Control Center")
        dlg.setMinimumSize(360, 290)
        dlg.setStyleSheet(self.styleSheet())
        v = QVBoxLayout(dlg)
        v.setContentsMargins(14, 14, 14, 14)
        v.setSpacing(10)

        lbl = QLabel("Pilih profil setelan untuk diterapkan ke Control Center & Notch:")
        lbl.setWordWrap(True)
        v.addWidget(lbl)

        lw = QListWidget()
        for k in profiles.keys():
            lw.addItem(QListWidgetItem(k))
        lw.setCurrentRow(0)
        v.addWidget(lw, 1)

        row = QHBoxLayout()
        btn_del = QPushButton("Hapus")
        btn_cancel = QPushButton("Batal")
        btn_apply = QPushButton("Terapkan")
        btn_apply.setObjectName("PrimaryBtn")
        row.addWidget(btn_del)
        row.addStretch()
        row.addWidget(btn_cancel)
        row.addWidget(btn_apply)
        v.addLayout(row)

        def _do_delete():
            cur = lw.currentItem()
            if not cur:
                return
            key = cur.text()
            profiles.pop(key, None)
            self._write_profiles(profiles)
            lw.takeItem(lw.row(cur))
            if lw.count() == 0:
                self._set_status_badge(True, "● Semua Profil Dihapus")
                dlg.reject()

        def _do_apply():
            cur = lw.currentItem()
            if not cur:
                return
            key = cur.text()
            chosen = profiles.get(key)
            if isinstance(chosen, dict):
                self.cfg.clear()
                self.cfg.update(copy.deepcopy(chosen))
                self._active_profile_name = key
                save_config(self.cfg, notify=True, preview_seconds=0.0)
                if hasattr(self, "_sync_ui_from_cfg"):
                    self._sync_ui_from_cfg()
                self._apply_cc_stylesheet()
                self._set_status_badge(True, f"● Dimuat: {key}")
            dlg.accept()

        btn_del.clicked.connect(_do_delete)
        btn_cancel.clicked.connect(dlg.reject)
        btn_apply.clicked.connect(_do_apply)
        lw.itemDoubleClicked.connect(lambda _: _do_apply())
        dlg.exec()

    def _commit(self, notify_notch: bool = True, preview_seconds: float = 0.0):
        ok = save_config(self.cfg, notify=notify_notch, preview_seconds=preview_seconds)
        if notify_notch:
            self._set_status_badge(ok, "● Tersinkron Live"if ok else"● Tersimpan (File)")
        else:
            self._set_status_badge(True, "● Tema Panel Diperbarui")

    def _apply_cc_stylesheet(self):
        cc = self.cfg.get("cc_theme", {})
        acc = QColor(cc.get("accent_color", "#FF4D8D"))
        if not acc.isValid():
            acc = QColor("#FF4D8D")
        sec = QColor(cc.get("secondary_color", "#A855F7"))
        if not sec.isValid():
            sec = QColor("#A855F7")

        win_bg = cc.get("window_bg", "#09070C")
        card_bg = cc.get("card_bg", "#130F19")
        r, g, b = acc.red(), acc.green(), acc.blue()
        sr, sg, sb = sec.red(), sec.green(), sec.blue()
        hex_c = acc.name().upper()
        sec_hex = sec.name().upper()
        btn_fg = "#09090B"if acc.lightness() > 195 else"#FFFFFF"

        self.setStyleSheet(f"""
            QMainWindow {{
                background-color: {win_bg};
            }}
            QWidget {{
                font-family: "SF Pro Text", "SF Pro Display", "Noto Color Emoji", "SF Pro Display", sans-serif;
                color: #F4F4F5;
            }}
            QScrollArea, QScrollArea QWidget {{
                background-color: {win_bg};
                border: none;
            }}
            QFrame#Card {{
                background-color: {card_bg};
                border: 1px solid rgba({r}, {g}, {b}, 0.22);
                border-radius: 20px;
            }}
            QFrame#Card QWidget {{
                background-color: {card_bg};
            }}
            QFrame#Card QLabel, QFrame#Card QCheckBox {{
                background-color: transparent;
            }}
            QLabel {{
                background: transparent;
                color: #E4E4E7;
                font-size: 12px;
            }}
            QLabel#SectionTitle {{
                color: {hex_c};
                font-size: 11px;
                font-weight: 700;
                letter-spacing: 0.7px;
            }}
            QLabel#SubText {{
                color: #A1A1AA;
                font-size: 12px;
            }}
            QWidget#FooterBar QPushButton {{
                font-size: 11px;
                min-height: 26px;
                padding: 3px 10px;
            }}
            QTabWidget::pane {{
                border: none;
                background: transparent;
            }}
            QPushButton#NavTabPill, QTabBar::tab {{
                background-color: rgba(255, 255, 255, 0.055);
                color: #A1A1AA;
                border: 1px solid rgba(255, 255, 255, 0.10);
                border-radius: 14px;
                min-height: 28px;
                padding: 3px 14px;
                margin-right: 6px;
                font-size: 12px;
                font-weight: 600;
            }}
            QPushButton#NavTabPill:checked, QTabBar::tab:selected {{
                background: qlineargradient(
                    x1:0, y1:0, x2:1, y2:0,
                    stop:0 rgba({r}, {g}, {b}, 0.28),
                    stop:1 rgba({sr}, {sg}, {sb}, 0.24)
                );
                color: #FFFFFF;
                border: 1px solid rgba({r}, {g}, {b}, 0.72);
            }}
            QPushButton#NavTabPill:hover:!checked, QTabBar::tab:hover:!selected {{
                background-color: rgba(255, 255, 255, 0.12);
                color: #F4F4F5;
            }}
            QComboBox, QLineEdit {{
                background-color: rgba(255, 255, 255, 0.07);
                color: #F9FAFB;
                border: 1px solid rgba(255, 255, 255, 0.15);
                border-radius: 14px;
                min-height: 28px;
                padding: 3px 12px;
                font-size: 12px;
                font-weight: 600;
            }}
            QComboBox:hover, QLineEdit:focus {{
                border-color: rgba({r}, {g}, {b}, 0.78);
            }}
            QComboBox::drop-down {{
                border: none;
                width: 24px;
            }}
            QComboBox QFrame, QComboBox QListView, QComboBox QAbstractItemView {{
                background-color: {card_bg};
                color: #F4F4F5;
                border: 1px solid rgba({r}, {g}, {b}, 0.35);
                border-radius: 12px;
                selection-background-color: rgba({r}, {g}, {b}, 0.30);
                outline: none;
            }}
            QSlider::groove:horizontal {{
                height: 6px;
                background: rgba(255, 255, 255, 0.13);
                border-radius: 3px;
            }}
            QSlider::sub-page:horizontal {{
                background: qlineargradient(
                    x1:0, y1:0, x2:1, y2:0,
                    stop:0 {hex_c}, stop:1 {sec_hex}
                );
                border-radius: 3px;
            }}
            QSlider::handle:horizontal {{
                background: #FFFFFF;
                border: 2px solid {hex_c};
                width: 14px;
                height: 14px;
                margin: -5px 0;
                border-radius: 8px;
            }}
            QPushButton {{
                background-color: rgba(255, 255, 255, 0.085);
                color: #F4F4F5;
                border: 1px solid rgba(255, 255, 255, 0.15);
                border-radius: 14px;
                min-height: 28px;
                padding: 3px 13px;
                font-size: 12px;
                font-weight: 600;
            }}
            QPushButton:hover {{
                background-color: rgba({r}, {g}, {b}, 0.18);
                border-color: rgba({r}, {g}, {b}, 0.72);
                color: #FFFFFF;
            }}
            QPushButton#PrimaryBtn {{
                background: qlineargradient(
                    x1:0, y1:0, x2:1, y2:0,
                    stop:0 {hex_c}, stop:1 {sec_hex}
                );
                color: {btn_fg};
                border: none;
            }}
            QCheckBox {{
                color: #F4F4F5;
                font-size: 12px;
                font-weight: 500;
                spacing: 10px;
                background: transparent;
            }}
            QCheckBox::indicator {{
                width: 36px;
                height: 20px;
                border-radius: 10px;
                background-color: rgba(255, 255, 255, 0.14);
                border: 1px solid rgba(255, 255, 255, 0.20);
            }}
            QCheckBox::indicator:checked {{
                background: qlineargradient(
                    x1:0, y1:0, x2:1, y2:0,
                    stop:0 {hex_c}, stop:1 {sec_hex}
                );
                border: 1px solid {hex_c};
            }}
            QScrollBar:vertical {{
                background: transparent;
                width: 6px;
                margin: 4px 0;
            }}
            QScrollBar::handle:vertical {{
                background: rgba(255, 255, 255, 0.22);
                border-radius: 3px;
                min-height: 24px;
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
                height: 0px;
            }}
        
            QFrame QComboBox, QComboBox {{
                background-color: rgba(255, 255, 255, 0.07);
                border: 1.5px solid rgba(255, 255, 255, 0.24);
                border-radius: 11px;
                padding: 6px 12px;
                min-height: 22px;
                color: #FFF5FA;
            }}
            QFrame QComboBox:hover, QComboBox:hover {{
                border: 1.5px solid #FF7EB6;
                background-color: rgba(255, 126, 182, 0.14);
            }}
            QFrame QComboBox::drop-down, QComboBox::drop-down {{
                subcontrol-origin: padding;
                subcontrol-position: top right;
                width: 24px;
                border-left: 1px solid rgba(255, 255, 255, 0.16);
                border-top-right-radius: 10px;
                border-bottom-right-radius: 10px;
            }}
            QFrame QCheckBox, QCheckBox {{
                background-color: rgba(255, 255, 255, 0.06);
                border: 1.5px solid rgba(255, 255, 255, 0.20);
                border-radius: 11px;
                padding: 8px 12px;
                spacing: 10px;
                color: #FFF5FA;
            }}
            QFrame QCheckBox:hover, QCheckBox:hover {{
                border: 1.5px solid #FF7EB6;
                background-color: rgba(255, 126, 182, 0.12);
            }}
            QFrame QPushButton {{
                background-color: rgba(255, 255, 255, 0.07);
                border: 1.5px solid rgba(255, 255, 255, 0.22);
                border-radius: 11px;
                padding: 7px 12px;
            }}
            QFrame QPushButton:hover {{
                border: 1.5px solid #FF7EB6;
                background-color: rgba(255, 126, 182, 0.16);
            }}
""")

    def _style_preset_button(self, btn: QPushButton, acc: str, sec: str, bg: str, active: bool):
        c1 = QColor(acc)
        c2 = QColor(sec)
        r1, g1, b1 = c1.red(), c1.green(), c1.blue()
        r2, g2, b2 = c2.red(), c2.green(), c2.blue()
        border_w = "2px"if active else"1px"
        alpha1 = "0.34"if active else"0.14"
        alpha2 = "0.30"if active else"0.12"
        btn.setStyleSheet(f"""
            QPushButton {{
                background: qlineargradient(
                    x1:0, y1:0, x2:1, y2:1,
                    stop:0 rgba({r1}, {g1}, {b1}, {alpha1}),
                    stop:0.55 {bg},
                    stop:1 rgba({r2}, {g2}, {b2}, {alpha2})
                );
                color: #FFFFFF;
                border: {border_w} solid {acc if active else f"rgba({r1}, {g1}, {b1}, 0.55)"};
                border-radius: 14px;
                min-height: 32px;
                padding: 4px 8px;
                font-size: 11px;
                font-weight: 700;
            }}
            QPushButton:hover {{
                border: 2px solid {acc};
            }}
        """)

    def _make_card(self, title: str) -> tuple[QFrame, QVBoxLayout]:
        card = QFrame()
        card.setObjectName("Card")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(10)
        lbl = QLabel(title)
        lbl.setObjectName("SectionTitle")
        lay.addWidget(lbl)
        return card, lay

    def _wrap_scroll(self, widget: QWidget) -> QScrollArea:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(widget)
        return scroll

    def _reset_defaults(self):
        import copy
        from config_manager import DEFAULT_CONFIG, save_config
        self.cfg = copy.deepcopy(DEFAULT_CONFIG)
        save_config(self.cfg)
        for fn_name in ("_load_values", "_sync_ui_from_cfg", "_load_cfg_to_ui", "_apply_cc_theme"):
            fn = getattr(self, fn_name, None)
            if callable(fn):
                fn()

    def _init_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        hdr_row = QHBoxLayout()
        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        lbl_title = QLabel("Notch Control Center")
        lbl_title.setStyleSheet("font-size: 18px; font-weight: 700; color: #FFFFFF;")
        lbl_sub = QLabel("Tema Dual-Tone terpisah antara Notch & Control Center")
        lbl_sub.setObjectName("SubText")
        title_col.addWidget(lbl_title)
        title_col.addWidget(lbl_sub)

        self.lbl_status = QLabel("● Siap")
        self._set_status_badge(True, "● Siap")

        hdr_row.addLayout(title_col)
        hdr_row.addStretch()
        hdr_row.addWidget(self.lbl_status)
        root.addLayout(hdr_row)

        self.tabs = ScrollableTabWidget()
        self.tabs.addTab(self._build_tab_themes(), "Tema")
        self.tabs.addTab(self._build_tab_mascot(), "Maskot")
        self.tabs.addTab(self._build_tab_greetings(), "Sapaan")
        self.tabs.addTab(self._build_tab_geometry(), "Ukuran")
        self.tabs.addTab(self._build_tab_breathing(), "〰 Breathing")
        self.tabs.addTab(self._build_tab_charge_anim(), "⚡ Animasi")
        self.tabs.addTab(self._build_tab_charge_sound(), "🎵 Suara")
        self.tabs.addTab(self._build_tab_modules(), "Modul")
        self.tabs.addTab(self._build_tab_system(), "Sistem • AI")
        root.addWidget(self.tabs, 1)

        footer_wrap = QWidget()
        footer_wrap.setObjectName("FooterBar")
        footer = QHBoxLayout(footer_wrap)
        footer.setContentsMargins(0, 2, 0, 0)
        footer.setSpacing(6)
        btn_restart = QPushButton("Restart Notch")
        btn_restart.clicked.connect(self._restart_notch)
        btn_reset = QPushButton("Reset Default")
        btn_reset.clicked.connect(self._reset_defaults)
        btn_load = QPushButton("Load")
        btn_load.setToolTip("Muat pengaturan terakhir yang disimpan di Control Center")
        btn_load.clicked.connect(self._load_local_now)
        btn_save = QPushButton("Simpan")
        btn_save.setToolTip("Simpan seluruh pengaturan saat ini di Control Center")
        btn_save.clicked.connect(self._save_local_now)
        btn_done = QPushButton("Selesai")
        btn_done.setObjectName("PrimaryBtn")
        btn_done.clicked.connect(self.close)
        footer.addWidget(btn_restart)
        footer.addWidget(btn_reset)
        footer.addStretch()
        footer.addWidget(btn_load)
        footer.addWidget(btn_save)
        footer.addWidget(btn_done)
        root.addWidget(footer_wrap)

    def _build_tab_themes(self) -> QScrollArea:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(2, 4, 6, 8)
        lay.setSpacing(12)

        # KARTU A: TEMA KAPSUL NOTCH
        c_notch, l_notch = self._make_card("TEMA KAPSUL NOTCH (OVERLAY ATAS)")
        n_grid = QGridLayout()
        n_grid.setSpacing(7)
        for idx, (name, acc, sec, bg) in enumerate(NOTCH_PRESETS):
            b = QPushButton(f"● {name}")
            b.clicked.connect(
                lambda _=False, n=name, a=acc, s=sec, g=bg: self._apply_notch_preset(n, a, s, g)
            )
            self.notch_preset_btns[name] = b
            n_grid.addWidget(b, idx // 2, idx % 2)
        l_notch.addLayout(n_grid)

        n_color_row = QHBoxLayout()
        self.btn_notch_accent = QPushButton("● Primer")
        self.btn_notch_accent.clicked.connect(self._pick_notch_accent)
        self.btn_notch_sec = QPushButton("● Sekunder")
        self.btn_notch_sec.clicked.connect(self._pick_notch_sec)
        self.btn_notch_bg = QPushButton("■ Latar")
        self.btn_notch_bg.clicked.connect(self._pick_notch_bg)
        n_color_row.addWidget(self.btn_notch_accent)
        n_color_row.addWidget(self.btn_notch_sec)
        n_color_row.addWidget(self.btn_notch_bg)
        l_notch.addLayout(n_color_row)

        bezel_row = QHBoxLayout()
        bezel_row.addWidget(QLabel("Mode Bezel Atas:"))
        self.combo_bezel = QComboBox()
        self.combo_bezel.addItem("Adaptive (Hitam Saat Maximize)", "adaptive")
        self.combo_bezel.addItem("Selalu Hitam Solid", "always_black")
        self.combo_bezel.addItem("Selalu Transparan", "transparent")
        self.combo_bezel.currentIndexChanged.connect(self._on_theme_changed)
        bezel_row.addWidget(self.combo_bezel)
        l_notch.addLayout(bezel_row)

        self.lbl_opacity = QLabel("Kepekatan Latar Kapsul: 96%")
        l_notch.addWidget(self.lbl_opacity)
        self.slider_opacity = QSlider(Qt.Orientation.Horizontal)
        self.slider_opacity.setRange(65, 100)
        self.slider_opacity.valueChanged.connect(self._on_theme_changed)
        l_notch.addWidget(self.slider_opacity)
        lay.addWidget(c_notch)


        # KARTU B: TEMA JENDELA CONTROL CENTER
        c_cc, l_cc = self._make_card("TEMA JENDELA CONTROL CENTER (KHUSUS PANEL INI)")
        cc_grid = QGridLayout()
        cc_grid.setSpacing(7)
        for idx, (name, acc, sec, wbg, cbg) in enumerate(CC_PRESETS):
            b = QPushButton(f"● {name}")
            b.clicked.connect(
                lambda _=False, n=name, a=acc, s=sec, w=wbg, c=cbg: self._apply_cc_preset(n, a, s, w, c)
            )
            self.cc_preset_btns[name] = b
            cc_grid.addWidget(b, idx // 2, idx % 2)
        l_cc.addLayout(cc_grid)

        cc_color_row = QHBoxLayout()
        self.btn_cc_accent = QPushButton("● Primer")
        self.btn_cc_accent.clicked.connect(self._pick_cc_accent)
        self.btn_cc_sec = QPushButton("● Sekunder")
        self.btn_cc_sec.clicked.connect(self._pick_cc_sec)
        self.btn_cc_bg = QPushButton("■ Latar")
        self.btn_cc_bg.clicked.connect(self._pick_cc_bg)
        cc_color_row.addWidget(self.btn_cc_accent)
        cc_color_row.addWidget(self.btn_cc_sec)
        cc_color_row.addWidget(self.btn_cc_bg)
        l_cc.addLayout(cc_color_row)

        lay.addWidget(c_cc)
        lay.addStretch()
        return self._wrap_scroll(page)

    def _build_tab_greetings(self) -> QScrollArea:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(2, 4, 6, 8)
        lay.setSpacing(12)

        c_act, l_act = self._make_card("GERAK & INTERAKSI KARAKTER")
        self.chk_desktop_roam = QCheckBox("Bebas Keliling Layar (Kejar Mouse & Pojok)")
        self.chk_mascot_roam = QCheckBox("Biarkan karakter jalan-jalan di atas kapsul Notch")
        self.chk_mascot_roam.toggled.connect(self._on_greet_changed)
        l_act.addWidget(self.chk_mascot_roam)

        self.chk_mascot_sound = QCheckBox("Nyalakan efek suara lucu saat maskot diklik / menyapa")
        self.chk_mascot_sound.toggled.connect(self._on_greet_changed)
        l_act.addWidget(self.chk_mascot_sound)

        self.lbl_roam_speed = QLabel("Kecepatan Jalan Karakter: 1.0x")
        l_act.addWidget(self.lbl_roam_speed)
        self.slider_roam_speed = QSlider(Qt.Orientation.Horizontal)
        self.slider_roam_speed.setRange(3, 25)
        self.slider_roam_speed.valueChanged.connect(self._on_greet_changed)
        l_act.addWidget(self.slider_roam_speed)

        btn_wave_now = QPushButton("Panggil & Sapa Sekarang")
        btn_wave_now.setObjectName("PrimaryBtn")
        btn_wave_now.clicked.connect(
            lambda: send_ipc_command({"action": "greet_mascot"})
        )
        l_act.addWidget(btn_wave_now)
        lay.addWidget(c_act)

        c_msg, l_msg = self._make_card("MENU SAPAAN OTOMATIS & KUSTOM")
        self.chk_greet_enabled = QCheckBox("Aktifkan sapaan berkala dari karakter")
        self.chk_greet_enabled.toggled.connect(self._on_greet_changed)
        l_msg.addWidget(self.chk_greet_enabled)

        row_nick = QHBoxLayout()
        row_nick.addWidget(QLabel("Nama Panggilan Kamu:"))
        self.edit_mascot_nick = QLineEdit()
        self.edit_mascot_nick.setPlaceholderText("Snarl")
        self.edit_mascot_nick.editingFinished.connect(self._on_greet_changed)
        row_nick.addWidget(self.edit_mascot_nick)
        l_msg.addLayout(row_nick)

        row_int = QHBoxLayout()
        row_int.addWidget(QLabel("Frekuensi Menyapa:"))
        self.combo_greet_int = QComboBox()
        self.combo_greet_int.addItem("Setiap 1 Menit (Aktif)", 1)
        self.combo_greet_int.addItem("Setiap 3 Menit", 3)
        self.combo_greet_int.addItem("Setiap 5 Menit", 5)
        self.combo_greet_int.addItem("Setiap 15 Menit", 15)
        self.combo_greet_int.addItem("Setiap 30 Menit", 30)
        self.combo_greet_int.addItem("Setiap 60 Menit", 60)
        self.combo_greet_int.currentIndexChanged.connect(self._on_greet_changed)
        row_int.addWidget(self.combo_greet_int)
        l_msg.addLayout(row_int)

        l_msg.addWidget(QLabel("Daftar Kalimat Sapaan (1 baris = 1 sapaan, gunakan {name} & {waktu}):"))
        self.txt_greetings = QPlainTextEdit()
        self.txt_greetings.setMinimumHeight(115)
        l_msg.addWidget(self.txt_greetings)

        row_g_btn = QHBoxLayout()
        btn_save_greet = QPushButton("Simpan & Tes Sapaan")
        btn_save_greet.clicked.connect(self._save_and_test_greetings)
        row_g_btn.addWidget(btn_save_greet)
        l_msg.addLayout(row_g_btn)

        lay.addWidget(c_msg)
        lay.addStretch()
        return self._wrap_scroll(page)

    def _build_tab_geometry(self) -> QScrollArea:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(2, 4, 6, 8)
        lay.setSpacing(12)

        c_dim, l_dim = self._make_card("DIMENSI & POSISI KAPSUL NOTCH")

        self.lbl_width = QLabel("Lebar Kapsul (Idle): 205 px")
        l_dim.addWidget(self.lbl_width)
        self.slider_width = QSlider(Qt.Orientation.Horizontal)
        self.slider_width.setRange(185, 320)
        self.slider_width.valueChanged.connect(self._on_theme_changed)
        l_dim.addWidget(self.slider_width)

        self.lbl_height = QLabel("Tinggi Kapsul (Idle): 34 px")
        l_dim.addWidget(self.lbl_height)
        self.slider_height = QSlider(Qt.Orientation.Horizontal)
        self.slider_height.setRange(34, 48)
        self.slider_height.valueChanged.connect(self._on_theme_changed)
        l_dim.addWidget(self.slider_height)

        self.lbl_offset_x = QLabel("Geser Horizontal (Offset X): 0 px")
        l_dim.addWidget(self.lbl_offset_x)
        self.slider_offset_x = QSlider(Qt.Orientation.Horizontal)
        self.slider_offset_x.setRange(-300, 300)
        self.slider_offset_x.valueChanged.connect(self._on_theme_changed)
        l_dim.addWidget(self.slider_offset_x)

        self.lbl_spring = QLabel("Durasi Animasi Transisi: 260 ms")
        l_dim.addWidget(self.lbl_spring)
        self.slider_spring = QSlider(Qt.Orientation.Horizontal)
        self.slider_spring.setRange(140, 450)
        self.slider_spring.valueChanged.connect(self._on_theme_changed)
        l_dim.addWidget(self.slider_spring)

        lay.addWidget(c_dim)
        lay.addStretch()
        return self._wrap_scroll(page)

    def _build_tab_breathing(self) -> QScrollArea:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(2, 4, 6, 8)
        lay.setSpacing(12)

        c_vis, l_vis = self._make_card("BREATHING WAVE & AUDIO VISUALIZER")

        row_style = QHBoxLayout()
        row_style.addWidget(QLabel("Gaya Animasi:"))
        self.combo_vis_style = QComboBox()
        self.combo_vis_style.addItem("Liquid Prism Halo Ring", "halo")
        self.combo_vis_style.addItem("Extended 8-Bar Wave", "bars")
        self.combo_vis_style.addItem("Nebula Radial Bloom", "nebula")
        self.combo_vis_style.addItem("Aurora Silk Wave", "aurora")
        self.combo_vis_style.addItem("Heartbeat Double-Pulse", "heartbeat")
        self.combo_vis_style.addItem("Comet Perimeter Orbit", "orbit")
        self.combo_vis_style.addItem("Cyber Plasma Arc", "plasma")
        self.combo_vis_style.addItem("Retro Pixel Equalizer", "pixel")
        self.combo_vis_style.addItem("Starlight Sparkle Dust", "sparkle")
        self.combo_vis_style.addItem("ECG Synth Pulse", "ecg")
        self.combo_vis_style.addItem("Neon Dual Brackets", "brackets")
        self.combo_vis_style.addItem("Sonar Radar Ripples", "sonar")
        self.combo_vis_style.addItem("Cherry Blossom Petals", "sakura")
        self.combo_vis_style.addItem("Royal Crown Fireworks", "fireworks")
        self.combo_vis_style.addItem("Imperial Gold Stardust", "stardust")
        self.combo_vis_style.addItem("Celestial DNA Helix", "helix")
        self.combo_vis_style.addItem("Holographic Prism Rays", "prism")
        self.combo_vis_style.addItem("Festival Confetti Burst", "confetti")
        self.combo_vis_style.addItem("Nonaktif (Off)", "off")
        self.combo_vis_style.currentIndexChanged.connect(self._on_vis_changed)
        row_style.addWidget(self.combo_vis_style)
        l_vis.addLayout(row_style)

        self.lbl_vis_speed = QLabel("Kecepatan Gerakan Idle: 1.0x")
        l_vis.addWidget(self.lbl_vis_speed)
        self.slider_vis_speed = QSlider(Qt.Orientation.Horizontal)
        self.slider_vis_speed.setRange(2, 35)
        self.slider_vis_speed.valueChanged.connect(self._on_vis_changed)
        l_vis.addWidget(self.slider_vis_speed)

        self.lbl_vis_beat = QLabel("Intensitas Denyut (Beat) Idle: 35%")
        l_vis.addWidget(self.lbl_vis_beat)
        self.slider_vis_beat = QSlider(Qt.Orientation.Horizontal)
        self.slider_vis_beat.setRange(0, 100)
        self.slider_vis_beat.valueChanged.connect(self._on_vis_changed)
        l_vis.addWidget(self.slider_vis_beat)

        btn_preview = QPushButton("▶ Tes Denyut Preview (3.5 Detik)")
        btn_preview.clicked.connect(
            lambda: send_ipc_command({"action": "preview_visualizer", "preview_seconds": 3.5})
        )
        l_vis.addWidget(btn_preview)

        lay.addWidget(c_vis)
        lay.addStretch()
        return self._wrap_scroll(page)

    def _build_tab_charge_anim(self) -> QScrollArea:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(2, 4, 6, 8)
        lay.setSpacing(12)

        c_main, l_main = self._make_card("ANIMASI COLOK & CABUT CHARGER")

        self.chk_canim_enabled = QCheckBox("Aktifkan Animasi Petir Saat Colok & Cabut Charger")
        self.chk_canim_enabled.stateChanged.connect(self._on_charge_anim_changed)
        l_main.addWidget(self.chk_canim_enabled)

        row_plug_pal = QHBoxLayout()
        row_plug_pal.addWidget(QLabel("Palet Warna Colok:"))
        self.combo_canim_plug_pal = QComboBox()
        self.combo_canim_plug_pal.addItem("Emerald Gold (Hijau - Emas)", "emerald_gold")
        self.combo_canim_plug_pal.addItem("Cyber Cyan (Biru Neon - Putih)", "cyber_cyan")
        self.combo_canim_plug_pal.addItem("Ikut Warna Tema Aktif", "theme")
        self.combo_canim_plug_pal.addItem("Royal Violet (Ungu - Pink)", "royal_violet")
        self.combo_canim_plug_pal.currentIndexChanged.connect(self._on_charge_anim_changed)
        row_plug_pal.addWidget(self.combo_canim_plug_pal)
        l_main.addLayout(row_plug_pal)

        row_unplug_pal = QHBoxLayout()
        row_unplug_pal.addWidget(QLabel("Palet Warna Cabut:"))
        self.combo_canim_unplug_pal = QComboBox()
        self.combo_canim_unplug_pal.addItem("Sunset Amber (Oranye - Rose)", "amber_rose")
        self.combo_canim_unplug_pal.addItem("Cool Slate (Biru Dingin)", "cool_slate")
        self.combo_canim_unplug_pal.addItem("Ikut Warna Sekunder Tema", "theme")
        self.combo_canim_unplug_pal.currentIndexChanged.connect(self._on_charge_anim_changed)
        row_unplug_pal.addWidget(self.combo_canim_unplug_pal)
        l_main.addLayout(row_unplug_pal)

        self.lbl_canim_plug_dur = QLabel("Durasi Animasi Colok: 2.6 detik")
        l_main.addWidget(self.lbl_canim_plug_dur)
        self.slider_canim_plug_dur = QSlider(Qt.Orientation.Horizontal)
        self.slider_canim_plug_dur.setRange(12, 45)
        self.slider_canim_plug_dur.valueChanged.connect(self._on_charge_anim_changed)
        l_main.addWidget(self.slider_canim_plug_dur)

        self.lbl_canim_unplug_dur = QLabel("Durasi Animasi Cabut: 2.2 detik")
        l_main.addWidget(self.lbl_canim_unplug_dur)
        self.slider_canim_unplug_dur = QSlider(Qt.Orientation.Horizontal)
        self.slider_canim_unplug_dur.setRange(10, 40)
        self.slider_canim_unplug_dur.valueChanged.connect(self._on_charge_anim_changed)
        l_main.addWidget(self.slider_canim_unplug_dur)

        self.lbl_canim_glow = QLabel("Intensitas Cahaya & Glow: 100%")
        l_main.addWidget(self.lbl_canim_glow)
        self.slider_canim_glow = QSlider(Qt.Orientation.Horizontal)
        self.slider_canim_glow.setRange(20, 150)
        self.slider_canim_glow.valueChanged.connect(self._on_charge_anim_changed)
        l_main.addWidget(self.slider_canim_glow)

        self.chk_canim_sweep = QCheckBox("Tampilkan Gelombang Arus Menyapu Kapsul")
        self.chk_canim_sweep.stateChanged.connect(self._on_charge_anim_changed)
        l_main.addWidget(self.chk_canim_sweep)

        self.chk_canim_sparks = QCheckBox("Tampilkan Percikan Partikel Listrik")
        self.chk_canim_sparks.stateChanged.connect(self._on_charge_anim_changed)
        l_main.addWidget(self.chk_canim_sparks)

        row_test_anim = QHBoxLayout()
        btn_test_plug_anim = QPushButton("⚡ Tes Animasi Colok")
        btn_test_plug_anim.clicked.connect(lambda: self._preview_charge_event("test_charge_anim"))
        btn_test_unplug_anim = QPushButton("🔌 Tes Animasi Cabut")
        btn_test_unplug_anim.clicked.connect(lambda: self._preview_charge_event("test_unplug_anim"))
        row_test_anim.addWidget(btn_test_plug_anim)
        row_test_anim.addWidget(btn_test_unplug_anim)
        l_main.addLayout(row_test_anim)

        lay.addWidget(c_main)
        lay.addStretch()
        return self._wrap_scroll(page)

    def _build_tab_charge_sound(self) -> QScrollArea:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(2, 4, 6, 8)
        lay.setSpacing(12)

        c_snd, l_snd = self._make_card("SUARA & MELODI PENGISIAN DAYA")

        self.chk_csnd_plug_en = QCheckBox("Bunyikan Melodi Saat Charger Dicolok")
        self.chk_csnd_plug_en.stateChanged.connect(self._on_charge_sound_changed)
        l_snd.addWidget(self.chk_csnd_plug_en)

        row_plug_mel = QHBoxLayout()
        row_plug_mel.addWidget(QLabel("Melodi Colok:"))
        self.combo_csnd_plug_style = QComboBox()
        self.combo_csnd_plug_style.addItem("Fmaj9 Berirama (4 Nada Hangat)", "fmaj9")
        self.combo_csnd_plug_style.addItem("Crystal Glass Arpeggio (C6-E6-G6)", "glass")
        self.combo_csnd_plug_style.addItem("Classic Harmonic Chime (E5-B5)", "chime")
        self.combo_csnd_plug_style.addItem("Cyber Synth Rise (Futuristik)", "cyber")
        self.combo_csnd_plug_style.currentIndexChanged.connect(self._on_charge_sound_changed)
        row_plug_mel.addWidget(self.combo_csnd_plug_style)
        l_snd.addLayout(row_plug_mel)

        self.chk_csnd_unplug_en = QCheckBox("Bunyikan Melodi Saat Charger Dicabut")
        self.chk_csnd_unplug_en.stateChanged.connect(self._on_charge_sound_changed)
        l_snd.addWidget(self.chk_csnd_unplug_en)

        row_unplug_mel = QHBoxLayout()
        row_unplug_mel.addWidget(QLabel("Melodi Cabut:"))
        self.combo_csnd_unplug_style = QComboBox()
        self.combo_csnd_unplug_style.addItem("Melodi Turun Hangat (E6-C6-A5)", "warm_down")
        self.combo_csnd_unplug_style.addItem("Soft Power Down (G5-D5)", "soft_down")
        self.combo_csnd_unplug_style.addItem("Gentle Drop Bell (C6-G5)", "gentle_bell")
        self.combo_csnd_unplug_style.currentIndexChanged.connect(self._on_charge_sound_changed)
        row_unplug_mel.addWidget(self.combo_csnd_unplug_style)
        l_snd.addLayout(row_unplug_mel)

        self.lbl_csnd_vol = QLabel("Volume Suara Charger: 85%")
        l_snd.addWidget(self.lbl_csnd_vol)
        self.slider_csnd_vol = QSlider(Qt.Orientation.Horizontal)
        self.slider_csnd_vol.setRange(10, 100)
        self.slider_csnd_vol.valueChanged.connect(self._on_charge_sound_changed)
        l_snd.addWidget(self.slider_csnd_vol)

        self.lbl_csnd_fade = QLabel("Kehalusan Fade-Out Akhir: 420 ms")
        l_snd.addWidget(self.lbl_csnd_fade)
        self.slider_csnd_fade = QSlider(Qt.Orientation.Horizontal)
        self.slider_csnd_fade.setRange(150, 650)
        self.slider_csnd_fade.valueChanged.connect(self._on_charge_sound_changed)
        l_snd.addWidget(self.slider_csnd_fade)

        row_test_snd = QHBoxLayout()
        btn_test_plug_snd = QPushButton("▶ Tes Suara Colok")
        btn_test_plug_snd.clicked.connect(lambda: self._preview_charge_event("test_charge_sound"))
        btn_test_unplug_snd = QPushButton("▶ Tes Suara Cabut")
        btn_test_unplug_snd.clicked.connect(lambda: self._preview_charge_event("test_unplug_sound"))
        row_test_snd.addWidget(btn_test_plug_snd)
        row_test_snd.addWidget(btn_test_unplug_snd)
        l_snd.addLayout(row_test_snd)

        lay.addWidget(c_snd)
        lay.addStretch()
        return self._wrap_scroll(page)

    def _build_tab_modules(self) -> QScrollArea:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(2, 4, 6, 8)
        lay.setSpacing(12)

        c_mod, l_mod = self._make_card("MODUL & PERILAKU INTERAKSI")
        self.mod_checks: dict[str, _ModuleToggleRow] = {}
        items = [
            ("auto_hide_fullscreen", "Sembunyikan Notch otomatis saat aplikasi Fullscreen"),
            ("media_player", "Kontrol Media MPRIS2 (Spotify, Browser, VLC)"),
            ("wifi_drop", "Wi-Fi File Drop (Kirim/terima file cepat ke HP)"),
            ("ai_assistant", "Asisten AI Kilat di dalam Notch"),
            ("pomodoro", "Timer Fokus Pomodoro"),
            ("clipboard_history", "Pemantau Riwayat Clipboard"),
            ("privacy_guard", "Indikator Privasi Mikrofon & Kamera aktif"),
            ("cursor_magnet", "Cursor Magnet (Gelombang liquid glass ngikutin kursor)"),
            ("snorch_pet_interactive", "Snorch Pet Interaktif (ON: Pet berkeliaran • OFF: Maskot diam di notch)"),
        ]
        for key, label in items:
            row_w = _ModuleToggleRow(label)
            row_w.toggled.connect(lambda checked, k=key: self._on_module_toggled(k, checked))
            self.mod_checks[key] = row_w
            l_mod.addWidget(row_w)

        lay.addWidget(c_mod)
        lay.addStretch()
        return self._wrap_scroll(page)

    def _build_tab_system(self) -> QScrollArea:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(2, 4, 6, 8)
        lay.setSpacing(12)

        c_ai, l_ai = self._make_card("KONFIGURASI ASISTEN AI")
        row_prov = QHBoxLayout()
        row_prov.addWidget(QLabel("Provider AI:"))
        self.combo_ai_provider = QComboBox()
        self.combo_ai_provider.addItem("Google Gemini", "gemini")
        self.combo_ai_provider.addItem("OpenAI (GPT)", "openai")
        self.combo_ai_provider.addItem("Anthropic Claude", "claude")
        self.combo_ai_provider.addItem("xAI Grok", "grok")
        self.combo_ai_provider.addItem("DeepSeek", "deepseek")
        self.combo_ai_provider.addItem("Ollama (Lokal)", "ollama")
        self.combo_ai_provider.currentIndexChanged.connect(self._on_ai_provider_changed)
        row_prov.addWidget(self.combo_ai_provider)
        l_ai.addLayout(row_prov)

        row_mod = QHBoxLayout()
        row_mod.addWidget(QLabel("Model AI:"))
        self.combo_ai_model = QComboBox()
        self._populate_ai_models("gemini", "gemini-2.5-flash")
        self.combo_ai_model.currentIndexChanged.connect(self._on_sys_changed)
        row_mod.addWidget(self.combo_ai_model)
        l_ai.addLayout(row_mod)

        self.lbl_ai_key_title = QLabel("API Key AI:")
        l_ai.addWidget(self.lbl_ai_key_title)
        key_row = QHBoxLayout()
        self.edit_ai_key = QLineEdit()
        self.edit_ai_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.edit_ai_key.setPlaceholderText("AIza...")
        self.edit_ai_key.editingFinished.connect(self._on_sys_changed)
        btn_eye = QPushButton("")
        btn_eye.setFixedWidth(36)
        btn_eye.clicked.connect(self._toggle_key_visibility)
        key_row.addWidget(self.edit_ai_key)
        key_row.addWidget(btn_eye)
        l_ai.addLayout(key_row)
        lay.addWidget(c_ai)

        c_sys, l_sys = self._make_card("WI-FI DROP & AUTOSTART")
        row_dev = QHBoxLayout()
        row_dev.addWidget(QLabel("Nama Perangkat:"))
        self.edit_device_name = QLineEdit()
        self.edit_device_name.editingFinished.connect(self._on_sys_changed)
        row_dev.addWidget(self.edit_device_name)
        l_sys.addLayout(row_dev)

        self.chk_autostart = QCheckBox("Jalankan Notch otomatis saat login (Autostart)")
        self.chk_autostart.setChecked(AUTOSTART_FILE.exists())
        self.chk_autostart.toggled.connect(self._toggle_autostart)
        l_sys.addWidget(self.chk_autostart)
        lay.addWidget(c_sys)

        lay.addStretch()
        return self._wrap_scroll(page)

    def _sync_ui_from_cfg(self):
        widgets = [
            self.combo_bezel,
            self.combo_mascot_char,
            self.combo_mascot_pos,
            self.combo_mascot_acc,
            self.slider_mascot_size,
            self.chk_mascot_roam,
            self.chk_mascot_sound,
            self.slider_roam_speed,
            self.chk_greet_enabled,
            self.edit_mascot_nick,
            self.combo_greet_int,
            self.slider_opacity,
            self.slider_width,
            self.slider_height,
            self.slider_offset_x,
            self.slider_spring,
            self.combo_vis_style,
            self.slider_vis_speed,
            self.slider_vis_beat,
            self.chk_canim_enabled, self.combo_canim_plug_pal, self.combo_canim_unplug_pal, self.slider_canim_plug_dur, self.slider_canim_unplug_dur, self.slider_canim_glow, self.chk_canim_sweep, self.chk_canim_sparks, self.chk_csnd_plug_en, self.combo_csnd_plug_style, self.chk_csnd_unplug_en, self.combo_csnd_unplug_style, self.slider_csnd_vol, self.slider_csnd_fade,
            self.chk_canim_enabled,
            self.combo_canim_plug_pal,
            self.combo_canim_unplug_pal,
            self.slider_canim_plug_dur,
            self.slider_canim_unplug_dur,
            self.slider_canim_glow,
            self.chk_canim_sweep,
            self.chk_canim_sparks,
            self.chk_csnd_plug_en,
            self.combo_csnd_plug_style,
            self.chk_csnd_unplug_en,
            self.combo_csnd_unplug_style,
            self.slider_csnd_vol,
            self.slider_csnd_fade,
            self.combo_ai_provider,
            self.combo_ai_model,
            self.edit_ai_key,
            self.edit_device_name,
            *self.mod_checks.values(),
        ]
        for w in widgets:
            w.blockSignals(True)

        t = self.cfg["theme"]
        n_preset = t.get("preset", "")
        for name, acc, sec, bg in NOTCH_PRESETS:
            if name in self.notch_preset_btns:
                self._style_preset_button(
                    self.notch_preset_btns[name], acc, sec, bg, active=(n_preset == name)
                )

        n_acc = t.get("accent_color", "#FF4D8D").upper()
        self.btn_notch_accent.setText(f"● {n_acc}")
        self.btn_notch_accent.setStyleSheet(f"color: {n_acc}; border-color: {n_acc};")

        n_sec = t.get("secondary_color", "#A855F7").upper()
        self.btn_notch_sec.setText(f"● {n_sec}")
        self.btn_notch_sec.setStyleSheet(f"color: {n_sec}; border-color: {n_sec};")

        n_bg = t.get("bg_color", "#050507").upper()
        self.btn_notch_bg.setText(f"■ {n_bg}")
        self.btn_notch_bg.setStyleSheet(
            f"background-color: {n_bg}; color: #F4F4F5; border-color: rgba(255,255,255,0.28);"
        )

        cc = self.cfg.get("cc_theme", {})
        c_preset = cc.get("preset", "")
        for name, acc, sec, wbg, cbg in CC_PRESETS:
            if name in self.cc_preset_btns:
                self._style_preset_button(
                    self.cc_preset_btns[name], acc, sec, cbg, active=(c_preset == name)
                )

        c_acc = cc.get("accent_color", "#FF4D8D").upper()
        self.btn_cc_accent.setText(f"● {c_acc}")
        self.btn_cc_accent.setStyleSheet(f"color: {c_acc}; border-color: {c_acc};")

        c_sec = cc.get("secondary_color", "#A855F7").upper()
        self.btn_cc_sec.setText(f"● {c_sec}")
        self.btn_cc_sec.setStyleSheet(f"color: {c_sec}; border-color: {c_sec};")

        c_bg = cc.get("window_bg", "#09070C").upper()
        self.btn_cc_bg.setText(f"■ {c_bg}")
        self.btn_cc_bg.setStyleSheet(
            f"background-color: {c_bg}; color: #F4F4F5; border-color: rgba(255,255,255,0.28);"
        )

        b_idx = self.combo_bezel.findData(t.get("bezel_mode", "adaptive"))
        if b_idx >= 0:
            self.combo_bezel.setCurrentIndex(b_idx)

        op = int(round(float(t.get("opacity", 0.96)) * 100))
        self.slider_opacity.setValue(op)
        self.lbl_opacity.setText(f"Kepekatan Latar Kapsul: {op}%")

        w_val = int(t.get("idle_width", 205))
        self.slider_width.setValue(w_val)
        self.lbl_width.setText(f"Lebar Kapsul (Idle): {w_val} px")

        h_val = int(t.get("idle_height", 34))
        self.slider_height.setValue(h_val)
        self.lbl_height.setText(f"Tinggi Kapsul (Idle): {h_val} px")

        ox = int(t.get("offset_x", 0))
        self.slider_offset_x.setValue(ox)
        self.lbl_offset_x.setText(f"Geser Horizontal (Offset X): {ox} px")

        sp = int(t.get("spring_speed", 260))
        self.slider_spring.setValue(sp)
        self.lbl_spring.setText(f"Durasi Animasi Transisi: {sp} ms")

        mc = self.cfg.get("mascot", {})
        mc_idx = self.combo_mascot_char.findData(mc.get("character", "cat"))
        if mc_idx >= 0:
            self.combo_mascot_char.setCurrentIndex(mc_idx)
        ma_idx = self.combo_mascot_acc.findData(mc.get("accessory", "auto"))
        if ma_idx >= 0:
            self.combo_mascot_acc.setCurrentIndex(ma_idx)
        mh_idx = self.combo_mascot_hand_acc.findData(mc.get("hand_accessory", "auto"))
        if mh_idx >= 0:
            self.combo_mascot_hand_acc.setCurrentIndex(mh_idx)
        self.row_m_hand_acc_widget.setVisible(mc.get("character", "cat") in {"jaehyun"})
        mp_idx = self.combo_mascot_pos.findData(mc.get("position", "right"))
        if mp_idx >= 0:
            self.combo_mascot_pos.setCurrentIndex(mp_idx)
        msz = int(round(float(mc.get("size", 1.0)) * 100))
        self.slider_mascot_size.setValue(msz)
        self.lbl_mascot_size.setText(f"Ukuran Karakter: {msz}%")
        self.chk_mascot_3d_look.setChecked(bool(mc.get("head_tracking_3d", True)))
        pb_idx = self.combo_pet_behavior.findData(mc.get("pet_behavior", "auto"))
        if pb_idx >= 0:
            self.combo_pet_behavior.setCurrentIndex(pb_idx)
        pf_val = int(mc.get("pet_spawn_interval_sec", 20))
        pf_idx = self.combo_pet_freq.findData(pf_val)
        self.combo_pet_freq.setCurrentIndex(pf_idx if pf_idx >= 0 else 1)
        pd_val = int(mc.get("pet_stay_duration_sec", 15))
        pd_idx = self.combo_pet_duration.findData(pd_val)
        self.combo_pet_duration.setCurrentIndex(pd_idx if pd_idx >= 0 else 1)
        poff = int(mc.get("pet_cursor_offset", 58))
        self.slider_pet_offset.setValue(poff)
        self.lbl_pet_offset.setText(f"Jarak Aman dari Kursor: {poff} px")

        self.chk_desktop_roam.setChecked(bool(mc.get("desktop_roam_enabled", True)))
        self.chk_mascot_roam.setChecked(bool(mc.get("roam_enabled", True)))
        self.chk_mascot_sound.setChecked(bool(mc.get("sound_enabled", True)))
        r_spd = float(mc.get("roam_speed", 1.0))
        self.slider_roam_speed.setValue(int(round(r_spd * 10)))
        self.lbl_roam_speed.setText(f"Kecepatan Jalan Karakter: {r_spd:.1f}x")
        self.chk_greet_enabled.setChecked(bool(mc.get("greet_enabled", True)))
        self.edit_mascot_nick.setText(str(mc.get("user_nickname", "Snarl")))
        g_idx = self.combo_greet_int.findData(int(mc.get("greet_interval_min", 3)))
        if g_idx >= 0:
            self.combo_greet_int.setCurrentIndex(g_idx)
        g_lines = mc.get("custom_greetings") or []
        self.txt_greetings.setPlainText("\n".join(g_lines))

        v = self.cfg["visualizer"]
        s_idx = self.combo_vis_style.findData(v.get("style", "halo"))
        if s_idx >= 0:
            self.combo_vis_style.setCurrentIndex(s_idx)

        spd = float(v.get("idle_speed", 1.0))
        self.slider_vis_speed.setValue(int(round(spd * 10)))
        self.lbl_vis_speed.setText(f"Kecepatan Gerakan Idle: {spd:.1f}x")

        bt = int(round(float(v.get("idle_beat", 0.35)) * 100))
        self.slider_vis_beat.setValue(bt)
        self.lbl_vis_beat.setText(f"Intensitas Denyut (Beat) Idle: {bt}%")
        ca = self.cfg.setdefault("charge_anim", {})
        self.chk_canim_enabled.setChecked(bool(ca.get("enabled", True)))
        for cb, k, df in [(self.combo_canim_plug_pal, "plug_palette", "emerald_gold"), (self.combo_canim_unplug_pal, "unplug_palette", "amber_rose")]:
            idx = cb.findData(ca.get(k, df))
            if idx >= 0: cb.setCurrentIndex(idx)
        self.slider_canim_plug_dur.setValue(int(round(float(ca.get("plug_duration", 2.6)) * 10)))
        self.lbl_canim_plug_dur.setText(f"Durasi Colok: {float(ca.get('plug_duration', 2.6)):.1f} detik")
        self.slider_canim_unplug_dur.setValue(int(round(float(ca.get("unplug_duration", 2.2)) * 10)))
        self.lbl_canim_unplug_dur.setText(f"Durasi Cabut: {float(ca.get('unplug_duration', 2.2)):.1f} detik")
        cg = int(round(float(ca.get("glow_intensity", 1.0)) * 100))
        self.slider_canim_glow.setValue(cg)
        self.lbl_canim_glow.setText(f"Intensitas Glow: {cg}%")
        self.chk_canim_sweep.setChecked(bool(ca.get("show_sweep", True)))
        self.chk_canim_sparks.setChecked(bool(ca.get("show_sparks", True)))

        cs = self.cfg.setdefault("charge_sound", {})
        self.chk_csnd_plug_en.setChecked(bool(cs.get("plug_enabled", True)))
        self.chk_csnd_unplug_en.setChecked(bool(cs.get("unplug_enabled", True)))
        for cb, k, df in [(self.combo_csnd_plug_style, "plug_style", "fmaj9"), (self.combo_csnd_unplug_style, "unplug_style", "warm_down")]:
            idx = cb.findData(cs.get(k, df))
            if idx >= 0: cb.setCurrentIndex(idx)
        cv = int(round(float(cs.get("volume", 0.85)) * 100))
        self.slider_csnd_vol.setValue(cv)
        self.lbl_csnd_vol.setText(f"Volume Suara: {cv}%")
        cf = int(cs.get("fade_out_ms", 420))
        self.slider_csnd_fade.setValue(cf)
        self.lbl_csnd_fade.setText(f"Kehalusan Fade-Out: {cf} ms")

        ca = self.cfg.setdefault("charge_anim", {})
        self.chk_canim_enabled.setChecked(bool(ca.get("enabled", True)))
        p_idx = self.combo_canim_plug_pal.findData(ca.get("plug_palette", "emerald_gold"))
        if p_idx >= 0:
            self.combo_canim_plug_pal.setCurrentIndex(p_idx)
        u_idx = self.combo_canim_unplug_pal.findData(ca.get("unplug_palette", "amber_rose"))
        if u_idx >= 0:
            self.combo_canim_unplug_pal.setCurrentIndex(u_idx)
        pdur = float(ca.get("plug_duration", 2.6))
        self.slider_canim_plug_dur.setValue(int(round(pdur * 10)))
        self.lbl_canim_plug_dur.setText(f"Durasi Animasi Colok: {pdur:.1f} detik")
        udur = float(ca.get("unplug_duration", 2.2))
        self.slider_canim_unplug_dur.setValue(int(round(udur * 10)))
        self.lbl_canim_unplug_dur.setText(f"Durasi Animasi Cabut: {udur:.1f} detik")
        cglow = int(round(float(ca.get("glow_intensity", 1.0)) * 100))
        self.slider_canim_glow.setValue(cglow)
        self.lbl_canim_glow.setText(f"Intensitas Cahaya & Glow: {cglow}%")
        self.chk_canim_sweep.setChecked(bool(ca.get("show_sweep", True)))
        self.chk_canim_sparks.setChecked(bool(ca.get("show_sparks", True)))

        cs = self.cfg.setdefault("charge_sound", {})
        self.chk_csnd_plug_en.setChecked(bool(cs.get("plug_enabled", True)))
        ps_idx = self.combo_csnd_plug_style.findData(cs.get("plug_style", "fmaj9"))
        if ps_idx >= 0:
            self.combo_csnd_plug_style.setCurrentIndex(ps_idx)
        self.chk_csnd_unplug_en.setChecked(bool(cs.get("unplug_enabled", True)))
        us_idx = self.combo_csnd_unplug_style.findData(cs.get("unplug_style", "warm_down"))
        if us_idx >= 0:
            self.combo_csnd_unplug_style.setCurrentIndex(us_idx)
        cvol = int(round(float(cs.get("volume", 0.85)) * 100))
        self.slider_csnd_vol.setValue(cvol)
        self.lbl_csnd_vol.setText(f"Volume Suara Charger: {cvol}%")
        cfade = int(cs.get("fade_out_ms", 420))
        self.slider_csnd_fade.setValue(cfade)
        self.lbl_csnd_fade.setText(f"Kehalusan Fade-Out Akhir: {cfade} ms")

        m = self.cfg["modules"]
        for k, chk in self.mod_checks.items():
            chk.setChecked(bool(m.get(k, True)))

        ai = self.cfg["ai"]
        prov_val = ai.get("provider", "gemini")
        p_idx = self.combo_ai_provider.findData(prov_val)
        if p_idx >= 0:
            self.combo_ai_provider.setCurrentIndex(p_idx)
        self._populate_ai_models(prov_val, ai.get("model", "gemini-2.5-flash"))
        self.edit_ai_key.setText(ai.get("api_key", ""))
        self.edit_device_name.setText(self.cfg["wifi_drop"].get("device_name", "Linux-Notch"))

        for w in widgets:
            w.blockSignals(False)

    def _apply_notch_preset(self, name: str, accent: str, sec: str, bg: str):
        self.cfg["theme"]["preset"] = name
        self.cfg["theme"]["accent_color"] = accent
        self.cfg["theme"]["secondary_color"] = sec
        self.cfg["theme"]["bg_color"] = bg
        self._sync_ui_from_cfg()
        self._commit(notify_notch=True, preview_seconds=0.0)

    def _pick_notch_accent(self):
        cur = QColor(self.cfg["theme"].get("accent_color", "#FF4D8D"))
        chosen = QColorDialog.getColor(cur, self, "Pilih Warna Primer Notch")
        if chosen.isValid():
            self.cfg["theme"]["preset"] = "Custom"
            self.cfg["theme"]["accent_color"] = chosen.name().upper()
            self._sync_ui_from_cfg()
            self._commit(notify_notch=True, preview_seconds=0.0)

    def _pick_notch_sec(self):
        cur = QColor(self.cfg["theme"].get("secondary_color", "#A855F7"))
        chosen = QColorDialog.getColor(cur, self, "Pilih Warna Sekunder Notch")
        if chosen.isValid():
            self.cfg["theme"]["preset"] = "Custom"
            self.cfg["theme"]["secondary_color"] = chosen.name().upper()
            self._sync_ui_from_cfg()
            self._commit(notify_notch=True, preview_seconds=0.0)

    def _pick_notch_bg(self):
        cur = QColor(self.cfg["theme"].get("bg_color", "#050507"))
        chosen = QColorDialog.getColor(cur, self, "Pilih Warna Latar Kapsul Notch")
        if chosen.isValid():
            self.cfg["theme"]["preset"] = "Custom"
            self.cfg["theme"]["bg_color"] = chosen.name().upper()
            self._sync_ui_from_cfg()
            self._commit(notify_notch=True, preview_seconds=0.0)

    def _apply_cc_preset(self, name: str, accent: str, sec: str, win_bg: str, card_bg: str):
        self.cfg.setdefault("cc_theme", {})
        self.cfg["cc_theme"]["preset"] = name
        self.cfg["cc_theme"]["accent_color"] = accent
        self.cfg["cc_theme"]["secondary_color"] = sec
        self.cfg["cc_theme"]["window_bg"] = win_bg
        self.cfg["cc_theme"]["card_bg"] = card_bg
        self._apply_cc_stylesheet()
        self._sync_ui_from_cfg()
        self._commit(notify_notch=False)

    def _pick_cc_accent(self):
        cur = QColor(self.cfg.get("cc_theme", {}).get("accent_color", "#FF4D8D"))
        chosen = QColorDialog.getColor(cur, self, "Pilih Warna Primer Control Center")
        if chosen.isValid():
            self.cfg.setdefault("cc_theme", {})["preset"] = "Custom"
            self.cfg["cc_theme"]["accent_color"] = chosen.name().upper()
            self._apply_cc_stylesheet()
            self._sync_ui_from_cfg()
            self._commit(notify_notch=False)

    def _pick_cc_sec(self):
        cur = QColor(self.cfg.get("cc_theme", {}).get("secondary_color", "#A855F7"))
        chosen = QColorDialog.getColor(cur, self, "Pilih Warna Sekunder Control Center")
        if chosen.isValid():
            self.cfg.setdefault("cc_theme", {})["preset"] = "Custom"
            self.cfg["cc_theme"]["secondary_color"] = chosen.name().upper()
            self._apply_cc_stylesheet()
            self._sync_ui_from_cfg()
            self._commit(notify_notch=False)

    def _pick_cc_bg(self):
        cur = QColor(self.cfg.get("cc_theme", {}).get("window_bg", "#09070C"))
        chosen = QColorDialog.getColor(cur, self, "Pilih Warna Latar Control Center")
        if chosen.isValid():
            w_col = chosen
            c_col = w_col.lighter(138) if w_col.lightness() < 30 else w_col.darker(115)
            self.cfg.setdefault("cc_theme", {})["preset"] = "Custom"
            self.cfg["cc_theme"]["window_bg"] = w_col.name().upper()
            self.cfg["cc_theme"]["card_bg"] = c_col.name().upper()
            self._apply_cc_stylesheet()
            self._sync_ui_from_cfg()
            self._commit(notify_notch=False)

    def _on_theme_changed(self):
        t = self.cfg["theme"]
        t["bezel_mode"] = self.combo_bezel.currentData()
        op = self.slider_opacity.value()
        t["opacity"] = round(op / 100.0, 2)
        self.lbl_opacity.setText(f"Kepekatan Latar Kapsul: {op}%")

        w_val = self.slider_width.value()
        t["idle_width"] = w_val
        self.lbl_width.setText(f"Lebar Kapsul (Idle): {w_val} px")

        h_val = self.slider_height.value()
        t["idle_height"] = h_val
        self.lbl_height.setText(f"Tinggi Kapsul (Idle): {h_val} px")

        ox = self.slider_offset_x.value()
        t["offset_x"] = ox
        self.lbl_offset_x.setText(f"Geser Horizontal (Offset X): {ox} px")

        sp = self.slider_spring.value()
        t["spring_speed"] = sp
        self.lbl_spring.setText(f"Durasi Animasi Transisi: {sp} ms")
        self._commit(notify_notch=True, preview_seconds=0.0)

    def _on_greet_changed(self):
        mc = self.cfg.setdefault("mascot", {})
        mc["roam_enabled"] = bool(self.chk_mascot_roam.isChecked())
        mc["sound_enabled"] = bool(self.chk_mascot_sound.isChecked())
        r_spd = self.slider_roam_speed.value() / 10.0
        mc["roam_speed"] = r_spd
        self.lbl_roam_speed.setText(f"Kecepatan Jalan Karakter: {r_spd:.1f}x")
        mc["greet_enabled"] = bool(self.chk_greet_enabled.isChecked())
        mc["user_nickname"] = self.edit_mascot_nick.text().strip() or"Snarl"
        mc["greet_interval_min"] = int(self.combo_greet_int.currentData() or 15)
        self._commit(notify_notch=True, preview_seconds=0.0)

    def _save_and_test_greetings(self):
        lines = [ln.strip() for ln in self.txt_greetings.toPlainText().splitlines() if ln.strip()]
        if not lines:
            lines = ["Hai {name}! Selamat {waktu} "]
        mc = self.cfg.setdefault("mascot", {})
        mc["custom_greetings"] = lines
        mc["user_nickname"] = self.edit_mascot_nick.text().strip() or"Snarl"
        self._commit(notify_notch=True, preview_seconds=0.0)
        send_ipc_command({"action": "greet_mascot"})

    def _test_mascot_voice(self):
        self.cfg.setdefault("mascot", {})["sound_enabled"] = True
        if hasattr(self, "chk_mascot_sound"):
            self.chk_mascot_sound.setChecked(True)
        self._on_mascot_changed()
        send_ipc_command({"action": "test_mascot_sound"})

    def _build_tab_mascot(self):
        sc=QScrollArea();sc.setWidgetResizable(True);sc.setFrameShape(QFrame.Shape.NoFrame);sc.setStyleSheet("background:transparent;")
        pg=QWidget();pg.setStyleSheet("background:transparent;");lay=QVBoxLayout(pg);lay.setContentsMargins(6,6,6,12);lay.setSpacing(10)

        # KARTU MASCOT: KARAKTER LUCU DI NOTCH
        c_mascot, l_mascot = self._make_card("KARAKTER MASKOT LUCU (NONGOL DI NOTCH)")
        row_m_char = QHBoxLayout()
        row_m_char.addWidget(QLabel("Pilih Karakter:"))
        self.combo_mascot_char = QComboBox()
        self.combo_mascot_char.addItem("Kucing Mochi (Pita & Lonceng)", "cat")
        self.combo_mascot_char.addItem("‍ Jaehyun (Chibi 3D)", "jaehyun")
        self.combo_mascot_char.addItem("Shiba Inu Mame (Pipi Fluffy)", "shiba")
        self.combo_mascot_char.addItem("Kelinci Boba (Telinga Panjang)", "bunny")
        self.combo_mascot_char.addItem("Hantu Nyx (Melayang Imut)", "ghost")
        self.combo_mascot_char.addItem("Nailong (Naga Kuning Gemoy)", "nailong")
        self.combo_mascot_char.addItem("SnarlyBot Neko (Robot Imut)", "bot")
        self.combo_mascot_char.addItem("Nonaktif (Sembunyikan)", "off")
        self.combo_mascot_char.currentIndexChanged.connect(self._on_mascot_changed)
        row_m_char.addWidget(self.combo_mascot_char)
        l_mascot.addLayout(row_m_char)

        row_m_pos = QHBoxLayout()
        row_m_pos.addWidget(QLabel("Posisi Nongol:"))
        self.combo_mascot_pos = QComboBox()
        self.combo_mascot_pos.addItem("Kanan Atas Kapsul", "right")
        self.combo_mascot_pos.addItem("Tengah Atas Kapsul", "center")
        self.combo_mascot_pos.addItem("Kiri Atas Kapsul", "left")
        self.combo_mascot_pos.addItem("Kanan Bawah Kapsul", "bottom_right")
        self.combo_mascot_pos.addItem("Tengah Bawah Kapsul", "bottom_center")
        self.combo_mascot_pos.addItem("Kiri Bawah Kapsul", "bottom_left")
        self.combo_mascot_pos.currentIndexChanged.connect(self._on_mascot_changed)
        row_m_pos.addWidget(self.combo_mascot_pos)
        l_mascot.addLayout(row_m_pos)

        row_m_acc = QHBoxLayout()
        row_m_acc.addWidget(QLabel("Aksesori Kepala:"))
        self.combo_mascot_acc = QComboBox()
        self.combo_mascot_acc.addItem("Bawaan Karakter (Auto)", "auto")
        self.combo_mascot_acc.addItem("Mahkota Mini Emas", "crown")
        self.combo_mascot_acc.addItem("Pita Kawaii", "bow")
        self.combo_mascot_acc.addItem("Tunas Daun Imut", "sprout")
        self.combo_mascot_acc.addItem("Polos (Tanpa Aksesori)", "none")
        self.combo_mascot_acc.currentIndexChanged.connect(self._on_mascot_changed)
        row_m_acc.addWidget(self.combo_mascot_acc)
        l_mascot.addLayout(row_m_acc)

        self.row_m_hand_acc_widget = QWidget()
        row_m_hand = QHBoxLayout(self.row_m_hand_acc_widget)
        row_m_hand.setContentsMargins(0, 0, 0, 0)
        row_m_hand.addWidget(QLabel("Aksesori Tangan (Manusia):"))
        self.combo_mascot_hand_acc = QComboBox()
        self.combo_mascot_hand_acc.addItem("Bawaan Karakter (Auto)", "auto")
        self.combo_mascot_hand_acc.addItem("Lightstick NCT (Meumwonbong)", "nct")
        self.combo_mascot_hand_acc.addItem("Mic Idol Blink", "mic")
        self.combo_mascot_hand_acc.addItem("Iced Americano", "coffee")
        self.combo_mascot_hand_acc.addItem("Polos (Tangan Kosong)", "none")
        self.combo_mascot_hand_acc.currentIndexChanged.connect(self._on_mascot_changed)
        row_m_hand.addWidget(self.combo_mascot_hand_acc)
        l_mascot.addWidget(self.row_m_hand_acc_widget)

        self.lbl_mascot_size = QLabel("Ukuran Karakter: 100%")
        l_mascot.addWidget(self.lbl_mascot_size)
        self.slider_mascot_size = QSlider(Qt.Orientation.Horizontal)
        self.slider_mascot_size.setRange(75, 135)
        self.slider_mascot_size.valueChanged.connect(self._on_mascot_changed)
        l_mascot.addWidget(self.slider_mascot_size)

        # --- Pengaturan Tambahan 3D & Desktop Pet ---
        self.chk_mascot_3d_look = QCheckBox("Efek 3D Parallax (Kepala Menoleh Ikut Kursor)")
        self.chk_mascot_3d_look.setChecked(True)
        self.chk_mascot_3d_look.toggled.connect(self._on_mascot_changed)
        l_mascot.addWidget(self.chk_mascot_3d_look)

        row_pet_beh = QHBoxLayout()
        row_pet_beh.addWidget(QLabel("Perilaku Turun:"))
        self.combo_pet_behavior = QComboBox()
        self.combo_pet_behavior.addItem("Dominan Ikut Kursor (Auto)", "auto")
        self.combo_pet_behavior.addItem("Selalu Mengejar Kursor", "cursor_only")
        self.combo_pet_behavior.addItem("Patroli Bawah & Ngintip Pojok", "roam_only")
        self.combo_pet_behavior.currentIndexChanged.connect(self._on_mascot_changed)
        row_pet_beh.addWidget(self.combo_pet_behavior)
        l_mascot.addLayout(row_pet_beh)

        row_pet_freq = QHBoxLayout()
        row_pet_freq.addWidget(QLabel("Jeda Turun Otomatis:"))
        self.combo_pet_freq = QComboBox()
        self.combo_pet_freq.addItem("10 Detik (Sering)", 10)
        self.combo_pet_freq.addItem("20 Detik (Normal)", 20)
        self.combo_pet_freq.addItem("45 Detik (Santai)", 45)
        self.combo_pet_freq.addItem("⏱ 1 Menit", 60)
        self.combo_pet_freq.addItem("3 Menit", 180)
        self.combo_pet_freq.addItem("5 Menit", 300)
        self.combo_pet_freq.addItem("10 Menit", 600)
        self.combo_pet_freq.addItem("Manual Saja (Double-Click)", 0)
        self.combo_pet_freq.currentIndexChanged.connect(self._on_mascot_changed)
        row_pet_freq.addWidget(self.combo_pet_freq)
        l_mascot.addLayout(row_pet_freq)

        row_pet_dur = QHBoxLayout()
        row_pet_dur.addWidget(QLabel("Durasi Main di Layar:"))
        self.combo_pet_duration = QComboBox()
        self.combo_pet_duration.addItem("10 Detik", 10)
        self.combo_pet_duration.addItem("15 Detik (Default)", 15)
        self.combo_pet_duration.addItem("30 Detik", 30)
        self.combo_pet_duration.addItem("⏱ 1 Menit", 60)
        self.combo_pet_duration.addItem("2 Menit", 120)
        self.combo_pet_duration.currentIndexChanged.connect(self._on_mascot_changed)
        row_pet_dur.addWidget(self.combo_pet_duration)
        l_mascot.addLayout(row_pet_dur)

        self.lbl_pet_offset = QLabel("Jarak Aman dari Kursor: 58 px")
        l_mascot.addWidget(self.lbl_pet_offset)
        self.slider_pet_offset = QSlider(Qt.Orientation.Horizontal)
        self.slider_pet_offset.setRange(40, 120)
        self.slider_pet_offset.setValue(58)
        self.slider_pet_offset.valueChanged.connect(self._on_mascot_changed)
        l_mascot.addWidget(self.slider_pet_offset)

        # Pengaturan Suara Chibi Karakter
        mc = self.cfg.setdefault("mascot", {})
        row_voice_lang = QHBoxLayout()
        lbl_vlang = QLabel("Gaya Vokal:")
        self.combo_mascot_voice_lang = QComboBox()
        self.combo_mascot_voice_lang.addItem("Auto (JPN & CN)", "auto")
        self.combo_mascot_voice_lang.addItem("Jepang Chibi (JPN)", "jpn")
        self.combo_mascot_voice_lang.addItem("Mandarin Chibi (CN)", "cn")
        cur_vlang = str(mc.get("voice_lang", "auto"))
        idx_vl = self.combo_mascot_voice_lang.findData(cur_vlang)
        self.combo_mascot_voice_lang.setCurrentIndex(idx_vl if idx_vl >= 0 else 0)
        self.combo_mascot_voice_lang.currentIndexChanged.connect(self._on_mascot_changed)

        self.btn_test_mascot_sound = QPushButton("Tes Suara")
        self.btn_test_mascot_sound.setStyleSheet("QPushButton { background: rgba(255, 111, 165, 0.22); border: 1px solid rgba(255, 111, 165, 0.55); border-radius: 10px; padding: 5px 12px; color: #FFEAF3; font-weight: 600; } QPushButton:hover { background: rgba(255, 111, 165, 0.36); }")
        self.btn_test_mascot_sound.clicked.connect(self._test_mascot_voice)

        row_voice_lang.addWidget(lbl_vlang)
        row_voice_lang.addWidget(self.combo_mascot_voice_lang, 1)
        row_voice_lang.addWidget(self.btn_test_mascot_sound)
        l_mascot.addLayout(row_voice_lang)

        row_voice_pitch = QHBoxLayout()
        cur_pitch = int(mc.get("voice_pitch", 56))
        self.lbl_mascot_pitch = QLabel(f"Pitch Chibi: +{cur_pitch}Hz")
        self.sl_mascot_pitch = QSlider(Qt.Orientation.Horizontal)
        self.sl_mascot_pitch.setRange(20, 80)
        self.sl_mascot_pitch.setValue(cur_pitch)
        self.sl_mascot_pitch.valueChanged.connect(
            lambda v: (self.lbl_mascot_pitch.setText(f"Pitch Chibi: +{v}Hz"), self._on_mascot_changed())
        )
        row_voice_pitch.addWidget(self.lbl_mascot_pitch)
        row_voice_pitch.addWidget(self.sl_mascot_pitch, 1)
        l_mascot.addLayout(row_voice_pitch)

        row_voice_rate = QHBoxLayout()
        cur_rate = int(mc.get("voice_rate", 8))
        self.lbl_mascot_rate = QLabel(f"Tempo Vokal: +{cur_rate}%")
        self.sl_mascot_rate = QSlider(Qt.Orientation.Horizontal)
        self.sl_mascot_rate.setRange(-10, 30)
        self.sl_mascot_rate.setValue(cur_rate)
        self.sl_mascot_rate.valueChanged.connect(
            lambda v: (self.lbl_mascot_rate.setText(f"Tempo Vokal: {v:+d}%"), self._on_mascot_changed())
        )
        row_voice_rate.addWidget(self.lbl_mascot_rate)
        row_voice_rate.addWidget(self.sl_mascot_rate, 1)
        l_mascot.addLayout(row_voice_rate)

        row_pet_btns = QHBoxLayout()
        btn_pill_css = (
            "QPushButton { background-color: rgba(255, 255, 255, 0.065); "
            "border: 1px solid rgba(255, 255, 255, 0.22); border-radius: 11px; "
            "padding: 7px 12px; font-weight: 600; } "
            "QPushButton:hover { border: 1px solid rgba(255, 126, 182, 0.85); "
            "background-color: rgba(255, 126, 182, 0.14); }"
        )
        self.btn_summon_pet = QPushButton("Panggil Pet ke Kursor")
        self.btn_summon_pet.setStyleSheet(btn_pill_css)
        self.btn_summon_pet.clicked.connect(lambda: send_ipc_command({"action": "summon_pet"}))
        self.btn_return_pet = QPushButton("Pulangkan ke Notch")
        self.btn_return_pet.setStyleSheet(btn_pill_css)
        self.btn_return_pet.clicked.connect(lambda: send_ipc_command({"action": "return_pet"}))
        row_pet_btns.addWidget(self.btn_summon_pet)
        row_pet_btns.addWidget(self.btn_return_pet)
        l_mascot.addLayout(row_pet_btns)

        lay.addWidget(c_mascot)
        lay.addStretch(1);sc.setWidget(pg);return sc

    def _on_mascot_changed(self):
        mc = self.cfg.setdefault("mascot", {})
        mc["character"] = self.combo_mascot_char.currentData()
        mc["position"] = self.combo_mascot_pos.currentData()
        mc["accessory"] = self.combo_mascot_acc.currentData()
        mc["hand_accessory"] = self.combo_mascot_hand_acc.currentData()
        self.row_m_hand_acc_widget.setVisible(mc["character"] in {"jaehyun"})
        sz = self.slider_mascot_size.value()
        mc["size"] = round(sz / 100.0, 2)
        self.lbl_mascot_size.setText(f"Ukuran Karakter: {sz}%")
        mc["head_tracking_3d"] = bool(self.chk_mascot_3d_look.isChecked())
        mc["pet_behavior"] = self.combo_pet_behavior.currentData()
        mc["pet_spawn_interval_sec"] = int(self.combo_pet_freq.currentData())
        mc["pet_stay_duration_sec"] = int(self.combo_pet_duration.currentData())
        poff = int(self.slider_pet_offset.value())
        mc["pet_cursor_offset"] = poff
        self.lbl_pet_offset.setText(f"Jarak Aman dari Kursor: {poff} px")
        if hasattr(self, "combo_mascot_voice_lang"):
            mc["voice_lang"] = self.combo_mascot_voice_lang.currentData()
        if hasattr(self, "sl_mascot_pitch"):
            mc["voice_pitch"] = int(self.sl_mascot_pitch.value())
        if hasattr(self, "sl_mascot_rate"):
            mc["voice_rate"] = int(self.sl_mascot_rate.value())
        self._commit(notify_notch=True, preview_seconds=0.0)

    def _on_charge_anim_changed(self):
        ca = self.cfg.setdefault("charge_anim", {})
        ca["enabled"] = bool(self.chk_canim_enabled.isChecked())
        ca["plug_palette"] = self.combo_canim_plug_pal.currentData()
        ca["unplug_palette"] = self.combo_canim_unplug_pal.currentData()
        pdur = round(self.slider_canim_plug_dur.value() / 10.0, 1)
        ca["plug_duration"] = pdur
        self.lbl_canim_plug_dur.setText(f"Durasi Animasi Colok: {pdur:.1f} detik")
        udur = round(self.slider_canim_unplug_dur.value() / 10.0, 1)
        ca["unplug_duration"] = udur
        self.lbl_canim_unplug_dur.setText(f"Durasi Animasi Cabut: {udur:.1f} detik")
        cglow = int(self.slider_canim_glow.value())
        ca["glow_intensity"] = round(cglow / 100.0, 2)
        self.lbl_canim_glow.setText(f"Intensitas Cahaya & Glow: {cglow}%")
        ca["show_sweep"] = bool(self.chk_canim_sweep.isChecked())
        ca["show_sparks"] = bool(self.chk_canim_sparks.isChecked())
        self._commit(notify_notch=True, preview_seconds=0.0)

    def _on_charge_sound_changed(self):
        cs = self.cfg.setdefault("charge_sound", {})
        cs["plug_enabled"] = bool(self.chk_csnd_plug_en.isChecked())
        cs["plug_style"] = self.combo_csnd_plug_style.currentData()
        cs["unplug_enabled"] = bool(self.chk_csnd_unplug_en.isChecked())
        cs["unplug_style"] = self.combo_csnd_unplug_style.currentData()
        cvol = int(self.slider_csnd_vol.value())
        cs["volume"] = round(cvol / 100.0, 2)
        self.lbl_csnd_vol.setText(f"Volume Suara Charger: {cvol}%")
        cfade = int(self.slider_csnd_fade.value())
        cs["fade_out_ms"] = cfade
        self.lbl_csnd_fade.setText(f"Kehalusan Fade-Out Akhir: {cfade} ms")
        self._commit(notify_notch=True, preview_seconds=0.0)

    def _preview_charge_event(self, action_name: str):
        save_config(self.cfg, notify=False, preview_seconds=0.0)
        try:
            import socket, json
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
                s.settimeout(0.8)
                s.connect("/tmp/linux_notch_ipc.sock")
                s.sendall(json.dumps({"action": action_name}).encode("utf-8"))
        except Exception as e:
            print("[CC Preview Error]", e)
    def _on_charge_anim_changed(self):
        ca = self.cfg.setdefault("charge_anim", {})
        ca["enabled"] = bool(self.chk_canim_enabled.isChecked())
        ca["plug_palette"] = self.combo_canim_plug_pal.currentData()
        ca["unplug_palette"] = self.combo_canim_unplug_pal.currentData()
        ca["plug_duration"] = round(self.slider_canim_plug_dur.value() / 10.0, 1)
        self.lbl_canim_plug_dur.setText(f"Durasi Colok: {ca['plug_duration']:.1f} detik")
        ca["unplug_duration"] = round(self.slider_canim_unplug_dur.value() / 10.0, 1)
        self.lbl_canim_unplug_dur.setText(f"Durasi Cabut: {ca['unplug_duration']:.1f} detik")
        cg = int(self.slider_canim_glow.value())
        ca["glow_intensity"] = round(cg / 100.0, 2)
        self.lbl_canim_glow.setText(f"Intensitas Glow: {cg}%")
        ca["show_sweep"] = bool(self.chk_canim_sweep.isChecked())
        ca["show_sparks"] = bool(self.chk_canim_sparks.isChecked())
        self._commit(notify_notch=True, preview_seconds=0.0)

    def _on_charge_sound_changed(self):
        cs = self.cfg.setdefault("charge_sound", {})
        cs["plug_enabled"] = bool(self.chk_csnd_plug_en.isChecked())
        cs["plug_style"] = self.combo_csnd_plug_style.currentData()
        cs["unplug_enabled"] = bool(self.chk_csnd_unplug_en.isChecked())
        cs["unplug_style"] = self.combo_csnd_unplug_style.currentData()
        cv = int(self.slider_csnd_vol.value())
        cs["volume"] = round(cv / 100.0, 2)
        self.lbl_csnd_vol.setText(f"Volume Suara: {cv}%")
        cf = int(self.slider_csnd_fade.value())
        cs["fade_out_ms"] = cf
        self.lbl_csnd_fade.setText(f"Kehalusan Fade-Out: {cf} ms")
        self._commit(notify_notch=True, preview_seconds=0.0)

    def _preview_charge_event(self, action_name: str):
        save_config(self.cfg, notify=False, preview_seconds=0.0)
        try:
            import socket, json
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
                s.settimeout(0.8)
                s.connect("/tmp/linux_notch_ipc.sock")
                s.sendall(json.dumps({"action": action_name}).encode("utf-8"))
        except Exception as e:
            print("[CC Preview Error]", e)
    def _on_vis_changed(self):
        v = self.cfg["visualizer"]
        v["style"] = self.combo_vis_style.currentData()
        spd = self.slider_vis_speed.value() / 10.0
        v["idle_speed"] = spd
        self.lbl_vis_speed.setText(f"Kecepatan Gerakan Idle: {spd:.1f}x")

        bt = self.slider_vis_beat.value()
        v["idle_beat"] = round(bt / 100.0, 2)
        self.lbl_vis_beat.setText(f"Intensitas Denyut (Beat) Idle: {bt}%")
        self._commit(notify_notch=True, preview_seconds=0.0)

    def _on_module_toggled(self, key: str, checked: bool):
        self.cfg["modules"][key] = bool(checked)
        self._commit(notify_notch=True, preview_seconds=0.0)

    def _populate_ai_models(self, provider: str, selected_model: str = ""):
        prov = (provider or "gemini").lower()
        presets = {
            "gemini": [
                ("Gemini 3.1 Pro Preview (Terbaru)", "gemini-3.1-pro-preview"),
                ("Gemini 3 Flash Preview (Terbaru & Cepat)", "gemini-3-flash-preview"),
                ("Gemini 2.5 Pro (Coding & Analisis)", "gemini-2.5-pro"),
                ("Gemini 2.5 Flash (Stabil & Harian)", "gemini-2.5-flash"),
                ("Gemini 2.5 Flash-Lite (Ultra Ringan)", "gemini-2.5-flash-lite"),
                ("Gemini 2.0 Flash", "gemini-2.0-flash"),
            ],
            "openai": [
                ("GPT-5 (Flagship Terbaru)", "gpt-5"),
                ("GPT-5 Mini (Cepat & Hemat)", "gpt-5-mini"),
                ("GPT-5 Nano (Ultra Ringan)", "gpt-5-nano"),
                ("GPT-4.1", "gpt-4.1"),
                ("o4-mini (Reasoning)", "o4-mini"),
                ("o3 (Deep Reasoning)", "o3"),
            ],
            "claude": [
                ("Claude Opus 4.6 (Terbaru & Terkuat)", "claude-opus-4-6"),
                ("Claude Sonnet 4.6 (Terbaru & Seimbang)", "claude-sonnet-4-6"),
                ("Claude Haiku 4.5 (Cepat & Ringan)", "claude-haiku-4-5"),
                ("Claude 3.7 Sonnet", "claude-3-7-sonnet-latest"),
            ],
            "grok": [
                ("Grok 4 (Terbaru)", "grok-4"),
                ("Grok 4 Fast Reasoning", "grok-4-fast-reasoning"),
                ("Grok 3", "grok-3"),
                ("Grok 3 Mini (Cepat)", "grok-3-mini"),
            ],
            "deepseek": [
                ("DeepSeek V3 (deepseek-chat)", "deepseek-chat"),
                ("DeepSeek R1 (deepseek-reasoner)", "deepseek-reasoner"),
            ],
            "ollama": [
                ("Llama 3.2 (llama3.2)", "llama3.2"),
                ("Llama 3 (llama3)", "llama3"),
                ("Qwen 2.5 Coder (qwen2.5-coder)", "qwen2.5-coder"),
                ("DeepSeek R1 Lokal (deepseek-r1)", "deepseek-r1"),
                ("Mistral (mistral)", "mistral"),
                ("Gemma 2 (gemma2)", "gemma2"),
            ],
        }
        key_labels = {
            "gemini": "Gemini API Key (Google AI Studio):",
            "openai": "OpenAI API Key (sk-...):",
            "claude": "Anthropic API Key (sk-ant-...):",
            "grok": "xAI Grok API Key (xai-...):",
            "deepseek": "DeepSeek API Key (sk-...):",
            "ollama": "API Key (Kosongkan untuk Ollama Lokal):",
        }
        if hasattr(self, "lbl_ai_key_title"):
            self.lbl_ai_key_title.setText(key_labels.get(prov, "API Key AI:"))
        if hasattr(self, "edit_ai_key"):
            self.edit_ai_key.setEnabled(prov != "ollama")
            self.edit_ai_key.setPlaceholderText("Tidak perlu API Key" if prov == "ollama" else "Tempel API Key di sini...")

        items = presets.get(prov, presets["gemini"])
        was_blocked = self.combo_ai_model.signalsBlocked()
        self.combo_ai_model.blockSignals(True)
        self.combo_ai_model.clear()
        for label, val in items:
            self.combo_ai_model.addItem(label, val)
        if selected_model:
            idx = self.combo_ai_model.findData(selected_model)
            if idx < 0:
                self.combo_ai_model.addItem(f"{selected_model} (Custom)", selected_model)
                idx = self.combo_ai_model.count() - 1
            self.combo_ai_model.setCurrentIndex(idx)
        self.combo_ai_model.blockSignals(was_blocked)

    def _on_ai_provider_changed(self):
        prov = self.combo_ai_provider.currentData() or "gemini"
        defaults = {
            "gemini": "gemini-2.5-flash",
            "openai": "gpt-5",
            "claude": "claude-sonnet-4-6",
            "grok": "grok-4",
            "deepseek": "deepseek-chat",
            "ollama": "llama3.2",
        }
        self._populate_ai_models(prov, defaults.get(prov, "gemini-2.5-flash"))
        self._on_sys_changed()

    def _on_sys_changed(self):
        self.cfg["ai"]["provider"] = self.combo_ai_provider.currentData()
        self.cfg["ai"]["model"] = self.combo_ai_model.currentData() or "gemini-2.5-flash"
        self.cfg["ai"]["api_key"] = self.edit_ai_key.text().strip()
        self.cfg["wifi_drop"]["device_name"] = self.edit_device_name.text().strip() or "Linux-Notch"
        self._commit(notify_notch=True, preview_seconds=0.0)

    def _toggle_key_visibility(self):
        is_pwd = self.edit_ai_key.echoMode() == QLineEdit.EchoMode.Password
        self.edit_ai_key.setEchoMode(
            QLineEdit.EchoMode.Normal if is_pwd else QLineEdit.EchoMode.Password
        )

    def _toggle_autostart(self, enabled: bool):
        AUTOSTART_DIR.mkdir(parents=True, exist_ok=True)
        if enabled:
            lines = [
                "[Desktop Entry]",
                "Type=Application",
                "Name=Linux Dynamic Notch",
                "Comment=macOS Dynamic Island Overlay for Linux",
                f"Exec=python3 -u {BASE_DIR / 'notch_overlay.py'}",
                f"Path={BASE_DIR}",
                "Terminal=false",
                "X-GNOME-Autostart-enabled=true",
            ]
            AUTOSTART_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
        else:
            AUTOSTART_FILE.unlink(missing_ok=True)

    def _restart_notch(self):
        if sys.platform == "win32":
            subprocess.run(
                ["taskkill", "/F", "/IM", "Snorch.exe"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=0x08000000
            )
            exe_dir = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
            snorch_exe = exe_dir / "Snorch.exe"
            if snorch_exe.exists():
                subprocess.Popen([str(snorch_exe)], cwd=str(exe_dir), creationflags=0x08000000)
            else:
                subprocess.Popen([sys.executable, str(exe_dir / "notch_overlay.py")], cwd=str(exe_dir))
            QTimer.singleShot(1200, self._check_ipc_alive)
            return
        subprocess.run(["pkill", "-9", "-f", "notch_overlay.py"], stderr=subprocess.DEVNULL)
        subprocess.run(["pkill", "-9", "-x", "parec"], stderr=subprocess.DEVNULL)
        subprocess.Popen(
            ["python3", "-u", str(BASE_DIR / "notch_overlay.py")],
            cwd=str(BASE_DIR),
            start_new_session=True,
        )
        QTimer.singleShot(800, self._check_ipc_alive)


def install_menu_shortcut():
    APP_MENU_DIR.mkdir(parents=True, exist_ok=True)
    lines = [
        "[Desktop Entry]",
        "Type=Application",
        "Name=Notch Control Center",
        "Comment=Atur Tampilan & Visualizer Linux Dynamic Notch",
        f"Exec=python3 {BASE_DIR / 'control_center.py'}",
        f"Path={BASE_DIR}",
        "Icon=preferences-desktop-display",
        "Terminal=false",
        "Categories=Settings;DesktopSettings;",
    ]
    APP_MENU_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    _ensure_single_instance()
    install_menu_shortcut()
    os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "1")
    try:
        QApplication.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
        )
    except Exception:
        pass
    app = QApplication(sys.argv)
    if"Fusion"in QStyleFactory.keys():
        app.setStyle("Fusion")
    dark_pal = QPalette()
    dark_pal.setColor(QPalette.ColorRole.Window, QColor("#09070C"))
    dark_pal.setColor(QPalette.ColorRole.WindowText, QColor("#F4F4F5"))
    dark_pal.setColor(QPalette.ColorRole.Base, QColor("#130F19"))
    dark_pal.setColor(QPalette.ColorRole.AlternateBase, QColor("#181822"))
    dark_pal.setColor(QPalette.ColorRole.ToolTipBase, QColor("#14141C"))
    dark_pal.setColor(QPalette.ColorRole.ToolTipText, QColor("#F4F4F5"))
    dark_pal.setColor(QPalette.ColorRole.Text, QColor("#F4F4F5"))
    dark_pal.setColor(QPalette.ColorRole.Button, QColor("#181822"))
    dark_pal.setColor(QPalette.ColorRole.ButtonText, QColor("#F4F4F5"))
    dark_pal.setColor(QPalette.ColorRole.Highlight, QColor("#FF4D8D"))
    dark_pal.setColor(QPalette.ColorRole.HighlightedText, QColor("#FFFFFF"))
    app.setPalette(dark_pal)

    inter_ttf = Path.home() / ".local" / "share" / "fonts" / "Inter.ttf"
    if inter_ttf.exists():
        QFontDatabase.addApplicationFont(str(inter_ttf))
    f = QFont("SF Pro Display")
    f.setHintingPreference(QFont.HintingPreference.PreferFullHinting)
    f.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    app.setFont(f)

    win = NotchControlCenter()
    avail = app.primaryScreen().availableGeometry()
    win.move(
        avail.x() + (avail.width() - win.width()) // 2,
        max(avail.y() + 12, avail.y() + (avail.height() - win.height()) // 2),
    )
    win.show()
    sys.exit(app.exec())

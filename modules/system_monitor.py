import ctypes
import ctypes.wintypes
import subprocess
import psutil
from datetime import datetime
from PyQt6.QtCore import QObject, QTimer, pyqtSignal
from PyQt6.QtWidgets import QApplication

try:
    from comtypes import CLSCTX_ALL
    from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
    HAS_PYCAW = True
except Exception:
    HAS_PYCAW = False


class SystemMonitor(QObject):
    status_updated = pyqtSignal(dict)
    clipboard_updated = pyqtSignal(list)
    fullscreen_changed = pyqtSignal(bool)
    maximized_changed = pyqtSignal(bool)

    def __init__(self):
        super().__init__()
        self.clip_history = []
        self._last_clip = ""
        self._is_fullscreen = False
        self._is_maximized = False
        self._vol_iface = None

        if HAS_PYCAW:
            try:
                devices = AudioUtilities.GetSpeakers()
                interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
                self._vol_iface = ctypes.cast(interface, ctypes.POINTER(IAudioEndpointVolume))
            except Exception:
                self._vol_iface = None

        self.clipboard = QApplication.clipboard()
        self.clipboard.dataChanged.connect(self._on_clipboard_change)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll_system)
        self.timer.start(1000)

    def _on_clipboard_change(self):
        text = self.clipboard.text().strip()
        if text and text != self._last_clip:
            self._last_clip = text
            if text in self.clip_history:
                self.clip_history.remove(text)
            self.clip_history.insert(0, text)
            self.clip_history = self.clip_history[:5]
            self.clipboard_updated.emit(self.clip_history)

    def _check_mic_active(self) -> bool:
        return False

    def _get_wifi_ssid(self) -> str:
        try:
            out = subprocess.check_output(
                ["netsh", "wlan", "show", "interfaces"],
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=0.8,
                creationflags=0x08000000,
            )
            for line in out.splitlines():
                if "SSID" in line and "BSSID" not in line and ":" in line:
                    ssid = line.split(":", 1)[1].strip()
                    if ssid:
                        return ssid
            return "Offline"
        except Exception:
            return "Wi-Fi"

    def _get_volume(self) -> int:
        if self._vol_iface:
            try:
                return int(round(self._vol_iface.GetMasterVolumeLevelScalar() * 100))
            except Exception:
                pass
        return 50

    def set_volume(self, percent: int):
        if self._vol_iface:
            try:
                val = max(0.0, min(1.0, float(percent) / 100.0))
                self._vol_iface.SetMasterVolumeLevelScalar(val, None)
            except Exception:
                pass

    def _check_window_states_win32(self) -> tuple[bool, bool]:
        try:
            user32 = ctypes.windll.user32
            hwnd = user32.GetForegroundWindow()
            if not hwnd:
                return False, False
            is_max = bool(user32.IsZoomed(hwnd))
            rect = ctypes.wintypes.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(rect))
            sw = user32.GetSystemMetrics(0)
            sh = user32.GetSystemMetrics(1)
            is_fs = (rect.left <= 0 and rect.top <= 0 and rect.right >= sw and rect.bottom >= sh)
            return is_fs, is_max
        except Exception:
            return False, False

    def poll_system(self):
        batt = psutil.sensors_battery()
        percent = int(batt.percent) if batt else 100
        plugged = bool(batt.power_plugged) if batt else True
        now = datetime.now()

        self.status_updated.emit({
            "time_str": now.strftime("%H:%M"),
            "date_str": now.strftime("%A, %d %b %Y"),
            "battery_percent": percent,
            "charging": plugged,
            "mic_active": self._check_mic_active(),
            "wifi_ssid": self._get_wifi_ssid(),
            "volume": self._get_volume(),
        })

        fs, is_max = self._check_window_states_win32()
        if fs != self._is_fullscreen:
            self._is_fullscreen = fs
            self.fullscreen_changed.emit(fs)
        if is_max != self._is_maximized:
            self._is_maximized = is_max
            self.maximized_changed.emit(is_max)

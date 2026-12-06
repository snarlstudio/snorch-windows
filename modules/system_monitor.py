import ctypes
import subprocess
import psutil
from PyQt6.QtCore import QObject, QTimer, pyqtSignal

try:
    from comtypes import CLSCTX_ALL
    from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
    HAS_PYCAW = True
except Exception:
    HAS_PYCAW = False


class SystemMonitor(QObject):
    """Adapter Windows untuk volume, baterai, Wi-Fi SSID, dan deteksi fullscreen."""
    state_updated = pyqtSignal(dict)

    def __init__(self):
        super().__init__()
        self._vol_iface = None
        if HAS_PYCAW:
            try:
                devices = AudioUtilities.GetSpeakers()
                interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
                self._vol_iface = ctypes.cast(interface, ctypes.POINTER(IAudioEndpointVolume))
            except Exception:
                self._vol_iface = None

        self._timer = QTimer(self)
        self._timer.timeout.connect(self.poll)
        self._timer.start(1500)

    def get_volume(self) -> int:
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
        except Exception:
            pass
        return "Offline"

    def _is_foreground_fullscreen(self) -> bool:
        try:
            user32 = ctypes.windll.user32
            hwnd = user32.GetForegroundWindow()
            if not hwnd:
                return False
            rect = ctypes.wintypes.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(rect))
            sw = user32.GetSystemMetrics(0)
            sh = user32.GetSystemMetrics(1)
            return (rect.left <= 0 and rect.top <= 0 and rect.right >= sw and rect.bottom >= sh)
        except Exception:
            return False

    def poll(self):
        bat = psutil.sensors_battery()
        pct = int(bat.percent) if bat else 100
        plugged = bool(bat.power_plugged) if bat else True
        self.state_updated.emit({
            "volume": self.get_volume(),
            "battery": pct,
            "charging": plugged,
            "wifi_ssid": self._get_wifi_ssid(),
            "mic_active": False,
            "cam_active": False,
            "fullscreen": self._is_foreground_fullscreen(),
        })

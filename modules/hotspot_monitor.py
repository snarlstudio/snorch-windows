import socket
import struct


class HotspotDataMonitor:
    """Deteksi koneksi tethering/hotspot HP & hitung pemakaian data sesi dari /proc/net/dev."""

    KEYWORDS = ("poco", "xiaomi", "redmi", "android", "iphone", "galaxy", "realme", "oppo", "vivo", "hotspot", "tether")

    def __init__(self, alert_mb: float = 500.0):
        self.alert_mb = float(alert_mb)
        self._active_ssid = ""
        self._base_bytes = None
        self._alert_sent = False

    def _default_wifi_iface_and_gw(self):
        iface, gw_ip = "", ""
        try:
            with open("/proc/net/route", "r", encoding="utf-8") as f:
                next(f, None)
                for line in f:
                    parts = line.strip().split()
                    if len(parts) >= 8 and parts[1] == "00000000":
                        iface = parts[0]
                        gw_ip = socket.inet_ntoa(struct.pack("<L", int(parts[2], 16)))
                        break
        except Exception:
            pass
        return iface, gw_ip

    def _read_iface_bytes(self, iface: str) -> int:
        if not iface:
            return 0
        try:
            with open("/proc/net/dev", "r", encoding="utf-8") as f:
                for line in f:
                    if ":" not in line:
                        continue
                    name, rest = line.split(":", 1)
                    if name.strip() == iface:
                        cols = rest.split()
                        # rx_bytes = cols[0], tx_bytes = cols[8]
                        return int(cols[0]) + int(cols[8])
        except Exception:
            pass
        return 0

    def is_hotspot(self, ssid: str, gw_ip: str) -> bool:
        s = (ssid or "").strip().lower()
        if not s or s in ("terputus", "offline", "disconnected", "tidak terhubung", "wi-fi"):
            return False
        if any(k in s for k in self.KEYWORDS):
            return True
        # Subnet umum tethering Android (192.168.43.x), Windows/Android USB-WiFi (192.168.137.x), iOS (172.20.10.x)
        if gw_ip.startswith(("192.168.43.", "192.168.137.", "172.20.10.")):
            return True
        return False

    def update(self, ssid: str) -> dict:
        iface, gw_ip = self._default_wifi_iface_and_gw()
        if not self.is_hotspot(ssid, gw_ip):
            self._active_ssid = ""
            self._base_bytes = None
            self._alert_sent = False
            return {"is_hotspot": False, "mb": 0.0, "text": "", "trigger_alert": False}

        total_now = self._read_iface_bytes(iface)
        if self._active_ssid != ssid or self._base_bytes is None or total_now < self._base_bytes:
            self._active_ssid = ssid
            self._base_bytes = total_now
            self._alert_sent = False

        used_mb = max(0.0, (total_now - self._base_bytes) / (1024.0 * 1024.0))
        if used_mb >= 1024.0:
            fmt = f"{used_mb / 1024.0:.2f} GB"
        else:
            fmt = f"{used_mb:.1f} MB"

        trigger_alert = False
        if used_mb >= self.alert_mb and not self._alert_sent:
            self._alert_sent = True
            trigger_alert = True

        return {
            "is_hotspot": True,
            "mb": used_mb,
            "text": fmt,
            "trigger_alert": trigger_alert,
        }

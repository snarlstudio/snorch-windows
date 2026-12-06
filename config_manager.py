import copy
import json
import os
import socket
import sys
import threading
from pathlib import Path
from PyQt6.QtCore import QObject, pyqtSignal

IS_WINDOWS = (sys.platform == "win32")
if IS_WINDOWS:
    _appdata = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    BASE_DIR = Path(_appdata) / "Snorch"
    BASE_DIR.mkdir(parents=True, exist_ok=True)
else:
    BASE_DIR = Path(__file__).resolve().parent

CONFIG_FILE = BASE_DIR / "config.json"
LEGACY_CONFIG_FILE = Path.home() / ".config" / "linux-notch" / "config.json"
SOCKET_PATH = "/tmp/linux_notch_ipc.sock"
IPC_TCP_PORT = 47621

DEFAULT_CONFIG = {
    "theme": {
        "preset": "Strawberry Milkshake",
        "bg_color": "#050507",
        "accent_color": "#FF4D8D",
        "secondary_color": "#A855F7",
        "text_color": "#FFFFFF",
        "opacity": 0.96,
        "idle_width": 205,
        "idle_height": 34,
        "offset_x": 0,
        "offset_y": 0,
        "spring_speed": 260,
        "bezel_mode": "adaptive",
    },
    "cc_theme": {
        "preset": "Cotton Candy",
        "accent_color": "#FF4D8D",
        "secondary_color": "#A855F7",
        "window_bg": "#08080C",
        "card_bg": "#121219",
    },
    "mascot": {
        "character": "cat",
        "accessory": "auto",
        "position": "right",
        "size": 1.0,
        "roam_enabled": True,
        "roam_speed": 1.0,
        "greet_enabled": True,
        "sound_enabled": True,
        "greet_interval_min": 3,
        "user_nickname": "Snarl",
        "custom_greetings": [
            "Selamat {waktu}, {name}! Aku udah standby jagain layar kamu 🛡️✨",
            "Psst {name}... pundaknya jangan tegang gitu dong, lemesin dikit~ 🐱",
            "Woi {name}, minum air putih dulu biar otaknya ga nge-lag! 💧",
            "Meow~ {name} keliatan serius banget, lagi ngerjain apa tuh? 👀",
            "Kalau error mulu, elus kepalaku dulu {name}, ntar langsung kelar! 🍀",
            "Halo {name}! Aku baru aja patroli dari ujung kiri ke kanan, aman jaya! 🫡",
            "Jangan lupa kedip {name}, kasian matanya mantengin layar terus 👁️✨",
            "Semangat {name}! Sedikit lagi kelar kok (kayaknya hehe) 💪😸",
            "Nyanyi bareng yuk {name}~ tinggal puter lagu, kupingku langsung joget! 🎵",
            "Ada yang butuh bantuan? Klik aku atau buka tab AI ya {name}~ 🤖💖",
            "Mode gemoy aktif! Hari ini {name} keren banget, lanjutkan! 🌟",
            "Hati-hati ngantuk {name}, mau ku-miao-in biar melek lagi? 🐾"
        ],
    },
    "visualizer": {
        "style": "halo",
        "idle_speed": 1.0,
        "idle_beat": 0.35,
    },
    "modules": {
        "media_player": True,
        "wifi_drop": True,
        "ai_assistant": True,
        "pomodoro": True,
        "clipboard_history": True,
        "privacy_guard": True,
        "cursor_magnet": True,
        "snorch_pet_interactive": True,
        "auto_hide_fullscreen": True,
    },
    "wifi_drop": {
        "device_name": "Linux-Notch",
        "port": 53318,
        "auto_send_primary": False,
        "primary_device_ip": "",
        "download_dir": str(Path.home() / "Downloads" / "NotchDrop"),
    },
    "ai": {
        "provider": "gemini",
        "api_key": "",
        "model": "gemini-2.5-flash",
        "ollama_url": "http://localhost:11434/api/generate",
        "system_prompt": (
            "Kamu adalah asisten kilat di dalam Notch layar Linux. "
            "Jawab singkat, padat, langsung ke inti, dan berikan perintah terminal Linux jika diminta."
        ),
    },
}


def _deep_merge(base: dict, override: dict) -> dict:
    result = copy.deepcopy(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(result.get(k), dict):
            result[k] = _deep_merge(result[k], v)
        else:
            result[k] = v
    return result


def load_config() -> dict:
    merged = copy.deepcopy(DEFAULT_CONFIG)
    if not CONFIG_FILE.exists() and LEGACY_CONFIG_FILE.exists():
        try:
            with open(LEGACY_CONFIG_FILE, "r", encoding="utf-8") as f:
                merged = _deep_merge(merged, json.load(f))
            save_config(merged, notify=False)
            LEGACY_CONFIG_FILE.unlink(missing_ok=True)
            return merged
        except Exception:
            pass

    if not CONFIG_FILE.exists():
        save_config(merged, notify=False)
        return merged

    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            merged = _deep_merge(merged, data)
    except Exception:
        pass
    return merged


def save_config(cfg: dict, notify: bool = True, preview_seconds: float = 2.5) -> bool:
    merged = _deep_merge(DEFAULT_CONFIG, cfg)
    tmp_path = CONFIG_FILE.with_suffix(".json.tmp")
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(merged, f, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp_path, CONFIG_FILE)
    if notify:
        return send_ipc_command({"action": "reload_config", "preview_seconds": preview_seconds})
    return True


def send_ipc_command(payload: dict) -> bool:
    if not IS_WINDOWS and not os.path.exists(SOCKET_PATH):
        return False
    try:
        sock_family = socket.AF_INET if IS_WINDOWS else socket.AF_UNIX
        with socket.socket(sock_family, socket.SOCK_STREAM) as client:
            client.settimeout(0.5)
            if IS_WINDOWS:
                client.connect(("127.0.0.1", IPC_TCP_PORT))
            else:
                client.connect(SOCKET_PATH)
            client.sendall(json.dumps(payload).encode("utf-8"))
        return True
    except Exception:
        return False


class IPCServer(QObject):
    command_received = pyqtSignal(dict)

    def __init__(self):
        super().__init__()
        self._running = False

    def start(self):
        self._running = True
        if not IS_WINDOWS and os.path.exists(SOCKET_PATH):
            try:
                os.unlink(SOCKET_PATH)
            except Exception:
                pass
        thread = threading.Thread(target=self._listen, daemon=True)
        thread.start()

    def _listen(self):
        sock_family = socket.AF_INET if IS_WINDOWS else socket.AF_UNIX
        with socket.socket(sock_family, socket.SOCK_STREAM) as server:
            if IS_WINDOWS:
                server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                server.bind(("127.0.0.1", IPC_TCP_PORT))
            else:
                server.bind(SOCKET_PATH)
            server.listen(5)
            while self._running:
                try:
                    conn, _ = server.accept()
                    with conn:
                        data = conn.recv(4096)
                        if data:
                            msg = json.loads(data.decode("utf-8"))
                            self.command_received.emit(msg)
                except Exception:
                    pass

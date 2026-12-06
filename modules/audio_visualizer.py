import collections
import math
import struct
import subprocess
import sys
import threading
from PyQt6.QtCore import QObject, pyqtSignal


class AudioVisualizer(QObject):
    """Menyadap audio sistem dengan latensi rendah (WASAPI Loopback di Windows / PulseAudio di Linux)."""
    energy_updated = pyqtSignal(float, float, float, bool)

    def __init__(self):
        super().__init__()
        self._running = False
        self._thread = None
        self._proc = None
        self._smooth_energy = 0.0
        self._beat_kick = 0.0
        self._treble_shimmer = 0.0
        self._prev_sample = 0.0
        self._history = collections.deque(maxlen=80)

    def set_enabled(self, enabled: bool):
        if enabled and not self._running:
            self.start()
        elif not enabled and self._running:
            self.stop()
            self.energy_updated.emit(0.0, 0.0, 0.0, False)

    def start(self):
        if self._running:
            return
        self._running = True
        target = self._capture_windows if sys.platform == "win32" else self._capture_linux
        self._thread = threading.Thread(target=target, daemon=True)
        self._thread.start()

    def stop(self):
        self._running = False
        if self._proc:
            try:
                self._proc.terminate()
            except Exception:
                pass
            self._proc = None

    def _process_pcm(self, raw_bytes: bytes, channels: int = 1):
        count = len(raw_bytes) // 2
        if count <= 0:
            return
        samples = struct.unpack(f"<{count}h", raw_bytes[:count * 2])
        if channels > 1:
            samples = samples[::channels]
        n = len(samples)
        if n == 0:
            return

        sq_sum = 0.0
        diff_sum = 0.0
        prev = self._prev_sample
        for s in samples:
            norm = s / 32768.0
            sq_sum += norm * norm
            diff_sum += abs(norm - prev)
            prev = norm
        self._prev_sample = prev

        rms = math.sqrt(sq_sum / n)
        hf = min(1.0, (diff_sum / n) * 4.5)
        self._history.append(rms)
        peak_ref = max(max(self._history), 0.025)
        norm_e = min(1.0, (rms / peak_ref) * 0.92)

        if norm_e < 0.015:
            self._smooth_energy *= 0.82
            self._beat_kick *= 0.75
            self._treble_shimmer *= 0.78
            self.energy_updated.emit(self._smooth_energy, self._beat_kick, self._treble_shimmer, self._smooth_energy > 0.02)
            return

        delta = max(0.0, norm_e - self._smooth_energy)
        self._smooth_energy = self._smooth_energy * 0.58 + norm_e * 0.42
        self._beat_kick = max(self._beat_kick * 0.76, min(1.0, delta * 2.8))
        self._treble_shimmer = self._treble_shimmer * 0.65 + hf * 0.35
        self.energy_updated.emit(self._smooth_energy, self._beat_kick, self._treble_shimmer, True)

    def _capture_windows(self):
        try:
            import pyaudiowpatch as pyaudio
        except Exception:
            return
        p = pyaudio.PyAudio()
        stream = None
        try:
            wasapi_info = p.get_host_api_info_by_type(pyaudio.paWASAPI)
            default_speakers = p.get_device_info_by_index(wasapi_info["defaultOutputDevice"])
            if not default_speakers.get("isLoopbackDevice", False):
                for loopback in p.get_loopback_device_info_generator():
                    if default_speakers["name"] in loopback["name"]:
                        default_speakers = loopback
                        break
            rate = int(default_speakers.get("defaultSampleRate", 48000))
            ch = int(default_speakers.get("maxInputChannels", 2))
            chunk = max(256, int(rate * 0.02))
            stream = p.open(
                format=pyaudio.paInt16,
                channels=ch,
                rate=rate,
                frames_per_buffer=chunk,
                input=True,
                input_device_index=default_speakers["index"],
            )
            while self._running:
                data = stream.read(chunk, exception_on_overflow=False)
                self._process_pcm(data, channels=ch)
        except Exception:
            pass
        finally:
            if stream:
                try:
                    stream.stop_stream()
                    stream.close()
                except Exception:
                    pass
            p.terminate()

    def _capture_linux(self):
        try:
            src = subprocess.check_output(
                ["pactl", "get-default-sink"], stderr=subprocess.DEVNULL, text=True
            ).strip() + ".monitor"
            self._proc = subprocess.Popen(
                ["parec", "--format=s16le", "--rate=16000", "--channels=1", "--latency-msec=20", "-d", src],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
            while self._running and self._proc and self._proc.stdout:
                chunk = self._proc.stdout.read(640)
                if not chunk:
                    break
                self._process_pcm(chunk, channels=1)
        except Exception:
            pass

import re
import json
import time
import threading
import urllib.request
import urllib.parse
import subprocess
from PyQt6.QtCore import Qt, QTimer, QThread, pyqtSignal, QPropertyAnimation, QEasingCurve, pyqtProperty, QRectF
from PyQt6.QtGui import QPainter, QColor, QFont, QPen, QPolygonF
from PyQt6.QtCore import QPointF
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton


def _query_exact_player_position() -> float:
    import sys
    if sys.platform == "win32":
        try:
            import asyncio
            from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as MediaManager
            async def _get_pos():
                mgr = await MediaManager.request_async()
                s = mgr.get_current_session()
                if not s:
                    return -1.0
                tl = s.get_timeline_properties()
                return float(tl.position.total_seconds()) if tl and tl.position else -1.0
            loop = asyncio.new_event_loop()
            res = loop.run_until_complete(_get_pos())
            loop.close()
            return res
        except Exception:
            return -1.0

    try:
        names_out = subprocess.check_output(
            [
                "dbus-send", "--session", "--dest=org.freedesktop.DBus",
                "--type=method_call", "--print-reply",
                "/org/freedesktop/DBus", "org.freedesktop.DBus.ListNames",
            ],
            stderr=subprocess.DEVNULL, text=True, timeout=0.4,
        )
        players = re.findall(r'"(org\.mpris\.MediaPlayer2\.[^"]+)"', names_out)
    except Exception:
        return -1.0

    fallback_pos = -1.0
    for dest in players:
        try:
            st_out = subprocess.check_output(
                [
                    "dbus-send", "--session", f"--dest={dest}",
                    "--type=method_call", "--print-reply",
                    "/org/mpris/MediaPlayer2", "org.freedesktop.DBus.Properties.Get",
                    "string:org.mpris.MediaPlayer2.Player", "string:PlaybackStatus",
                ],
                stderr=subprocess.DEVNULL, text=True, timeout=0.35,
            )
            m_st = re.search(r'string\s+"([^"]+)"', st_out)
            status = m_st.group(1).strip().lower() if m_st else ""

            pos_out = subprocess.check_output(
                [
                    "dbus-send", "--session", f"--dest={dest}",
                    "--type=method_call", "--print-reply",
                    "/org/mpris/MediaPlayer2", "org.freedesktop.DBus.Properties.Get",
                    "string:org.mpris.MediaPlayer2.Player", "string:Position",
                ],
                stderr=subprocess.DEVNULL, text=True, timeout=0.35,
            )
            m_pos = re.search(r'int64\s+(-?\d+)', pos_out)
            if not m_pos:
                continue
            sec = int(m_pos.group(1)) / 1_000_000.0
            if sec < 0:
                continue
            if status == "playing":
                return sec
            if fallback_pos < 0:
                fallback_pos = sec
        except Exception:
            continue

    return fallback_pos


class _LyricsFetchWorker(QThread):
    loaded = pyqtSignal(str, list, str)  # track_key, [(sec, text), ...], fallback_text

    def __init__(self, track_key: str, title: str, artist: str, parent=None):
        super().__init__(parent)
        self.track_key = track_key
        self.title = title
        self.artist = artist

    def _clean_title(self, raw: str) -> str:
        t = re.sub(r"[\(\[\{].*?[\)\]\}]", "", raw)
        t = re.sub(r"\b(feat\.|ft\.|with)\b.*", "", t, flags=re.IGNORECASE)
        t = re.sub(r"[^\w\s'\-]", " ", t)
        return " ".join(t.split()).strip()

    def _parse_lrc(self, lrc_text: str):
        lines = []
        pattern = re.compile(r"\[(\d+):(\d+(?:\.\d+)?)\](.*)")
        for raw_ln in lrc_text.splitlines():
            m = pattern.match(raw_ln.strip())
            if not m:
                continue
            mins = int(m.group(1))
            secs = float(m.group(2))
            lyric = m.group(3).strip()
            if not lyric:
                lyric = "♪ • • • ♪"
            lines.append((mins * 60.0 + secs, lyric))
        lines.sort(key=lambda x: x[0])
        return lines

    def run(self):
        clean_t = self._clean_title(self.title)
        clean_a = self.artist.split(",")[0].strip() if self.artist else ""
        if not clean_t or clean_t.lower() == "tidak ada musik diputar":
            self.loaded.emit(self.track_key, [], "Putar lagu di Spotify, YouTube, atau pemutar musik")
            return

        queries = []
        if clean_a and "pemutar musik" not in clean_a.lower():
            queries.append(f"https://lrclib.net/api/search?track_name={urllib.parse.quote(clean_t)}&artist_name={urllib.parse.quote(clean_a)}")
        queries.append(f"https://lrclib.net/api/search?q={urllib.parse.quote(f'{clean_t} {clean_a}'.strip())}")

        for url in queries:
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "SnorchNotch/1.0"})
                with urllib.request.urlopen(req, timeout=4.5) as resp:
                    items = json.loads(resp.read().decode("utf-8"))
                if not items:
                    continue
                for it in items:
                    synced = it.get("syncedLyrics") or ""
                    if synced.strip():
                        parsed = self._parse_lrc(synced)
                        if parsed:
                            self.loaded.emit(self.track_key, parsed, "")
                            return
                for it in items:
                    plain = (it.get("plainLyrics") or "").strip()
                    if plain:
                        plain_lines = [(i * 4.0, ln.strip()) for i, ln in enumerate(plain.splitlines()) if ln.strip()]
                        self.loaded.emit(self.track_key, plain_lines, "plain")
                        return
            except Exception:
                continue

        self.loaded.emit(self.track_key, [], "Lirik tidak ditemukan untuk lagu ini")


class _SmoothLyricsCanvas(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._prev_text = ""
        self._curr_text = "Putar musik untuk menampilkan lirik"
        self._next_text = ""
        self._old_curr_text = ""
        self._progress = 1.0

        self._anim = QPropertyAnimation(self, b"slideProgress", self)
        self._anim.setDuration(230)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    @pyqtProperty(float)
    def slideProgress(self):
        return self._progress

    @slideProgress.setter
    def slideProgress(self, val):
        self._progress = float(val)
        self.update()

    def set_lines(self, prev_t: str, curr_t: str, next_t: str, animate: bool = True):
        if prev_t == self._prev_text and curr_t == self._curr_text and next_t == self._next_text:
            return
        self._old_curr_text = self._curr_text
        self._prev_text = prev_t
        self._curr_text = curr_t
        self._next_text = next_t

        self._anim.stop()
        if animate and self._old_curr_text and self._old_curr_text != curr_t:
            self._progress = 0.0
            self._anim.setStartValue(0.0)
            self._anim.setEndValue(1.0)
            self._anim.start()
        else:
            self._progress = 1.0
            self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        w = float(self.width())
        h = float(self.height())
        t = max(0.0, min(1.0, self._progress))
        slide_offset = (1.0 - t) * 10.0

        # 1. Baris sebelumnya (1 baris ringkas di atas agar tidak tabrakan)
        if self._prev_text:
            f_prev = QFont("Sans Serif", 8)
            p.setFont(f_prev)
            alpha_prev = int(95 * (0.4 + 0.6 * t))
            p.setPen(QColor(228, 228, 235, alpha_prev))
            prev_elided = p.fontMetrics().elidedText(self._prev_text, Qt.TextElideMode.ElideRight, int(w - 16))
            p.drawText(
                QRectF(8.0, 0.0 + slide_offset * 0.4, w - 16.0, h * 0.24),
                Qt.AlignmentFlag.AlignCenter,
                prev_elided,
            )

        # 2. Baris lama yang baru lewat (cross-fade keluar)
        if t < 0.98 and self._old_curr_text:
            f_old = QFont("Sans Serif", 10)
            f_old.setBold(True)
            p.setFont(f_old)
            p.setPen(QColor(255, 255, 255, int(190 * (1.0 - t))))
            p.drawText(
                QRectF(6.0, h * 0.23 - (t * 10.0), w - 12.0, h * 0.50),
                Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                self._old_curr_text,
            )

        # 3. Baris aktif sekarang (tengah lega, bisa 2 baris rapi tanpa kepotong)
        if self._curr_text:
            f_curr = QFont("Sans Serif", 10)
            f_curr.setBold(True)
            p.setFont(f_curr)
            p.setPen(QColor(255, 255, 255, int(130 + 125 * t)))
            p.drawText(
                QRectF(6.0, h * 0.23 + slide_offset * 0.7, w - 12.0, h * 0.50),
                Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                self._curr_text,
            )

        # 4. Baris berikutnya (1 baris ringkas di bawah agar tidak terpotong)
        if self._next_text:
            f_next = QFont("Sans Serif", 8)
            p.setFont(f_next)
            alpha_next = int(135 * (0.5 + 0.5 * t))
            p.setPen(QColor(220, 220, 230, alpha_next))
            next_elided = p.fontMetrics().elidedText(self._next_text, Qt.TextElideMode.ElideRight, int(w - 16))
            p.drawText(
                QRectF(8.0, h * 0.74 + slide_offset * 0.5, w - 16.0, h * 0.24),
                Qt.AlignmentFlag.AlignCenter,
                next_elided,
            )


class _MinimalPillMediaBtn(QWidget):
    clicked = pyqtSignal()

    def __init__(self, kind: str, parent=None):
        super().__init__(parent)
        self._kind = kind  # "prev", "play", "next"
        self._playing = False
        self._hovered = False
        self._pressed = False
        # Proporsi pill sempurna: lebar 26px (atau 30px untuk play), tinggi 18px -> radius 9px
        self.setFixedSize(30 if kind == "play" else 24, 18)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def set_playing(self, playing: bool):
        if self._playing != bool(playing):
            self._playing = bool(playing)
        if hasattr(self, 'btn_play'):
            self.btn_play.set_playing(self._playing)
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
        if event.button() == Qt.MouseButton.LeftButton:
            self._pressed = True
            self.update()
            event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            was_pressed = self._pressed
            self._pressed = False
            self.update()
            if was_pressed and self.rect().contains(event.pos()):
                self.clicked.emit()
            event.accept()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        r = QRectF(0.6, 0.6, self.width() - 1.2, self.height() - 1.2)
        rad = r.height() / 2.0  # Pill sempurna (semicircle ends)

        if self._pressed:
            bg = QColor(255, 77, 141, 95)
            border = QColor(255, 77, 141, 180)
        elif self._hovered:
            bg = QColor(255, 255, 255, 42)
            border = QColor(255, 255, 255, 95)
        else:
            bg = QColor(255, 255, 255, 20)
            border = QColor(255, 255, 255, 48)

        p.setPen(QPen(border, 1.0))
        p.setBrush(bg)
        p.drawRoundedRect(r, rad, rad)

        # Ikon vektor minimalis monokrom putih bersih
        cx = self.width() / 2.0
        cy = self.height() / 2.0
        icon_col = QColor(255, 255, 255, 240 if self._hovered else 205)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(icon_col)

        if self._kind == "prev":
            # Garis vertikal kiri + segitiga menghadap kiri
            p.drawRoundedRect(QRectF(cx - 4.2, cy - 3.3, 1.4, 6.6), 0.7, 0.7)
            tri = QPolygonF([
                QPointF(cx - 1.8, cy),
                QPointF(cx + 3.6, cy - 3.3),
                QPointF(cx + 3.6, cy + 3.3),
            ])
            p.drawPolygon(tri)
        elif self._kind == "next":
            # Segitiga menghadap kanan + garis vertikal kanan
            tri = QPolygonF([
                QPointF(cx - 3.6, cy - 3.3),
                QPointF(cx + 1.8, cy),
                QPointF(cx - 3.6, cy + 3.3),
            ])
            p.drawPolygon(tri)
            p.drawRoundedRect(QRectF(cx + 2.8, cy - 3.3, 1.4, 6.6), 0.7, 0.7)
        else:
            if self._playing:
                # Dua batang Pause minimalis
                p.drawRoundedRect(QRectF(cx - 3.0, cy - 3.4, 2.0, 6.8), 0.9, 0.9)
                p.drawRoundedRect(QRectF(cx + 1.0, cy - 3.4, 2.0, 6.8), 0.9, 0.9)
            else:
                # Segitiga Play minimalis
                tri = QPolygonF([
                    QPointF(cx - 2.6, cy - 3.6),
                    QPointF(cx + 3.6, cy),
                    QPointF(cx - 2.6, cy + 3.6),
                ])
                p.drawPolygon(tri)


class LiveLyricsWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._cache = {}
        self._current_key = ""
        self._synced_lines = []
        self._is_plain = False
        self._worker = None
        self._playing = False
        self._base_title = "♪ Lirik Lagu"

        self._lock = threading.Lock()
        self._anchor_pos = 0.0
        self._anchor_mono = time.monotonic()
        self._force_sync_now = threading.Event()
        self._polling_active = True

        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 0, 4, 0)
        lay.setSpacing(1)

        # Header kompak: Judul + Waktu di kiri, kontrol mini ⏮ ⏯ ⏭ di kanan
        top_row = QHBoxLayout()
        top_row.setContentsMargins(4, 0, 4, 0)
        top_row.setSpacing(4)

        self.lbl_header = QLabel("♪ Lirik Lagu")
        self.lbl_header.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.lbl_header.setStyleSheet("color: #A1A1AA; font-size: 9px; font-weight: 600; background: transparent;")

        self.btn_prev = _MinimalPillMediaBtn("prev", self)
        self.btn_play = _MinimalPillMediaBtn("play", self)
        self.btn_next = _MinimalPillMediaBtn("next", self)

        top_row.addWidget(self.lbl_header, 1)
        top_row.addWidget(self.btn_prev)
        top_row.addWidget(self.btn_play)
        top_row.addWidget(self.btn_next)

        self.canvas = _SmoothLyricsCanvas(self)

        lay.addLayout(top_row)
        lay.addWidget(self.canvas, 1)

        self._poll_thread = threading.Thread(target=self._bg_position_loop, daemon=True)
        self._poll_thread.start()

        self._sync_timer = QTimer(self)
        self._sync_timer.setInterval(33)
        self._sync_timer.timeout.connect(self._tick_sync)
        self._sync_timer.start()

    def _bg_position_loop(self):
        while self._polling_active:
            if self._current_key:
                sec = _query_exact_player_position()
                if sec >= 0.0:
                    with self._lock:
                        est = self._anchor_pos + (time.monotonic() - self._anchor_mono if self._playing else 0.0)
                        if abs(sec - est) > 0.25:
                            self._anchor_pos = sec
                            self._anchor_mono = time.monotonic()
            self._force_sync_now.wait(0.45)
            self._force_sync_now.clear()

    def update_track(self, title: str, artist: str, playing: bool):
        title = (title or "").strip()
        artist = (artist or "").strip()
        was_playing = self._playing

        with self._lock:
            if was_playing and not playing:
                self._anchor_pos += time.monotonic() - self._anchor_mono
            elif not was_playing and playing:
                self._anchor_mono = time.monotonic()
            self._playing = bool(playing)
        if hasattr(self, 'btn_play'):
            self.btn_play.set_playing(self._playing)

        key = f"{title}::{artist}"

        if not title or title.lower() == "tidak ada musik diputar":
            self._current_key = ""
            self._synced_lines = []
            self._base_title = "♪ Lirik Lagu"
            self.lbl_header.setText(self._base_title)
            self.canvas.set_lines("", "Tidak ada musik diputar", "", animate=False)
            return

        short_info = f"♪ {title} — {artist}" if artist and "pemutar musik" not in artist.lower() else f"♪ {title}"
        if len(short_info) > 22:
            short_info = short_info[:21] + "…"
        self._base_title = short_info

        if key == self._current_key:
            return

        self._current_key = key
        init_pos = _query_exact_player_position()
        with self._lock:
            self._anchor_pos = init_pos if init_pos >= 0.0 else 0.0
            self._anchor_mono = time.monotonic()
        self._force_sync_now.set()

        if key in self._cache:
            lines, fb = self._cache[key]
            self._apply_lyrics(key, lines, fb)
            return

        self._synced_lines = []
        self.canvas.set_lines("", "Mencari lirik...", "", animate=False)

        if self._worker is not None and self._worker.isRunning():
            try:
                self._worker.loaded.disconnect()
            except Exception:
                pass
        w = _LyricsFetchWorker(key, title, artist, parent=self)
        w.loaded.connect(self._apply_lyrics)
        self._worker = w
        w.start()

    def _apply_lyrics(self, key: str, lines: list, fallback: str):
        self._cache[key] = (lines, fallback)
        if key != self._current_key:
            return
        if not lines:
            self._synced_lines = []
            self.canvas.set_lines("", fallback or "Lirik tidak tersedia", "", animate=False)
            return
        self._synced_lines = lines
        self._is_plain = (fallback == "plain")
        self._force_sync_now.set()
        self._tick_sync()

    def _tick_sync(self):
        if not self.isVisible() or not self._current_key:
            return

        with self._lock:
            pos = self._anchor_pos + (time.monotonic() - self._anchor_mono if self._playing else 0.0)

        mins, secs = divmod(int(max(0.0, pos)), 60)
        self.lbl_header.setText(f"{self._base_title} • {mins:02d}:{secs:02d}")

        if not self._synced_lines:
            return

        effective_pos = pos + 0.45
        idx = 0
        for i, (ts, _txt) in enumerate(self._synced_lines):
            if effective_pos >= ts:
                idx = i
            else:
                break

        prev_txt = self._synced_lines[idx - 1][1] if idx > 0 else ""
        curr_txt = self._synced_lines[idx][1]
        next_txt = self._synced_lines[idx + 1][1] if idx + 1 < len(self._synced_lines) else ""

        self.canvas.set_lines(prev_txt, curr_txt, next_txt, animate=True)

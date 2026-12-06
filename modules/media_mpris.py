import asyncio
import threading
import time
from PyQt6.QtCore import QObject, pyqtSignal

try:
    from winrt.windows.media.control import (
        GlobalSystemMediaTransportControlsSessionManager as MediaManager,
        GlobalSystemMediaTransportControlsSessionPlaybackStatus as PlaybackStatus,
    )
    HAS_WINRT = True
except Exception:
    HAS_WINRT = False


class MediaController(QObject):
    """Adapter Windows SMTC dengan antarmuka identik seperti MediaController Linux."""
    media_updated = pyqtSignal(dict)

    def __init__(self):
        super().__init__()
        self.active_player = "winrt_smtc" if HAS_WINRT else None
        self.state = {
            "playing": False,
            "title": "Tidak ada media",
            "artist": "",
            "has_player": False,
        }
        self._running = True
        self._session = None
        if HAS_WINRT:
            self._thread = threading.Thread(target=self._poll_loop, daemon=True)
            self._thread.start()

    def _poll_loop(self):
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        while self._running:
            try:
                new_state = loop.run_until_complete(self._fetch_session_info())
                if new_state != self.state:
                    self.state = new_state
                    self.media_updated.emit(self.state)
            except Exception:
                pass
            time.sleep(1.0)

    async def _fetch_session_info(self) -> dict:
        mgr = await MediaManager.request_async()
        session = mgr.get_current_session()
        self._session = session
        if not session:
            return {
                "playing": False,
                "title": "Tidak ada media",
                "artist": "",
                "has_player": False,
            }
        pb = session.get_playback_info()
        is_playing = bool(pb and pb.playback_status == PlaybackStatus.PLAYING)
        props = await session.try_get_media_properties_async()
        title = (getattr(props, "title", "") or "").strip() or "Unknown Track"
        artist = (getattr(props, "artist", "") or "").strip()
        return {
            "playing": is_playing,
            "title": title,
            "artist": artist,
            "has_player": True,
        }

    def poll_media(self):
        if not HAS_WINRT:
            return
        def _once():
            try:
                loop = asyncio.new_event_loop()
                new_state = loop.run_until_complete(self._fetch_session_info())
                loop.close()
                if new_state != self.state:
                    self.state = new_state
                    self.media_updated.emit(self.state)
            except Exception:
                pass
        threading.Thread(target=_once, daemon=True).start()

    def _run_session_cmd(self, coro_fn):
        if not HAS_WINRT or not self._session:
            return
        def _worker():
            try:
                loop = asyncio.new_event_loop()
                loop.run_until_complete(coro_fn())
                loop.close()
                time.sleep(0.25)
                self.poll_media()
            except Exception:
                pass
        threading.Thread(target=_worker, daemon=True).start()

    def play_pause(self):
        if self._session:
            self._run_session_cmd(self._session.try_toggle_play_pause_async)

    def next_track(self):
        if self._session:
            self._run_session_cmd(self._session.try_skip_next_async)

    def prev_track(self):
        if self._session:
            self._run_session_cmd(self._session.try_skip_previous_async)

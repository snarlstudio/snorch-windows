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
except ImportError:
    HAS_WINRT = False


class MPRISController(QObject):
    """Adapter Windows SMTC dengan antarmuka identik seperti MPRISController Linux."""
    track_changed = pyqtSignal(dict)

    def __init__(self):
        super().__init__()
        self._last_info = {}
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
                info = loop.run_until_complete(self._fetch_session_info())
                if info != self._last_info:
                    self._last_info = info
                    self.track_changed.emit(info)
            except Exception:
                pass
            time.sleep(1.0)

    async def _fetch_session_info(self) -> dict:
        mgr = await MediaManager.request_async()
        session = mgr.get_current_session()
        self._session = session
        if not session:
            return {"status": "Stopped", "title": "", "artist": "", "art_url": ""}
        pb = session.get_playback_info()
        status = "Playing" if pb and pb.playback_status == PlaybackStatus.PLAYING else "Paused"
        props = await session.try_get_media_properties_async()
        return {
            "status": status,
            "title": getattr(props, "title", "") or "",
            "artist": getattr(props, "artist", "") or "",
            "art_url": "",
        }

    def _run_session_cmd(self, coro_fn):
        if not HAS_WINRT or not self._session:
            return
        def _worker():
            try:
                loop = asyncio.new_event_loop()
                loop.run_until_complete(coro_fn())
                loop.close()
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

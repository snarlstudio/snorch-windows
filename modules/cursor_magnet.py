import math
from PyQt6.QtCore import QPointF, QRectF
from PyQt6.QtGui import QCursor, QPainterPath


class CursorMagnetEngine:
    """
    120Hz Liquid Bulge / Wave Magnet Engine:
    Hanya aktif saat notch dalam mode kapsul ringkas (idle/hover),
    dan otomatis merata kembali saat notch melebar (expanded/drop).
    """

    def __init__(self, activation_radius: float = 105.0, max_bulge: float = 8.5):
        self.enabled = True
        self.activation_radius = activation_radius
        self.max_bulge = max_bulge

        self.bulge_amp = 0.0
        self.bulge_vel = 0.0
        self.wave_x = 0.0

        self.stiffness = 280.0
        self.damping = 20.0

    def set_enabled(self, state: bool):
        self.enabled = bool(state)
        if not self.enabled:
            self.bulge_amp = 0.0
            self.bulge_vel = 0.0

    def step(self, dt: float, global_pill_rect: QRectF, is_compact: bool = True) -> float:
        if not self.enabled or dt <= 0.0:
            return 0.0

        dt = min(dt, 0.033)
        target_amp = 0.0

        # Hanya munculkan gelombang jika notch sedang dalam mode kapsul kecil (bukan expanded)
        if is_compact:
            cursor = QPointF(QCursor.pos())
            closest_x = max(global_pill_rect.left(), min(cursor.x(), global_pill_rect.right()))
            closest_y = max(global_pill_rect.top(), min(cursor.y(), global_pill_rect.bottom()))
            dist = math.hypot(cursor.x() - closest_x, cursor.y() - closest_y)

            if dist < self.activation_radius:
                proximity = 1.0 - (dist / self.activation_radius)
                target_amp = (proximity ** 1.45) * self.max_bulge

                rel_x = cursor.x() - global_pill_rect.left()
                if self.bulge_amp < 0.25:
                    self.wave_x = rel_x
                else:
                    self.wave_x += (rel_x - self.wave_x) * min(1.0, dt * 24.0)

        force = (target_amp - self.bulge_amp) * self.stiffness - self.bulge_vel * self.damping
        self.bulge_vel += force * dt
        self.bulge_amp += self.bulge_vel * dt
        return self.bulge_amp

    def build_liquid_path(self, rect: QRectF, radius: float) -> QPainterPath:
        path = QPainterPath()
        amp = self.bulge_amp
        if not self.enabled or abs(amp) < 0.08:
            path.addRoundedRect(rect, radius, radius)
            return path

        x0, y0 = rect.left(), rect.top()
        x1, y1 = rect.right(), rect.bottom()
        w, h = rect.width(), rect.height()
        r = min(radius, w * 0.5, h * 0.5)

        cx = max(x0 + r * 0.7, min(x0 + self.wave_x, x1 - r * 0.7))
        sigma = max(24.0, min(40.0, w * 0.22))

        def bottom_wave_y(px: float) -> float:
            dx = (px - cx) / sigma
            return y1 + amp * math.exp(-0.5 * dx * dx)

        path.moveTo(x0 + r, y0)
        path.lineTo(x1 - r, y0)
        path.quadTo(x1, y0, x1, y0 + r)
        path.lineTo(x1, y1 - r)

        y_br = bottom_wave_y(x1 - r)
        path.quadTo(x1, y1, x1 - r, y_br)

        span_start = x1 - r
        span_end = x0 + r
        steps = max(18, int(abs(span_start - span_end) / 3.0))
        for i in range(1, steps + 1):
            t = i / steps
            px = span_start + (span_end - span_start) * t
            path.lineTo(px, bottom_wave_y(px))

        path.quadTo(x0, y1, x0, y1 - r)
        path.lineTo(x0, y0 + r)
        path.quadTo(x0, y0, x0 + r, y0)
        path.closeSubpath()
        return path


class LiquidWavePopupFilter:
    @staticmethod
    def build_wave_box_path(rect: QRectF, radius: float, progress: float, closing: bool = False) -> QPainterPath:
        path = QPainterPath()
        p = max(0.0, min(1.0, progress))
        amp = 6.5 * math.sin(p * math.pi) * (0.85 if closing else (1.0 - p * 0.45))
        if amp < 0.12 or rect.width() < 42.0 or rect.height() < 42.0:
            path.addRoundedRect(rect, radius, radius)
            return path
        x0, y0, x1, y1 = rect.left(), rect.top(), rect.right(), rect.bottom()
        w, h = rect.width(), rect.height()
        r = min(radius, w * 0.45, h * 0.45)
        phase = p * math.pi * 3.0
        by = lambda px: y1 - (amp * 0.75) * math.sin(((px - x0) / max(1.0, w)) * math.pi) * math.sin(((px - x0) / max(1.0, w)) * math.pi * 2.2 - phase)
        lx = lambda py: x0 - (amp * 1.15) * math.sin(((py - y0) / max(1.0, h)) * math.pi) * math.cos(((py - y0) / max(1.0, h)) * math.pi * 1.6 - phase)
        path.moveTo(x0 + r, y0)
        path.lineTo(x1 - r, y0)
        path.quadTo(x1, y0, x1, y0 + r)
        path.lineTo(x1, y1 - r)
        path.quadTo(x1, y1, x1 - r, by(x1 - r))
        sb = max(14, int((w - 2 * r) / 5.0))
        for i in range(1, sb + 1):
            px = (x1 - r) + ((x0 + r) - (x1 - r)) * (i / sb)
            path.lineTo(px, by(px))
        path.quadTo(x0, y1, lx(y1 - r), y1 - r)
        sl = max(12, int((h - 2 * r) / 5.0))
        for i in range(1, sl + 1):
            py = (y1 - r) + ((y0 + r) - (y1 - r)) * (i / sl)
            path.lineTo(lx(py), py)
        path.quadTo(x0, y0, x0 + r, y0)
        path.closeSubpath()
        return path

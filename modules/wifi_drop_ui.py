import shutil
import hashlib
import os
import subprocess
import tempfile
from PyQt6.QtCore import QMimeData, QRectF, QSize, Qt, QUrl
from PyQt6.QtGui import (
    QColor,
    QDrag,
    QFont,
    QIcon,
    QImageReader,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListView,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)
from modules.wifi_transfer import format_bytes

_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".svg", ".ico", ".tiff", ".avif"}
_VIDEO_EXTS = {".mp4", ".mkv", ".webm", ".avi", ".mov", ".flv", ".wmv"}
_THUMB_CACHE: dict[str, QIcon] = {}


def _round_pixmap(src: QPixmap, size: int) -> QPixmap:
    scaled = src.scaled(
        size, size,
        Qt.AspectRatioMode.KeepAspectRatioByExpanding,
        Qt.TransformationMode.SmoothTransformation,
    )
    cx = max(0, (scaled.width() - size) // 2)
    cy = max(0, (scaled.height() - size) // 2)
    cropped = scaled.copy(cx, cy, size, size)

    out = QPixmap(size, size)
    out.fill(Qt.GlobalColor.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    clip = QPainterPath()
    clip.addRoundedRect(QRectF(0.5, 0.5, size - 1.0, size - 1.0), 7.0, 7.0)
    p.setClipPath(clip)
    p.drawPixmap(0, 0, cropped)
    p.setClipping(False)
    p.setPen(QPen(QColor(255, 255, 255, 95), 1.0))
    p.drawRoundedRect(QRectF(0.5, 0.5, size - 1.0, size - 1.0), 7.0, 7.0)
    p.end()
    return out


def _make_badge_pixmap(ext: str, is_dir: bool, size: int) -> QPixmap:
    out = QPixmap(size, size)
    out.fill(Qt.GlobalColor.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    r = QRectF(0.5, 0.5, size - 1.0, size - 1.0)
    grad = QLinearGradient(r.topLeft(), r.bottomRight())
    if is_dir:
        grad.setColorAt(0.0, QColor("#F59E0B"))
        grad.setColorAt(1.0, QColor("#D97706"))
        label = "DIR"
    elif ext == ".pdf":
        grad.setColorAt(0.0, QColor("#FB7185"))
        grad.setColorAt(1.0, QColor("#E11D48"))
        label = "PDF"
    elif ext in {".doc", ".docx", ".odt", ".txt", ".md"}:
        grad.setColorAt(0.0, QColor("#38BDF8"))
        grad.setColorAt(1.0, QColor("#2563EB"))
        label = ext.lstrip(".").upper()[:4] or "DOC"
    elif ext in {".xls", ".xlsx", ".csv"}:
        grad.setColorAt(0.0, QColor("#34D399"))
        grad.setColorAt(1.0, QColor("#059669"))
        label = ext.lstrip(".").upper()[:4] or "XLS"
    elif ext in {".zip", ".rar", ".7z", ".tar", ".gz"}:
        grad.setColorAt(0.0, QColor("#C084FC"))
        grad.setColorAt(1.0, QColor("#7C3AED"))
        label = ext.lstrip(".").upper()[:4] or "ZIP"
    elif ext in _VIDEO_EXTS:
        grad.setColorAt(0.0, QColor("#F472B6"))
        grad.setColorAt(1.0, QColor("#9333EA"))
        label = "VID"
    else:
        grad.setColorAt(0.0, QColor("#FF4D8D"))
        grad.setColorAt(1.0, QColor("#8B5CF6"))
        label = (ext.lstrip(".").upper()[:4]) or "FILE"

    p.setBrush(grad)
    p.setPen(QPen(QColor(255, 255, 255, 100), 1.0))
    p.drawRoundedRect(r, 7.0, 7.0)
    p.setPen(QColor("#FFFFFF"))
    f = QFont()
    f.setPointSize(6 if len(label) >= 4 else 7)
    f.setBold(True)
    p.setFont(f)
    p.drawText(r, Qt.AlignmentFlag.AlignCenter, label)
    p.end()
    return out


def _make_file_preview_icon(filepath: str, size: int = 28) -> QIcon:
    key = f"{filepath}:{size}"
    if key in _THUMB_CACHE:
        return _THUMB_CACHE[key]

    ext = os.path.splitext(filepath)[1].lower()
    is_dir = os.path.isdir(filepath)

    if not is_dir and os.path.isfile(filepath):
        reader = QImageReader(filepath)
        reader.setAutoTransform(True)
        if reader.canRead() or ext in _IMAGE_EXTS:
            img = reader.read()
            if not img.isNull():
                ico = QIcon(_round_pixmap(QPixmap.fromImage(img), size))
                _THUMB_CACHE[key] = ico
                return ico

    if ext == ".pdf" and os.path.isfile(filepath):
        try:
            h = hashlib.md5(filepath.encode("utf-8")).hexdigest()[:12]
            prefix = os.path.join(tempfile.gettempdir(), f"snorch_pdf_{h}")
            png_out = prefix + ".png"
            if not os.path.exists(png_out):
                subprocess.run(
                    ["pdftoppm", "-png", "-f", "1", "-l", "1", "-singlefile", "-scale-to", "96", filepath, prefix],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=1.5, check=False,
                )
            if os.path.exists(png_out):
                pm = QPixmap(png_out)
                if not pm.isNull():
                    ico = QIcon(_round_pixmap(pm, size))
                    _THUMB_CACHE[key] = ico
                    return ico
        except Exception:
            pass

    if ext in _VIDEO_EXTS and os.path.isfile(filepath):
        try:
            h = hashlib.md5(filepath.encode("utf-8")).hexdigest()[:12]
            png_out = os.path.join(tempfile.gettempdir(), f"snorch_vid_{h}.png")
            if not os.path.exists(png_out):
                subprocess.run(
                    ["ffmpegthumbnailer", "-i", filepath, "-o", png_out, "-s", "96"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=1.5, check=False,
                )
            if os.path.exists(png_out):
                pm = QPixmap(png_out)
                if not pm.isNull():
                    ico = QIcon(_round_pixmap(pm, size))
                    _THUMB_CACHE[key] = ico
                    return ico
        except Exception:
            pass

    ico = QIcon(_make_badge_pixmap(ext, is_dir, size))
    _THUMB_CACHE[key] = ico
    return ico


def make_qr_pixmap(text: str, size: int = 132) -> QPixmap:
    from PyQt6.QtGui import QImage
    try:
        import qrcode, io
        qr = qrcode.QRCode(
            version=None,
            error_correction=qrcode.constants.ERROR_CORRECT_L,
            box_size=6,
            border=2,
        )
        qr.add_data(text)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white").convert("RGB")
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        pm = QPixmap()
        pm.loadFromData(buf.getvalue(), "PNG")
        if not pm.isNull():
            return pm.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.FastTransformation)
    except Exception:
        pass
    if shutil.which("qrencode"):
        try:
            tmp_qr = os.path.join(tempfile.gettempdir(), "snorch_pair_qr.png")
            subprocess.run(
                ["qrencode", "-o", tmp_qr, "-s", "6", "-m", "1", "-l", "L", text],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=1.5, check=True,
            )
            pm = QPixmap(tmp_qr)
            if not pm.isNull():
                return pm.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.FastTransformation)
        except Exception:
            pass
    data = text.encode("utf-8")
    specs = [
        (1, 21, 19, 7, []),
        (2, 25, 34, 10, [18]),
        (3, 29, 55, 15, [22]),
        (4, 33, 80, 20, [26]),
        (5, 37, 108, 26, [30]),
        (6, 41, 136, 18, [34]),
        (7, 45, 156, 20, [6, 22, 38]),
        (8, 49, 194, 24, [6, 24, 42]),
        (9, 53, 232, 30, [6, 26, 46]),
        (10, 57, 274, 18, [6, 28, 50]),
    ]
    spec = next((s for s in specs if len(data) + 2 <= s[2]), None)
    if not spec:
        pm = QPixmap(size, size)
        pm.fill(QColor("#FFFFFF"))
        return pm

    _, dim, data_cw, ec_cw, aligns = spec
    bits = [0, 1, 0, 0] + [(len(data) >> b) & 1 for b in range(7, -1, -1)]
    for ch in data:
        bits.extend((ch >> b) & 1 for b in range(7, -1, -1))
    bits.extend([0] * min(4, data_cw * 8 - len(bits)))
    while len(bits) % 8:
        bits.append(0)
    cw = [sum(bits[i + k] << (7 - k) for k in range(8)) for i in range(0, len(bits), 8)]
    while len(cw) < data_cw:
        cw.append((0xEC, 0x11)[len(cw) % 2])

    exp_t, log_t, v = [1] * 512, [0] * 256, 1
    for i in range(1, 255):
        v = (v << 1) ^ (0x11D if (v & 0x80) else 0)
        exp_t[i] = v
        log_t[v] = i
    for i in range(255, 512):
        exp_t[i] = exp_t[i - 255]

    mul = lambda a, b: 0 if (not a or not b) else exp_t[log_t[a] + log_t[b]]
    poly = [1]
    for i in range(ec_cw):
        nxt = [0] * (len(poly) + 1)
        for j, c in enumerate(poly):
            nxt[j] ^= c
            nxt[j + 1] ^= mul(c, exp_t[i])
        poly = nxt

    rem = cw + [0] * ec_cw
    for i in range(data_cw):
        if rem[i]:
            for j in range(1, len(poly)):
                rem[i + j] ^= mul(poly[j], rem[i])
    full_cw = cw + rem[data_cw:]

    grid = [[None] * dim for _ in range(dim)]
    func = [[False] * dim for _ in range(dim)]

    def put(r, c, dark):
        if 0 <= r < dim and 0 <= c < dim:
            grid[r][c] = 1 if dark else 0
            func[r][c] = True

    for r0, c0 in ((0, 0), (0, dim - 7), (dim - 7, 0)):
        for r in range(-1, 8):
            for c in range(-1, 8):
                put(r0 + r, c0 + c, (0 <= r <= 6 and 0 <= c <= 6) and (r in (0, 6) or c in (0, 6) or (2 <= r <= 4 and 2 <= c <= 4)))

    for ac in aligns:
        for ar in aligns:
            if (ar < 9 and ac < 9) or (ar < 9 and ac > dim - 10) or (ar > dim - 10 and ac < 9):
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    put(ar + dr, ac + dc, max(abs(dr), abs(dc)) != 1)

    for i in range(8, dim - 8):
        put(6, i, i % 2 == 0)
        put(i, 6, i % 2 == 0)
    put(dim - 8, 8, True)
    for i in range(9):
        if i != 6:
            func[8][i] = func[i][8] = True
    for i in range(8):
        func[8][dim - 1 - i] = func[dim - 1 - i][8] = True

    stream = [(bval >> b) & 1 for bval in full_cw for b in range(7, -1, -1)]
    bi, col, up = 0, dim - 1, True
    while col > 0:
        if col == 6:
            col -= 1
        for r in (range(dim - 1, -1, -1) if up else range(dim)):
            for dc in (0, -1):
                cc = col + dc
                if not func[r][cc]:
                    bit = stream[bi] if bi < len(stream) else 0
                    bi += 1
                    grid[r][cc] = bit ^ (1 if (r + cc) % 2 == 0 else 0)
        up = not up
        col -= 2

    fmt = [1, 1, 1, 0, 1, 1, 1, 1, 1, 0, 0, 0, 1, 0, 0]
    f1 = [(8, 0), (8, 1), (8, 2), (8, 3), (8, 4), (8, 5), (8, 7), (8, 8), (7, 8), (5, 8), (4, 8), (3, 8), (2, 8), (1, 8), (0, 8)]
    f2 = [(dim - 1, 8), (dim - 2, 8), (dim - 3, 8), (dim - 4, 8), (dim - 5, 8), (dim - 6, 8), (dim - 7, 8), (8, dim - 8), (8, dim - 7), (8, dim - 6), (8, dim - 5), (8, dim - 4), (8, dim - 3), (8, dim - 2), (8, dim - 1)]
    for idx, bval in enumerate(fmt):
        grid[f1[idx][0]][f1[idx][1]] = grid[f2[idx][0]][f2[idx][1]] = bval

    q = 2
    img = QImage(dim + q * 2, dim + q * 2, QImage.Format.Format_RGB888)
    img.fill(QColor("#FFFFFF"))
    for r in range(dim):
        for c in range(dim):
            if grid[r][c] == 1:
                img.setPixelColor(c + q, r + q, QColor("#0D080C"))
    return QPixmap.fromImage(img).scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.FastTransformation)


class _DraggableShelfList(QListWidget):
    """Rak horizontal kartu file dengan thumbnail preview & dukungan drag-out."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setViewMode(QListView.ViewMode.ListMode)
        self.setFlow(QListView.Flow.LeftToRight)
        self.setWrapping(True)
        self.setResizeMode(QListView.ResizeMode.Adjust)
        self.setGridSize(QSize(156, 48))
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setDragEnabled(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragOnly)
        self.setDefaultDropAction(Qt.DropAction.CopyAction)
        self.setIconSize(QSize(32, 32))
        self.setSpacing(5)
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def startDrag(self, supportedActions):
        selected = self.selectedItems()
        if not selected:
            cur = self.currentItem()
            if cur:
                selected = [cur]
        urls = []
        names = []
        first_icon = None
        for it in selected:
            fp = it.data(Qt.ItemDataRole.UserRole)
            if fp and os.path.exists(fp):
                urls.append(QUrl.fromLocalFile(fp))
                names.append(os.path.basename(fp))
                if first_icon is None:
                    first_icon = it.icon()
        if not urls:
            return

        mime = QMimeData()
        mime.setUrls(urls)
        mime.setText("\n".join(u.toLocalFile() for u in urls))

        badge_txt = names[0] if len(names) == 1 else f"{len(names)} file ({names[0]}...)"
        if len(badge_txt) > 30:
            badge_txt = badge_txt[:27] + "..."
        pm = QPixmap(228, 32)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(1, 1, 226, 30)
        p.setBrush(QColor(22, 14, 24, 245))
        p.setPen(QPen(QColor(255, 111, 165, 230), 1.3))
        p.drawRoundedRect(r, 15, 15)
        if first_icon and not first_icon.isNull():
            first_icon.paint(p, 5, 2, 28, 28)
        p.setPen(QColor("#FFFFFF"))
        f = p.font()
        f.setPointSize(9)
        f.setBold(True)
        p.setFont(f)
        p.drawText(r.adjusted(38, 0, -10, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, badge_txt)
        p.end()

        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.setPixmap(pm)
        drag.setHotSpot(pm.rect().center())
        drag.exec(Qt.DropAction.CopyAction | Qt.DropAction.MoveAction)


class QrSecondNotchWidget(QWidget):
    """Notch kedua bergaya Liquid Glass khusus untuk QR Code & link unduhan."""

    def __init__(self, notch_parent):
        super().__init__(notch_parent)
        self.notch = notch_parent
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(356, 184)
        self.hide()

        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(12)

        qr_wrap = QWidget()
        qr_wrap.setFixedSize(156, 156)
        qr_wrap.setStyleSheet("background: #FFFFFF; border-radius: 14px;")
        qw_lay = QVBoxLayout(qr_wrap)
        qw_lay.setContentsMargins(6, 6, 6, 6)
        self.lbl_qr = QLabel()
        self.lbl_qr.setAlignment(Qt.AlignmentFlag.AlignCenter)
        qw_lay.addWidget(self.lbl_qr)

        info = QVBoxLayout()
        info.setContentsMargins(0, 2, 0, 2)
        info.setSpacing(4)

        badge = QLabel("📲 WI-FI DROP QR")
        badge.setStyleSheet("color: #FF85B3; font-size: 10px; font-weight: 800; letter-spacing: 0.6px;")

        self.lbl_url = QLabel("http://192.168.1.x:8765")
        self.lbl_url.setWordWrap(True)
        self.lbl_url.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.lbl_url.setStyleSheet("color: #FFFFFF; font-size: 12px; font-weight: 800;")

        self.lbl_info = QLabel("Scan QR atau buka alamat di atas lewat browser HP")
        self.lbl_info.setWordWrap(True)
        self.lbl_info.setStyleSheet("color: #A1A1AA; font-size: 10px;")

        btns = QHBoxLayout()
        btns.setSpacing(6)

        self.btn_hide = QPushButton("Sembunyikan")
        self.btn_hide.setFixedHeight(26)
        self.btn_hide.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_hide.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_hide.setStyleSheet(
            "QPushButton { background: rgba(255,255,255,0.12); color: #F4F4F5; "
            "border: 1px solid rgba(255,255,255,0.20); border-radius: 13px; padding: 0px 10px; font-size: 10px; font-weight: 700; }"
            "QPushButton:hover { background: rgba(255,255,255,0.22); }"
        )
        self.btn_hide.clicked.connect(self.hide_notch)

        self.btn_finish = QPushButton("Selesai")
        self.btn_finish.setFixedHeight(26)
        self.btn_finish.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_finish.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_finish.setStyleSheet(
            "QPushButton { background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #FF4D8D, stop:1 #C084FC); "
            "color: #FFFFFF; border: none; border-radius: 13px; padding: 0px 12px; font-size: 10px; font-weight: 800; }"
            "QPushButton:hover { background: #FF6FA5; }"
        )
        self.btn_finish.clicked.connect(self._on_finish)

        btns.addWidget(self.btn_hide)
        btns.addWidget(self.btn_finish)

        info.addWidget(badge)
        info.addWidget(self.lbl_url)
        info.addWidget(self.lbl_info)
        info.addStretch(1)
        info.addLayout(btns)

        lay.addWidget(qr_wrap)
        lay.addLayout(info, 1)

    def _on_finish(self):
        self.hide_notch()
        if hasattr(self.notch, "wifi"):
            self.notch.wifi.clear_all()

    def sync_position(self):
        pill = self.notch._pill_rect()
        nx = int(pill.center().x() - self.width() / 2.0)
        ny = int(pill.bottom() + 10.0)
        self.move(max(8, nx), ny)

    def show_qr(self, url: str, count: int, total_size: int):
        qr_payload = url
        if hasattr(self.notch, "wifi") and hasattr(self.notch.wifi, "get_pairing_qr_payload"):
            qr_payload = self.notch.wifi.get_pairing_qr_payload()
        self.lbl_url.setText(url)
        info_txt = (
            f"{count} file ({format_bytes(total_size)}) siap • Scan 1x di app Snorch Drop"
            if count > 0
            else "Scan 1x di app Snorch Drop untuk pairing permanen"
        )
        self.lbl_info.setText(info_txt)
        self.lbl_qr.setPixmap(make_qr_pixmap(qr_payload, 144))
        self.sync_position()
        self.show()
        self.raise_()
        if hasattr(self.notch, "_update_mask"):
            self.notch._update_mask()

    def hide_notch(self):
        self.hide()
        if hasattr(self.notch, "_update_mask"):
            self.notch._update_mask()
        if hasattr(self.notch, "wifi_shelf_widget"):
            self.notch.wifi_shelf_widget.on_qr_closed()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1.0, 1.0, -1.0, -1.0)
        path = QPainterPath()
        path.addRoundedRect(r, 24.0, 24.0)

        bg = QLinearGradient(r.topLeft(), r.bottomLeft())
        bg.setColorAt(0.0, QColor(18, 12, 18, 248))
        bg.setColorAt(0.5, QColor(13, 8, 13, 250))
        bg.setColorAt(1.0, QColor(24, 14, 22, 248))
        p.fillPath(path, bg)

        sheen = QLinearGradient(r.topLeft(), r.center())
        sheen.setColorAt(0.0, QColor(255, 255, 255, 34))
        sheen.setColorAt(1.0, QColor(255, 77, 141, 0))
        p.fillPath(path, sheen)

        rim = QLinearGradient(r.topLeft(), r.bottomLeft())
        rim.setColorAt(0.0, QColor(255, 165, 205, 155))
        rim.setColorAt(0.5, QColor(255, 77, 141, 80))
        rim.setColorAt(1.0, QColor(255, 255, 255, 42))
        p.setPen(QPen(rim, 1.25))
        p.drawPath(path)


class _LiquidGlassPillBtn(QPushButton):
    """Tombol pil Liquid Glass dengan custom QPainter (kebal QSS kotak kartu)."""

    def __init__(self, text: str, variant: str = "glass", height: int = 22, parent=None):
        super().__init__(text, parent)
        self.variant = variant
        self._hovered = False
        self.setFixedHeight(height)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet("QPushButton { background: transparent; border: none; color: transparent; padding: 0px; margin: 0px; }")
        self._sync_width()

    def setText(self, text: str):
        super().setText(text)
        self._sync_width()
        self.update()

    def _sync_width(self):
        f = QFont(self.font())
        f.setPointSize(8 if self.height() <= 20 else 9)
        f.setBold(True)
        self.setFont(f)
        tw = self.fontMetrics().horizontalAdvance(self.text())
        self.setFixedWidth(max(44, tw + (20 if self.height() <= 20 else 24)))

    def enterEvent(self, event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.75, 0.75, -0.75, -0.75)
        rad = r.height() / 2.0
        path = QPainterPath()
        path.addRoundedRect(r, rad, rad)

        if self.variant == "accent":
            bg = QLinearGradient(r.topLeft(), r.bottomRight())
            if self._hovered:
                bg.setColorAt(0.0, QColor(255, 95, 152, 235))
                bg.setColorAt(1.0, QColor(198, 140, 255, 225))
            else:
                bg.setColorAt(0.0, QColor(255, 77, 141, 200))
                bg.setColorAt(1.0, QColor(180, 120, 248, 185))
            rim_c = QColor(255, 195, 220, 180)
            txt_c = QColor("#FFFFFF")
        elif self.variant == "muted":
            bg = QLinearGradient(r.topLeft(), r.bottomLeft())
            bg.setColorAt(0.0, QColor(255, 255, 255, 28 if self._hovered else 16))
            bg.setColorAt(1.0, QColor(255, 255, 255, 14 if self._hovered else 8))
            rim_c = QColor(255, 120, 170, 120 if self._hovered else 45)
            txt_c = QColor("#FFFFFF" if self._hovered else "#B4B4BC")
        else:
            bg = QLinearGradient(r.topLeft(), r.bottomLeft())
            bg.setColorAt(0.0, QColor(255, 255, 255, 48 if self._hovered else 30))
            bg.setColorAt(1.0, QColor(255, 255, 255, 22 if self._hovered else 12))
            rim_c = QColor(255, 255, 255, 115 if self._hovered else 65)
            txt_c = QColor("#F4F4F5")

        p.fillPath(path, bg)

        # Kilau kaca tipis di separuh atas pil
        gloss_r = QRectF(r.x() + 1.0, r.y() + 0.5, r.width() - 2.0, r.height() * 0.48)
        gloss = QLinearGradient(gloss_r.topLeft(), gloss_r.bottomLeft())
        gloss.setColorAt(0.0, QColor(255, 255, 255, 48))
        gloss.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.save()
        p.setClipPath(path)
        p.fillRect(gloss_r, gloss)
        p.restore()

        p.setPen(QPen(rim_c, 1.0))
        p.drawPath(path)

        p.setPen(txt_c)
        p.setFont(self.font())
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, self.text())


class _DropIconBadge(QWidget):
    """Ikon lingkaran Liquid Glass custom QPainter agar tidak pernah terpotong QSS."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._symbol = "↓"
        self._active = False
        self.setFixedSize(40, 40)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

    def setState(self, symbol: str, active: bool = False):
        self._symbol = symbol
        self._active = active
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(2.0, 2.0, -2.0, -2.0)
        path = QPainterPath()
        path.addEllipse(r)

        bg = QLinearGradient(r.topLeft(), r.bottomRight())
        if self._active:
            bg.setColorAt(0.0, QColor(255, 77, 141, 120))
            bg.setColorAt(1.0, QColor(192, 132, 252, 95))
            rim = QColor(255, 160, 200, 220)
        else:
            bg.setColorAt(0.0, QColor(255, 77, 141, 52))
            bg.setColorAt(1.0, QColor(192, 132, 252, 32))
            rim = QColor(255, 133, 179, 135)

        p.fillPath(path, bg)
        p.setPen(QPen(rim, 1.2))
        p.drawPath(path)

        p.setPen(QColor("#FF85B3"))
        f = QFont(self.font())
        f.setPointSize(13)
        f.setBold(True)
        p.setFont(f)
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, self._symbol)


class WiFiDropShelfWidget(QWidget):
    """UI Rak Penyimpanan Sementara bergaya Liquid Glass dengan pil custom & ikon simpel."""

    def __init__(self, wifi_mgr, parent=None):
        super().__init__(parent)
        self.wifi = wifi_mgr
        self.notch = parent
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # === KONDISI 1: KOSONG ===
        self.empty_capsule = QFrame()
        # full height empty_capsule
        self.empty_capsule.setStyleSheet("QFrame { background: transparent; border: none; }")
        ec_lay = QHBoxLayout(self.empty_capsule)
        ec_lay.setContentsMargins(2, 4, 2, 4)
        ec_lay.setSpacing(10)

        self.icon_badge = _DropIconBadge()

        txt_col = QVBoxLayout()
        txt_col.setContentsMargins(0, 0, 0, 0)
        txt_col.setSpacing(1)
        txt_col.setAlignment(Qt.AlignmentFlag.AlignVCenter)

        self.lbl_title = QLabel("Drop file ke sini")
        self.lbl_title.setStyleSheet("color: #F4F4F5; font-size: 12px; font-weight: 700; border: none; background: transparent;")

        self.lbl_sub = QLabel("Simpan sementara • seret keluar atau kirim QR")
        self.lbl_sub.setStyleSheet("color: #A1A1AA; font-size: 10px; border: none; background: transparent;")

        txt_col.addWidget(self.lbl_title)
        txt_col.addWidget(self.lbl_sub)

        self.btn_add_empty = _LiquidGlassPillBtn("+ File", variant="accent", height=28)
        self.btn_add_empty.clicked.connect(self._pick_files)

        ec_lay.addWidget(self.icon_badge, 0, Qt.AlignmentFlag.AlignVCenter)
        ec_lay.addLayout(txt_col, 1)
        ec_lay.addWidget(self.btn_add_empty, 0, Qt.AlignmentFlag.AlignVCenter)
        self.btn_qr_empty = _LiquidGlassPillBtn("◈ QR", variant="glass", height=28)
        self.btn_qr_empty.clicked.connect(self._toggle_qr_notch)
        ec_lay.addWidget(self.btn_qr_empty, 0, Qt.AlignmentFlag.AlignVCenter)

        # === KONDISI 2: TERISI FILE ===
        self.filled_box = QWidget()
        self.filled_box.setVisible(False)
        # full height filled_box
        fb_lay = QVBoxLayout(self.filled_box)
        fb_lay.setContentsMargins(2, 1, 2, 1)
        fb_lay.setSpacing(4)

        top_bar = QHBoxLayout()
        top_bar.setContentsMargins(0, 0, 0, 0)
        top_bar.setSpacing(5)

        self.lbl_count = QLabel("1 file")
        self.lbl_count.setStyleSheet("color: #FF85B3; font-size: 10px; font-weight: 700;")

        self.btn_add = _LiquidGlassPillBtn("+ File", variant="glass", height=19)
        self.btn_add.clicked.connect(self._pick_files)

        self.btn_clear = _LiquidGlassPillBtn("Hapus", variant="muted", height=19)
        self.btn_clear.clicked.connect(self._clear_selected_or_all)

        self.btn_send = _LiquidGlassPillBtn("◈ QR", variant="accent", height=19)
        self.btn_send.clicked.connect(self._toggle_qr_notch)

        top_bar.addWidget(self.lbl_count)
        top_bar.addStretch(1)
        top_bar.addWidget(self.btn_add)
        top_bar.addWidget(self.btn_clear)
        top_bar.addWidget(self.btn_send)

        self.file_list = _DraggableShelfList()
        self.file_list.setMinimumHeight(46)
        self.file_list.setToolTip("Seret kartu file keluar ke folder, browser, atau aplikasi lain")
        self.file_list.setStyleSheet(
            "QListWidget { background: transparent; border: none; padding: 0px; margin: 0px; color: #F4F4F5; font-size: 9px; outline: none; }"
            "QListWidget::item { background: rgba(255,255,255,0.08); border: 1px solid rgba(255,255,255,0.15); "
            "border-radius: 10px; padding: 1px 6px; margin-right: 4px; }"
            "QListWidget::item:selected { background: rgba(255, 111, 165, 0.30); border: 1px solid rgba(255, 111, 165, 0.80); color: #FFFFFF; }"
        )

        fb_lay.addLayout(top_bar)
        fb_lay.addWidget(self.file_list, 1)

        root.addWidget(self.empty_capsule, 1)
        root.addWidget(self.filled_box, 1)

        self.wifi.shelf_updated.connect(self._sync_list)

    def _get_qr_win(self) -> QrSecondNotchWidget:
        qw = getattr(self.notch, "_qr_second_notch", None)
        if qw is None:
            qw = QrSecondNotchWidget(self.notch)
            self.notch._qr_second_notch = qw
        return qw

    def set_drag_hover(self, hovering: bool):
        if hovering:
            self.filled_box.setVisible(False)
            self.empty_capsule.setVisible(True)
            self.empty_capsule.setStyleSheet("QFrame { background: rgba(255, 77, 141, 0.14); border: none; border-radius: 14px; }")
            self.icon_badge.setState("+", True)
            self.lbl_title.setText("Lepas file sekarang")
            self.lbl_sub.setText("Tambahkan ke rak penyimpanan sementara")
        else:
            self.empty_capsule.setStyleSheet("QFrame { background: transparent; border: none; }")
            self.icon_badge.setState("↓", False)
            self.lbl_title.setText("Drop file ke sini")
            self.lbl_sub.setText("Simpan sementara • seret keluar atau kirim QR")
            self._sync_list(self.wifi.staged_files)

    def _pick_files(self):
        files, _ = QFileDialog.getOpenFileNames(None, "Pilih File untuk Disimpan Sementara")
        if files:
            self.wifi.add_paths(files)

    def _clear_selected_or_all(self):
        selected = self.file_list.selectedItems()
        if selected and len(selected) < len(self.wifi.staged_files):
            rem_paths = {it.data(Qt.ItemDataRole.UserRole) for it in selected}
            self.wifi.staged_files = [x for x in self.wifi.staged_files if x["path"] not in rem_paths]
            self.wifi.shelf_updated.emit(list(self.wifi.staged_files))
            return
        qw = getattr(self.notch, "_qr_second_notch", None)
        if qw is not None and qw.isVisible():
            qw.hide_notch()
        self.wifi.clear_all()

    def _sync_list(self, items: list):
        has = len(items) > 0
        self.empty_capsule.setVisible(not has)
        self.filled_box.setVisible(has)

        self.file_list.clear()
        total = 0
        for it in items:
            total += it["size"]
            short_n = it["name"] if len(it["name"]) <= 16 else (it["name"][:13] + "…")
            li = QListWidgetItem(_make_file_preview_icon(it["path"], 32), short_n + chr(10) + format_bytes(it["size"]))
            li.setSizeHint(QSize(148, 44))
            li.setToolTip(f"{it['name']} ({format_bytes(it['size'])}) — seret keluar ke aplikasi lain")
            li.setData(Qt.ItemDataRole.UserRole, it["path"])
            self.file_list.addItem(li)

        qw = getattr(self.notch, "_qr_second_notch", None)
        if has:
            self.lbl_count.setText(f"{len(items)} file • {format_bytes(total)}")
            if qw is not None and qw.isVisible():
                url = self.wifi.start_sharing()
                if url:
                    qw.show_qr(url, len(items), total)
                self.btn_send.setText("Tutup QR")
            else:
                self.btn_send.setText("◈ QR")
        if hasattr(self, "btn_qr_empty"):
            self.btn_qr_empty.setText("◈ QR")
        else:
            if qw is not None and qw.isVisible():
                qw.hide_notch()

    def _toggle_qr_notch(self):
        qw = self._get_qr_win()
        if qw.isVisible():
            qw.hide_notch()
            return
        url = self.wifi.start_sharing()
        if not url:
            return
        total = sum(x["size"] for x in self.wifi.staged_files)
        qw.show_qr(url, len(self.wifi.staged_files), total)
        self.btn_send.setText("Tutup QR")

    def on_qr_closed(self):
        self.btn_send.setText("◈ QR")
        if hasattr(self, "btn_qr_empty"):
            self.btn_qr_empty.setText("◈ QR")

import hashlib, re, secrets, time, urllib.request
import cgi, html as _html
import io, json, mimetypes, os, shutil, socket, subprocess, threading, urllib.parse, zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from PyQt6.QtCore import QObject, pyqtSignal

_IMG_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".svg", ".ico", ".avif"}
_VID_EXTS = {".mp4", ".mkv", ".webm", ".avi", ".mov"}
_AUD_EXTS = {".mp3", ".wav", ".ogg", ".flac", ".m4a", ".aac"}


def get_local_wifi_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def format_bytes(size: int) -> str:
    val = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if val < 1024.0:
            return f"{val:.0f} {unit}" if unit == "B" else f"{val:.1f} {unit}"
        val /= 1024.0
    return f"{val:.1f} TB"


def _safe_dest_path(inbox_dir: str, filename: str) -> str:
    base = os.path.basename(filename or "file_hp").strip() or "file_hp"
    stem, ext = os.path.splitext(base)
    candidate = os.path.join(inbox_dir, base)
    n = 1
    while os.path.exists(candidate):
        candidate = os.path.join(inbox_dir, f"{stem}_{n}{ext}")
        n += 1
    return candidate


def _thumb_html(idx: int, name: str) -> str:
    ext = os.path.splitext(name)[1].lower()
    if ext in _IMG_EXTS:
        return (
            f'<a href="/preview/{idx}" target="_blank" class="thumb-link">'
            f'<img class="thumb-img" src="/preview/{idx}" loading="lazy" alt="">'
            f'</a>'
        )
    if ext == ".pdf":
        bg, lbl = "linear-gradient(135deg,#fb7185,#e11d48)", "PDF"
    elif ext in _VID_EXTS:
        bg, lbl = "linear-gradient(135deg,#f472b6,#9333ea)", "VID"
    elif ext in _AUD_EXTS:
        bg, lbl = "linear-gradient(135deg,#38bdf8,#6366f1)", "AUD"
    elif ext in {".zip", ".rar", ".7z", ".tar", ".gz"}:
        bg, lbl = "linear-gradient(135deg,#c084fc,#7c3aed)", ext.lstrip(".").upper()[:4]
    elif ext in {".doc", ".docx", ".txt", ".md", ".odt"}:
        bg, lbl = "linear-gradient(135deg,#38bdf8,#2563eb)", ext.lstrip(".").upper()[:4]
    elif ext in {".xls", ".xlsx", ".csv"}:
        bg, lbl = "linear-gradient(135deg,#34d399,#059669)", ext.lstrip(".").upper()[:4]
    else:
        bg, lbl = "linear-gradient(135deg,#ff4d8d,#8b5cf6)", (ext.lstrip(".").upper()[:4] or "FILE")
    return f'<div class="thumb-badge" style="background:{bg}">{lbl}</div>'


class WiFiTransferManager(QObject):
    shelf_updated = pyqtSignal(list)
    server_state_changed = pyqtSignal(bool, str)
    files_received = pyqtSignal(list)

    def __init__(self, config: dict = None):
        super().__init__()
        self.cfg = (config or {}).get("wifi_drop", {})
        self.inbox_dir = os.path.expanduser(self.cfg.get("inbox_dir", "~/Downloads/Snorch"))
        self.staged_files = []
        self._server = None
        self._is_serving = False
        self._share_url = ""
        self._tunnel_proc = None
        self._tunnel_url = ""
        self._tunnel_running = False
        self._device_id = self.cfg.get("device_id", "")
        self._auth_token = self.cfg.get("auth_token", "")
        self._ensure_pairing_creds()
        threading.Thread(target=self.start_sharing, daemon=True).start()

    def start(self):
        self.start_sharing()
        self._start_quick_tunnel()


    def _ensure_pairing_creds(self):
        try:
            cfg_file = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config.json")
            data = json.load(open(cfg_file)) if os.path.exists(cfg_file) else {}
            wd = data.setdefault("wifi_drop", {})
            changed = False
            if not wd.get("device_id"):
                wd["device_id"] = "snorch_" + secrets.token_hex(8)
                changed = True
            if not wd.get("auth_token"):
                wd["auth_token"] = secrets.token_urlsafe(32)
                changed = True
            if changed:
                with open(cfg_file, "w") as f:
                    json.dump(data, f, indent=2)
            self._device_id = wd["device_id"]
            self._auth_token = wd["auth_token"]
        except Exception:
            pass

    def get_pairing_qr_payload(self) -> str:
        """Payload QR permanen untuk pairing pertama kali di HP (cukup 1x seumur hidup)."""
        self._ensure_pairing_creds()
        ip = get_local_wifi_ip()
        port = getattr(self, "_active_port", None) or int(self.cfg.get("port", 8765))
        payload = {
            "v": 2,
            "app": "snorch-drop",
            "name": socket.gethostname(),
            "device_id": self._device_id,
            "token": self._auth_token,
            "lan": f"http://{ip}:{port}" if ip and ip != "127.0.0.1" else "",
            "tunnel": getattr(self, "_tunnel_url", ""),
        }
        return json.dumps(payload, separators=(",", ":"))

    def _rendezvous_topic(self) -> str:
        raw = f"{self._device_id}:{self._auth_token}".encode("utf-8")
        return "snorch_rv_" + hashlib.sha256(raw).hexdigest()[:28]

    def _publish_tunnel_presence(self, event_type: str = "online"):
        if not self._device_id or not self._auth_token:
            return
        try:
            topic = self._rendezvous_topic()
            ip = get_local_wifi_ip()
            port = getattr(self, "_active_port", None) or int(self.cfg.get("port", 8765))
            msg = json.dumps({
                "event": event_type,
                "name": socket.gethostname(),
                "tunnel": getattr(self, "_tunnel_url", ""),
                "lan": f"http://{ip}:{port}" if ip and ip != "127.0.0.1" else "",
                "ts": int(time.time()),
            }, separators=(",", ":")).encode("utf-8")
            req = urllib.request.Request(
                f"https://ntfy.sh/{topic}",
                data=msg,
                headers={"Title": "SnorchSync", "Cache": "yes"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=12) as resp:
                resp.read()
        except Exception:
            pass

    def _find_cloudflared(self) -> str:
        local_bin = os.path.expanduser("~/.local/bin/cloudflared")
        if os.path.isfile(local_bin) and os.access(local_bin, os.X_OK):
            return local_bin
        return shutil.which("cloudflared") or ""

    def _start_quick_tunnel(self):
        if self._tunnel_running:
            return
        self._tunnel_running = True
        threading.Thread(target=self._quick_tunnel_loop, daemon=True).start()

    def _quick_tunnel_loop(self):
        threading.Event().wait(5.0)
        port = getattr(self, "_active_port", None) or int(self.cfg.get("port", 8765))
        while self._tunnel_running:
            if self._tunnel_proc is not None and self._tunnel_proc.poll() is None:
                threading.Event().wait(5.0)
                continue
            cf_bin = self._find_cloudflared()
            if not cf_bin:
                threading.Event().wait(10.0)
                continue
            try:
                subprocess.run(["pkill", "-9", "-f", "cloudflared tunnel"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                proc = subprocess.Popen(
                    [cf_bin, "tunnel", "--no-autoupdate", "--protocol", "http2", "--url", f"http://127.0.0.1:{port}"],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    bufsize=1,
                )
                self._tunnel_proc = proc
                url_re = re.compile(r"https://[a-zA-Z0-9-]+\.trycloudflare\.com")
                for line in proc.stdout:
                    if not self._tunnel_running:
                        break
                    m = url_re.search(line)
                    if m and m.group(0) != self._tunnel_url:
                        self._tunnel_url = m.group(0)
                        print("SNORCH_TUNNEL_READY:", self._tunnel_url, flush=True)
                        self._publish_tunnel_presence("online")
                        self.server_state_changed.emit(True, self.get_pairing_qr_payload())
                proc.wait()
            except Exception as e:
                print("TUNNEL_ERR:", repr(e), flush=True)
            self._tunnel_url = ""
            if self._tunnel_running:
                threading.Event().wait(4.0)

    def stop_server(self):
        if self._server:
            try:
                self._server.shutdown()
                self._server.server_close()
            except Exception:
                pass
            self._server = None
        self._is_serving = False
        self._share_url = ""
        self.server_state_changed.emit(False, "")

    def add_paths(self, paths: list):
        existing = {x["path"] for x in self.staged_files}
        changed = False
        for p in paths:
            if not p or not os.path.exists(p):
                continue
            targets = [os.path.join(r, fn) for r, _, fns in os.walk(p) for fn in sorted(fns)] if os.path.isdir(p) else [p]
            for fp in targets:
                if os.path.isfile(fp) and fp not in existing:
                    self.staged_files.append({"path": fp, "name": os.path.basename(fp), "size": os.path.getsize(fp)})
                    existing.add(fp)
                    changed = True
        if changed:
            self.shelf_updated.emit(list(self.staged_files))

    def clear_all(self):
        self.staged_files.clear()
        self.shelf_updated.emit([])


    def _udp_beacon_loop(self, port: int):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        payload = json.dumps({
            "app": "snorch",
            "host": socket.gethostname(),
            "port": port,
        }).encode("utf-8")
        while self._is_serving:
            try:
                ip = get_local_wifi_ip()
                if ip and ip != "127.0.0.1":
                    self._share_url = f"http://{ip}:{port}"
                sub_bcast = ".".join(ip.split(".")[:3] + ["255"]) if ip.count(".") == 3 else "255.255.255.255"
                for target in {sub_bcast, "255.255.255.255"}:
                    sock.sendto(payload, (target, 45876))
            except Exception:
                pass
            threading.Event().wait(1.5)
        try:
            sock.close()
        except Exception:
            pass

    def start_sharing(self) -> str:
        if self._is_serving and self._share_url:
            return self._share_url
        mgr = self
        base_port = getattr(self, "_active_port", None) or int(self.cfg.get("port", 8765))

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *a):
                pass

            def _check_auth(self) -> bool:
                if not mgr._auth_token:
                    return True
                hdr_tok = self.headers.get("X-Snorch-Token", "").strip()
                qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                q_tok = (qs.get("token") or [""])[0].strip()
                via_cf = bool(self.headers.get("CF-Connecting-IP") or self.headers.get("Cf-Ray"))
                if not via_cf and not hdr_tok and not q_tok:
                    return True
                return secrets.compare_digest(hdr_tok or q_tok, mgr._auth_token)

            def do_POST(self):
                if not self._check_auth():
                    self.send_error(403, "Invalid Snorch Pairing Token")
                    return
                path = urllib.parse.urlparse(self.path).path
                if path in ("/phone/status", "/phone/notify"):
                    try:
                        ln = int(self.headers.get("Content-Length", "0"))
                        raw = self.rfile.read(min(ln, 16384))
                        import urllib.request
                        req = urllib.request.Request("http://127.0.0.1:8767" + path, data=raw, headers={"Content-Type": "application/json"}, method="POST")
                        with urllib.request.urlopen(req, timeout=1.0) as r:
                            out = r.read()
                        self.send_response(200)
                        self.send_header("Content-Type", "application/json")
                        self.send_header("Content-Length", str(len(out)))
                        self.end_headers()
                        self.wfile.write(out)
                    except Exception:
                        self.send_error(502)
                    return
                if path != "/upload":
                    self.send_error(404)
                    return
                try:
                    os.makedirs(mgr.inbox_dir, exist_ok=True)
                    ctype, pdict = cgi.parse_header(self.headers.get("Content-Type", ""))
                    if ctype != "multipart/form-data":
                        self.send_error(400, "Expected multipart/form-data")
                        return
                    te = (self.headers.get("Transfer-Encoding") or "").lower()
                    if "chunked" in te:
                        raw_buf = io.BytesIO()
                        while True:
                            sz_line = self.rfile.readline()
                            if not sz_line:
                                break
                            sz_str = sz_line.strip().split(b";", 1)[0]
                            if not sz_str:
                                continue
                            chunk_len = int(sz_str, 16)
                            if chunk_len == 0:
                                self.rfile.readline()
                                break
                            raw_buf.write(self.rfile.read(chunk_len))
                            self.rfile.readline()
                        raw_buf.seek(0)
                        body_fp = raw_buf
                        env = {
                            "REQUEST_METHOD": "POST",
                            "CONTENT_TYPE": self.headers.get("Content-Type", ""),
                            "CONTENT_LENGTH": str(raw_buf.getbuffer().nbytes),
                        }
                    else:
                        body_fp = self.rfile
                        env = {
                            "REQUEST_METHOD": "POST",
                            "CONTENT_TYPE": self.headers.get("Content-Type", ""),
                        }
                        if "Content-Length" in self.headers:
                            env["CONTENT_LENGTH"] = self.headers["Content-Length"]
                    form = cgi.FieldStorage(
                        fp=body_fp,
                        headers=self.headers,
                        environ=env,
                    )
                    items = form["files"] if "files" in form else []
                    if not isinstance(items, list):
                        items = [items]
                    saved_paths = []
                    for it in items:
                        if getattr(it, "filename", None):
                            dest = _safe_dest_path(mgr.inbox_dir, it.filename)
                            with open(dest, "wb") as out:
                                while chunk := it.file.read(65536):
                                    out.write(chunk)
                            saved_paths.append(dest)
                    if saved_paths:
                        mgr.add_paths(saved_paths)
                        mgr.files_received.emit(saved_paths)
                        try:
                            if shutil.which("notify-send"):
                                names = ", ".join(os.path.basename(p) for p in saved_paths[:3])
                                if len(saved_paths) > 3:
                                    names += f" (+{len(saved_paths) - 3} lainnya)"
                                subprocess.Popen([
                                    "notify-send", "-a", "Snorch Drop",
                                    f"📥 {len(saved_paths)} file diterima dari HP",
                                    f"{names}\nTersimpan di ~/Downloads/Snorch"
                                ])
                        except Exception:
                            pass
                    resp = json.dumps({"ok": True, "count": len(saved_paths)}).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(resp)))
                    self.end_headers()
                    self.wfile.write(resp)
                except Exception as exc:
                    err = json.dumps({"ok": False, "error": str(exc)}).encode("utf-8")
                    self.send_response(500)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(err)))
                    self.end_headers()
                    self.wfile.write(err)

            def do_GET(self):
                if not self._check_auth():
                    self.send_error(403, "Invalid Snorch Pairing Token")
                    return
                path = urllib.parse.urlparse(self.path).path
                if path in ("/", ""):
                    total_sz = sum(f["size"] for f in mgr.staged_files)
                    rows = []
                    for i, f in enumerate(mgr.staged_files):
                        safe_n = _html.escape(f["name"])
                        ext = os.path.splitext(f["name"])[1].lower()
                        preview_btn = (
                            f'<a class="btn-prev" href="/preview/{i}" target="_blank">Lihat</a>'
                            if ext in (_IMG_EXTS | {".pdf"} | _VID_EXTS | _AUD_EXTS)
                            else ""
                        )
                        rows.append(
                            f'<div class="item">'
                            f'{_thumb_html(i, f["name"])}'
                            f'<div class="meta"><div class="name">{safe_n}</div>'
                            f'<div class="size">{format_bytes(f["size"])}</div></div>'
                            f'<div class="actions">{preview_btn}<a class="btn" href="/dl/{i}">Unduh</a></div>'
                            f'</div>'
                        )
                    zip_link = (
                        f'<a class="btn-all" href="/dl-all">⬇ Unduh Semua ({len(mgr.staged_files)} file • {format_bytes(total_sz)})</a>'
                        if len(mgr.staged_files) > 1
                        else ""
                    )
                    laptop_section = (
                        f'<div class="sec-title">Dari Laptop ({len(mgr.staged_files)} file • {format_bytes(total_sz)})</div>{zip_link}{"".join(rows)}'
                        if mgr.staged_files
                        else '<div class="empty-note">Belum ada file dibagikan dari laptop.</div>'
                    )
                    html = f"""<!doctype html>
<html lang="id"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Snorch Wi-Fi Drop</title>
<style>
*{{box-sizing:border-box}}
body{{margin:0;padding:18px;font-family:-apple-system,BlinkMacSystemFont,sans-serif;background:#0d080c;color:#f4f4f5}}
.card{{max-width:480px;margin:0 auto;background:rgba(255,255,255,0.05);border:1px solid rgba(255,111,165,0.35);border-radius:22px;padding:18px}}
h2{{margin:0 0 4px;font-size:18px;color:#ff6fa5}}
p{{margin:0 0 14px;font-size:12px;color:#a1a1aa}}
.upload-box{{display:block;text-align:center;padding:16px 12px;margin-bottom:14px;border-radius:16px;border:1.5px dashed rgba(255,111,165,0.55);background:rgba(255,77,141,0.10);cursor:pointer}}
.upload-box strong{{display:block;font-size:14px;color:#fff;margin-bottom:3px}}
.upload-box span{{font-size:11px;color:#d4d4d8}}
.prog{{display:none;margin-bottom:14px;padding:10px 12px;border-radius:12px;background:rgba(255,255,255,0.06);font-size:12px;color:#ff9ec3}}
.sec-title{{font-size:12px;font-weight:700;color:#d4d4d8;margin:6px 0 10px}}
.empty-note{{text-align:center;font-size:12px;color:#71717a;padding:8px 0 2px}}
.btn-all{{display:block;text-align:center;background:linear-gradient(135deg,#ff4d8d,#c084fc);color:#fff;text-decoration:none;font-weight:700;padding:11px;border-radius:14px;margin-bottom:14px;font-size:13px}}
.item{{display:flex;align-items:center;gap:11px;padding:9px 11px;background:rgba(255,255,255,0.04);border:1px solid rgba(255,255,255,0.08);border-radius:14px;margin-bottom:9px}}
.thumb-link{{flex-shrink:0;display:block;width:46px;height:46px;border-radius:10px;overflow:hidden;border:1px solid rgba(255,255,255,0.16)}}
.thumb-img{{width:46px;height:46px;object-fit:cover;display:block}}
.thumb-badge{{flex-shrink:0;width:46px;height:46px;border-radius:10px;display:flex;align-items:center;justify-content:center;font-size:11px;font-weight:800;color:#fff;letter-spacing:0.4px}}
.meta{{min-width:0;flex:1}}
.name{{font-size:13px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
.size{{font-size:11px;color:#a1a1aa;margin-top:2px}}
.actions{{display:flex;gap:6px;flex-shrink:0}}
.btn-prev{{background:rgba(255,255,255,0.09);border:1px solid rgba(255,255,255,0.18);color:#e4e4e7;text-decoration:none;padding:7px 10px;border-radius:10px;font-size:12px;font-weight:600}}
.btn{{background:rgba(255,111,165,0.22);border:1px solid rgba(255,111,165,0.5);color:#ff9ec3;text-decoration:none;padding:7px 12px;border-radius:10px;font-size:12px;font-weight:700}}
</style></head><body>
<div class="card">
<h2>Snorch Wi-Fi Drop</h2>
<p>Kirim langsung ke ~/Downloads/Snorch &amp; rak laptop</p>
<label class="upload-box">
  <input id="picker" type="file" multiple style="display:none">
  <strong>⬆ Kirim File dari HP ke Laptop</strong>
  <span>Ketuk untuk pilih foto, video, atau dokumen</span>
</label>
<div id="status" class="prog"></div>
{laptop_section}
</div>
<script>
const picker = document.getElementById('picker');
const statusEl = document.getElementById('status');
picker.addEventListener('change', () => {{
  if (!picker.files.length) return;
  const fd = new FormData();
  for (const f of picker.files) fd.append('files', f);
  statusEl.style.display = 'block';
  statusEl.textContent = 'Mengirim ' + picker.files.length + ' file...';
  const xhr = new XMLHttpRequest();
  xhr.open('POST', '/upload');
  xhr.upload.onprogress = (e) => {{
    if (e.lengthComputable) {{
      const pct = Math.round((e.loaded / e.total) * 100);
      statusEl.textContent = 'Mengunggah ke laptop... ' + pct + '%';
    }}
  }};
  xhr.onload = () => {{
    if (xhr.status === 200) {{
      statusEl.textContent = '✓ Terkirim! Tersimpan di Downloads/Snorch & rak laptop.';
      setTimeout(() => location.reload(), 900);
    }} else {{
      statusEl.textContent = 'Gagal mengirim file (' + xhr.status + ')';
    }}
  }};
  xhr.onerror = () => {{ statusEl.textContent = 'Koneksi ke laptop terputus.'; }};
  xhr.send(fd);
}});
</script>
</body></html>"""
                    body = html.encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                elif path == "/api/files":
                    items = [
                        {"idx": i, "name": f["name"], "size": f["size"], "size_fmt": format_bytes(f["size"])}
                        for i, f in enumerate(mgr.staged_files)
                    ]
                    body = json.dumps({"host": socket.gethostname(), "files": items}).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                elif path.startswith("/preview/"):
                    try:
                        item = mgr.staged_files[int(path.split("/")[-1])]
                        fp = item["path"]
                        mime = mimetypes.guess_type(fp)[0] or "application/octet-stream"
                        self.send_response(200)
                        self.send_header("Content-Type", mime)
                        self.send_header("Content-Disposition", "inline")
                        self.send_header("Content-Length", str(os.path.getsize(fp)))
                        self.end_headers()
                        with open(fp, "rb") as f:
                            while chunk := f.read(65536):
                                self.wfile.write(chunk)
                    except Exception:
                        self.send_error(404)
                elif path.startswith("/dl/"):
                    try:
                        item = mgr.staged_files[int(path.split("/")[-1])]
                        fp = item["path"]
                        self.send_response(200)
                        self.send_header("Content-Type", mimetypes.guess_type(fp)[0] or "application/octet-stream")
                        self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{urllib.parse.quote(item['name'])}")
                        self.send_header("Content-Length", str(os.path.getsize(fp)))
                        self.end_headers()
                        with open(fp, "rb") as f:
                            while chunk := f.read(65536):
                                self.wfile.write(chunk)
                    except Exception:
                        self.send_error(404)
                elif path == "/dl-all":
                    buf = io.BytesIO()
                    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as zf:
                        for it in mgr.staged_files:
                            if os.path.isfile(it["path"]):
                                zf.write(it["path"], arcname=it["name"])
                    data = buf.getvalue()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/zip")
                    self.send_header("Content-Disposition", 'attachment; filename="SnorchDrop.zip"')
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                else:
                    self.send_error(404)

        for p in range(base_port, base_port + 25):
            try:
                srv = ThreadingHTTPServer(("0.0.0.0", p), Handler)
                srv.daemon_threads = True
                self._server = srv
                self._active_port = p
                self._share_url = f"http://{get_local_wifi_ip()}:{p}"
                self._is_serving = True
                if getattr(self, "_tunnel_url", ""):
                    threading.Thread(target=self._publish_tunnel_presence, args=("online",), daemon=True).start()
                threading.Thread(target=srv.serve_forever, daemon=True).start()
                threading.Thread(target=self._udp_beacon_loop, args=(p,), daemon=True).start()
                self.server_state_changed.emit(True, self.get_pairing_qr_payload())
                return self._share_url
            except OSError:
                continue
        return ""

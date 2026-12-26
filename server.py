"""lan-share - one-click static file download server.

Serves a directory over HTTP with directory listing, GET/HEAD and Range
(resume) support. Defaults: bind 0.0.0.0, port 10001, root ./shared.
Logs one line per request to ./access.log.

Usage: python server.py [--bind 0.0.0.0] [--port 10001] [--root DIR] [--log FILE]
"""
import argparse
import html
import os
import posixpath
import socket
import sys
import time
import urllib.parse
from email.utils import formatdate
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

CHUNK = 1024 * 256


def local_ipv4_addresses():
    """This host's IPv4 addresses, for the console banner only (never written to files)."""
    ips = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except OSError:
        pass
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(("192.0.2.1", 9))
            ips.add(s.getsockname()[0])
        finally:
            s.close()
    except OSError:
        pass
    return sorted(ips)


def parse_range(header, size):
    """Return (start, end_inclusive) for a single usable byte range, else None."""
    if not header or not header.startswith("bytes="):
        return None
    spec = header[len("bytes="):].split(",")[0].strip()
    if "-" not in spec:
        return None
    lo, hi = spec.split("-", 1)
    try:
        if lo == "":
            n = int(hi)
            if n <= 0:
                return None
            start, end = max(0, size - n), size - 1
        else:
            start = int(lo)
            end = int(hi) if hi else size - 1
    except ValueError:
        return None
    if start > end or start >= size:
        return None
    return start, min(end, size - 1)


class Handler(BaseHTTPRequestHandler):
    server_version = "lan-share/1.1"
    protocol_version = "HTTP/1.1"
    root = None
    log_path = None

    def send_response(self, code, message=None):
        # No Server header: avoid leaking software/version fingerprint.
        self.log_request(code)
        self.send_response_only(code, message)
        self.send_header("Date", self.date_time_string())

    def log_message(self, fmt, *args):
        line = "%s %s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), self.client_address[0], fmt % args)
        try:
            with open(self.log_path, "a", encoding="utf-8") as f:
                f.write(line)
        except OSError:
            pass

    def _resolve(self):
        path = urllib.parse.unquote(urllib.parse.urlsplit(self.path).path)
        norm = posixpath.normpath(path)
        rel = "" if norm in (".", "/") else norm.lstrip("/")
        full = os.path.realpath(os.path.join(self.root, rel))
        root_real = os.path.realpath(self.root)
        if full != root_real and not full.startswith(root_real + os.sep):
            return None, None
        return rel, full

    def _send_error(self, code, msg):
        body = ("%d %s\n" % (code, msg)).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _listing(self, rel, full):
        try:
            names = sorted(os.listdir(full), key=lambda n: (not os.path.isdir(os.path.join(full, n)), n.lower()))
        except OSError:
            self._send_error(403, "Forbidden")
            return
        base = "/" + (rel + "/" if rel else "")
        items = []
        for name in names:
            child = os.path.join(full, name)
            try:
                st = os.stat(child)
            except OSError:
                continue
            isdir = os.path.isdir(child)
            href = base + urllib.parse.quote(name) + ("/" if isdir else "")
            size = "" if isdir else "%.1f KB" % (st.st_size / 1024.0)
            mtime = time.strftime("%Y-%m-%d %H:%M", time.localtime(st.st_mtime))
            items.append(
                '<li><a href="%s">%s</a> <span>%s %s</span></li>'
                % (href, html.escape(name + ("/" if isdir else "")), html.escape(mtime), size)
            )
        up = '<p><a href="../">.. (up)</a></p>' if rel else ""
        crumbs = ['<a href="/">lan-share</a>']
        parts = rel.split("/") if rel else []
        for i, part in enumerate(parts):
            crumbs.append('<a href="/%s/">%s</a>' % (urllib.parse.quote("/".join(parts[: i + 1])), html.escape(part)))
        if not items:
            items.append('<li class="empty">(empty directory)</li>')
        body = ("<!doctype html><meta charset='utf-8'><title>lan-share /%s</title>"
                "<style>body{font-family:system-ui,sans-serif;margin:2em}"
                "ul{list-style:none;padding:0}li{margin:.35em 0}"
                "span{color:#666;font-size:.9em;margin-left:1em}</style>"
                "<h3>%s</h3>%s<ul>%s</ul>"
                % (html.escape(rel), " / ".join(crumbs), up, "".join(items))).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_GET(self):
        rel, full = self._resolve()
        if full is None:
            self._send_error(403, "Forbidden")
            return
        if os.path.isdir(full):
            path = urllib.parse.urlsplit(self.path).path
            if not path.endswith("/"):
                loc = path + "/"
                q = urllib.parse.urlsplit(self.path).query
                if q:
                    loc += "?" + q
                self.send_response(301)
                self.send_header("Location", loc)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            self._listing(rel, full)
            return
        if not os.path.isfile(full):
            self._send_error(404, "Not Found")
            return
        size = os.path.getsize(full)
        rng = parse_range(self.headers.get("Range"), size)
        if self.headers.get("Range") and rng is None:
            self.send_response(416)
            self.send_header("Content-Range", "bytes */%d" % size)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        start, end = rng if rng else (0, size - 1)
        length = end - start + 1
        self.send_response(206 if rng else 200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(length))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Last-Modified", formatdate(os.path.getmtime(full), usegmt=True))
        if rng:
            self.send_header("Content-Range", "bytes %d-%d/%d" % (start, end, size))
        self.end_headers()
        if self.command == "HEAD":
            return
        try:
            with open(full, "rb") as f:
                f.seek(start)
                remaining = length
                while remaining > 0:
                    chunk = f.read(min(CHUNK, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_HEAD(self):
        self.do_GET()


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser()
    ap.add_argument("--bind", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=10001)
    ap.add_argument("--root", default=os.path.join(here, "shared"))
    ap.add_argument("--log", default=None)
    a = ap.parse_args()
    root = os.path.realpath(a.root)
    if not os.path.isdir(root):
        os.makedirs(root, exist_ok=True)
    Handler.root = root
    Handler.log_path = a.log or os.path.join(here, "access.log")
    httpd = ThreadingHTTPServer((a.bind, a.port), Handler)
    httpd.daemon_threads = True
    print("lan-share listening on %s:%d  root=%s" % (a.bind, a.port, root))
    print("reachable at:")
    print("  http://127.0.0.1:%d/" % a.port)
    for ip in local_ipv4_addresses():
        print("  http://%s:%d/" % (ip, a.port))
    print("log: %s" % Handler.log_path)
    print("close this window or press Ctrl+C to stop.")
    sys.stdout.flush()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()

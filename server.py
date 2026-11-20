#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
@author: duanwei
AI 配置统一管理台（本地单机版）
启动: python3 server.py [--port 8420]
"""
import argparse
import json
import mimetypes
import os
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))

from app import router, scanner, settings  # noqa: E402

WEB_DIR = BASE_DIR / "web"
MIME_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
    ".woff2": "font/woff2",
}
ALLOWED_HOSTS = {"127.0.0.1", "localhost", "::1"}


class ControlCenterHandler(BaseHTTPRequestHandler):
    server_version = "AIControlCenter/1.0"

    def log_message(self, fmt, *args):
        if os.environ.get("AI_CONTROL_VERBOSE") == "1":
            super().log_message(fmt, *args)

    def _check_host(self):
        host = (self.headers.get("Host") or "").split(":")[0]
        if host and host not in ALLOWED_HOSTS:
            self._send_json(403, {"ok": False, "error": "仅允许本地访问"})
            return False
        return True

    def _send_json(self, status, payload, headers=None):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _send_bytes(self, status, headers, body):
        self.send_response(status)
        for key, value in headers.items():
            self.send_header(key, value)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _send_file(self, path, content_type=None, download=False):
        try:
            size = path.stat().st_size
            self.send_response(200)
            self.send_header("Content-Type", content_type or MIME_TYPES.get(path.suffix, "application/octet-stream"))
            self.send_header("Content-Length", str(size))
            if download:
                self.send_header("Content-Disposition", f'attachment; filename="{path.name}"')
            self.end_headers()
            with path.open("rb") as handle:
                while True:
                    chunk = handle.read(65536)
                    if not chunk:
                        break
                    self.wfile.write(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _read_body(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return b""
        if length > 20 * 1024 * 1024:
            raise ValueError("请求体过大")
        return self.rfile.read(length)

    def _handle_api(self, method):
        parsed = urlparse(self.path)
        try:
            body = self._read_body() if method in ("POST", "PUT") else b""
            status, headers, payload = router.handle_request(method, parsed.path, parse_qs(parsed.query), body)
        except router.ApiError as error:
            self._send_json(error.status, {"ok": False, "error": error.message})
            return
        except Exception as error:  # noqa: BLE001
            self._send_json(500, {"ok": False, "error": f"服务端异常: {error}"})
            return

        if isinstance(payload, Path):
            self._send_file(payload, headers.get("Content-Type"), download=True)
            return
        self._send_bytes(status, headers, payload)

    def do_GET(self):
        if not self._check_host():
            return
        parsed = urlparse(self.path)
        if parsed.path.startswith("/api/"):
            self._handle_api("GET")
            return
        relative = parsed.path.lstrip("/") or "index.html"
        if ".." in Path(relative).parts:
            self._send_json(400, {"ok": False, "error": "非法路径"})
            return
        target = (WEB_DIR / relative).resolve()
        if WEB_DIR.resolve() not in target.parents and target != WEB_DIR.resolve():
            self._send_json(400, {"ok": False, "error": "非法路径"})
            return
        if target.is_file():
            self._send_file(target)
            return
        index = WEB_DIR / "index.html"
        if index.is_file():
            self._send_file(index)
            return
        self._send_json(404, {"ok": False, "error": "页面不存在"})

    def do_POST(self):
        if not self._check_host():
            return
        if self.path.startswith("/api/"):
            self._handle_api("POST")
            return
        self._send_json(404, {"ok": False, "error": "接口不存在"})

    def do_PUT(self):
        if not self._check_host():
            return
        self._handle_api("PUT")


def main():
    parser = argparse.ArgumentParser(description="AI 配置统一管理台")
    parser.add_argument("--port", type=int, default=8420)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--open", action="store_true", help="启动后自动打开浏览器")
    args = parser.parse_args()

    settings.ensure_app_dirs()
    scanner.clear_cache()
    server = None
    last_error = None
    for offset in range(12):
        candidate_port = args.port + offset
        try:
            server = ThreadingHTTPServer((args.host, candidate_port), ControlCenterHandler)
            args.port = candidate_port
            break
        except OSError as error:
            last_error = error
    if server is None:
        print(f"启动失败，端口 {args.port}~{args.port + 11} 均不可用: {last_error}")
        raise SystemExit(1)
    server.daemon_threads = True
    url = f"http://{args.host}:{args.port}"
    print("=" * 58)
    print("  AI 控制台 已启动")
    print(f"  访问地址: {url}")
    print(f"  技能主库: {settings.MASTER_SKILLS}")
    print(f"  备份目录: {settings.BACKUP_DIR}")
    print("  按 Ctrl+C 停止")
    print("=" * 58)
    if args.open:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()

"""Local stand-in for the dead PWND backend (api.pwnd.com), on 127.0.0.1 only. Answers come from routes.py."""
import json
import os
import re
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

import routes
from paths import LOG, ensure
from redact import redact
from version import PORT, VERSION

MAX_LOG = 2 * 1024 * 1024
_log_lock, _handle_lock = threading.Lock(), threading.Lock()
verbose = False


def log(line):
    with _log_lock:
        try:
            if os.path.exists(LOG) and os.path.getsize(LOG) > MAX_LOG:
                os.replace(LOG, LOG + '.old')
            with open(LOG, 'a', encoding='utf-8') as f:
                f.write(time.strftime('%Y-%m-%d %H:%M:%S ') + redact(line) + '\n')
        except OSError:
            pass                      # logging must never break a request


def _is_polling(method, path):
    """The client asks these every few seconds (and looks up every Steam friend); they would bury everything else."""
    parts = path.strip('/').split('/')
    return method == 'GET' and (parts[-1] in ('stats', 'heartbeat', 'notifications', 'time', 'wallet', 'version')
                                or parts[0] in ('players', 'parties') and len(parts) == 2 or path == '/players')


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def _body(self):
        if 'chunked' in (self.headers.get('Transfer-Encoding') or '').lower():
            raw = b''
            while True:
                size = int(self.rfile.readline().split(b';')[0].strip() or b'0', 16)
                if size == 0:
                    while self.rfile.readline().strip():
                        pass                              # trailers
                    return raw
                raw += self.rfile.read(size)
                self.rfile.readline()                     # line break after the chunk
        n = int(self.headers.get('Content-Length') or 0)
        return self.rfile.read(n) if n else b''

    def _handle(self):
        raw = self._body()
        url = urlsplit(self.path)
        try:
            body = json.loads(raw) if raw else None
        except ValueError:
            body = raw.decode('utf-8', 'replace')
        # the client puts a junk segment ("/WindowsEngine.ini", sometimes "/DefaultEngine.ini") in front of every path
        path = re.sub(r'^/\w+\.ini(?=/|$)', '', url.path) or '/'
        try:
            if self.headers.get('Origin'):                # a web page in a browser; the game never sends this
                status, payload = 403, {'message': 'not for browsers'}
            else:
                with _handle_lock:                        # one at a time: handlers read, change and write the saves
                    status, payload = routes.handle(self.command, path, parse_qs(url.query), body)
                    while routes.NOTES:
                        log(routes.NOTES.pop(0))
        except Exception as e:
            log(f'ERROR in {self.command} {path}\n{traceback.format_exc()}')
            status, payload = 500, {'httpStatusCode': 500, 'errorCode': 'SERVER_ERROR', 'message': repr(e)}
        out = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        if verbose or status >= 400 or not _is_polling(self.command, path):
            log(f'{self.command} {path}{"?" + url.query if url.query else ""} -> {status}')
        if verbose:
            log(f'   in  {json.dumps(body)[:3000]}\n   out {out[:3000].decode("utf-8", "replace")}')
        try:
            self.send_response(status)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(out)))
            self.end_headers()
            self.wfile.write(out)
        except ConnectionError:
            pass                                          # the game closed the connection

    do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = _handle

    def log_message(self, *args):
        pass


class Server(ThreadingHTTPServer):
    # on Windows, address reuse would let two copies listen on the port at once
    allow_reuse_address = False
    daemon_threads = True


def _exit_with(pid):
    """Stop when the launcher that started us is gone, even if it crashed."""
    import ctypes
    k = ctypes.windll.kernel32
    k.OpenProcess.restype = ctypes.c_void_p
    h = k.OpenProcess(0x00100000, False, pid)             # SYNCHRONIZE
    if h:
        k.WaitForSingleObject(ctypes.c_void_p(h), 0xFFFFFFFF)
    log('launcher closed, stopping')
    os._exit(0)


def run(port=PORT, parent=None, be_verbose=False):
    global verbose
    verbose = be_verbose
    ensure()
    try:
        srv = Server(('127.0.0.1', port), Handler)
    except OSError:
        print(f'FAIL Port {port} is in use by another program. Close it, then start again.', flush=True)
        return 3
    log(f'=== server {VERSION} on 127.0.0.1:{port}')
    if parent:
        threading.Thread(target=_exit_with, args=(parent,), daemon=True).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0

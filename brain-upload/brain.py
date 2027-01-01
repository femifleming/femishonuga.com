#!/usr/bin/env python3
"""Run from your website folder:  python3 brain.py
Then open http://localhost:8765/femi-brain-3d.html
Speaks with macOS `say -v Whisper`; up to three voices overlap. Listens on this Mac only."""
import http.server, subprocess, threading, urllib.parse
ALLOWED = {None, "http://localhost:8765", "http://127.0.0.1:8765", "https://femishonuga.com"}
voices = threading.Semaphore(3)

class H(http.server.SimpleHTTPRequestHandler):
    def cors(self):
        o = self.headers.get("Origin")
        if o and o in ALLOWED:
            self.send_header("Access-Control-Allow-Origin", o)
            self.send_header("Access-Control-Allow-Headers", "X-Brain")
            self.send_header("Access-Control-Allow-Private-Network", "true")

    def reply(self, code):
        self.send_response(code); self.cors(); self.send_header("Content-Length", "0"); self.end_headers()

    def do_OPTIONS(self):
        self.reply(204 if self.headers.get("Origin") in ALLOWED else 403)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        if u.path not in ("/ping", "/say"):
            return super().do_GET()
        # the custom header stops other websites from making your Mac talk
        if self.headers.get("X-Brain") != "1" or self.headers.get("Origin") not in ALLOWED:
            return self.reply(403)
        text = urllib.parse.parse_qs(u.query).get("t", [""])[0][:220]
        if u.path == "/say" and text and voices.acquire(blocking=False):
            def talk():
                try: subprocess.run(["say", "-v", "Whisper", "--", text])
                finally: voices.release()
            threading.Thread(target=talk, daemon=True).start()
        self.reply(204)

    def log_message(self, *a): pass

print("Open http://localhost:8765/femi-brain-3d.html")
http.server.ThreadingHTTPServer(("127.0.0.1", 8765), H).serve_forever()

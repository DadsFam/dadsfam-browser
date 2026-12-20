#!/usr/bin/env python3
"""A small stand-in for GitHub's releases, for the update tests. It serves one release from a folder:

    tests/fake_github.py FOLDER VERSION [PORT]       (prints the port it listens on, then serves until stopped)

    GET /repos/DadsFam/dadsfam-browser/releases/latest            the release, as GitHub's API describes it
    GET /DadsFam/dadsfam-browser/releases/download/vVERSION/NAME  a file of FOLDER

Every request is written to requests.log beside FOLDER. FOLDER/control.json, when it is there, is read again for every request and changes the answers:
    {"tag": "v9.9.9"}            another tag
    {"url_prefix": "https://evil.example/"}   download addresses that aren't GitHub's
    {"redirect": "https://evil.example/x"}    every download is sent on to another address
    {"big": true}                an API answer bigger than the browser takes
    {"status": 500}              every answer is an error
    {"draft": true}              a draft release
Only 127.0.0.1 is listened on.
"""
import http.server
import json
import os
import sys

FOLDER, VERSION = sys.argv[1], sys.argv[2]
PORT = int(sys.argv[3]) if len(sys.argv) > 3 else 0
LOG = os.environ.get("FAKE_GITHUB_LOG", os.path.dirname(os.path.abspath(FOLDER)))   # requests.log, beside FOLDER
REPO = "DadsFam/dadsfam-browser"


def control():
    try:
        with open(os.path.join(FOLDER, "control.json")) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, code, body=b"", kind="application/octet-stream", headers=()):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        for k, v in headers:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        with open(os.path.join(LOG, "requests.log"), "a") as f:
            f.write(self.path + "\n")
        c = control()
        base = f"http://127.0.0.1:{self.server.server_port}"
        if c.get("status"):
            return self.send(int(c["status"]), b"no")
        if self.path == f"/repos/{REPO}/releases/latest":
            tag = c.get("tag", f"v{VERSION}")
            prefix = c.get("url_prefix", f"{base}/{REPO}/releases/download/{tag}/")
            names = sorted(n for n in os.listdir(FOLDER) if n != "control.json")
            body = {"tag_name": tag, "name": f"DadsFam Browser {tag}", "draft": bool(c.get("draft")), "prerelease": False,
                    "html_url": f"{base}/{REPO}/releases/tag/{tag}",
                    "assets": [{"name": n, "size": os.path.getsize(os.path.join(FOLDER, n)), "browser_download_url": prefix + n} for n in names]}
            data = json.dumps(body).encode()
            if c.get("big"):
                data = json.dumps({**body, "padding": "x" * (3 << 20)}).encode()
            return self.send(200, data, "application/json")
        start = f"/{REPO}/releases/download/"
        if self.path.startswith(start):
            if c.get("redirect"):
                return self.send(302, b"", headers=[("Location", c["redirect"])])
            tag, _, name = self.path[len(start):].partition("/")
            path = os.path.join(FOLDER, name)
            if "/" in name or name == "control.json" or not os.path.isfile(path):
                return self.send(404, b"no such file")
            with open(path, "rb") as f:
                return self.send(200, f.read())
        return self.send(404, b"no")


class Server(http.server.ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        pass                                  # the browser hangs up on answers it doesn't want: that is the point


server = Server(("127.0.0.1", PORT), Handler)
print(server.server_port, flush=True)
server.serve_forever()

#!/usr/bin/env python3
"""A stand-in for GitHub's releases, for the update tests, that answers the way GitHub does. It serves one release from a
folder:

    tests/fake_github.py FOLDER VERSION [PORT]

It prints two ports, one per line, then serves until stopped: the first plays api.github.com and github.com
(DADSFAM_UPDATE_TEST), the second GitHub's file store, release-assets.githubusercontent.com (DADSFAM_UPDATE_TEST_FILES).

    GET /repos/DadsFam/dadsfam-browser/releases/latest            the release, as GitHub's API describes it, with GitHub's
                                                                  rate limit: 60 questions an hour, then 403 and when to come back
    GET /DadsFam/dadsfam-browser/releases/download/vVERSION/NAME  never the file: "302 Found", on to a signed address in the
                                                                  file store that is only good for a few minutes, as GitHub
                                                                  does. Cookies come along, and must never come back.
    GET /github-production-release-asset/ID/UUID?...&se=...&sig=...   the file (403 when the address isn't one that was handed
                                                                  out, or has run out; 206 for a part)

Every request is written to requests.log beside FOLDER, one line each; a request that carries a cookie or a password is
written once more as "COOKIE ..." or "AUTH ...". FOLDER/control.json, when it is there, is read again for every request
and changes the answers:
    {"tag": "v9.9.9"}                     another tag
    {"url_prefix": "https://evil.example/"}   download addresses that aren't GitHub's
    {"redirect": "https://evil.example/x"}    github.com sends every download on to another address instead
    {"second_hop": "https://evil.example/x"}  the file store sends it on once more, to another address
    {"downgrade": true}                   github.com sends it on to the file store's name without a secure connection (http://)
    {"hops": 6}                           this many steps on before the file (GitHub takes one)
    {"expired": true}                     the signed address has run out before it is used
    {"store": "same"}                     the file store answers on the first port (for builds that only know one address)
    {"ratelimit": "primary"}              the API's hourly limit is used up: 403, x-ratelimit-remaining: 0, x-ratelimit-reset
                                          (in 25 minutes, or {"reset_in": SECONDS})
    {"ratelimit": "secondary"}            GitHub's other limit: 429 with retry-after
    {"big": true}                         an API answer bigger than the browser takes
    {"status": 500}                       every answer is an error
    {"draft": true}                       a draft release
Only 127.0.0.1 is listened on.
"""
import base64
import calendar
import email.utils
import hashlib
import hmac
import http.server
import json
import os
import secrets
import sys
import threading
import time
import urllib.parse
import uuid

FOLDER, VERSION = sys.argv[1], sys.argv[2]
PORT = int(sys.argv[3]) if len(sys.argv) > 3 else 0
LOG = os.environ.get("FAKE_GITHUB_LOG", os.path.dirname(os.path.abspath(FOLDER)))   # requests.log, beside FOLDER
REPO, REPO_ID, OWNER_ID = "DadsFam/dadsfam-browser", 987654321, 281978140
SECRET = secrets.token_bytes(32)
LIMIT, WINDOW = 60, 3600
calls, lock = [], threading.Lock()
started = time.time()
servers = {}


def control():
    try:
        with open(os.path.join(FOLDER, "control.json")) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def stamp(t):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


def asset_id(name):
    return int(hashlib.sha256(name.encode()).hexdigest()[:8], 16)


def asset_uuid(name):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"{REPO}/{name}"))


def signature(path, expires):
    return base64.b64encode(hmac.new(SECRET, f"{path}\n{expires}".encode(), hashlib.sha256).digest()).decode()


def store_link(base, name, expired=False):
    """The signed address in the file store that GitHub's 302 points to, shaped like GitHub's own."""
    path = f"/github-production-release-asset/{REPO_ID}/{asset_uuid(name)}"
    expires = stamp(time.time() + (-60 if expired else 300))
    query = urllib.parse.urlencode([
        ("sp", "r"), ("sv", "2018-11-09"), ("sr", "b"), ("spr", "https"), ("se", expires),
        ("rscd", f"attachment; filename={name}"), ("rsct", "application/octet-stream"),
        ("skoid", "96c2d410-5711-43a1-aedd-ab1947aa7ab0"), ("sktid", "398a6654-997b-47e9-b12b-9515b896b4de"),
        ("skt", stamp(started)), ("ske", stamp(started + 3600)), ("sks", "b"), ("skv", "2018-11-09"),
        ("sig", signature(path, expires))])
    return f"{base}{path}?{query}"


def release_json(base, c):
    tag = c.get("tag", f"v{VERSION}")
    prefix = c.get("url_prefix", f"{base}/{REPO}/releases/download/{tag}/")
    names = sorted(n for n in os.listdir(FOLDER) if n != "control.json")
    when = stamp(started - 600)
    uploader = {"login": "DadsFam", "id": OWNER_ID, "node_id": "U_kgDOEGkHHA", "type": "User", "site_admin": False,
                "html_url": f"{base}/DadsFam", "url": f"{base}/users/DadsFam"}
    assets = []
    for n in names:
        p = os.path.join(FOLDER, n)
        with open(p, "rb") as f:
            digest = hashlib.sha256(f.read()).hexdigest()
        assets.append({"url": f"{base}/repos/{REPO}/releases/assets/{asset_id(n)}", "id": asset_id(n), "node_id": f"RA_kwDOWal{asset_id(n)}",
                       "name": n, "label": "", "uploader": uploader, "content_type": "application/octet-stream", "state": "uploaded",
                       "size": os.path.getsize(p), "digest": f"sha256:{digest}", "download_count": 0, "created_at": when, "updated_at": when,
                       "browser_download_url": prefix + n})
    return {"url": f"{base}/repos/{REPO}/releases/1", "assets_url": f"{base}/repos/{REPO}/releases/1/assets",
            "upload_url": f"{base}/repos/{REPO}/releases/1/assets{{?name,label}}", "html_url": f"{base}/{REPO}/releases/tag/{tag}",
            "id": 1, "author": uploader, "node_id": "RE_kwDOWal", "tag_name": tag, "target_commitish": "main",
            "name": f"DadsFam Browser {tag.lstrip('v')}", "draft": bool(c.get("draft")), "immutable": False, "prerelease": False,
            "created_at": when, "updated_at": when, "published_at": when, "assets": assets,
            "tarball_url": f"{base}/repos/{REPO}/tarball/{tag}", "zipball_url": f"{base}/repos/{REPO}/zipball/{tag}",
            "body": "What is new."}


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def send(self, code, body=b"", kind="application/octet-stream", headers=()):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        for k, v in headers:
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def note(self):
        lines = [self.path]
        if self.headers.get("Cookie"):
            lines.append("COOKIE " + self.path)
        if self.headers.get("Authorization"):
            lines.append("AUTH " + self.path)
        with lock, open(os.path.join(LOG, "requests.log"), "a") as f:
            f.write("".join(x + "\n" for x in lines))

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        self.note()
        c = control()
        if c.get("status"):
            return self.send(int(c["status"]), json.dumps({"message": "Server Error", "status": str(c["status"])}).encode(), "application/json; charset=utf-8")
        base, store = f"http://127.0.0.1:{servers['github']}", f"http://127.0.0.1:{servers['store']}"
        if c.get("store") == "same":
            store = base
        path, _, query = self.path.partition("?")
        if path.startswith("/github-production-release-asset/") and (self.server is servers["store_server"] or c.get("store") == "same"):
            return self.asset(path, query, c)
        if self.server is not servers["github_server"]:
            return self.send(404, b'<?xml version="1.0" encoding="utf-8"?><Error><Code>ResourceNotFound</Code></Error>', "application/xml")
        if path.startswith(f"/repos/{REPO}/"):
            return self.api(path, base, c)
        start = f"/{REPO}/releases/download/"
        if path.startswith(start):
            return self.download(path[len(start):], query, base, store, c)
        return self.send(404, b"Not Found", "text/plain; charset=utf-8")

    # ---- api.github.com
    def api(self, path, base, c):
        now = time.time()
        with lock:
            calls[:] = [t for t in calls if t > now - WINDOW]
            calls.append(now)
            used, reset = len(calls), int(calls[0] + WINDOW)
        limit = int(c.get("limit", LIMIT))
        rate = [("x-ratelimit-limit", str(limit)), ("x-ratelimit-remaining", str(max(0, limit - used))), ("x-ratelimit-reset", str(reset)),
                ("x-ratelimit-used", str(min(used, limit))), ("x-ratelimit-resource", "core"), ("x-github-api-version-selected", "2022-11-28"),
                ("x-github-media-type", "github.v3; format=json")]
        kind = "application/json; charset=utf-8"
        if c.get("ratelimit") == "primary" or used > limit:
            body = {"message": "API rate limit exceeded for 127.0.0.1. (But here's the good news: Authenticated requests get a higher rate "
                    "limit. Check out the documentation for more details.)",
                    "documentation_url": "https://docs.github.com/rest/overview/resources-in-the-rest-api#rate-limiting"}
            rate[1] = ("x-ratelimit-remaining", "0")
            if c.get("ratelimit") == "primary":
                rate[2] = ("x-ratelimit-reset", str(int(now) + int(c.get("reset_in", 1500))))
            return self.send(403, json.dumps(body).encode(), kind, rate)
        if c.get("ratelimit") == "secondary":
            body = {"message": "You have exceeded a secondary rate limit. Please wait a few minutes before you try again. If you reach out "
                    "to GitHub Support for help, please include the request ID.",
                    "documentation_url": "https://docs.github.com/free-pro-team@latest/rest/overview/rate-limits-for-the-rest-api#about-secondary-rate-limits"}
            return self.send(429, json.dumps(body).encode(), kind, rate + [("retry-after", "120")])
        if path == f"/repos/{REPO}/releases/latest":
            body = release_json(base, c)
            data = json.dumps(body).encode()
            if c.get("big"):
                data = json.dumps({**body, "padding": "x" * (3 << 20)}).encode()
            etag = 'W/"' + hashlib.sha256(data).hexdigest()[:32] + '"'
            return self.send(200, data, kind, rate + [("cache-control", "public, max-age=60, s-maxage=60"), ("etag", etag),
                                                      ("vary", "Accept, Accept-Encoding, Accept, X-Requested-With")])
        return self.send(404, json.dumps({"message": "Not Found", "documentation_url": "https://docs.github.com/rest", "status": "404"}).encode(), kind, rate)

    # ---- github.com/OWNER/REPO/releases/download/TAG/NAME: never the file itself, always on to the file store
    def download(self, rest, query, base, store, c):
        tag, _, name = rest.partition("/")
        hop = int(dict(urllib.parse.parse_qsl(query)).get("hop", "1"))
        # plain cookies, as github.com hands out: a browser that keeps them sends them back on the next step
        cookies = [("Set-Cookie", f"_gh_sess={secrets.token_urlsafe(24)}; Path=/; HttpOnly; SameSite=Lax"),
                   ("Set-Cookie", f"_octo=GH1.1.{secrets.randbelow(10**9)}.{int(time.time())}; Path=/; Max-Age=31536000; SameSite=Lax"),
                   ("Set-Cookie", "logged_in=no; Path=/; Max-Age=31536000; HttpOnly; SameSite=Lax")]
        file = os.path.join(FOLDER, name)
        # control "missing": one file that the release names, but that answers 404 (taken away after the browser looked)
        if tag != c.get("tag", f"v{VERSION}") or "/" in name or name == "control.json" or not os.path.isfile(file) or name == c.get("missing"):
            return self.send(404, b"Not Found", "text/plain; charset=utf-8", cookies)
        if c.get("redirect"):
            where = c["redirect"]
        elif hop < int(c.get("hops", 1)):
            where = f"{base}/{REPO}/releases/download/{rest}?hop={hop + 1}"
        elif c.get("downgrade"):
            where = store_link("http://release-assets.githubusercontent.com", name)
        else:
            where = store_link(store, name, bool(c.get("expired")))
        return self.send(302, b"", "text/html; charset=utf-8", [("Location", where), ("Cache-Control", "no-cache")] + cookies)

    # ---- release-assets.githubusercontent.com
    def asset(self, path, query, c):
        q = dict(urllib.parse.parse_qsl(query))
        name = q.get("rscd", "").partition("filename=")[2]
        try:
            good = hmac.compare_digest(q.get("sig", ""), signature(path, q.get("se", ""))) and \
                calendar.timegm(time.strptime(q["se"], "%Y-%m-%dT%H:%M:%SZ")) > time.time()
        except (KeyError, ValueError):
            good = False
        if not good:
            return self.send(403, b'<?xml version="1.0" encoding="utf-8"?><Error><Code>AuthenticationFailed</Code>'
                             b'<Message>Server failed to authenticate the request.</Message></Error>', "application/xml")
        if c.get("second_hop"):
            return self.send(302, b"", "text/plain", [("Location", c["second_hop"])])
        file = os.path.join(FOLDER, name)
        if path != f"/github-production-release-asset/{REPO_ID}/{asset_uuid(name)}" or "/" in name or not os.path.isfile(file):
            return self.send(404, b'<?xml version="1.0" encoding="utf-8"?><Error><Code>BlobNotFound</Code></Error>', "application/xml")
        with open(file, "rb") as f:
            data = f.read()
        head = [("Last-Modified", email.utils.formatdate(os.path.getmtime(file), usegmt=True)),
                ("ETag", '"0x8DF' + hashlib.sha256(data).hexdigest()[:12].upper() + '"'),
                ("Content-Disposition", f"attachment; filename={name}"), ("Accept-Ranges", "bytes")]
        r = self.headers.get("Range", "")
        if r.startswith("bytes=") and r[6:].split("-")[0].isdigit():
            first = int(r[6:].split("-")[0])
            if first >= len(data):
                return self.send(416, b"", "application/octet-stream", [("Content-Range", f"bytes */{len(data)}")])
            return self.send(206, data[first:], "application/octet-stream", head + [("Content-Range", f"bytes {first}-{len(data) - 1}/{len(data)}")])
        return self.send(200, data, "application/octet-stream", head)


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        pass                                  # the browser hangs up on answers it doesn't want: that is the point


github = Server(("127.0.0.1", PORT), Handler)
store = Server(("127.0.0.1", 0), Handler)
servers.update(github=github.server_port, store=store.server_port, github_server=github, store_server=store)
print(github.server_port, flush=True)
print(store.server_port, flush=True)
threading.Thread(target=store.serve_forever, daemon=True).start()
github.serve_forever()

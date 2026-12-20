#!/usr/bin/env python3
"""Signs a release: writes SHA256SUMS.sig next to SHA256SUMS.

    tools/sign_release.py OUTDIR PRIVATE_KEY [--public packaging/release-key.pem]

OUTDIR holds the release files. SHA256SUMS is written first (one line per file, sha256sum's own format), then signed
with the DadsFam release key (Ed25519). The private key stays where it is: it is only handed to openssl by its path,
never read, copied or shown here. The signature is checked against the public key in the source before this ends, so
a release can't go out signed with the wrong key.

SHA256SUMS.sig has one line per signature: "ed25519 KEYID BASE64". KEYID is the first 16 hex digits of the SHA-256 of
the 32 bytes of the public key; the browser and install-update look for their own key by it.
"""
import argparse
import base64
import hashlib
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ED25519_DER = bytes.fromhex("302a300506032b6570032100")
NAMES = ("SHA256SUMS", "SHA256SUMS.sig")


def raw_public(pem_bytes):
    lines = [ln.strip() for ln in pem_bytes.decode("ascii").splitlines() if ln.strip() and not ln.startswith("-----")]
    der = base64.b64decode("".join(lines), validate=True)
    if len(der) != 44 or not der.startswith(ED25519_DER):
        sys.exit("not an Ed25519 public key")
    return der[12:]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("outdir")
    ap.add_argument("private_key")
    ap.add_argument("--public", default=os.path.join(ROOT, "packaging", "release-key.pem"))
    a = ap.parse_args()
    if os.stat(a.private_key).st_mode & 0o077:
        sys.exit(f"{a.private_key} can be read by others; it has to be mode 0600")
    public = open(a.public, "rb").read()
    # the private key has to be the partner of the public one in the source
    derived = subprocess.run(["openssl", "pkey", "-in", a.private_key, "-pubout"], capture_output=True, check=True).stdout
    if raw_public(derived) != raw_public(public):
        sys.exit("that private key doesn't belong to the public key in the source")

    files = sorted(n for n in os.listdir(a.outdir) if n not in NAMES and not n.endswith(".md") and os.path.isfile(os.path.join(a.outdir, n)))
    if not files:
        sys.exit("nothing to sign")
    with open(os.path.join(a.outdir, "SHA256SUMS"), "w", encoding="ascii", newline="\n") as f:
        for n in files:
            with open(os.path.join(a.outdir, n), "rb") as g:
                f.write(f"{hashlib.sha256(g.read()).hexdigest()}  {n}\n")

    sums = os.path.join(a.outdir, "SHA256SUMS")
    with tempfile.TemporaryDirectory() as tmp:
        sig = os.path.join(tmp, "sig")
        subprocess.run(["openssl", "pkeyutl", "-sign", "-inkey", a.private_key, "-rawin", "-in", sums, "-out", sig], check=True)
        pub = os.path.join(tmp, "pub.pem")
        open(pub, "wb").write(public)
        subprocess.run(["openssl", "pkeyutl", "-verify", "-pubin", "-inkey", pub, "-rawin", "-in", sums, "-sigfile", sig],
                       check=True, capture_output=True)
        signature = open(sig, "rb").read()
    if len(signature) != 64:
        sys.exit("openssl made a signature of the wrong size")
    keyid = hashlib.sha256(raw_public(public)).hexdigest()[:16]
    with open(os.path.join(a.outdir, "SHA256SUMS.sig"), "w", encoding="ascii", newline="\n") as f:
        f.write(f"ed25519 {keyid} {base64.b64encode(signature).decode()}\n")
    print(f"signed {len(files)} files with key {keyid}")


if __name__ == "__main__":
    main()

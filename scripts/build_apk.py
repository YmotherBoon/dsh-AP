#!/usr/bin/env python3
"""Repack the official DSH Go APK with the rebuilt runtime assets.

Replaces only:
  assets/runtime/rootfs-arm64-v8a.tar.xz  (ZIP_STORED, streamed)
  assets/runtime/manifest.json            (kept deflated)
All other entries keep their original order, metadata and compression method.
The output is an unsigned APK ready for `apktool d --no-src`, rebrand and re-sign.

CLI / env:
  --base-apk    official DSH Go APK (env DSHAP_BASE_APK)
  --rootfs-xz   rebuilt rootfs xz (env DSHAP_ROOTFS_XZ)
  --manifest    rebuilt manifest.json (env DSHAP_MANIFEST)
  --out         output APK path, default build/dsh-AP-base.apk
                (env DSHAP_BASE_OUT)
"""
import argparse
import hashlib
import json
import os
import shutil
import sys
import time
import zipfile

ROOTFS_ENTRY = "assets/runtime/rootfs-arm64-v8a.tar.xz"
MANIFEST_ENTRY = "assets/runtime/manifest.json"
CHUNK = 8 * 1024 * 1024


def env(name, default=None):
    return os.environ.get(name, default)


def sha_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(CHUNK), b""):
            h.update(b)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base-apk", default=env("DSHAP_BASE_APK"), required=env("DSHAP_BASE_APK") is None)
    ap.add_argument("--rootfs-xz", default=env("DSHAP_ROOTFS_XZ"), required=env("DSHAP_ROOTFS_XZ") is None)
    ap.add_argument("--manifest", default=env("DSHAP_MANIFEST"), required=env("DSHAP_MANIFEST") is None)
    ap.add_argument("--out", default=env("DSHAP_BASE_OUT", os.path.join("build", "dsh-AP-base.apk")))
    args = ap.parse_args()
    for label, p in [("base apk", args.base_apk), ("rootfs xz", args.rootfs_xz), ("manifest", args.manifest)]:
        if not os.path.isfile(p):
            raise SystemExit("%s not found: %s" % (label, p))
    man_bytes = open(args.manifest, "rb").read()
    man = json.loads(man_bytes.decode("utf-8"))
    xz_sha = sha_file(args.rootfs_xz)
    xz_size = os.path.getsize(args.rootfs_xz)
    if man.get("rootfsSha256") != xz_sha or man.get("rootfsBytes") != xz_size:
        raise SystemExit("manifest does not match rootfs xz (sha256/size)")
    out = os.path.abspath(args.out)
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    t0 = time.time()
    n = 0
    with zipfile.ZipFile(args.base_apk, "r") as zin:
        names = zin.namelist()
        for req in (ROOTFS_ENTRY, MANIFEST_ENTRY):
            if req not in names:
                raise SystemExit("base APK is missing " + req)
        with zipfile.ZipFile(out, "w") as zout:
            for zi in zin.infolist():
                name = zi.filename
                if name == ROOTFS_ENTRY:
                    ni = zipfile.ZipInfo(name, date_time=zi.date_time)
                    ni.compress_type = zipfile.ZIP_STORED
                    ni.external_attr = zi.external_attr
                    ni.internal_attr = zi.internal_attr
                    ni.create_system = zi.create_system
                    ni.comment = zi.comment
                    with open(args.rootfs_xz, "rb") as src, zout.open(ni, "w") as dst:
                        shutil.copyfileobj(src, dst, CHUNK)
                elif name == MANIFEST_ENTRY:
                    zout.writestr(zi, man_bytes)
                elif zi.is_dir():
                    zout.writestr(zi, b"")
                else:
                    with zin.open(zi) as src, zout.open(zi, "w") as dst:
                        shutil.copyfileobj(src, dst, CHUNK)
                n += 1
            zout.comment = zin.comment
    print("BUILD_APK_OK " + json.dumps({
        "out": out, "entries": n, "bytes": os.path.getsize(out),
        "sha256": sha_file(out), "seconds": round(time.time() - t0, 1),
    }), flush=True)


if __name__ == "__main__":
    main()

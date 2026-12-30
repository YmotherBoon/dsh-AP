"""Repack the official APK with the v2 runtime and manifest (unaligned output).

Every one of the original entries is written in its original order. Only
assets/runtime/rootfs-arm64-v8a.tar.xz (now ZIP_STORED, streamed) and
assets/runtime/manifest.json (deflate, as before) differ in content.
"""
import os
import shutil
import sys
import time
import zipfile

BASE = r"D:\dshgo-mod"
SRC = os.path.join(BASE, "dsh-go-2.3.3-arm64.apk")
DST = os.path.join(BASE, "dsh-go-2.3.3-arm64-bai-permanent-unaligned.apk")
NEW_XZ = os.path.join(BASE, "rootfs-arm64-v8a-mod-v2.tar.xz")
NEW_MAN = open(os.path.join(BASE, "manifest.mod-v2.json"), "rb").read()
ROOTFS_ENTRY = "assets/runtime/rootfs-arm64-v8a.tar.xz"
MANIFEST_ENTRY = "assets/runtime/manifest.json"
EXPECTED_ENTRIES = 816
CHUNK = 8 * 1024 * 1024

t0 = time.time()
n = 0
with zipfile.ZipFile(SRC, "r") as zin, zipfile.ZipFile(DST, "w") as zout:
    if len(zin.infolist()) != EXPECTED_ENTRIES:
        raise SystemExit("source APK entry count %d != %d" % (len(zin.infolist()), EXPECTED_ENTRIES))
    for zi in zin.infolist():
        name = zi.filename
        if name == ROOTFS_ENTRY:
            ni = zipfile.ZipInfo(name, date_time=zi.date_time)
            ni.compress_type = zipfile.ZIP_STORED
            ni.external_attr = zi.external_attr
            ni.internal_attr = zi.internal_attr
            ni.create_system = zi.create_system
            ni.comment = zi.comment
            with open(NEW_XZ, "rb") as src, zout.open(ni, "w") as dst:
                shutil.copyfileobj(src, dst, CHUNK)
        elif name == MANIFEST_ENTRY:
            # Keeps the original ZipInfo, including its deflate compression type.
            zout.writestr(zi, NEW_MAN)
        elif zi.is_dir():
            zout.writestr(zi, b"")
        else:
            with zin.open(zi) as src, zout.open(zi, "w") as dst:
                shutil.copyfileobj(src, dst, CHUNK)
        n += 1
        if n % 100 == 0:
            print("packed", n, "%.1fs" % (time.time() - t0), flush=True)
    zout.comment = zin.comment

if n != EXPECTED_ENTRIES:
    raise SystemExit("packed %d entries, expected %d" % (n, EXPECTED_ENTRIES))
print("APK_V2_REPACK_OK entries", n, "size", os.path.getsize(DST), "path", DST, "%.1fs" % (time.time() - t0), flush=True)

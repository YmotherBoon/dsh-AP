"""Build the v2 rootfs tar/xz and manifest for the permanent profile-fix APK.

Reads the pristine original tar once (streaming), swaps opt/dsh-go/local-web.mjs
for peek/local-web.mod2.mjs, appends two copies of the plugin plus the missing
profile directories, then compresses and writes manifest.mod-v2.json.
No old artifact is overwritten.
"""
import hashlib
import io
import json
import lzma
import os
import re
import sys
import tarfile
import time

BASE = r"D:\dshgo-mod"
SRC = os.path.join(BASE, "rootfs-arm64-v8a.tar")
OUT = os.path.join(BASE, "rootfs-mod-v2.tar")
XZ = os.path.join(BASE, "rootfs-arm64-v8a-mod-v2.tar.xz")
MAN_IN = os.path.join(BASE, "peek", "manifest.orig.json")
MAN_OUT = os.path.join(BASE, "manifest.mod-v2.json")
LW_PATCHED = open(os.path.join(BASE, "peek", "local-web.mod2.mjs"), "rb").read()
PLUGIN = os.path.expanduser(r"~\.dsh\plugins\dsh-infinite-gen-n")
MTIME = 1767225600
EXPECTED_ORIGINAL = 39863
EXPECTED_PLUGIN_ENTRIES = 140
RUNTIME_SUFFIX = "-bai2"
PLUGIN_NAME = "dsh-infinite-gen-n"
PROFILE_DIRS = [
    "root/.dsh/profiles",
    "root/.dsh/profiles/web",
    "root/.dsh/profiles/web/node_modules",
]
PLUGIN_ROOTS = [
    "opt/dsh/node_modules/dsh-infinite-gen-n",
    "root/.dsh/profiles/web/node_modules/dsh-infinite-gen-n",
]

t0 = time.time()

# ---- collect plugin tree first so the count is known before bytes are written
for required in ("package.json", "index.js"):
    if not os.path.isfile(os.path.join(PLUGIN, required)):
        raise SystemExit("plugin source missing " + required)


def collect_plugin(root_arc):
    entries = []  # (arcname, "dir"|"file", fs_path)
    dirnames, filenames = [], []
    for dirpath, dn, fn in os.walk(PLUGIN, followlinks=False):
        dn[:] = sorted(d for d in dn if not os.path.islink(os.path.join(dirpath, d)))
        fn = sorted(f for f in fn if not os.path.islink(os.path.join(dirpath, f)))
        rel = os.path.relpath(dirpath, PLUGIN).replace("\\", "/")
        prefix = root_arc if rel == "." else root_arc + "/" + rel
        for d in dn:
            entries.append((prefix + "/" + d, "dir", None))
        for f in fn:
            entries.append((prefix + "/" + f, "file", os.path.join(dirpath, f)))
    entries.insert(0, (root_arc, "dir", None))
    # os.walk lists a directory before its children; the explicit root goes first.
    if len(entries) != EXPECTED_PLUGIN_ENTRIES:
        raise SystemExit("plugin entry count %d != %d for %s" % (len(entries), EXPECTED_PLUGIN_ENTRIES, root_arc))
    if len(set(e[0] for e in entries)) != len(entries):
        raise SystemExit("duplicate plugin arcnames for " + root_arc)
    return entries


plugin_trees = [(root, collect_plugin(root)) for root in PLUGIN_ROOTS]
plugin_entries_total = sum(len(t) for _, t in plugin_trees)
print("plugin entries per copy:", [len(t) for _, t in plugin_trees], flush=True)

# ---- stream the original tar into the v2 tar
ntf = tarfile.open(OUT, "w", format=tarfile.GNU_FORMAT, encoding="utf-8")
seen = set()
count = 0
replaced = 0
orig_bytes_copied = 0
with tarfile.open(SRC, "r:", encoding="utf-8") as tf:
    for m in tf:
        name = m.name
        if name in seen:
            raise SystemExit("duplicate original member " + name)
        seen.add(name)
        if name == "opt/dsh-go/local-web.mjs":
            if not m.isreg():
                raise SystemExit("local-web.mjs is not a regular file in the source tar")
            data = LW_PATCHED
            m.size = len(data)
            m.mtime = MTIME
            if m.pax_headers:
                m.pax_headers = {k: v for k, v in m.pax_headers.items() if k not in ("size", "mtime")}
            ntf.addfile(m, io.BytesIO(data))
            replaced += 1
            orig_bytes_copied += len(data)
        elif m.isreg():
            f = tf.extractfile(m)
            if f is None:
                raise SystemExit("cannot read " + name)
            ntf.addfile(m, f)
            orig_bytes_copied += m.size
        else:
            ntf.addfile(m)
        count += 1
        if count % 8000 == 0:
            print("copied", count, "%.1fs" % (time.time() - t0), flush=True)

if count != EXPECTED_ORIGINAL:
    raise SystemExit("original member count %d != %d" % (count, EXPECTED_ORIGINAL))
if replaced != 1:
    raise SystemExit("expected exactly one local-web.mjs replacement, got %d" % replaced)
print("original members copied:", count, "replaced:", replaced, "%.1fs" % (time.time() - t0), flush=True)

added = 0


def add_dir(arc):
    global added
    ti = tarfile.TarInfo(arc)
    ti.type = tarfile.DIRTYPE
    ti.mode = 0o755
    ti.uid = 0
    ti.gid = 0
    ti.uname = "root"
    ti.gname = "root"
    ti.mtime = MTIME
    ntf.addfile(ti)
    added += 1


def add_file(arc, path, mode=0o644):
    global added
    data = open(path, "rb").read()
    ti = tarfile.TarInfo(arc)
    ti.type = tarfile.REGTYPE
    ti.mode = mode
    ti.uid = 0
    ti.gid = 0
    ti.uname = "root"
    ti.gname = "root"
    ti.mtime = MTIME
    ti.size = len(data)
    ntf.addfile(ti, io.BytesIO(data))
    added += 1


# Missing profile directories, parent before child.
for d in PROFILE_DIRS:
    if d not in seen:
        parent = d.rsplit("/", 1)[0]
        if parent not in seen:
            raise SystemExit("parent %s missing before %s" % (parent, d))
        add_dir(d)
        seen.add(d)
        print("added dir", d, flush=True)

for root_arc, entries in plugin_trees:
    for arc, kind, fs_path in entries:
        parent = arc.rsplit("/", 1)[0]
        if parent not in seen:
            raise SystemExit("parent %s missing before %s" % (parent, arc))
        if kind == "dir":
            add_dir(arc)
        else:
            add_file(arc, fs_path, 0o644)
        seen.add(arc)

if added != plugin_entries_total + len(PROFILE_DIRS):
    raise SystemExit("unexpected added entry count %d" % added)
ntf.close()
tar_bytes = os.path.getsize(OUT)
print("entries added:", added, "total members:", count + added, "tar bytes:", tar_bytes, "%.1fs" % (time.time() - t0), flush=True)

# ---- hashes of the tar
h = hashlib.sha256()
with open(OUT, "rb") as f:
    for b in iter(lambda: f.read(8 * 1024 * 1024), b""):
        h.update(b)
tar_sha = h.hexdigest()
print("tar sha256", tar_sha, "bytes", tar_bytes, flush=True)

# ---- xz compress (streaming, same settings as the official archive)
t1 = time.time()
with lzma.open(XZ, "wb", preset=6, format=lzma.FORMAT_XZ, check=lzma.CHECK_CRC64) as xz, open(OUT, "rb") as src:
    while True:
        b = src.read(8 * 1024 * 1024)
        if not b:
            break
        xz.write(b)
xz_bytes = os.path.getsize(XZ)
print("xz compressed %.1fs bytes=%d" % (time.time() - t1, xz_bytes), flush=True)
hx = hashlib.sha256()
with open(XZ, "rb") as f:
    for b in iter(lambda: f.read(8 * 1024 * 1024), b""):
        hx.update(b)
xz_sha = hx.hexdigest()
print("xz sha256", xz_sha, "bytes", xz_bytes, flush=True)

# ---- manifest
man = json.load(open(MAN_IN, "r", encoding="utf-8"))
orig_version = man["runtimeVersion"]
new_version = orig_version + RUNTIME_SUFFIX
if not re.fullmatch(r"[A-Za-z0-9._-]+", new_version):
    raise SystemExit("runtimeVersion suffix rejected by EngineUpgrade.validateVersion: " + new_version)
if not orig_version.endswith("-f14c19342b3b"):
    raise SystemExit("unexpected original runtimeVersion " + orig_version)
man["runtimeVersion"] = new_version
man["rootfsSha256"] = xz_sha
man["rootfsBytes"] = xz_bytes
man["tarSha256"] = tar_sha
man["tarBytes"] = tar_bytes
note = (
    " ; mod-v2 permanent profile fix: dsh-infinite-gen-n injected twice in the archive "
    "(opt/dsh/node_modules/dsh-infinite-gen-n as the installation anchor and "
    "root/.dsh/profiles/web/node_modules/dsh-infinite-gen-n as the profile dependency target); "
    "opt/dsh-go/local-web.mjs now ensures dsh.profile.bundles contains "
    "@deepseek-ai/dsh-client-ui-exec-host and dsh-infinite-gen-n, writes top-level "
    "dependencies[\"dsh-infinite-gen-n\"]=\"file:../../plugins/dsh-infinite-gen-n\" even when the "
    "bundles are already complete, and re-materializes the profile-local plugin from the anchor "
    "when absent; no prebuilt profiles/web/package.json"
)
if "mod-v2 permanent profile fix" not in man.get("archiveNotes", ""):
    man["archiveNotes"] = man.get("archiveNotes", "") + note
with open(MAN_OUT, "w", encoding="utf-8", newline="\n") as f:
    json.dump(man, f, ensure_ascii=False, indent=2)
    f.write("\n")
print("manifest written:", MAN_OUT, "runtimeVersion:", new_version, flush=True)
print("ROOTFS_V2_RESULT", json.dumps({
    "tarSha256": tar_sha, "tarBytes": tar_bytes,
    "xzSha256": xz_sha, "xzBytes": xz_bytes,
    "runtimeVersion": new_version,
}, ensure_ascii=False), flush=True)
print("ALL DONE %.1fs" % (time.time() - t0), flush=True)

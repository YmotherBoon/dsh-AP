"""End-to-end verification of the v2 permanent-fix APK and its runtime."""
import hashlib
import io
import json
import os
import re
import sys
import tarfile
import zipfile

BASE = r"D:\dshgo-mod"
FINAL = os.path.join(BASE, "dsh-go-2.3.3-arm64-bai-permanent-signed.apk")
ORIG_APK = os.path.join(BASE, "dsh-go-2.3.3-arm64.apk")
ORIG_TAR = os.path.join(BASE, "rootfs-arm64-v8a.tar")
NEW_TAR = os.path.join(BASE, "rootfs-mod-v2.tar")
NEW_XZ = os.path.join(BASE, "rootfs-arm64-v8a-mod-v2.tar.xz")
MAN_NEW = os.path.join(BASE, "manifest.mod-v2.json")
MAN_ORIG = os.path.join(BASE, "peek", "manifest.orig.json")
PLUGIN = os.path.expanduser(r"~\.dsh\plugins\dsh-infinite-gen-n")
MOD2 = os.path.join(BASE, "peek", "local-web.mod2.mjs")
ROOTFS_ENTRY = "assets/runtime/rootfs-arm64-v8a.tar.xz"
MANIFEST_ENTRY = "assets/runtime/manifest.json"
MTIME = 1767225600
fails = []


def ok(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg, flush=True)
    if not cond:
        fails.append(msg)


def sha_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(8 * 1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()


def sha_stream(f):
    h = hashlib.sha256()
    for b in iter(lambda: f.read(8 * 1024 * 1024), b""):
        h.update(b)
    return h.hexdigest()


# ---------- source plugin manifest of relative paths -> sha256
src_files = {}
src_dirs = []
for dirpath, dn, fn in os.walk(PLUGIN, followlinks=False):
    dn[:] = sorted(d for d in dn if not os.path.islink(os.path.join(dirpath, d)))
    fn = sorted(f for f in fn if not os.path.islink(os.path.join(dirpath, f)))
    rel = os.path.relpath(dirpath, PLUGIN).replace("\\", "/")
    if rel != ".":
        src_dirs.append(rel)
    for f in fn:
        r = f if rel == "." else rel + "/" + f
        src_files[r] = sha_file(os.path.join(dirpath, f))
ok(len(src_files) == 128 and len(src_dirs) == 11, "plugin source: 128 files + 11 subdirs (+root = 140 entries)")

# ---------- original tar metadata snapshot
orig_meta = {}
with tarfile.open(ORIG_TAR, "r:", encoding="utf-8") as tf:
    for m in tf:
        orig_meta[m.name] = (m.type, m.mode, m.uid, m.gid, m.uname, m.gname, m.mtime, m.size if m.isreg() else None, m.linkname)
ok(len(orig_meta) == 39863, "original tar has 39863 members")

# ---------- APK static checks
UNALIGNED = os.path.join(BASE, "dsh-go-2.3.3-arm64-bai-permanent-unaligned.apk")
zfinal = zipfile.ZipFile(FINAL)
zorig = zipfile.ZipFile(ORIG_APK)
zun = zipfile.ZipFile(UNALIGNED)
nfinal = zfinal.namelist()
norig = zorig.namelist()
nun = zun.namelist()
ok(len(nfinal) == 816, "final APK entry count == 816 (got %d)" % len(nfinal))
ok(len(norig) == 816 and nun == norig, "repacked (pre-sign) APK keeps the original 816 entry names and order")
sig_old = {"META-INF/CERT.SF", "META-INF/CERT.RSA"}
sig_new = {"META-INF/DSHGOMOD.SF", "META-INF/DSHGOMOD.RSA"}
rename = {"META-INF/CERT.SF": "META-INF/DSHGOMOD.SF", "META-INF/CERT.RSA": "META-INF/DSHGOMOD.RSA"}
expected_final = [rename.get(n, n) for n in norig]
ok(nfinal == expected_final, "final APK keeps all 816 entries in original order; only the two v1 signature files are renamed CERT->DSHGOMOD")
ok(sig_new <= set(nfinal), "final APK carries the v1 signature block files DSHGOMOD.SF / DSHGOMOD.RSA")
i_root = zfinal.getinfo(ROOTFS_ENTRY)
i_man = zfinal.getinfo(MANIFEST_ENTRY)
ok(i_root.compress_type == zipfile.ZIP_STORED, "rootfs entry compress_type == 0 (ZIP_STORED)")
ok(i_root.compress_size == i_root.file_size == os.path.getsize(NEW_XZ), "rootfs zip entry stored size == xz file size (%d)" % i_root.file_size)
ok(i_man.compress_type == 8, "manifest entry keeps deflate (compress_type 8)")

# pre-sign repack: only rootfs and manifest differ from the official APK
changed = {ROOTFS_ENTRY, MANIFEST_ENTRY}
bad_un = []
for zi in zorig.infolist():
    if zi.filename in changed:
        continue
    zj = zun.getinfo(zi.filename)
    if zi.compress_type != zj.compress_type or zi.file_size != zj.file_size or zi.CRC != zj.CRC:
        bad_un.append(zi.filename)
        continue
    with zorig.open(zi) as a, zun.open(zj) as b:
        if sha_stream(a) != sha_stream(b):
            bad_un.append(zi.filename)
ok(not bad_un, "pre-sign repack: all 814 untouched entries byte-identical, same compression (%s)" % (bad_un[:3] if bad_un else "ok"))

# final signed APK: every non-runtime, non-v1-signature entry identical to original
skip_final = changed | sig_old | sig_new | {"META-INF/MANIFEST.MF"}
bad = []
for zi in zorig.infolist():
    if zi.filename in skip_final:
        continue
    zj = zfinal.getinfo(zi.filename)
    if zi.compress_type != zj.compress_type or zi.file_size != zj.file_size or zi.CRC != zj.CRC:
        bad.append(zi.filename)
        continue
    with zorig.open(zi) as a, zfinal.open(zj) as b:
        if sha_stream(a) != sha_stream(b):
            bad.append(zi.filename)
ok(not bad, "final APK: all %d non-runtime non-v1-signature entries byte-identical with same compression (%s)" % (len(norig) - len(skip_final), bad[:3] if bad else "ok"))
ok(set(nfinal) - set(norig) == sig_new and set(norig) - set(nfinal) == sig_old, "final vs official APK entry sets differ only by the renamed v1 signature files")

man = json.loads(zfinal.read(MANIFEST_ENTRY).decode("utf-8"))
man_file = json.load(open(MAN_NEW, "r", encoding="utf-8"))
man_orig = json.load(open(MAN_ORIG, "r", encoding="utf-8"))
ok(man == man_file, "APK manifest.json equals manifest.mod-v2.json")
with zfinal.open(i_root) as f:
    actual_rootfs_sha = sha_stream(f)
ok(actual_rootfs_sha == man["rootfsSha256"], "APK rootfs entry sha256 == manifest.rootfsSha256 (%s)" % actual_rootfs_sha)
ok(i_root.file_size == man["rootfsBytes"], "APK rootfs entry size == manifest.rootfsBytes (%d)" % i_root.file_size)
ok(sha_file(NEW_XZ) == man["rootfsSha256"], "on-disk xz sha256 == manifest.rootfsSha256")
ok(os.path.getsize(NEW_XZ) == man["rootfsBytes"], "on-disk xz bytes == manifest.rootfsBytes")
ok(sha_file(NEW_TAR) == man["tarSha256"], "on-disk v2 tar sha256 == manifest.tarSha256 (%s)" % man["tarSha256"])
ok(os.path.getsize(NEW_TAR) == man["tarBytes"], "on-disk v2 tar bytes == manifest.tarBytes (%d)" % man["tarBytes"])
diff = sorted(k for k in set(man) | set(man_orig) if man.get(k) != man_orig.get(k))
ok(set(diff) == {"runtimeVersion", "rootfsSha256", "rootfsBytes", "tarSha256", "tarBytes", "archiveNotes"}, "only expected manifest keys changed: %s" % diff)
rv = man["runtimeVersion"]
ok(rv == "r17-dsh0.3.0-rc.2-node24.22.3-ubuntu24.04.5-f14c19342b3b-bai2", "runtimeVersion == %s" % rv)
ok(bool(re.fullmatch(r"[A-Za-z0-9._-]+", rv)), "runtimeVersion passes EngineUpgrade.validateVersion regex [A-Za-z0-9._-]+")
ok(man["entries"] == man_orig["entries"] and man["uncompressedBytes"] == man_orig["uncompressedBytes"] and man["launch"] == man_orig["launch"] and man["dshVersion"] == man_orig["dshVersion"], "entries/uncompressedBytes/launch/dshVersion untouched")
ok("permanent profile fix" in man["archiveNotes"], "archiveNotes records the permanent profile fix")

# ---------- scan the v2 tar inside the xz (streaming, no extraction to disk)
mod2 = open(MOD2, "rb").read()
targets = {
    "opt/dsh-go/local-web.mjs",
    "opt/dsh/node_modules/dsh-infinite-gen-n/package.json",
    "root/.dsh/profiles/web/node_modules/dsh-infinite-gen-n/package.json",
}
seen = {}
lw = None
lw_meta = None
new_meta = {}
for m in tarfile.open(NEW_XZ, "r:xz", encoding="utf-8"):
    if m.name in new_meta:
        ok(False, "duplicate tar member " + m.name)
    new_meta[m.name] = (m.type, m.mode, m.uid, m.gid, m.uname, m.gname, m.mtime, m.size if m.isreg() else None, m.linkname)
    if m.name in targets and m.isreg():
        seen[m.name] = True
# second streaming pass to read contents of the targets and plugin files
plugin_prefixes = ("opt/dsh/node_modules/dsh-infinite-gen-n/", "root/.dsh/profiles/web/node_modules/dsh-infinite-gen-n/")
plugin_entries = {p: [] for p in plugin_prefixes}
plugin_files_seen = {p: 0 for p in plugin_prefixes}
plugin_bad = []
with tarfile.open(NEW_XZ, "r:xz", encoding="utf-8") as tf:
    for m in tf:
        if m.name == "opt/dsh-go/local-web.mjs":
            lw = tf.extractfile(m).read()
            lw_meta = new_meta[m.name]
        for p in plugin_prefixes:
            if m.name == p[:-1] or m.name.startswith(p):
                rel = "" if m.name == p[:-1] else m.name[len(p):]
                plugin_entries[p].append(rel)
                if m.isreg():
                    plugin_files_seen[p] += 1
                    want = src_files.get(rel)
                    if want is None:
                        plugin_bad.append((p, rel, "unexpected"))
                    else:
                        got = sha_stream(tf.extractfile(m))
                        if got != want:
                            plugin_bad.append((p, rel, "sha mismatch"))

ok(len(new_meta) == 40146, "v2 tar member count == 40146 (got %d)" % len(new_meta))
ok(all(n in new_meta for n in targets), "v2 tar contains the 3 required target members")
ok(lw == mod2, "local-web.mjs content identical to peek/local-web.mod2.mjs (%d bytes)" % len(mod2))
ok(b"dsh-infinite-gen-n" in lw and b"dependencies" in lw and b"file:../../plugins/dsh-infinite-gen-n" in lw, "local-web.mjs contains dsh-infinite-gen-n, dependencies and the profile file: spec")
ok(lw_meta[0] == tarfile.REGTYPE and lw_meta[1] == 0o644 and lw_meta[2:6] == (0, 0, "root", "root") and lw_meta[6] == MTIME, "local-web.mjs mode 0644, uid/gid 0, root/root, mtime %d" % MTIME)
for p in plugin_prefixes:
    ents = plugin_entries[p]
    ok(len(ents) == 140 and "" in ents, "%s: exactly 140 entries incl. root dir (got %d)" % (p[:-1], len(ents)))
    ok(sorted(e for e in ents if e) == sorted(list(src_files.keys()) + src_dirs), "%s: entry set matches plugin source (128 files + 11 dirs)" % p[:-1])
    ok(plugin_files_seen[p] == 128, "%s: 128 regular files read back" % p[:-1])
ok(not plugin_bad, "both plugin copies byte-identical to source (%s)" % (plugin_bad[:3] if plugin_bad else "ok"))
for p in plugin_prefixes:
    root = p[:-1]
    mt = new_meta[root]
    ok(mt[0] == tarfile.DIRTYPE and mt[1] == 0o755 and mt[2:6] == (0, 0, "root", "root") and mt[6] == MTIME, "%s: root dir 0755 uid/gid 0 root/root mtime %d" % (root, MTIME))
    sub = [e for e in plugin_entries[p] if e in src_dirs]
    badmeta = [e for e in sub if new_meta[p + e][:2] != (tarfile.DIRTYPE, 0o755) or new_meta[p + e][2:6] != (0, 0, "root", "root") or new_meta[p + e][6] != MTIME]
    badfile = [e for e in plugin_entries[p] if e and e not in src_dirs and (new_meta[p + e][:2] != (tarfile.REGTYPE, 0o644) or new_meta[p + e][2:6] != (0, 0, "root", "root") or new_meta[p + e][6] != MTIME)]
    ok(not badmeta and not badfile, "%s: all subdirs 0755 and files 0644, uid/gid 0, root/root, mtime %d" % (p[:-1], MTIME))
for d in ("root/.dsh/profiles", "root/.dsh/profiles/web", "root/.dsh/profiles/web/node_modules"):
    mt = new_meta.get(d)
    ok(mt is not None and mt[0] == tarfile.DIRTYPE and mt[1] == 0o755 and mt[2:6] == (0, 0, "root", "root") and mt[6] == MTIME, "profile dir %s exists as 0755 root/root mtime %d" % (d, MTIME))
ok("root/.dsh/profiles/web/package.json" not in new_meta, "no prebuilt root/.dsh/profiles/web/package.json in tar")
type_count = {}
for meta in new_meta.values():
    t = meta[0]
    t = "dir" if t == tarfile.DIRTYPE else ("file" if t == tarfile.REGTYPE else ("symlink" if t == tarfile.SYMTYPE else str(t)))
    type_count[t] = type_count.get(t, 0) + 1
print("v2 tar types:", type_count, flush=True)
ok(type_count == {"dir": 6751, "file": 31714, "symlink": 1681}, "v2 tar type counts dir 6751 / file 31714 / symlink 1681")

# original 39863 members preserved: same metadata, except local-web.mjs size/mtime/content
missing = [n for n in orig_meta if n not in new_meta]
ok(not missing, "all 39863 original member names present in v2 tar (%d missing)" % len(missing))
diffmeta = []
for n, om in orig_meta.items():
    nm = new_meta.get(n)
    if nm is None:
        continue
    if n == "opt/dsh-go/local-web.mjs":
        if nm[0] != om[0] or nm[1] != om[1] or nm[2:6] != om[2:6] or nm[7] != len(mod2):
            diffmeta.append(n)
        continue
    if nm != om:
        diffmeta.append(n)
ok(not diffmeta, "all other original members keep identical metadata (mode/uid/gid/uname/gname/mtime/size/link) (%s)" % (diffmeta[:3] if diffmeta else "ok"))
added_names = sorted(set(new_meta) - set(orig_meta))
ok(len(added_names) == 283, "exactly 283 new members appended (3 dirs + 2x140 plugin entries), got %d" % len(added_names))

zfinal.close()
zorig.close()
zun.close()

print("=" * 60)
if fails:
    print("VERIFY_V2_FAILED: %d failure(s)" % len(fails))
    for f in fails:
        print("  -", f)
    sys.exit(1)
print("VERIFY_V2_ALL_PASS")
print("final APK:", FINAL)
print("final APK bytes:", os.path.getsize(FINAL))
print("final APK sha256:", sha_file(FINAL))
print("runtimeVersion:", rv)
print("rootfs xz sha256:", man["rootfsSha256"], "bytes:", man["rootfsBytes"])
print("rootfs tar sha256:", man["tarSha256"], "bytes:", man["tarBytes"])

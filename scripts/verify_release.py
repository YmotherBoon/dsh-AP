#!/usr/bin/env python3
"""Verify a signed DSH AP release APK end to end. No check is silently skipped.

CLI / env (all paths are explicit; env equivalents are DSHAP_VERIFY_<UPPER>):
  --apk PATH                 signed release APK to verify
  --base-apk PATH            pristine official DSH Go APK
  --manifest-new PATH        manifest.mod.json used to build the runtime
  --manifest-orig PATH       pristine manifest.json from the official APK
  --rootfs-xz PATH           rebuilt rootfs xz on disk
  --rootfs-tar PATH          rebuilt rootfs tar on disk
  --plugin-dir PATH          source plugin tree (package.json + MANIFEST-SHA256.txt)
  --local-web PATH           patched local-web.mjs (e.g. scripts/local-web.mod3.mjs)
  --plugin-sync PATH         plugin-sync.mjs
  --icon PATH                master launcher icon (default repo branding PNG)
  --expected-package STR     e.g. com.ymotherboon.dshap
  --expected-label STR       e.g. "DSH AP"
  --expected-version-code N
  --expected-version-name S  e.g. 2.3.3-bai.3
  --expected-runtime-version S
  --expected-cert-sha256 HEX default 42300bb0c284a5348369fe06033891e5fea79299163b959de9f7f9d3803a7432
  --java PATH, --apktool-jar PATH, --zipalign PATH, --apksigner PATH
Requires Pillow and Java/apktool/zipalign/apksigner.
"""
import argparse
import collections
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import xml.etree.ElementTree as ET
import zipfile

try:
    from PIL import Image
except ImportError:  # pragma: no cover
    raise SystemExit("Pillow is required: pip install Pillow")

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_ICON = os.path.join(REPO_ROOT, "branding", "dsh-ap-icon-chosen.png")
ROOTFS_ENTRY = "assets/runtime/rootfs-arm64-v8a.tar.xz"
MANIFEST_ENTRY = "assets/runtime/manifest.json"
OLD_PKG = "io.github.ccch1mneyyy.dsh_app"
OLD_LABEL = "DSH Go"
EXPECTED_AUTHORITIES = {
    "androidx-startup", "documents", "files", "flutter.image_provider",
    "flutter.share_provider", "shizuku",
}
CHUNK = 8 * 1024 * 1024
NS = "{http://schemas.android.com/apk/res/android}"


def env(name, default=None):
    return os.environ.get("DSHAP_VERIFY_" + name, default)


class Checker:
    def __init__(self):
        self.fails = []
        self.passed = 0

    def ok(self, cond, msg):
        print(("PASS " if cond else "FAIL ") + msg, flush=True)
        if cond:
            self.passed += 1
        else:
            self.fails.append(msg)

    def finish(self):
        print("=" * 60)
        if self.fails:
            print("VERIFY_RELEASE_FAILED: %d failure(s)" % len(self.fails))
            for f in self.fails:
                print("  -", f)
            sys.exit(1)
        print("VERIFY_RELEASE_ALL_PASS (%d checks)" % self.passed)


def sha_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(CHUNK), b""):
            h.update(b)
    return h.hexdigest()


def sha_stream(f):
    h = hashlib.sha256()
    for b in iter(lambda: f.read(CHUNK), b""):
        h.update(b)
    return h.hexdigest()


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", **kw)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("apk", "base-apk", "manifest-new", "manifest-orig", "rootfs-xz", "rootfs-tar", "orig-tar",
                 "plugin-dir", "local-web", "plugin-sync", "expected-package", "expected-label",
                 "expected-version-name", "expected-runtime-version", "apktool-jar", "zipalign", "apksigner"):
        ap.add_argument("--" + name, default=env(name.replace("-", "_").upper()), required=env(name.replace("-", "_").upper()) is None)
    ap.add_argument("--icon", default=env("ICON", DEFAULT_ICON))
    ap.add_argument("--expected-version-code", type=int, default=int(env("EXPECTED_VERSION_CODE", "0")) or None, required=env("EXPECTED_VERSION_CODE") is None)
    ap.add_argument("--expected-cert-sha256", default=env("EXPECTED_CERT_SHA256", "42300bb0c284a5348369fe06033891e5fea79299163b959de9f7f9d3803a7432"))
    ap.add_argument("--java", default=env("JAVA", "java"))
    ap.add_argument("--keep-decoded", action="store_true")
    a = ap.parse_args()
    c = Checker()
    for label, p in [("apk", a.apk), ("base apk", a.base_apk), ("manifest-new", a.manifest_new),
                     ("manifest-orig", a.manifest_orig), ("rootfs-xz", a.rootfs_xz), ("rootfs-tar", a.rootfs_tar), ("orig-tar", a.orig_tar),
                     ("local-web", a.local_web), ("plugin-sync", a.plugin_sync), ("icon", a.icon),
                     ("apktool-jar", a.apktool_jar), ("zipalign", a.zipalign), ("apksigner", a.apksigner)]:
        if not os.path.isfile(p):
            c.ok(False, "%s file exists: %s" % (label, p))
    if c.fails:
        c.finish()

    # ---------- plugin source manifest ----------
    src_files, src_dirs = {}, []
    plugin_dir = os.path.abspath(a.plugin_dir)
    for dirpath, dn, fn in os.walk(plugin_dir, followlinks=False):
        dn[:] = sorted(d for d in dn if not os.path.islink(os.path.join(dirpath, d)))
        fn = sorted(f for f in fn if not os.path.islink(os.path.join(dirpath, f)))
        rel = os.path.relpath(dirpath, plugin_dir).replace("\\", "/")
        if rel != ".":
            src_dirs.append(rel)
        for f in fn:
            r = f if rel == "." else rel + "/" + f
            src_files[r] = (sha_file(os.path.join(dirpath, f)), os.path.getsize(os.path.join(dirpath, f)))
    with open(os.path.join(plugin_dir, "package.json"), encoding="utf-8") as f:
        plugin_pkg = json.load(f)
    c.ok(plugin_pkg.get("name") == "dsh-infinite-gen-n" and plugin_pkg.get("version") == "3.2.1",
         "source plugin is dsh-infinite-gen-n v3.2.1 (got %s v%s)" % (plugin_pkg.get("name"), plugin_pkg.get("version")))
    manifest_lines = {}
    with open(os.path.join(plugin_dir, "MANIFEST-SHA256.txt"), encoding="utf-8") as f:
        for line in f:
            m = re.match(r"^([0-9a-f]{64})\s+(\d+)\s+(.+)$", line.strip())
            if m:
                manifest_lines[m.group(3).replace("\\", "/")] = (m.group(1), int(m.group(2)))
    bad_src = [rel for rel, (sha, size) in src_files.items() if rel != "MANIFEST-SHA256.txt" and manifest_lines.get(rel) != (sha, size)]
    c.ok(not bad_src, "all shipped plugin files match upstream MANIFEST-SHA256.txt (%d files, %d bad)" % (len(src_files), len(bad_src)))
    plugin_entries_per_copy = 1 + len(src_dirs) + len(src_files)
    c.ok(plugin_entries_per_copy == 140, "plugin tar entries per copy == 140 (got %d)" % plugin_entries_per_copy)

    # ---------- on-disk runtime artifacts ----------
    man = json.load(open(a.manifest_new, encoding="utf-8"))
    man_orig = json.load(open(a.manifest_orig, encoding="utf-8"))
    c.ok(sha_file(a.rootfs_xz) == man["rootfsSha256"] and os.path.getsize(a.rootfs_xz) == man["rootfsBytes"],
         "on-disk rootfs xz matches manifest sha256/bytes (%d)" % os.path.getsize(a.rootfs_xz))
    c.ok(sha_file(a.rootfs_tar) == man["tarSha256"] and os.path.getsize(a.rootfs_tar) == man["tarBytes"],
         "on-disk rootfs tar matches manifest sha256/bytes (%d)" % os.path.getsize(a.rootfs_tar))
    c.ok(man["runtimeVersion"] == a.expected_runtime_version, "manifest runtimeVersion == %s (got %s)" % (a.expected_runtime_version, man["runtimeVersion"]))
    c.ok(bool(re.fullmatch(r"[A-Za-z0-9._-]+", man["runtimeVersion"])), "runtimeVersion passes EngineUpgrade.validateVersion regex")
    allowed_manifest_diff = {"runtimeVersion", "rootfsSha256", "rootfsBytes", "tarSha256", "tarBytes", "archiveNotes"}
    diff = sorted(k for k in set(man) | set(man_orig) if man.get(k) != man_orig.get(k))
    c.ok(set(diff) <= allowed_manifest_diff, "manifest changed keys subset of allowed %s (got %s)" % (sorted(allowed_manifest_diff), diff))

    # ---------- rootfs tar content (streamed from xz) ----------
    local_web_bytes = open(a.local_web, "rb").read()
    plugin_sync_bytes = open(a.plugin_sync, "rb").read()
    with tarfile.open(a.orig_tar, "r:", encoding="utf-8") as tf:
        orig_meta = {m.name: (m.type, m.mode, m.uid, m.gid, m.uname, m.gname, m.mtime, m.size if m.isreg() else None, m.linkname) for m in tf}
    c.ok(len(orig_meta) == 39863, "original tar has 39863 members (got %d)" % len(orig_meta))
    targets = {
        "opt/dsh-go/local-web.mjs",
        "opt/dsh-go/plugin-sync.mjs",
        "opt/dsh/node_modules/dsh-infinite-gen-n/package.json",
        "root/.dsh/profiles/web/node_modules/dsh-infinite-gen-n/package.json",
    }
    new_meta = {}
    lw = psync = None
    lw_meta = psync_meta = None
    plugin_prefixes = ("opt/dsh/node_modules/dsh-infinite-gen-n/", "root/.dsh/profiles/web/node_modules/dsh-infinite-gen-n/")
    plugin_entries = {p: [] for p in plugin_prefixes}
    plugin_files_seen = {p: 0 for p in plugin_prefixes}
    plugin_bad = []
    with tarfile.open(a.rootfs_xz, "r:xz", encoding="utf-8") as tf:
        for m in tf:
            if m.name in new_meta:
                c.ok(False, "duplicate tar member " + m.name)
            new_meta[m.name] = (m.type, m.mode, m.uid, m.gid, m.uname, m.gname, m.mtime, m.size if m.isreg() else None, m.linkname)
            if m.name == "opt/dsh-go/local-web.mjs" and m.isreg():
                lw = tf.extractfile(m).read(); lw_meta = new_meta[m.name]
            elif m.name == "opt/dsh-go/plugin-sync.mjs" and m.isreg():
                psync = tf.extractfile(m).read(); psync_meta = new_meta[m.name]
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
                            data = tf.extractfile(m).read()
                            if hashlib.sha256(data).hexdigest() != want[0] or len(data) != want[1]:
                                plugin_bad.append((p, rel, "sha/size mismatch"))
    expected_new_members = len(orig_meta) + 3 + 2 * plugin_entries_per_copy + 1
    c.ok(len(new_meta) == expected_new_members, "new tar member count == %d (got %d)" % (expected_new_members, len(new_meta)))
    c.ok(all(n in new_meta for n in targets), "tar contains local-web, plugin-sync and both plugin package.json files")
    c.ok(lw == local_web_bytes, "local-web.mjs content identical to %s (%d bytes)" % (os.path.basename(a.local_web), len(local_web_bytes)))
    c.ok(psync == plugin_sync_bytes, "plugin-sync.mjs content identical to %s (%d bytes)" % (os.path.basename(a.plugin_sync), len(plugin_sync_bytes)))
    c.ok(b"./plugin-sync.mjs" in lw and b"syncProfilePlugin" in lw, "local-web.mjs imports ./plugin-sync.mjs and calls syncProfilePlugin")
    c.ok(b"dsh-infinite-gen-n" in lw and b"dependencies" in lw and b"file:../../plugins/dsh-infinite-gen-n" in lw, "local-web.mjs keeps bundle/dependency registration")
    for meta, label in [(lw_meta, "local-web.mjs"), (psync_meta, "plugin-sync.mjs")]:
        c.ok(meta and meta[0] == tarfile.REGTYPE and meta[1] == 0o644 and meta[2:6] == (0, 0, "root", "root") and meta[6] == 1767225600,
             "%s mode 0644, uid/gid 0, root/root, mtime 1767225600" % label)
    for p in plugin_prefixes:
        ents = plugin_entries[p]
        c.ok(len(ents) == plugin_entries_per_copy and "" in ents, "%s: exactly %d entries incl. root dir (got %d)" % (p[:-1], plugin_entries_per_copy, len(ents)))
        c.ok(sorted(e for e in ents if e) == sorted(list(src_files.keys()) + src_dirs), "%s: entry set matches plugin source" % p[:-1])
        c.ok(plugin_files_seen[p] == len(src_files), "%s: %d regular files read back" % (p[:-1], len(src_files)))
    c.ok(not plugin_bad, "both plugin copies byte-identical to source manifest (%s)" % (plugin_bad[:3] if plugin_bad else "ok"))
    for d in ("root/.dsh/profiles", "root/.dsh/profiles/web", "root/.dsh/profiles/web/node_modules"):
        mt = new_meta.get(d)
        c.ok(mt is not None and mt[0] == tarfile.DIRTYPE and mt[1] == 0o755 and mt[2:6] == (0, 0, "root", "root") and mt[6] == 1767225600,
             "profile dir %s exists as 0755 root/root" % d)
    c.ok("root/.dsh/profiles/web/package.json" not in new_meta, "no prebuilt root/.dsh/profiles/web/package.json in tar")
    missing = [n for n in orig_meta if n not in new_meta]
    c.ok(not missing, "all 39863 original member names preserved (%d missing)" % len(missing))
    diffmeta = []
    for n, om in orig_meta.items():
        nm = new_meta.get(n)
        if nm is None:
            continue
        if n == "opt/dsh-go/local-web.mjs":
            if nm[0] != om[0] or nm[1] != om[1] or nm[2:6] != om[2:6] or nm[7] != len(local_web_bytes):
                diffmeta.append(n)
        elif nm != om:
            diffmeta.append(n)
    c.ok(not diffmeta, "all other original members keep identical metadata/content size (%s)" % (diffmeta[:3] if diffmeta else "ok"))
    added_names = sorted(set(new_meta) - set(orig_meta))
    c.ok(len(added_names) == len(new_meta) - len(orig_meta), "new members appended: %d" % len(added_names))

    # ---------- APK zip structure ----------
    zfinal = zipfile.ZipFile(a.apk)
    zbase = zipfile.ZipFile(a.base_apk)
    nf, nb = zfinal.namelist(), zbase.namelist()
    c.ok(len(nf) == len(nb) == 816, "final and official base APKs both have 816 entries (got %d, %d)" % (len(nf), len(nb)))
    c.ok(len(set(nf)) == len(nf), "final APK has no duplicate entry names")
    c.ok(ROOTFS_ENTRY in nf and MANIFEST_ENTRY in nf, "final APK contains runtime rootfs and manifest entries")
    i_root, i_man = zfinal.getinfo(ROOTFS_ENTRY), zfinal.getinfo(MANIFEST_ENTRY)
    c.ok(i_root.compress_type == zipfile.ZIP_STORED, "rootfs entry is ZIP_STORED")
    c.ok(i_root.file_size == i_root.compress_size == os.path.getsize(a.rootfs_xz), "rootfs stored size equals xz size (%d)" % i_root.file_size)
    c.ok(i_man.compress_type == 8, "manifest entry kept deflated (compress_type 8)")
    actual_root_sha = sha_stream(zfinal.open(i_root))
    c.ok(actual_root_sha == man["rootfsSha256"], "APK rootfs entry sha256 == manifest.rootfsSha256")
    c.ok(i_root.file_size == man["rootfsBytes"], "APK rootfs entry size == manifest.rootfsBytes")
    apk_man = json.loads(zfinal.read(MANIFEST_ENTRY).decode("utf-8"))
    c.ok(apk_man == man, "APK manifest.json equals manifest.mod.json")

    # allowed differences vs official base
    sig_base = {"META-INF/CERT.SF", "META-INF/CERT.RSA"}
    sig_final = {"META-INF/DSHGOMOD.SF", "META-INF/DSHGOMOD.RSA"}
    c.ok(sig_base <= set(nb) and sig_final <= set(nf), "signature blocks: base has CERT.*, final has DSHGOMOD.*")
    allow_top = {"AndroidManifest.xml", "resources.arsc", ROOTFS_ENTRY, MANIFEST_ENTRY, "META-INF/MANIFEST.MF"} | sig_base | sig_final
    base_res = [n for n in nb if n.startswith("res/")]
    final_res = [n for n in nf if n.startswith("res/")]
    c.ok(len(base_res) == len(final_res), "res/** entry count unchanged by apktool rebuild (%d == %d)" % (len(base_res), len(final_res)))
    base_other = [n for n in nb if not n.startswith("res/") and n not in allow_top]
    final_other = [n for n in nf if not n.startswith("res/") and n not in allow_top]
    c.ok(set(base_other) == set(final_other), "non-resource/non-signature entry names identical to official base (%d entries)" % len(base_other))
    bad_other = []
    for n in base_other:
        if n not in nf:
            bad_other.append(n); continue
        zi, zj = zbase.getinfo(n), zfinal.getinfo(n)
        if zi.CRC != zj.CRC or zi.file_size != zj.file_size or zi.compress_type != zj.compress_type or zi.is_dir() != zj.is_dir():
            bad_other.append(n); continue
        if not zi.is_dir():
            if sha_stream(zbase.open(zi)) != sha_stream(zfinal.open(zj)):
                bad_other.append(n)
    c.ok(not bad_other, "all %d untouched entries (dex, libs, assets, flutter) byte-identical to official base (%s)" % (len(base_other), bad_other[:4] if bad_other else "ok"))
    unexpected_top = (set(nb) | set(nf)) - set(base_res) - set(final_res) - allow_top - set(base_other) - set(final_other)
    c.ok(not unexpected_top, "no unexpected top-level entry sets beyond res/APK metadata/runtime/signature (%s)" % sorted(unexpected_top)[:4])
    c.ok(set(n for n in nb if not n.startswith("res/")) - set(nf) == sig_base - sig_final,
         "non-res base entries missing from final are only CERT.* signature files")
    c.ok(set(nf) - set(nb) - set(final_res) == sig_final - sig_base, "final-added non-res entries are only DSHGOMOD.* signature files")

    # ---------- external: zipalign, apksigner ----------
    p = run([a.zipalign, "-c", "-p", "4", a.apk])
    c.ok(p.returncode == 0, "zipalign -c -p 4 passes (exit %d)" % p.returncode)
    p = run([a.apksigner, "verify", "--verbose", "--print-certs", a.apk])
    out = (p.stdout or "") + (p.stderr or "")
    c.ok(p.returncode == 0 and "Verifies" in out, "apksigner verify succeeds")
    c.ok("Verified using v2 scheme (APK Signature Scheme v2): true" in out, "v2 signature scheme verified")
    c.ok("Verified using v3 scheme (APK Signature Scheme v3): true" in out, "v3 signature scheme verified")
    c.ok("Signer #1 certificate DN: CN=DSHGoMod" in out, "signer certificate DN is CN=DSHGoMod")
    c.ok(("Signer #1 certificate SHA-256 digest: " + a.expected_cert_sha256) in out, "signer certificate SHA-256 matches pinned digest")

    # ---------- external: apktool decode of the final APK ----------
    tmp = tempfile.mkdtemp(prefix="dsh-ap-verify-")
    dec = os.path.join(tmp, "decoded")
    try:
        p = run([a.java, "-jar", a.apktool_jar, "d", "--no-src", "-f", "-o", dec, a.apk])
        c.ok(p.returncode == 0 and os.path.isfile(os.path.join(dec, "AndroidManifest.xml")), "apktool decodes final APK for semantic checks")
        if os.path.isfile(os.path.join(dec, "AndroidManifest.xml")):
            r = ET.parse(os.path.join(dec, "AndroidManifest.xml")).getroot()
            app = r.find("application")
            c.ok(r.get("package") == a.expected_package, "manifest package == %s (got %s)" % (a.expected_package, r.get("package")))
            c.ok(app.get(NS + "label") == a.expected_label, "application label == %r (got %r)" % (a.expected_label, app.get(NS + "label")))
            c.ok(app.get(NS + "icon") == "@mipmap/ic_launcher", "application icon points to @mipmap/ic_launcher")
            y = open(os.path.join(dec, "apktool.yml"), encoding="utf-8").read()
            m1 = re.search(r"(?m)^\s*versionCode:\s*(\S+)\s*$", y)
            m2 = re.search(r"(?m)^\s*versionName:\s*(\S+)\s*$", y)
            c.ok(m1 and int(m1.group(1)) == int(a.expected_version_code), "versionCode == %s (got %s)" % (a.expected_version_code, m1.group(1) if m1 else None))
            c.ok(m2 and m2.group(1) == a.expected_version_name, "versionName == %s (got %s)" % (a.expected_version_name, m2.group(1) if m2 else None))
            auth = sorted(x.get(NS + "authorities") for x in r.iter() if x.get(NS + "authorities"))
            expected_auth = sorted(a.expected_package + "." + s for s in EXPECTED_AUTHORITIES)
            c.ok(auth == expected_auth, "all six provider authorities use the new package (%s)" % auth)
            perms = [x.get(NS + "name") for x in r.iter() if x.get(NS + "name") == a.expected_package + ".DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION"]
            c.ok(len(perms) == 2, "dynamic receiver permission declared and used with new package (count %d)" % len(perms))
            c.ok(not any(OLD_PKG in (x.get(NS + "authorities") or "") or OLD_PKG in (x.get(NS + "taskAffinity") or "") for x in r.iter()),
                 "no old package left in authorities/taskAffinity")
            comps = [x.get(NS + "name") for x in r.iter() if (x.get(NS + "name") or "").startswith(OLD_PKG + ".")]
            c.ok(len(comps) > 30, "component class names still point to original classes (%d)" % len(comps))
            # strings
            left, new_hits = [], 0
            for fp in sorted(__import__("glob").glob(os.path.join(dec, "res", "values*", "strings.xml"))):
                s = open(fp, encoding="utf-8").read()
                if OLD_LABEL in s:
                    left.append(os.path.relpath(fp, dec))
                new_hits += s.count(a.expected_label)
            c.ok(not left, "no %r left in decoded strings.xml files (%s)" % (OLD_LABEL, left[:3]))
            c.ok(new_hits > 0, "new label appears in decoded Android strings (%d occurrences)" % new_hits)
            # launcher icon pixel checks against master icon
            from PIL import ImageChops, ImageDraw, ImageStat
            master = Image.open(a.icon).convert("RGB").resize((1024, 1024), Image.LANCZOS)
            def rounded(size, radius, src_rgba):
                s = 4; m = Image.new("L", (size * s, size * s), 0)
                ImageDraw.Draw(m).rounded_rectangle([0, 0, size * s - 1, size * s - 1], radius=radius * s, fill=255)
                m = m.resize((size, size), Image.LANCZOS)
                out = Image.new("RGBA", (size, size), (0, 0, 0, 0)); out.paste(src_rgba, (0, 0), m); return out
            def circle(size, src_rgba):
                s = 4; m = Image.new("L", (size * s, size * s), 0)
                ImageDraw.Draw(m).ellipse([0, 0, size * s - 1, size * s - 1], fill=255)
                m = m.resize((size, size), Image.LANCZOS)
                out = Image.new("RGBA", (size, size), (0, 0, 0, 0)); out.paste(src_rgba, (0, 0), m); return out
            rgba = master.convert("RGBA")
            sq = rounded(1024, 224, rgba); rd = circle(1024, rgba)
            dens = {"mdpi": (48, 108), "hdpi": (72, 162), "xhdpi": (96, 216), "xxhdpi": (144, 324), "xxxhdpi": (192, 432)}
            def icon_close(got, exp):
                if got.size != exp.size or got.mode != exp.mode:
                    return False
                diff = ImageChops.difference(got, exp)
                mean = sum(ImageStat.Stat(diff).mean) / 4.0
                return mean <= 5.0
            icon_bad = []
            for d, (legacy, fg) in dens.items():
                for v in ("", "_frost", "_ink", "_night"):
                    for fn, exp in ((f"ic_launcher{v}.png", sq.resize((legacy, legacy), Image.LANCZOS)),
                                    (f"ic_launcher{v}_round.png", rd.resize((legacy, legacy), Image.LANCZOS)),
                                    (f"ic_launcher{v}_foreground.png", rgba.resize((fg, fg), Image.LANCZOS))):
                        fp = os.path.join(dec, "res", "mipmap-" + d, fn)
                        if not os.path.isfile(fp):
                            icon_bad.append("missing " + d + "/" + fn); continue
                        got = Image.open(fp).convert("RGBA")
                        if not icon_close(got, exp):
                            icon_bad.append(d + "/" + fn)
            c.ok(not icon_bad, "all 60 launcher icon PNGs match the master icon at their densities (aapt2 crunch tolerance <=5/255: %s)" % icon_bad[:4])
            bg_bad = []
            bg_expected = tuple(Image.open(a.icon).convert("RGB").resize((1024, 1024), Image.LANCZOS).getpixel((2, 2)))
            for name in ("ic_launcher_background.xml", "ic_launcher_ink_background.xml", "ic_launcher_frost_background.xml", "ic_launcher_night_background.xml"):
                fp = os.path.join(dec, "res", "drawable", name)
                txt = open(fp, encoding="utf-8").read() if os.path.isfile(fp) else ""
                mm = re.search(r'android:fillColor="#ff([0-9a-fA-F]{6})"', txt)
                if not mm:
                    bg_bad.append(name)
                    continue
                rgb = (int(mm.group(1)[0:2], 16), int(mm.group(1)[2:4], 16), int(mm.group(1)[4:6], 16))
                old_orange = abs(rgb[0] - 255) <= 3 and 90 <= rgb[1] <= 200 and rgb[2] <= 40
                if old_orange or max(abs(rgb[i] - bg_expected[i]) for i in range(3)) > 3:
                    bg_bad.append("%s:#%s" % (name, mm.group(1)))
            c.ok(not bg_bad, "adaptive icon background drawables are solid colour near master %s (%s)" % (bg_expected, bg_bad[:3]))
            c.ok(os.path.isfile(os.path.join(dec, "res", "drawable", "ic_launcher_monochrome.xml")) and "M54,20" in open(os.path.join(dec, "res", "drawable", "ic_launcher_monochrome.xml"), encoding="utf-8").read(),
                 "monochrome icon replaced with original AP dart glyph")
    finally:
        if a.keep_decoded:
            print("decoded kept at", dec)
        else:
            shutil.rmtree(tmp, ignore_errors=True)
    c.finish()
    print("final APK:", os.path.abspath(a.apk))
    print("bytes:", os.path.getsize(a.apk))
    print("sha256:", sha_file(a.apk))
    print("runtimeVersion:", man["runtimeVersion"])


if __name__ == "__main__":
    main()

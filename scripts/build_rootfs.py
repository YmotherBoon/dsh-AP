#!/usr/bin/env python3
"""Rebuild the Android runtime rootfs with the bundled plugin and boot patch.

Inputs (all passed on the command line, or via environment variables):
  --source-tar   pristine rootfs tar extracted from the official DSH Go APK
                 (env DSHAP_SOURCE_TAR)
  --manifest-in  pristine assets/runtime/manifest.json from that APK
                 (env DSHAP_MANIFEST_IN)
  --plugin-dir   source tree of dsh-infinite-gen-n (package.json + MANIFEST-SHA256.txt)
                 (env DSHAP_PLUGIN_DIR)
  --local-web    patched opt/dsh-go/local-web.mjs (e.g. scripts/local-web.mod3.mjs)
                 (env DSHAP_LOCAL_WEB)
  --plugin-sync  plugin-sync.mjs to install next to local-web.mjs
                 (env DSHAP_PLUGIN_SYNC)
  --out-dir      output directory (default: ./build/rootfs)
  --runtime-suffix  appended to the pristine runtimeVersion, e.g. -bai3
                 (env DSHAP_RUNTIME_SUFFIX)
Optional: --mtime (default 1767225600), --xz-preset (default 6).

Outputs (inside --out-dir): rootfs-mod.tar, rootfs-mod.tar.xz, manifest.mod.json.
The script never writes outside --out-dir and never modifies its inputs.
"""
import argparse
import hashlib
import io
import json
import lzma
import os
import re
import sys
import tarfile
import time

PROFILE_DIRS = [
    "root/.dsh/profiles",
    "root/.dsh/profiles/web",
    "root/.dsh/profiles/web/node_modules",
]
PLUGIN_NAME = "dsh-infinite-gen-n"
PLUGIN_ROOTS = [
    "opt/dsh/node_modules/" + PLUGIN_NAME,
    "root/.dsh/profiles/web/node_modules/" + PLUGIN_NAME,
]
LOCAL_WEB = "opt/dsh-go/local-web.mjs"
PLUGIN_SYNC = "opt/dsh-go/plugin-sync.mjs"
MANIFEST_NAME = "MANIFEST-SHA256.txt"


def env(name, default=None):
    return os.environ.get(name, default)


def sha_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(8 * 1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()


def parse_manifest(plugin_dir):
    path = os.path.join(plugin_dir, MANIFEST_NAME)
    if not os.path.isfile(path):
        raise SystemExit("plugin manifest missing: " + path)
    result = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\r\n")
            if not line.strip() or line.startswith("#"):
                continue
            m = re.match(r"^([0-9a-fA-F]{64})\s+(\d+)\s+(.+)$", line)
            if not m:
                raise SystemExit("bad line in plugin manifest: " + line[:80])
            result[m.group(3).replace("\\", "/")] = (m.group(1).lower(), int(m.group(2)))
    return result


def verify_plugin(plugin_dir):
    """Ensure every shipped plugin file is listed and matches the upstream manifest."""
    manifest = parse_manifest(plugin_dir)
    pkg_path = os.path.join(plugin_dir, "package.json")
    with open(pkg_path, encoding="utf-8") as f:
        pkg = json.load(f)
    if pkg.get("name") != PLUGIN_NAME or not pkg.get("version"):
        raise SystemExit("unexpected plugin package.json")
    count = 0
    for dirpath, dn, fn in os.walk(plugin_dir, followlinks=False):
        dn[:] = sorted(d for d in dn if not os.path.islink(os.path.join(dirpath, d)))
        fn = sorted(f for f in fn if not os.path.islink(os.path.join(dirpath, f)))
        for f in fn:
            rel = os.path.relpath(os.path.join(dirpath, f), plugin_dir).replace("\\", "/")
            if rel == MANIFEST_NAME:
                continue
            if rel not in manifest:
                raise SystemExit("plugin file not listed in manifest: " + rel)
            sha, size = manifest[rel]
            p = os.path.join(dirpath, f)
            if os.path.getsize(p) != size or sha_file(p) != sha:
                raise SystemExit("plugin file does not match manifest: " + rel)
            count += 1
    for req in ("package.json", "index.js"):
        if req not in manifest:
            raise SystemExit("plugin manifest is missing " + req)
    return pkg, count


def collect_plugin(plugin_dir, root_arc):
    entries = [(root_arc, "dir", None)]
    for dirpath, dn, fn in os.walk(plugin_dir, followlinks=False):
        dn[:] = sorted(d for d in dn if not os.path.islink(os.path.join(dirpath, d)))
        fn = sorted(f for f in fn if not os.path.islink(os.path.join(dirpath, f)))
        rel = os.path.relpath(dirpath, plugin_dir).replace("\\", "/")
        prefix = root_arc if rel == "." else root_arc + "/" + rel
        for d in dn:
            entries.append((prefix + "/" + d, "dir", None))
        for f in fn:
            entries.append((prefix + "/" + f, "file", os.path.join(dirpath, f)))
    names = [e[0] for e in entries]
    if len(set(names)) != len(names):
        raise SystemExit("duplicate plugin archive names under " + root_arc)
    return entries


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source-tar", default=env("DSHAP_SOURCE_TAR"), required=env("DSHAP_SOURCE_TAR") is None)
    ap.add_argument("--manifest-in", default=env("DSHAP_MANIFEST_IN"), required=env("DSHAP_MANIFEST_IN") is None)
    ap.add_argument("--plugin-dir", default=env("DSHAP_PLUGIN_DIR"), required=env("DSHAP_PLUGIN_DIR") is None)
    ap.add_argument("--local-web", default=env("DSHAP_LOCAL_WEB"), required=env("DSHAP_LOCAL_WEB") is None)
    ap.add_argument("--plugin-sync", default=env("DSHAP_PLUGIN_SYNC"), required=env("DSHAP_PLUGIN_SYNC") is None)
    ap.add_argument("--out-dir", default=env("DSHAP_OUT_DIR", os.path.join("build", "rootfs")))
    ap.add_argument("--runtime-suffix", default=env("DSHAP_RUNTIME_SUFFIX"), required=env("DSHAP_RUNTIME_SUFFIX") is None)
    ap.add_argument("--mtime", type=int, default=int(env("DSHAP_MTIME", "1767225600")))
    ap.add_argument("--xz-preset", type=int, default=int(env("DSHAP_XZ_PRESET", "6")))
    # argparse treats values such as "-bai3" as options; fold the suffix into
    # --runtime-suffix=... so both "--runtime-suffix -bai3" and the = form work.
    argv = sys.argv[1:]
    if "--runtime-suffix" in argv:
        i = argv.index("--runtime-suffix")
        if i + 1 < len(argv):
            argv[i:i + 2] = ["--runtime-suffix=" + argv[i + 1]]
    args = ap.parse_args(argv)

    t0 = time.time()
    for label, path in [("source tar", args.source_tar), ("manifest", args.manifest_in),
                        ("local-web", args.local_web), ("plugin-sync", args.plugin_sync)]:
        if not os.path.isfile(path):
            raise SystemExit("%s not found: %s" % (label, path))
    if not os.path.isdir(args.plugin_dir):
        raise SystemExit("plugin dir not found: " + args.plugin_dir)
    if not re.fullmatch(r"[A-Za-z0-9._-]+", args.runtime_suffix or ""):
        raise SystemExit("runtime suffix contains characters rejected by EngineUpgrade.validateVersion")

    out_dir = os.path.abspath(args.out_dir)
    os.makedirs(out_dir, exist_ok=True)
    out_tar = os.path.join(out_dir, "rootfs-mod.tar")
    out_xz = os.path.join(out_dir, "rootfs-mod.tar.xz")
    out_manifest = os.path.join(out_dir, "manifest.mod.json")
    local_web_bytes = open(args.local_web, "rb").read()
    plugin_sync_bytes = open(args.plugin_sync, "rb").read()
    pkg, plugin_file_count = verify_plugin(args.plugin_dir)
    plugin_trees = [(root, collect_plugin(args.plugin_dir, root)) for root in PLUGIN_ROOTS]
    plugin_entries_total = sum(len(t) for _, t in plugin_trees)
    print("plugin %s v%s: %d files verified; entries/copy=%s" % (
        PLUGIN_NAME, pkg["version"], plugin_file_count, [len(t) for _, t in plugin_trees]), flush=True)

    # ---- stream original members, replacing local-web.mjs
    seen = set()
    count = replaced = 0
    ntf = tarfile.open(out_tar, "w", format=tarfile.GNU_FORMAT, encoding="utf-8")
    try:
        with tarfile.open(args.source_tar, "r:", encoding="utf-8") as tf:
            for m in tf:
                if m.name in seen:
                    raise SystemExit("duplicate original member " + m.name)
                seen.add(m.name)
                if m.name == LOCAL_WEB:
                    if not m.isreg():
                        raise SystemExit(LOCAL_WEB + " is not a regular file in source tar")
                    data = local_web_bytes
                    m.size = len(data)
                    m.mtime = args.mtime
                    if m.pax_headers:
                        m.pax_headers = {k: v for k, v in m.pax_headers.items() if k not in ("size", "mtime")}
                    ntf.addfile(m, io.BytesIO(data))
                    replaced += 1
                elif m.isreg():
                    f = tf.extractfile(m)
                    if f is None:
                        raise SystemExit("cannot read " + m.name)
                    ntf.addfile(m, f)
                else:
                    ntf.addfile(m)
                count += 1
                if count % 8000 == 0:
                    print("copied", count, "%.1fs" % (time.time() - t0), flush=True)
        if replaced != 1:
            raise SystemExit("expected exactly one %s in source tar, replaced %d" % (LOCAL_WEB, replaced))
        print("original members copied:", count, flush=True)

        # ---- append missing profile directories, plugin copies, plugin-sync.mjs
        def add_dir(arc):
            ti = tarfile.TarInfo(arc)
            ti.type = tarfile.DIRTYPE
            ti.mode = 0o755
            ti.uid = ti.gid = 0
            ti.uname = ti.gname = "root"
            ti.mtime = args.mtime
            ntf.addfile(ti)

        def add_file(arc, data, mode=0o644):
            ti = tarfile.TarInfo(arc)
            ti.type = tarfile.REGTYPE
            ti.mode = mode
            ti.uid = ti.gid = 0
            ti.uname = ti.gname = "root"
            ti.mtime = args.mtime
            ti.size = len(data)
            ntf.addfile(ti, io.BytesIO(data))

        added = 0
        for d in PROFILE_DIRS:
            if d not in seen:
                parent = d.rsplit("/", 1)[0]
                if parent not in seen:
                    raise SystemExit("parent %s missing before %s" % (parent, d))
                add_dir(d)
                seen.add(d)
                added += 1
        for root_arc, entries in plugin_trees:
            for arc, kind, fs_path in entries:
                if arc in seen:
                    raise SystemExit("archive name collision: " + arc)
                parent = arc.rsplit("/", 1)[0]
                if parent not in seen:
                    raise SystemExit("parent %s missing before %s" % (parent, arc))
                if kind == "dir":
                    add_dir(arc)
                else:
                    add_file(arc, open(fs_path, "rb").read())
                seen.add(arc)
                added += 1
        if PLUGIN_SYNC in seen:
            raise SystemExit("archive name collision: " + PLUGIN_SYNC)
        add_file(PLUGIN_SYNC, plugin_sync_bytes)
        seen.add(PLUGIN_SYNC)
        added += 1
    finally:
        ntf.close()

    expected_added = plugin_entries_total + len(PROFILE_DIRS) + 1
    if added != expected_added:
        raise SystemExit("unexpected added entry count %d != %d" % (added, expected_added))
    tar_bytes = os.path.getsize(out_tar)
    tar_sha = sha_file(out_tar)
    print("entries added:", added, "total members:", count + added, "tar bytes:", tar_bytes, flush=True)

    # ---- xz compress
    t1 = time.time()
    with lzma.open(out_xz, "wb", preset=args.xz_preset, format=lzma.FORMAT_XZ, check=lzma.CHECK_CRC64) as xz, open(out_tar, "rb") as src:
        while True:
            b = src.read(8 * 1024 * 1024)
            if not b:
                break
            xz.write(b)
    xz_bytes = os.path.getsize(out_xz)
    xz_sha = sha_file(out_xz)
    print("xz compressed %.1fs bytes=%d" % (time.time() - t1, xz_bytes), flush=True)

    # ---- manifest
    with open(args.manifest_in, encoding="utf-8") as f:
        man = json.load(f)
    orig_version = man["runtimeVersion"]
    new_version = orig_version + args.runtime_suffix
    if not re.fullmatch(r"[A-Za-z0-9._-]+", new_version):
        raise SystemExit("new runtimeVersion rejected: " + new_version)
    if man.get("schema") != 1 or "rootfs" not in man:
        raise SystemExit("only schema 1 manifests (single rootfs archive) are supported")
    man["runtimeVersion"] = new_version
    man["rootfsSha256"] = xz_sha
    man["rootfsBytes"] = xz_bytes
    man["tarSha256"] = tar_sha
    man["tarBytes"] = tar_bytes
    note = (" ; mod %s: plugin %s v%s placed in opt/dsh/node_modules and root/.dsh/profiles/web/node_modules; "
            "opt/dsh-go/local-web.mjs installs the plugin-sync helper and keeps profile bundles/dependencies "
            "in sync with atomic, versioned, integrity-checked plugin synchronisation" % (
                args.runtime_suffix, PLUGIN_NAME, pkg["version"]))
    if "plugin-sync helper" not in man.get("archiveNotes", ""):
        man["archiveNotes"] = man.get("archiveNotes", "") + note
    with open(out_manifest, "w", encoding="utf-8", newline="\n") as f:
        json.dump(man, f, ensure_ascii=False, indent=2)
        f.write("\n")
    result = {
        "tar": out_tar, "tarSha256": tar_sha, "tarBytes": tar_bytes,
        "xz": out_xz, "xzSha256": xz_sha, "xzBytes": xz_bytes,
        "manifest": out_manifest, "runtimeVersion": new_version,
        "pluginVersion": pkg["version"], "totalMembers": count + added,
    }
    print("ROOTFS_BUILD_OK " + json.dumps(result, ensure_ascii=False), flush=True)
    print("ALL DONE %.1fs" % (time.time() - t0), flush=True)


if __name__ == "__main__":
    main()

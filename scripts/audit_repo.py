#!/usr/bin/env python3
"""Audit the repository tree for privacy leaks, keys, hard-coded local paths,
and documentation/packaging consistency. Exits non-zero on any finding."""
import argparse
import os
import re
import sys

REQUIRED = [
    "README.md", "LICENSE", "THIRD_PARTY_NOTICES.md",
    "licenses/LICENSE-dsh-infinite-gen-n.txt",
    "docs/screenshots/01-presets.jpg", "docs/screenshots/02-bai-reply.jpg",
    "branding/dsh-ap-icon-chosen.png",
    "scripts/local-web.mod3.mjs", "scripts/plugin-sync.mjs",
    "scripts/build_rootfs.py", "scripts/build_apk.py",
    "scripts/rebrand_decode.py", "scripts/verify_release.py",
    "scripts/test_plugin_sync.mjs", "scripts/reassemble_apk.py", "scripts/audit_repo.py",
    "scripts/run_tests.mjs", "docs/BUILD.md",
    "docs/release-notes/v2.3.3-bai.2.md", "docs/release-notes/v2.3.3-bai.3.md",
]
FORBIDDEN_EXT = {".apk", ".idsig", ".jks", ".keystore", ".p12", ".pfx", ".tar", ".xz", ".zst"}
# Patterns are split so this file itself does not contain the literal secrets.
PATTERNS = [
    ("windows user path", re.compile(r"[A-Za-z]:\\Users\\[A-Za-z0-9_.-]+")),
    ("author build dir", re.compile(r"[A-Za-z]:\\dshgo-mod")),
    ("administrator account", re.compile(r"\bAdministrator\b")),
    ("old signing password", re.compile(r"dshgomod" + r"123")),
    ("keystore password flag", re.compile(r"--ks-pass\s+pass:|--key-pass\s+pass:")),
    ("private key block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("github token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b")),
    ("generic secret assignment", re.compile(r"(?i)(api[_-]?key|token|secret|password)\s*[:=]\s*['\"][A-Za-z0-9_\-]{16,}['\"]")),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    ap.add_argument("--skip-release-notes", action="store_true", help="release notes may not exist before first publication")
    a = ap.parse_args()
    root = os.path.abspath(a.repo)
    problems = []

    for rel in REQUIRED:
        if a.skip_release_notes and rel.startswith("docs/release-notes/"):
            continue
        if not os.path.isfile(os.path.join(root, rel)):
            problems.append("missing required file: " + rel)

    readme = open(os.path.join(root, "README.md"), encoding="utf-8").read()
    for needle in ("非官方", "https://github.com/ccch1mneyyy/dsh-Go", "https://github.com/Minglink/dsh-infinite-gen-n",
                   "AGPL-3.0", "Minglink", "com.ymotherboon.dshap"):
        if needle not in readme:
            problems.append("README.md missing required statement/link: " + needle)

    scanned = 0
    for dirpath, dn, fn in os.walk(root):
        dn[:] = [d for d in dn if d not in (".git", "__pycache__", "node_modules", "build", "dist")]
        for f in fn:
            p = os.path.join(dirpath, f)
            rel = os.path.relpath(p, root).replace("\\", "/")
            ext = os.path.splitext(f)[1].lower()
            if ext in FORBIDDEN_EXT:
                problems.append("forbidden binary/key file in repo: " + rel)
                continue
            size = os.path.getsize(p)
            if size > 8 * 1024 * 1024:
                problems.append("oversized file (>8 MiB): %s (%d)" % (rel, size))
                continue
            if ext not in {".md", ".py", ".mjs", ".js", ".json", ".yml", ".yaml", ".txt", ".gitignore", ".svg"} and f != ".gitignore":
                continue
            try:
                text = open(p, encoding="utf-8").read()
            except UnicodeDecodeError:
                continue
            scanned += 1
            for label, rx in PATTERNS:
                for m in rx.finditer(text):
                    # Allow documented placeholder/env indirection only.
                    line_no = text.count("\n", 0, m.start()) + 1
                    problems.append("%s:%d: %s (%s)" % (rel, line_no, label, m.group(0)[:60]))
            if rel == "scripts/audit_repo.py":
                continue  # its regex definitions and doc mention paths conceptually; no literal paths/secrets
            # no hard-coded drive-letter paths in scripts/docs (examples use placeholders/env vars)
            if ext in {".py", ".mjs", ".md"}:
                for m in re.finditer(r"(?<![A-Za-z0-9_])[A-Za-z]:\\", text):
                    line_no = text.count("\n", 0, m.start()) + 1
                    problems.append("%s:%d: hard-coded Windows absolute path (%s)" % (rel, line_no, m.group(0)))

    print("AUDIT_REPO scanned_files=%d problems=%d" % (scanned, len(problems)))
    for p in problems:
        print("  FAIL", p)
    if problems:
        sys.exit(1)
    print("AUDIT_REPO_OK")


if __name__ == "__main__":
    main()

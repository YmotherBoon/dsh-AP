#!/usr/bin/env python3
"""Reassemble a split APK download and verify its SHA-256.

GitHub Release assets are limited by upload stability on slow links, so large
APKs may be published as `NAME.part1` .. `NAME.partN`. Download all parts into
one directory and run:

  python scripts/reassemble_apk.py --parts-dir downloads \
      --name dsh-AP-2.3.3-bai.3.apk \
      --expected-sha256 8FD88E17578E1A4AED50A9E47CC257844B062444859189EAFF9ACF75E08ECEEA

The script requires contiguous part numbers starting at 1, writes the combined
file atomically (temp file + rename), and exits non-zero on hash mismatch.
"""
import argparse
import glob
import hashlib
import os
import re
import sys
import tempfile

DEFAULT_SHA = "8FD88E17578E1A4AED50A9E47CC257844B062444859189EAFF9ACF75E08ECEEA"
CHUNK = 8 * 1024 * 1024


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--parts-dir", default=".")
    ap.add_argument("--name", default="dsh-AP-2.3.3-bai.3.apk")
    ap.add_argument("--expected-sha256", default=DEFAULT_SHA)
    ap.add_argument("--out", default=None, help="output path (default: parts-dir/name)")
    a = ap.parse_args()
    parts = {}
    for p in glob.glob(os.path.join(a.parts_dir, a.name + ".part*")):
        m = re.search(r"\.part(\d+)$", p)
        if m:
            parts[int(m.group(1))] = p
    if not parts:
        raise SystemExit("no parts found for %s in %s" % (a.name, a.parts_dir))
    nums = sorted(parts)
    if nums != list(range(1, len(nums) + 1)):
        raise SystemExit("part numbers are not contiguous starting at 1: %s" % nums)
    out = a.out or os.path.join(a.parts_dir, a.name)
    fd, tmp = tempfile.mkstemp(prefix=".reassemble-", dir=os.path.dirname(os.path.abspath(out)) or ".")
    h = hashlib.sha256()
    total = 0
    try:
        with os.fdopen(fd, "wb") as dst:
            for n in nums:
                with open(parts[n], "rb") as src:
                    while True:
                        b = src.read(CHUNK)
                        if not b:
                            break
                        dst.write(b)
                        h.update(b)
                        total += len(b)
        got = h.hexdigest()
        if got.lower() != a.expected_sha256.lower():
            raise SystemExit("SHA-256 mismatch: expected %s, got %s" % (a.expected_sha256, got))
        os.replace(tmp, out)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    print("REASSEMBLE_OK parts=%d bytes=%d sha256=%s out=%s" % (len(nums), total, got.lower(), os.path.abspath(out)))


if __name__ == "__main__":
    main()

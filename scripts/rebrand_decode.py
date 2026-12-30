#!/usr/bin/env python3
"""Apply the DSH AP rebranding to an apktool-decoded APK directory.

Run after `apktool d --no-src -o <decoded> <base.apk>` and before `apktool b`.
It changes only:
  * AndroidManifest.xml: package, authorities, taskAffinity, dynamic-receiver
    permission name, application label (component class names are preserved)
  * apktool.yml: versionCode / versionName
  * res/values*/strings.xml: "DSH Go" -> new label
  * launcher icons / adaptive backgrounds / monochrome icon from --icon
  * removes <monochrome> children pointing to the old themed glyph

CLI / env:
  --decoded DIR          apktool decoded directory (required)
  --icon PNG             master square icon (default: branding/dsh-ap-icon-chosen.png
                          next to the repository root)
  --from-package         default io.github.ccch1mneyyy.dsh_app
  --to-package           default com.ymotherboon.dshap
  --from-label           default "DSH Go"
  --to-label             default "DSH AP"
  --version-code INT     optional new versionCode (also written to apktool.yml)
  --version-name STR     optional new versionName (also written to apktool.yml)
Requires Pillow.
"""
import argparse
import glob
import json
import os
import re
import sys

try:
    from PIL import Image, ImageDraw
except ImportError:  # pragma: no cover
    raise SystemExit("Pillow is required: pip install Pillow")

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_ICON = os.path.join(REPO_ROOT, "branding", "dsh-ap-icon-chosen.png")
BG_NAMES = [
    "ic_launcher_background.xml",
    "ic_launcher_ink_background.xml",
    "ic_launcher_frost_background.xml",
    "ic_launcher_night_background.xml",
]
MONO_XML = '''<?xml version="1.0" encoding="utf-8"?>
<vector android:height="108.0dip" android:width="108.0dip" android:viewportWidth="108.0" android:viewportHeight="108.0"
  xmlns:android="http://schemas.android.com/apk/res/android">
    <path android:fillColor="#ffffffff" android:pathData="M54,20 L72,46 L60,46 L60,88 L48,88 L48,46 L36,46 Z" />
    <path android:fillColor="#ffffffff" android:pathData="M28,54 L36,62 L36,72 L28,64 Z M80,54 L72,62 L72,72 L80,64 Z" />
</vector>
'''


def rounded_mask(size, radius):
    s = 4
    m = Image.new("L", (size * s, size * s), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, size * s - 1, size * s - 1], radius=radius * s, fill=255)
    return m.resize((size, size), Image.LANCZOS)


def circle_mask(size):
    s = 4
    m = Image.new("L", (size * s, size * s), 0)
    ImageDraw.Draw(m).ellipse([0, 0, size * s - 1, size * s - 1], fill=255)
    return m.resize((size, size), Image.LANCZOS)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--decoded", required=True)
    ap.add_argument("--icon", default=DEFAULT_ICON)
    ap.add_argument("--from-package", default="io.github.ccch1mneyyy.dsh_app")
    ap.add_argument("--to-package", default="com.ymotherboon.dshap")
    ap.add_argument("--from-label", default="DSH Go")
    ap.add_argument("--to-label", default="DSH AP")
    ap.add_argument("--version-code", type=int)
    ap.add_argument("--version-name")
    args = ap.parse_args()
    dec = os.path.abspath(args.decoded)
    if not os.path.isdir(dec):
        raise SystemExit("decoded dir not found: " + dec)
    if not os.path.isfile(args.icon):
        raise SystemExit("icon not found: " + args.icon)

    # ---------- icons ----------
    im = Image.open(args.icon).convert("RGB").resize((1024, 1024), Image.LANCZOS)
    bg = im.getpixel((2, 2))
    square_rounded = Image.new("RGBA", (1024, 1024), (0, 0, 0, 0))
    square_rounded.paste(im, (0, 0), rounded_mask(1024, 224))
    round_icon = Image.new("RGBA", (1024, 1024), (0, 0, 0, 0))
    round_icon.paste(im, (0, 0), circle_mask(1024))
    foreground = im.convert("RGBA")
    densities = {"mdpi": (48, 108), "hdpi": (72, 162), "xhdpi": (96, 216),
                 "xxhdpi": (144, 324), "xxxhdpi": (192, 432)}
    variants = ["", "_frost", "_ink", "_night"]
    icon_count = 0
    for d, (legacy, fg) in densities.items():
        dd = os.path.join(dec, "res", "mipmap-" + d)
        if not os.path.isdir(dd):
            raise SystemExit("missing " + dd)
        for v in variants:
            square_rounded.resize((legacy, legacy), Image.LANCZOS).save(os.path.join(dd, f"ic_launcher{v}.png"))
            round_icon.resize((legacy, legacy), Image.LANCZOS).save(os.path.join(dd, f"ic_launcher{v}_round.png"))
            foreground.resize((fg, fg), Image.LANCZOS).save(os.path.join(dd, f"ic_launcher{v}_foreground.png"))
            icon_count += 3
    hexcol = "#FF%02X%02X%02X" % bg
    bgxml = ('<?xml version="1.0" encoding="utf-8"?>\n'
             '<vector android:height="108.0dip" android:width="108.0dip" android:viewportWidth="108.0" android:viewportHeight="108.0"\n'
             '  xmlns:android="http://schemas.android.com/apk/res/android">\n'
             '    <path android:fillColor="%s" android:pathData="M0,0h108v108h-108z" />\n'
             '</vector>\n' % hexcol)
    for name in BG_NAMES:
        p = os.path.join(dec, "res", "drawable", name)
        if not os.path.isfile(p):
            raise SystemExit("missing " + p)
        open(p, "w", encoding="utf-8", newline="\n").write(bgxml)
    mono_path = os.path.join(dec, "res", "drawable", "ic_launcher_monochrome.xml")
    if os.path.isfile(mono_path):
        open(mono_path, "w", encoding="utf-8", newline="\n").write(MONO_XML)
    adaptive = glob.glob(os.path.join(dec, "res", "mipmap-anydpi", "ic_launcher*.xml"))
    if not adaptive:
        raise SystemExit("no adaptive icon XML found")
    for p in adaptive:
        s = open(p, encoding="utf-8").read()
        s2 = re.sub(r"\n\s*<monochrome[^>]*/>", "", s)
        if s2 != s:
            open(p, "w", encoding="utf-8", newline="\n").write(s2)

    # ---------- manifest ----------
    mp = os.path.join(dec, "AndroidManifest.xml")
    m = open(mp, encoding="utf-8").read()
    old, new = args.from_package, args.to_package
    if f'package="{old}"' not in m:
        raise SystemExit("source manifest does not have package=%s" % old)
    m = m.replace(f'package="{old}"', f'package="{new}"', 1)
    auth = m.replace(f'android:authorities="{old}.', f'android:authorities="{new}.')
    if auth == m and f'android:authorities="{old}.' in m:
        raise SystemExit("authority rewrite failed")
    m = auth
    m = m.replace(f'android:name="{old}.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION"',
                  f'android:name="{new}.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION"')
    m = m.replace(f'android:taskAffinity="{old}.', f'android:taskAffinity="{new}.')
    if f'android:label="{args.from_label}"' not in m:
        raise SystemExit("application label %r not found in manifest" % args.from_label)
    m = m.replace(f'android:label="{args.from_label}"', f'android:label="{args.to_label}"')
    open(mp, "w", encoding="utf-8", newline="\n").write(m)

    # ---------- strings ----------
    replaced = 0
    string_files = 0
    for p in glob.glob(os.path.join(dec, "res", "values*", "strings.xml")):
        s = open(p, encoding="utf-8").read()
        if args.from_label in s:
            n = s.count(args.from_label)
            replaced += n
            string_files += 1
            open(p, "w", encoding="utf-8", newline="\n").write(s.replace(args.from_label, args.to_label))

    # ---------- apktool.yml versions ----------
    yml = os.path.join(dec, "apktool.yml")
    if not os.path.isfile(yml):
        raise SystemExit("apktool.yml missing: " + yml)
    y = open(yml, encoding="utf-8").read()
    if args.version_code is not None:
        y, n1 = re.subn(r"(?m)^(\s*versionCode:\s*)\S+", lambda mo: mo.group(1) + str(args.version_code), y, count=1)
        if n1 != 1:
            raise SystemExit("could not update versionCode in apktool.yml")
    if args.version_name is not None:
        y, n2 = re.subn(r"(?m)^(\s*versionName:\s*).*$", lambda mo: mo.group(1) + args.version_name, y, count=1)
        if n2 != 1:
            raise SystemExit("could not update versionName in apktool.yml")
    open(yml, "w", encoding="utf-8", newline="\n").write(y)

    print("REBRAND_OK " + json.dumps({
        "package": new, "label": args.to_label, "icons_written": icon_count,
        "strings_replaced": replaced, "string_files": string_files,
        "version_code": args.version_code, "version_name": args.version_name,
        "old_package_specs_remaining": m.count('"' + old),
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()

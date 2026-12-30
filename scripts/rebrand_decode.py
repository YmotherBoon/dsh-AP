from PIL import Image, ImageDraw
import os, re, glob, shutil
DEC=r"D:\dshgo-mod\decoded"
SRC=r"D:\dshgo-mod\branding\dsh-ap-icon-chosen.png"
im=Image.open(SRC).convert("RGB")
# sample background color at corner
bg=im.getpixel((2,2)); print("corner color",bg)
# make square canvas 1024 from 1254 source
im=im.resize((1024,1024), Image.LANCZOS)
# mask helpers at 4x for antialias
def rounded_mask(size, radius):
    S=4; m=Image.new("L",(size*S,size*S),0)
    ImageDraw.Draw(m).rounded_rectangle([0,0,size*S-1,size*S-1], radius=radius*S, fill=255)
    return m.resize((size,size), Image.LANCZOS)
def circle_mask(size):
    S=4; m=Image.new("L",(size*S,size*S),0)
    ImageDraw.Draw(m).ellipse([0,0,size*S-1,size*S-1], fill=255)
    return m.resize((size,size), Image.LANCZOS)
square_rounded=Image.new("RGBA",(1024,1024),(0,0,0,0)); square_rounded.paste(im,(0,0),rounded_mask(1024,224))
round_icon=Image.new("RGBA",(1024,1024),(0,0,0,0)); round_icon.paste(im,(0,0),circle_mask(1024))
foreground=im.convert("RGBA")
dens={"mdpi":(48,108),"hdpi":(72,162),"xhdpi":(96,216),"xxhdpi":(144,324),"xxxhdpi":(192,432)}
variants=["","_frost","_ink","_night"]
for d,(legacy,fg) in dens.items():
    dd=os.path.join(DEC,"res","mipmap-"+d)
    for v in variants:
        # legacy square + round
        square_rounded.resize((legacy,legacy), Image.LANCZOS).save(os.path.join(dd,f"ic_launcher{v}.png"))
        round_icon.resize((legacy,legacy), Image.LANCZOS).save(os.path.join(dd,f"ic_launcher{v}_round.png"))
        foreground.resize((fg,fg), Image.LANCZOS).save(os.path.join(dd,f"ic_launcher{v}_foreground.png"))
print("icons written")
# background drawables -> solid color matching icon bg
hexcol="#FF%02X%02X%02X"%bg
bgxml=f'''<?xml version="1.0" encoding="utf-8"?>
<vector android:height="108.0dip" android:width="108.0dip" android:viewportWidth="108.0" android:viewportHeight="108.0"
  xmlns:android="http://schemas.android.com/apk/res/android">
    <path android:fillColor="{hexcol}" android:pathData="M0,0h108v108h-108z" />
</vector>
'''
for name in ["ic_launcher_background.xml","ic_launcher_ink_background.xml","ic_launcher_frost_background.xml","ic_launcher_night_background.xml"]:
    open(os.path.join(DEC,"res","drawable",name),"w",encoding="utf-8",newline="\n").write(bgxml)
# monochrome -> white upward dart/shield shape
mono='''<?xml version="1.0" encoding="utf-8"?>
<vector android:height="108.0dip" android:width="108.0dip" android:viewportWidth="108.0" android:viewportHeight="108.0"
  xmlns:android="http://schemas.android.com/apk/res/android">
    <path android:fillColor="#ffffffff" android:pathData="M54,20 L72,46 L60,46 L60,88 L48,88 L48,46 L36,46 Z" />
    <path android:fillColor="#ffffffff" android:pathData="M28,54 L36,62 L36,72 L28,64 Z M80,54 L72,62 L72,72 L80,64 Z" />
</vector>
'''
open(os.path.join(DEC,"res","drawable","ic_launcher_monochrome.xml"),"w",encoding="utf-8",newline="\n").write(mono)
# remove monochrome lines from adaptive-icon xmls
for p in glob.glob(os.path.join(DEC,"res","mipmap-anydpi","ic_launcher*.xml")):
    s=open(p,encoding="utf-8").read()
    s2=re.sub(r'\n\s*<monochrome[^>]*/>','',s)
    if s2!=s: open(p,"w",encoding="utf-8",newline="\n").write(s2)
# ---- manifest patch ----
mp=os.path.join(DEC,"AndroidManifest.xml")
m=open(mp,encoding="utf-8").read()
OLD="io.github.ccch1mneyyy.dsh_app"; NEW="com.ymotherboon.dshap"
assert f'package="{OLD}"' in m
m=m.replace(f'package="{OLD}"', f'package="{NEW}"',1)
m=m.replace(f'android:authorities="{OLD}.', f'android:authorities="{NEW}.')
m=m.replace(f'android:name="{OLD}.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION"', f'android:name="{NEW}.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION"')
m=m.replace(f'android:taskAffinity="{OLD}.', f'android:taskAffinity="{NEW}.')
m=m.replace('android:label="DSH Go"', 'android:label="DSH AP"')
open(mp,"w",encoding="utf-8",newline="\n").write(m)
# verify counts
print("manifest old-pkg remaining occurrences:", m.count(OLD), "(component class names expected)")
for pat in ['authorities="'+NEW, 'DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION', 'android:label="DSH AP"','package="'+NEW+'"']:
    print(pat[:50], m.count(pat))
# ---- strings replace DSH Go -> DSH AP ----
cnt=0
for p in glob.glob(os.path.join(DEC,"res","values*","strings.xml")):
    s=open(p,encoding="utf-8").read()
    if "DSH Go" in s:
        n=s.count("DSH Go"); cnt+=n
        open(p,"w",encoding="utf-8",newline="\n").write(s.replace("DSH Go","DSH AP"))
print("strings DSH Go replaced:",cnt)

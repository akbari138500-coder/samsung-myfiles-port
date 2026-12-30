#!/usr/bin/env python3
"""Repack apktool output optimized: deflate-9 everything except
resources.arsc (stored, mmap) and baseline.prof(m) (stored, Android 11+
rule). Dex/.so compression is the big win vs apktool's stored entries;
extractNativeLibs=true in manifest so .so extract at install as before.
Usage: repack.py IN.apk OUT.apk"""
import sys, zipfile
src, dst = sys.argv[1], sys.argv[2]
zin = zipfile.ZipFile(src)
zout = zipfile.ZipFile(dst, 'w')
stored = deflated = 0
for i in zin.infolist():
    if i.filename.startswith('META-INF/') and i.filename.rsplit('.', 1)[-1] in ('SF', 'RSA', 'DSA', 'EC', 'MF'):
        continue
    data = zin.read(i.filename)
    keep_stored = i.filename == 'resources.arsc' or \
        i.filename.startswith('assets/dexopt/')
    if keep_stored:
        zout.writestr(i.filename, data, compress_type=zipfile.ZIP_STORED)
        stored += 1
    else:
        zout.writestr(i.filename, data, compress_type=zipfile.ZIP_DEFLATED,
                      compresslevel=9)
        deflated += 1
zout.close()
print(f'repacked: {deflated} deflated, {stored} stored')

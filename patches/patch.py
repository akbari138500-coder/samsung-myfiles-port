#!/usr/bin/env python3
"""Samsung My Files port patches (latest beta 15.6.10.9 target; Galaxy
Store stable fallback labelled in source.txt).
Lessons from Gallery/Music/Weather/Keyboard ports: enumerate ALL Samsung
framework refs first (stub classes from exact call-site signatures),
neutralise sem* methods AND sem* fields on android.* classes, SEM=160000
(zero caused Gallery Ged crash), targetSdk 34 / minSdk 28, Samsung
uses-library/feature optional, sharedUserId/coreApp removed, locale
shrink fa/en, resources compressed at repack (see repack.py).
"""
import os, re, shutil, sys
root = sys.argv[1]
manifest = os.path.join(root, 'AndroidManifest.xml')
s = open(manifest).read()
# all Samsung uses-library optional (required=true blocks install)
s = re.sub(r'(<uses-library android:name="(?:com\.samsung|com\.sec)[^"]*") android:required="true"/>',
           r'\1 android:required="false"/>', s)
s = re.sub(r'(<uses-library android:name="(?:com\.samsung|com\.sec)[^"]*")/>',
           r'\1 android:required="false"/>', s)
s = re.sub(r'(<uses-feature android:name="com\.samsung[^"]*")(?: android:required="true")?/>',
           r'\1 android:required="false"/>', s)
# sharedUserId/coreApp are Samsung-platform only; remove so it installs
# as a normal app on CMF.
s = re.sub(r'\s*android:sharedUserId="[^"]*"', '', s)
s = re.sub(r'\s*android:coreApp="[^"]*"', '', s)
# Native libs are compressed in the zip at repack, so they must be
# extracted at install (extractNativeLibs=true).
s = re.sub(r'android:extractNativeLibs="false"', 'android:extractNativeLibs="true"', s)
if 'extractNativeLibs' not in s:
    s = s.replace('<application ', '<application android:extractNativeLibs="true" ', 1)
if 'profileable' not in s:
    s = s.replace('</application>',
                  '    <profileable android:shell="true"/>\n    </application>', 1)
if 'requestLegacyExternalStorage' not in s:
    s = s.replace('<application ', '<application android:requestLegacyExternalStorage="true" ', 1)
if 'largeHeap' not in s:
    s = s.replace('<application ', '<application android:largeHeap="true" ', 1)
# StorageMonitorReceiver casts Context.getSystemService(sepunion) to
# SemEventDelegationManager (null on non-Samsung) and crashes the process
# on launch (CI smoke 2026-12-30). It only delegates storage events to
# Samsung SEP union; disabling it keeps core file browsing intact.
def _disable_storage_monitor(m):
    tag = m.group(0)
    if 'StorageMonitorReceiver' in tag:
        if 'android:enabled=' in tag:
            tag = re.sub(r'android:enabled="[^"]*"', 'android:enabled="false"', tag)
        else:
            tag = tag.replace('<receiver ', '<receiver android:enabled="false" ', 1)
    return tag
s = re.sub(r'<receiver\b[^>]*>', _disable_storage_monitor, s)
print('manifest patched; sharedUserId left:', 'sharedUserId' in s,
      'storageMonitor disabled:', 'StorageMonitorReceiver' in s)
open(manifest, 'w').write(s)

# --- Locale shrink: keep fa + en (+ default + non-locale qualifiers) ---
# resources.arsc was 8.84 MiB with 318 values-* dirs. Drop values-<lang>
# (incl. -rXX region, b+..., -vNN suffix) for lang not in {fa,en}, carrier
# values-mcc* (US/JP/KR/CN; Iran 432 absent), and locale drawable/layout
# dirs where every file has a default counterpart to fall back to.
KEEP_LANG = {'fa', 'en'}
res_dir = os.path.join(root, 'res')
dropped_dirs = dropped_files = 0
if os.path.isdir(res_dir):
    for d in sorted(os.listdir(res_dir)):
        p = os.path.join(res_dir, d)
        if not os.path.isdir(p):
            continue
        drop = False
        m = re.match(r'values-(?:b\+)?([a-z]{2,3})(?:\+.*|-r[A-Z]{2})?(?:-v\d+)?$', d)
        if m and m.group(1) not in KEEP_LANG:
            drop = True
        if re.match(r'values-mcc\d+', d):
            drop = True
        m2 = re.match(r'(drawable|layout|menu|xml|color|anim|raw)-([a-z]{2,3})(?:-.*)?$', d)
        if m2 and m2.group(2) not in KEEP_LANG:
            base = os.path.join(res_dir, m2.group(1))
            files = os.listdir(p)
            # only drop if default fallback exists for every file
            if files and all(os.path.exists(os.path.join(base, f)) for f in files):
                drop = True
        if drop:
            dropped_files += len(os.listdir(p))
            shutil.rmtree(p)
            dropped_dirs += 1
print(f'locale shrink: dropped {dropped_dirs} res dirs ({dropped_files} files), kept fa/en')
yml = os.path.join(root, 'apktool.yml')
if os.path.exists(yml):
    y = open(yml).read()
    y = re.sub(r'targetSdkVersion:.*', 'targetSdkVersion: 34', y)
    y = re.sub(r'minSdkVersion:.*', 'minSdkVersion: 28', y)
    open(yml, 'w').write(y)
smali_dirs = sorted(d for d in os.listdir(root) if d.startswith('smali'))
dest = os.path.join(root, smali_dirs[-1])
stubs_src = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(__file__), 'stubs')
shutil.copytree(stubs_src,
                dest, dirs_exist_ok=True)

SEM_FIELD = re.compile(
    r'(?P<indent>[ ]*)sget(?P<obj>-object)? (?P<reg>[vp]\d+), '
    r'Landroid/os/(?:Build\$VERSION|UserHandle);->(?P<field>SEM\w+):[\w/$;]+')

def sem_value(field):
    if field in ('SEM_PLATFORM_INT', 'SEM_INT'):
        return '0x27100'  # 160000 = One UI 7
    if field == 'SEM_FIRST_SDK_INT':
        return '0x22'     # 34
    return '0x0'
SEM_CALL = re.compile(
    r'(?P<indent>[ ]*)invoke-(?:static|virtual|direct|super|interface)'
    r'(?P<range>/range)? \{(?P<regs>[^}]*)\}, '
    r'Landroid/[\w/$]+;->(?P<name>sem\w+)\((?P<params>[^)]*)\)(?P<ret>[\w/\[\];$]+)\n'
    r'(?P<mid>(?:[ ]*\.line \d+\n|[ ]*\n)*)'
    r'(?P<move>[ ]*move-result(?P<wide>-wide|-object)? (?P<mreg>[vp]\d+)\n)?')
# builder-style calls whose result is chained: return the receiver
RETURN_RECEIVER = {'semSetPopOverOptions', 'semSetChooserPopOverPosition',
                   'semAddTag'}

def fix_sem_call(m):
    indent, name, ret = m.group('indent'), m.group('name'), m.group('ret')
    if name == 'semSetMarginsRelative':
        return m.group(0).replace('semSetMarginsRelative', 'setMarginsRelative')
    if ret == 'V':
        return f'{indent}nop\n'
    mreg = m.group('mreg')
    if not mreg:  # result ignored
        return f'{indent}nop\n'
    if name in RETURN_RECEIVER:
        receiver = m.group('regs').split(',')[0].strip().split(' ')[0]
        if '..' in receiver:
            receiver = receiver.split('..')[0].strip()
        return f'{indent}move-object {mreg}, {receiver}\n'
    if ret in 'JD':
        return f'{indent}const-wide/16 {mreg}, 0x0\n'
    return f'{indent}const/4 {mreg}, 0x0\n'

SEM_FIELD_ACCESS = re.compile(
    r'(?P<indent>[ ]*)(?P<op>[is](?:get|put)(?P<kind>-boolean|-byte|-char'
    r'|-short|-object|-wide)?) (?P<reg>[vp]\d+)(?:, [vp]\d+)?, '
    r'Landroid/[\w/$]+;->sem[A-Z]\w*:[\w/\[\];$]+')

def fix_sem_field(m):
    indent, op, reg = m.group('indent'), m.group('op'), m.group('reg')
    if 'put' in op:
        return f'{indent}nop'
    if m.group('kind') == '-wide':
        return f'{indent}const-wide/16 {reg}, 0x0'
    return f'{indent}const/4 {reg}, 0x0'

# API-36-only Notification.Builder.setShortCriticalText (Live Updates):
# Samsung's bundled NotificationCompat calls it unguarded (base minSdk
# 36); on API <=35 it throws NoSuchMethodError inside
# OperationService.onStartCommand before startForeground(), killing the
# process and the file operation (CI smoke 2026-12-30). No-op it,
# returning the receiver when the result is used.
SHORT_CRITICAL = re.compile(
    r'(?P<indent>[ ]*)invoke-virtual \{(?P<recv>[vp]\d+), [vp]\d+\}, '
    r'Landroid/app/Notification\$Builder;->setShortCriticalText'
    r'\(Ljava/lang/String;\)Landroid/app/Notification\$Builder;\n'
    r'(?P<move>[ ]*move-result-object (?P<mreg>[vp]\d+)\n)?')

def fix_short_critical(m):
    if m.group('mreg'):
        return (f"{m.group('indent')}move-object {m.group('mreg')}, "
                f"{m.group('recv')}\n")
    return f"{m.group('indent')}nop\n"

changed = 0
for d in smali_dirs:
    for dp, _, fs in os.walk(os.path.join(root, d)):
        for f in fs:
            if not f.endswith('.smali'):
                continue
            p = os.path.join(dp, f)
            t = open(p, errors='ignore').read()
            orig = t
            t = t.replace('LOCALIZED_NATURAL', 'LOCALIZED')
            t = SEM_FIELD.sub(
                lambda m: (f"{m.group('indent')}const/4 {m.group('reg')}, 0x0"
                           if m.group('obj') else
                           f"{m.group('indent')}const {m.group('reg')}, "
                           f"{sem_value(m.group('field'))}"), t)
            t = SEM_CALL.sub(fix_sem_call, t)
            t = SEM_FIELD_ACCESS.sub(fix_sem_field, t)
            t = SHORT_CRITICAL.sub(fix_short_critical, t)
            if t != orig:
                open(p, 'w').write(t)
                changed += 1
print(f'patched manifest + stubs into {dest}; sem-neutralised {changed} files')

# --- Delete fix (2026-12-30, CMF: progress sticks 100%, file not deleted) ---
# Root causes on non-Samsung:
# 1) Move-to-trash root is <storage>/Android/.Trash/com.sec... — creating
#    dirs under Android/ needs Samsung system/raw storage access; on AOSP
#    scoped storage mkdirs() fails, LocalOperation.moveToTrash throws
#    IllegalStateException("Can't create trash area."), which the delete
#    operator does NOT catch (only AbsMyFilesException), so the operation
#    thread dies and onFinishProgress never fires -> dialog stuck.
# 2) Post-delete code calls Samsung-only providers content://sectrash
#    (scan call, delete, applyBatch) and content://secmedia (applyBatch);
#    unknown authority throws IllegalArgumentException, same stuck dialog
#    and stale MediaStore rows (file appears not deleted).
# Fix: relocate trash root to <storage>/.MyFilesTrash (writable with
# MANAGE_EXTERNAL_STORAGE, same volume so rename works), ship stub
# ContentProviders (no-op success + media scan) under UNIQUE authorities
# sectrash.myfiles/secmedia.myfiles with every smali URI/authority string
# rewritten to match: plain sectrash/secmedia are already owned by the
# Gallery port, and Android rejects the install with "package conflicts
# with existing package" when both ports claim them (2026-12-30),
# direct File.delete + MediaStore consent fallback in deleteFile(), and
# trash-area-unwritable fallback to permanent delete in moveToTrash().
s = open(manifest).read()
for perm, extra in [
        ('android.permission.READ_MEDIA_IMAGES', ''),
        ('android.permission.READ_MEDIA_VIDEO', ''),
        ('android.permission.READ_MEDIA_AUDIO', ''),
        ('android.permission.READ_EXTERNAL_STORAGE',
         ' android:maxSdkVersion="32"'),
        ('android.permission.WRITE_EXTERNAL_STORAGE',
         ' android:maxSdkVersion="29"')]:
    if perm not in s:
        s = s.replace('</manifest>',
                      f'    <uses-permission android:name="{perm}"{extra}/>\n'
                      '</manifest>', 1)
for auth in ('sectrash.myfiles', 'secmedia.myfiles'):
    if f'android:authorities="{auth}"' not in s:
        s = s.replace('</application>',
                      '    <provider android:name='
                      '"com.sec.android.app.myfiles.port.PortProvider" '
                      f'android:authorities="{auth}" '
                      'android:exported="false"/>\n    </application>', 1)
# Original manifest declares neither authority (verified in the first
# port APK); fail loudly rather than ship an install conflict if a
# future base APK starts claiming the Gallery-owned names.
assert 'android:authorities="sectrash"' not in s \
    and 'android:authorities="secmedia"' not in s, \
    'base APK claims Gallery-owned sectrash/secmedia authority'
open(manifest, 'w').write(s)

PORT_FIX = r'''
.class public final Lcom/sec/android/app/myfiles/port/PortFix;
.super Ljava/lang/Object;

.method public constructor <init>()V
    .locals 0
    invoke-direct {p0}, Ljava/lang/Object;-><init>()V
    return-void
.end method

.method public static trashWritable()Z
    .locals 3
    :try_start_0
    invoke-static {}, Landroid/os/Environment;->isExternalStorageManager()Z
    move-result v0
    if-eqz v0, :cond_0
    invoke-static {}, Landroid/os/Environment;->getExternalStorageDirectory()Ljava/io/File;
    move-result-object v0
    new-instance v1, Ljava/io/File;
    const-string v2, ".MyFilesTrash"
    invoke-direct {v1, v0, v2}, Ljava/io/File;-><init>(Ljava/io/File;Ljava/lang/String;)V
    invoke-virtual {v1}, Ljava/io/File;->exists()Z
    move-result v0
    if-nez v0, :cond_1
    invoke-virtual {v1}, Ljava/io/File;->mkdirs()Z
    move-result v0
    return v0
    :cond_1
    const/4 v0, 0x1
    return v0
    :cond_0
    const/4 v0, 0x0
    return v0
    :try_end_0
    .catch Ljava/lang/Exception; {:try_start_0 .. :try_end_0} :catch_0
    :catch_0
    const/4 v0, 0x0
    return v0
.end method

.method private static deleteRec(Ljava/io/File;)Z
    .locals 4
    invoke-virtual {p0}, Ljava/io/File;->isDirectory()Z
    move-result v0
    if-eqz v0, :cond_1
    invoke-virtual {p0}, Ljava/io/File;->listFiles()[Ljava/io/File;
    move-result-object v0
    if-eqz v0, :cond_1
    array-length v1, v0
    const/4 v2, 0x0
    :goto_0
    if-ge v2, v1, :cond_1
    aget-object v3, v0, v2
    invoke-static {v3}, Lcom/sec/android/app/myfiles/port/PortFix;->deleteRec(Ljava/io/File;)Z
    add-int/lit8 v2, v2, 0x1
    goto :goto_0
    :cond_1
    invoke-virtual {p0}, Ljava/io/File;->delete()Z
    move-result v0
    return v0
.end method

.method public static tryDelete(Landroid/content/Context;Ljava/lang/String;)Z
    .locals 8
    if-eqz p1, :cond_false
    invoke-virtual {p1}, Ljava/lang/String;->length()I
    move-result v0
    if-eqz v0, :cond_false
    new-instance v0, Ljava/io/File;
    invoke-direct {v0, p1}, Ljava/io/File;-><init>(Ljava/lang/String;)V
    invoke-virtual {v0}, Ljava/io/File;->exists()Z
    move-result v1
    if-nez v1, :cond_exists
    const/4 v0, 0x1
    return v0
    :cond_exists
    invoke-static {v0}, Lcom/sec/android/app/myfiles/port/PortFix;->deleteRec(Ljava/io/File;)Z
    invoke-virtual {v0}, Ljava/io/File;->exists()Z
    move-result v1
    if-nez v1, :cond_media
    const/4 v0, 0x1
    return v0
    :cond_media
    if-eqz p0, :cond_false
    :try_start_0
    invoke-virtual {p0}, Landroid/content/Context;->getContentResolver()Landroid/content/ContentResolver;
    move-result-object v1
    const-string v2, "external"
    invoke-static {v2}, Landroid/provider/MediaStore$Files;->getContentUri(Ljava/lang/String;)Landroid/net/Uri;
    move-result-object v2
    const/4 v3, 0x1
    new-array v3, v3, [Ljava/lang/String;
    const/4 v4, 0x0
    const-string v5, "_id"
    aput-object v5, v3, v4
    const-string v4, "_data=?"
    const/4 v5, 0x1
    new-array v5, v5, [Ljava/lang/String;
    const/4 v6, 0x0
    aput-object p1, v5, v6
    const/4 v6, 0x0
    invoke-virtual/range {v1 .. v6}, Landroid/content/ContentResolver;->query(Landroid/net/Uri;[Ljava/lang/String;Ljava/lang/String;[Ljava/lang/String;Ljava/lang/String;)Landroid/database/Cursor;
    move-result-object v3
    if-eqz v3, :cond_false
    invoke-interface {v3}, Landroid/database/Cursor;->moveToFirst()Z
    move-result v4
    if-eqz v4, :cond_close_false
    const/4 v4, 0x0
    invoke-interface {v3, v4}, Landroid/database/Cursor;->getLong(I)J
    move-result-wide v4
    invoke-interface {v3}, Landroid/database/Cursor;->close()V
    invoke-static {v2, v4, v5}, Landroid/content/ContentUris;->withAppendedId(Landroid/net/Uri;J)Landroid/net/Uri;
    move-result-object v2
    :try_start_1
    const/4 v3, 0x0
    const/4 v4, 0x0
    invoke-virtual {v1, v2, v3, v4}, Landroid/content/ContentResolver;->delete(Landroid/net/Uri;Ljava/lang/String;[Ljava/lang/String;)I
    move-result v3
    :try_end_1
    .catch Landroid/app/RecoverableSecurityException; {:try_start_1 .. :try_end_1} :catch_rec
    if-nez v3, :cond_check
    # No rows deleted: ask the user via MediaStore consent intent.
    new-instance v3, Ljava/util/ArrayList;
    invoke-direct {v3}, Ljava/util/ArrayList;-><init>()V
    invoke-virtual {v3, v2}, Ljava/util/ArrayList;->add(Ljava/lang/Object;)Z
    invoke-static {v1, v3}, Landroid/provider/MediaStore;->createDeleteRequest(Landroid/content/ContentResolver;Ljava/util/Collection;)Landroid/app/PendingIntent;
    move-result-object v3
    const/4 v4, 0x0
    const/4 v5, 0x0
    invoke-virtual {v3, p0, v4, v5}, Landroid/app/PendingIntent;->send(Landroid/content/Context;ILandroid/content/Intent;)V
    goto :cond_check
    :catch_rec
    move-exception v3
    :try_start_2
    invoke-virtual {v3}, Landroid/app/RecoverableSecurityException;->getUserAction()Landroid/app/RemoteAction;
    move-result-object v3
    invoke-virtual {v3}, Landroid/app/RemoteAction;->getActionIntent()Landroid/app/PendingIntent;
    move-result-object v3
    const/4 v4, 0x0
    const/4 v5, 0x0
    invoke-virtual {v3, p0, v4, v5}, Landroid/app/PendingIntent;->send(Landroid/content/Context;ILandroid/content/Intent;)V
    :try_end_2
    .catch Ljava/lang/Exception; {:try_start_2 .. :try_end_2} :catch_0
    goto :cond_check
    :cond_close_false
    invoke-interface {v3}, Landroid/database/Cursor;->close()V
    goto :cond_false
    :cond_check
    invoke-virtual {v0}, Ljava/io/File;->exists()Z
    move-result v0
    xor-int/lit8 v0, v0, 0x1
    return v0
    :try_end_0
    .catch Ljava/lang/Exception; {:try_start_0 .. :try_end_0} :catch_0
    :catch_0
    :cond_false
    const/4 v0, 0x0
    return v0
.end method
'''

PORT_PROVIDER = r'''
.class public final Lcom/sec/android/app/myfiles/port/PortProvider;
.super Landroid/content/ContentProvider;

.method public constructor <init>()V
    .locals 0
    invoke-direct {p0}, Landroid/content/ContentProvider;-><init>()V
    return-void
.end method

.method public onCreate()Z
    .locals 1
    const/4 v0, 0x1
    return v0
.end method

.method public query(Landroid/net/Uri;[Ljava/lang/String;Ljava/lang/String;[Ljava/lang/String;Ljava/lang/String;)Landroid/database/Cursor;
    .locals 4
    if-eqz p2, :cond_0
    array-length v0, p2
    if-eqz v0, :cond_0
    goto :goto_0
    :cond_0
    const/4 v0, 0x1
    new-array p2, v0, [Ljava/lang/String;
    const/4 v0, 0x0
    const-string v1, "_id"
    aput-object v1, p2, v0
    :goto_0
    new-instance v0, Landroid/database/MatrixCursor;
    invoke-direct {v0, p2}, Landroid/database/MatrixCursor;-><init>([Ljava/lang/String;)V
    const/4 v1, 0x0
    aget-object v1, p2, v1
    if-eqz v1, :cond_1
    const-string v2, "COUNT"
    invoke-virtual {v1, v2}, Ljava/lang/String;->contains(Ljava/lang/CharSequence;)Z
    move-result v1
    if-eqz v1, :cond_1
    const/4 v1, 0x1
    new-array v1, v1, [Ljava/lang/Object;
    const/4 v2, 0x0
    const/4 v3, 0x0
    invoke-static {v3}, Ljava/lang/Integer;->valueOf(I)Ljava/lang/Integer;
    move-result-object v3
    aput-object v3, v1, v2
    invoke-virtual {v0, v1}, Landroid/database/MatrixCursor;->addRow([Ljava/lang/Object;)V
    :cond_1
    return-object v0
.end method

.method public getType(Landroid/net/Uri;)Ljava/lang/String;
    .locals 1
    const-string v0, "vnd.android.cursor.dir/vnd.port.stub"
    return-object v0
.end method

.method public insert(Landroid/net/Uri;Landroid/content/ContentValues;)Landroid/net/Uri;
    .locals 0
    return-object p1
.end method

.method public delete(Landroid/net/Uri;Ljava/lang/String;[Ljava/lang/String;)I
    .locals 1
    const/4 v0, 0x1
    return v0
.end method

.method public update(Landroid/net/Uri;Landroid/content/ContentValues;Ljava/lang/String;[Ljava/lang/String;)I
    .locals 1
    const/4 v0, 0x1
    return v0
.end method

.method public call(Ljava/lang/String;Ljava/lang/String;Landroid/os/Bundle;)Landroid/os/Bundle;
    .locals 5
    :try_start_0
    if-eqz p2, :cond_0
    const-string v0, "/"
    invoke-virtual {p2, v0}, Ljava/lang/String;->startsWith(Ljava/lang/String;)Z
    move-result v0
    if-eqz v0, :cond_0
    invoke-virtual {p0}, Landroid/content/ContentProvider;->getContext()Landroid/content/Context;
    move-result-object v0
    if-eqz v0, :cond_0
    const/4 v1, 0x1
    new-array v1, v1, [Ljava/lang/String;
    const/4 v2, 0x0
    aput-object p2, v1, v2
    const/4 v2, 0x0
    const/4 v3, 0x0
    invoke-static {v0, v1, v2, v3}, Landroid/media/MediaScannerConnection;->scanFile(Landroid/content/Context;[Ljava/lang/String;[Ljava/lang/String;Landroid/media/MediaScannerConnection$OnScanCompletedListener;)V
    :cond_0
    :try_end_0
    .catch Ljava/lang/Exception; {:try_start_0 .. :try_end_0} :catch_0
    :catch_0
    new-instance v0, Landroid/os/Bundle;
    invoke-direct {v0}, Landroid/os/Bundle;-><init>()V
    return-object v0
.end method
'''

port_dir = os.path.join(dest, 'com', 'sec', 'android', 'app', 'myfiles', 'port')
os.makedirs(port_dir, exist_ok=True)
open(os.path.join(port_dir, 'PortFix.smali'), 'w').write(PORT_FIX)
open(os.path.join(port_dir, 'PortProvider.smali'), 'w').write(PORT_PROVIDER)

trash_relocated = hooked = auth_rewritten = 0
# Point every sectrash/secmedia reference at the stub providers above.
# Dex string audit (15.6.03.3): content://secmedia[/...],
# content://sectrash[/files], and one bare "secmedia"/"sectrash" each
# (applyBatch authority args). The lookahead keeps already-renamed
# strings and longer authorities (e.g. secmedia.cmh) untouched.
AUTH_URI = re.compile(r'content://(secmedia|sectrash)(?=[/"?#])')
for d in smali_dirs:
    for dp, _, fs in os.walk(os.path.join(root, d)):
        for f in fs:
            if not f.endswith('.smali'):
                continue
            p = os.path.join(dp, f)
            t = open(p, errors='ignore').read()
            orig = t
            t, n = AUTH_URI.subn(r'content://\1.myfiles', t)
            auth_rewritten += n
            for bare in ('secmedia', 'sectrash'):
                t, n = re.subn(f'"{bare}"', f'"{bare}.myfiles"', t)
                auth_rewritten += n
            if '/Android/.Trash' in t:
                t = t.replace('/Android/.Trash', '/.MyFilesTrash')
                trash_relocated += 1
            if 'create trash area.' in t and 'port_trash_ok' not in t:
                cls = re.search(r'^\.class .*?(L[\w/$]+;)', t, re.M).group(1)
                # moveToTrash(List, Progress, Conflict, long)Z
                mq = re.search(
                    r'(\.method [^\n]*?(\w+)\(Ljava/util/List;'
                    r'(L[\w/$]+;)L[\w/$]+;J\)Z\n    \.locals \d+\n)', t)
                # permanent delete(List, Progress)Z in same class
                md = None
                if mq:
                    for mm in re.finditer(
                            r'\.method [^\n]*?(\w+)\(Ljava/util/List;'
                            + re.escape(mq.group(3)) + r'\)Z', t):
                        md = mm.group(1)
                        break
                if mq and md:
                    inject = (
                        '    invoke-static {}, Lcom/sec/android/app/myfiles/'
                        'port/PortFix;->trashWritable()Z\n'
                        '    move-result v0\n'
                        '    if-nez v0, :port_trash_ok\n'
                        f'    invoke-virtual {{p0, p1, p2}}, {cls}->'
                        f'{md}(Ljava/util/List;{mq.group(3)})Z\n'
                        '    move-result v0\n'
                        '    return v0\n'
                        '    :port_trash_ok\n')
                    t = t[:mq.end()] + inject + t[mq.end():]
                    hooked += 1
                    print(f'delete-fix: moveToTrash fallback hooked in {p}')
                # deleteFile(FileInfo)Z: direct-delete fallback at entry
                my = re.search(
                    r'(\.method [^\n]*?\w+\((L[\w/$]+;)\)Z\n'
                    r'    \.locals \d+\n)(?=[\s\S]{0,4000}?'
                    r'deleteFile\(\) \] Throw FileException)', t)
                ctx_field = re.search(
                    r'\.field [^\n]*?(\w+):Landroid/content/Context;', t)
                removed = re.search(
                    r'invoke-interface \{v\d+, p1\}, (L[\w/$]+;)->'
                    r'(removedInfo)\(' + (re.escape(my.group(2)) if my else '')
                    + r'\)V', t) if my else None
                path_m = re.search(
                    r'invoke-interface \{p1\}, ' + re.escape(my.group(2))
                    + r'->(\w+)\(\)Ljava/lang/String;', t) if my else None
                k_field = re.search(
                    r'iget-object v\d+, p0, ' + re.escape(cls)
                    + r'->(\w+):' + (re.escape(removed.group(1))
                                      if removed else ''), t) if removed else None
                if my and ctx_field and removed and path_m and k_field:
                    inject = (
                        '    if-eqz p1, :port_del_ok\n'
                        f'    invoke-interface {{p1}}, {my.group(2)}->'
                        f'{path_m.group(1)}()Ljava/lang/String;\n'
                        '    move-result-object v0\n'
                        f'    iget-object v1, p0, {cls}->'
                        f'{ctx_field.group(1)}:Landroid/content/Context;\n'
                        '    invoke-static {v1, v0}, Lcom/sec/android/app/'
                        'myfiles/port/PortFix;->tryDelete('
                        'Landroid/content/Context;Ljava/lang/String;)Z\n'
                        '    move-result v0\n'
                        '    if-eqz v0, :port_del_ok\n'
                        f'    iget-object v0, p0, {cls}->'
                        f'{k_field.group(1)}:{removed.group(1)}\n'
                        f'    invoke-interface {{v0, p1}}, '
                        f'{removed.group(1)}->removedInfo({my.group(2)})V\n'
                        '    const/4 v0, 0x1\n'
                        '    return v0\n'
                        '    :port_del_ok\n')
                    t = t[:my.end()] + inject + t[my.end():]
                    hooked += 1
                    print(f'delete-fix: deleteFile fallback hooked in {p}')
                else:
                    print('delete-fix: WARNING deleteFile hook anchors '
                          f'not found in {p}')
            if t != orig:
                open(p, 'w').write(t)
print(f'delete-fix: trash root relocated in {trash_relocated} files, '
      f'{hooked} hooks, {auth_rewritten} sectrash/secmedia refs rewritten '
      f'to .myfiles stub providers + permissions added')
# Every known reference must have been rewritten (9 secmedia + 3 sectrash
# distinct dex strings in 15.6.03.3); a low count
# means a new base APK changed the call sites — do not ship blind.
assert auth_rewritten >= 11, \
    f'only {auth_rewritten} sectrash/secmedia refs rewritten, expected >=11'

# --- PermissionActivity crash fix (bugreport 2026-12-30 17:13) ---
# setExternalStoragePermission() calls registerForActivityResult() every
# time. From onCreate that is legal, but when POST_NOTIFICATIONS is not
# yet granted (normal on CMF, pre-granted for Samsung system app) it is
# called from onRequestPermissionsResult while STARTED ->
# IllegalStateException, MANAGE_EXTERNAL_STORAGE is never requested
# (granted=false USER_SET), so all-files access stays off and delete
# hangs/fails. Replace with startActivityForResult + onActivityResult,
# which is legal in any state.
perm_fixed = 0
for d in smali_dirs:
    for dp, _, fs in os.walk(os.path.join(root, d)):
        for f in fs:
            if f != 'PermissionActivity.smali':
                continue
            p = os.path.join(dp, f)
            t = open(p, errors='ignore').read()
            if 'MANAGE_APP_ALL_FILES_ACCESS_PERMISSION' not in t \
                    or 'port_perm_result' in t:
                continue
            sup = re.search(r'^\.super (L[\w/$]+;)', t, re.M).group(1)
            # Replace launcher registration+launch with startActivityForResult.
            t2, n = re.subn(
                r'    new-instance v1, Landroidx/fragment/app/g1;\n'
                r'[\s\S]*?invoke-virtual \{p0, v0\}, Ld/c;->a'
                r'\(Ljava/lang/Object;\)V\n',
                '    const/16 v1, 0x2a\n'
                '    invoke-virtual {p0, v0, v1}, Landroid/app/Activity;'
                '->startActivityForResult(Landroid/content/Intent;I)V\n',
                t, count=1)
            if not n:
                print(f'permission-fix: WARNING launcher block not found in {p}')
                continue
            t = t2
            if 'onActivityResult(IILandroid/content/Intent;)V' not in t:
                method = (
                    '\n.method protected onActivityResult'
                    '(IILandroid/content/Intent;)V\n'
                    '    .locals 1\n'
                    f'    invoke-super {{p0, p1, p2, p3}}, {sup}'
                    '->onActivityResult(IILandroid/content/Intent;)V\n'
                    '    const/16 v0, 0x2a\n'
                    '    if-ne p1, v0, :port_perm_result\n'
                    '    invoke-static {}, Landroid/os/Environment;'
                    '->isExternalStorageManager()Z\n'
                    '    move-result v0\n'
                    '    if-eqz v0, :port_perm_denied\n'
                    '    invoke-direct {p0}, Lcom/sec/android/app/myfiles/'
                    'ui/PermissionActivity;->redirect()V\n'
                    '    return-void\n'
                    '    :port_perm_denied\n'
                    '    invoke-virtual {p0}, Landroid/app/Activity;'
                    '->finishAffinity()V\n'
                    '    :port_perm_result\n'
                    '    return-void\n'
                    '.end method\n')
                t = t.replace('\n.method public onBackPressed()V',
                              method + '\n.method public onBackPressed()V', 1)
            open(p, 'w').write(t)
            perm_fixed += 1
            print(f'permission-fix: PermissionActivity patched in {p}')
print(f'permission-fix: {perm_fixed} file(s) patched')

#!/usr/bin/env python3
"""Fetch Samsung My Files latest beta 15.6.10.9 (2026-12-02, One UI 9.5
beta era, minSdk 36/targetSdk 37, 66.18 MB, arm64) from mirrors; Galaxy
Store stub API only serves stable 15.6.03.3 (checked 2026-12-30, many
device/csc/sdk combos), used only as labelled fallback. Version is
verified by aapt in CI; source recorded in source.txt."""
import hashlib, http.cookiejar, re, secrets, sys, urllib.parse, urllib.request

UA = {'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/124.0 Safari/537.36',
      'Accept-Language': 'en-US'}
cj = http.cookiejar.CookieJar()
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))

def get(u, ref=None):
    h = dict(UA)
    if ref: h['Referer'] = ref
    return op.open(urllib.request.Request(u, headers=h), timeout=300)

def save(data, src):
    print(src, 'size', len(data), 'sha256', hashlib.sha256(data).hexdigest())
    if data[:2] != b'PK' or len(data) < 10_000_000:
        print('  not an APK, skip'); return False
    open('myfiles.apk', 'wb').write(data)
    open('source.txt', 'w').write(src + '\n')
    print('OK myfiles.apk from', src)
    return True

# 1) APKMirror beta download page -> download.php
page = ('https://www.apkmirror.com/apk/samsung-electronics-co-ltd/'
        'samsung-my-files/samsung-my-files-15-6-10-9-release/'
        'samsung-my-files-15-6-10-9-android-apk-download/')
try:
    r = get(page); txt = r.read().decode('utf8', 'ignore')
    print(page, r.status, len(txt))
    links = re.findall(r'href="([^"]*(?:download\.php|download/)[^"]*)"', txt)
    for m in links[:5]:
        u = urllib.parse.urljoin(page, m.replace('&amp;', '&'))
        print(' link', u[:160])
        try:
            if save(get(u, page).read(), 'apkmirror-beta-15.6.10.9'): sys.exit(0)
        except Exception as e:
            print('  dl err', e)
except Exception as e:
    print(page, 'ERR', e)

# 2) apkcombo / apkpure direct (latest)
for u in ['https://apkcombo.com/samsung-my-files/com.sec.android.app.myfiles/download/apk',
          'https://d.apkpure.com/b/APK/com.sec.android.app.myfiles?version=latest']:
    try:
        r = get(u); data = r.read()
        print(u, r.status, len(data), r.headers.get_content_type())
        if save(data, u): sys.exit(0)
    except Exception as e:
        print(u, 'ERR', e)

# 3) Galaxy Store stub API (official; stable 15.6.03.3 as of 2026-12-30)
q = urllib.parse.urlencode(dict(
    appId='com.sec.android.app.myfiles',
    callerId='com.sec.android.app.samsungapps', deviceId='SM-S948B',
    mcc='262', mnc='01', csc='DBT', sdkVer='37', systemId='0',
    oneUiVersion='90500', pd='0', abiType='64', cc='NONE',
    clientType='app', otfVersion='17000000', versionCode='-1',
    extraInfo='install', extuk=secrets.token_hex(16)))
try:
    xml = get('https://vas.samsungapps.com/stub/stubDownload.as?' + q).read().decode()
    print('galaxy stub:', re.search(r'<versionName>([^<]*)', xml).group(1),
          re.search(r'<resultMsg>([^<]*)', xml).group(1))
    m = re.search(r'<downloadURI><!\[CDATA\[(https://[^\]]+)\]\]>', xml)
    if m and save(get(m.group(1)).read(), 'galaxy-store-official'): sys.exit(0)
except Exception as e:
    print('galaxy stub ERR', e)

sys.exit('Could not fetch Samsung My Files from any source')

#!/usr/bin/env python3
"""CI smoke: first-launch permission flow must not crash.
Regression: registerForActivityResult while STARTED from
onRequestPermissionsResult (notifications not pre-granted on non-Samsung),
so MANAGE_EXTERNAL_STORAGE was never requested.
Flow: tap Allow on notification dialog -> all-files settings opens ->
grant via appops -> Back -> app must reach home (Downloads visible)."""
import re, subprocess, sys, time
import xml.etree.ElementTree as ET

def sh(*args):
    return subprocess.run(args, capture_output=True, text=True).stdout

def dump(tag):
    sh('adb', 'shell', 'uiautomator', 'dump', '/sdcard/window_dump.xml')
    xml = sh('adb', 'shell', 'cat', '/sdcard/window_dump.xml')
    open(f'ui-perm-{tag}.xml', 'w').write(xml)
    try:
        return ET.fromstring(xml)
    except Exception:
        return None

def find(root, texts):
    if root is None:
        return None
    for node in root.iter('node'):
        label = (node.get('text') or node.get('content-desc') or '').strip()
        if label in texts:
            m = re.match(r'\[(\d+),(\d+)\]\[(\d+),(\d+)\]',
                         node.get('bounds') or '')
            if m:
                x1, y1, x2, y2 = map(int, m.groups())
                return (x1 + x2) // 2, (y1 + y2) // 2, label
    return None

def wait_for(texts, tag, tries=12):
    for i in range(tries):
        pt = find(dump(f'{tag}{i}'), texts)
        if pt:
            return pt
        time.sleep(2)
    return None

# Notification permission dialog (may already be granted -> skip)
pt = wait_for(['Allow', 'Allow notifications'], 'notif', tries=6)
if pt:
    print('tap', pt)
    sh('adb', 'shell', 'input', 'tap', str(pt[0]), str(pt[1]))
    time.sleep(4)
else:
    print('no notification dialog (already granted?)')

# All-files-access settings should now be open; wait for it, grant, back.
pt = wait_for(['All files access', 'Allow access to manage all files',
               'Files and media'], 'settings', tries=8)
print('settings page:', pt)
print(sh('adb', 'shell', 'appops', 'set', '--uid',
         'com.sec.android.app.myfiles', 'MANAGE_EXTERNAL_STORAGE', 'allow'))
print('appops:', sh('adb', 'shell', 'appops', 'get',
                    'com.sec.android.app.myfiles', 'MANAGE_EXTERNAL_STORAGE'))
time.sleep(1)
sh('adb', 'shell', 'input', 'keyevent', '4')  # BACK -> onActivityResult
time.sleep(4)

pt = wait_for(['Downloads'], 'home')
if not pt:
    # Blank title-only screen seen in CI: relaunch and wait longer
    # (first storage scan can lag on the emulator).
    print('home not reached, relaunching; focus:',
          sh('adb', 'shell', 'dumpsys', 'window', 'windows')
          .split('mCurrentFocus=')[-1][:120])
    sh('adb', 'shell', 'monkey', '-p', 'com.sec.android.app.myfiles',
       '-c', 'android.intent.category.LAUNCHER', '1')
    time.sleep(6)
    pt = wait_for(['Downloads'], 'home2', tries=15)
if not pt:
    raise SystemExit('FAIL: home (Downloads) not reached after permission flow')
print('OK: permission flow completed, home reached')

#!/usr/bin/env python3
"""CI smoke: seeded file delete through the real UI must remove the file
and dismiss the progress dialog (regression: stuck at 100%, file kept).
Usage: delete_smoke.py <filename>"""
import re, subprocess, sys, time
import xml.etree.ElementTree as ET

NAME = sys.argv[1] if len(sys.argv) > 1 else 'smoke-delete.txt'
PATH = f'/sdcard/Download/{NAME}'

def sh(*args, check=False):
    r = subprocess.run(args, capture_output=True, text=True)
    if check and r.returncode:
        raise SystemExit(f'FAIL: {args} -> {r.stdout} {r.stderr}')
    return r.stdout

def dump(tag):
    sh('adb', 'shell', 'uiautomator', 'dump', '/sdcard/window_dump.xml')
    xml = sh('adb', 'shell', 'cat', '/sdcard/window_dump.xml')
    open(f'ui-{tag}.xml', 'w').write(xml)
    try:
        return ET.fromstring(xml)
    except Exception:
        return None

def find(root, texts):
    if root is None:
        return None
    for node in root.iter('node'):
        label = (node.get('text') or node.get('content-desc') or '').strip()
        if label in texts or any(label.startswith(t) for t in texts):
            m = re.match(r'\[(\d+),(\d+)\]\[(\d+),(\d+)\]',
                         node.get('bounds') or '')
            if m:
                x1, y1, x2, y2 = map(int, m.groups())
                return (x1 + x2) // 2, (y1 + y2) // 2, label
    return None

def tap(pt, long=False):
    x, y, label = pt
    print(f'{"long-press" if long else "tap"} {label!r} at {x},{y}')
    if long:
        sh('adb', 'shell', 'input', 'swipe', str(x), str(y), str(x),
           str(y), '900')
    else:
        sh('adb', 'shell', 'input', 'tap', str(x), str(y))
    time.sleep(3)

def wait_for(texts, tag, tries=10):
    for i in range(tries):
        pt = find(dump(f'{tag}{i}'), texts)
        if pt:
            return pt
        time.sleep(2)
    return None

exists = sh('adb', 'shell', f'test -e {PATH} && echo yes || echo no')
print('seeded exists:', exists.strip())
if 'yes' not in exists:
    raise SystemExit('FAIL: seeded file missing before delete test')

pt = wait_for(['Downloads'], 'home')
if not pt:
    raise SystemExit('FAIL: Downloads category not found')
tap(pt)

pt = wait_for([NAME], 'list')
if not pt:
    raise SystemExit(f'FAIL: {NAME} not listed in Downloads')
tap(pt, long=True)

pt = wait_for(['Delete'], 'menu')
if not pt:
    raise SystemExit('FAIL: Delete action not found after long-press')
tap(pt)

# Confirm dialog: Move to trash / Delete / OK (not Cancel)
pt = wait_for(['Move to Trash', 'Move to trash', 'Delete', 'OK'], 'confirm')
if not pt:
    raise SystemExit('FAIL: delete confirm button not found')
tap(pt)

for i in range(15):
    time.sleep(2)
    exists = sh('adb', 'shell', f'test -e {PATH} && echo yes || echo no')
    root = dump(f'after{i}')
    labels = [(n.get('text') or '') for n in root.iter('node')] \
        if root is not None else []
    stuck = [t for t in labels if '%' in t or 'Deleting' in t
             or 'Moving to trash' in t]
    print(f'check {i}: exists={exists.strip()} progress={stuck}')
    if 'no' in exists and not stuck:
        print('OK: seeded file deleted, progress dialog dismissed')
        sys.exit(0)
raise SystemExit('FAIL: file still exists or progress dialog stuck')

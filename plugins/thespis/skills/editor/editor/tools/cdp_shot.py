#!/usr/bin/env python3
"""Headless Chrome screenshot at 2x via the DevTools protocol (stdlib only).
Usage: cdp_shot.py URL OUT.png [--selector CSS] [--width 1000] [--height 1400] [--cookie name=value@domain] [--wait 4] [--dark|--light] [--mobile]
--selector: clip to that element's box (first match). Logged-out, fresh profile."""
import argparse, json, base64, os, socket, struct, subprocess, tempfile, time, urllib.request, random
ap = argparse.ArgumentParser(); ap.add_argument('url'); ap.add_argument('out'); ap.add_argument('--selector'); ap.add_argument('--js')
ap.add_argument('--width', type=int, default=1000); ap.add_argument('--height', type=int, default=1400); ap.add_argument('--cookie', action='append', default=[])
ap.add_argument('--wait', type=float, default=4); ap.add_argument('--transparent', action='store_true')
ap.add_argument('--dark', action='store_true'); ap.add_argument('--light', action='store_true'); ap.add_argument('--scale', type=float, default=2)
ap.add_argument('--mobile', action='store_true', help='phone emulation: iPhone Safari UA, touch, mobile viewport (use --width 390 --height 844 --scale 3)')
ap.add_argument('--js-wait', type=float, default=1.0, help='seconds to wait after --js before the capture (dismiss a cookie dialog, then a login popup)')
a = ap.parse_args()
from kitpaths import CHROME as CH, CHROME_FLAGS  # noqa: E402
prof = tempfile.mkdtemp(); port = random.randint(9300, 9800)
p = subprocess.Popen([CH, '--headless=new', *CHROME_FLAGS, f'--remote-debugging-port={port}', f'--user-data-dir={prof}', '--hide-scrollbars', f'--window-size={a.width},{a.height}', 'about:blank'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
for _ in range(50):
    try: tabs = json.load(urllib.request.urlopen(f'http://127.0.0.1:{port}/json')); break
    except Exception: time.sleep(0.2)
ws_url = [t for t in tabs if t['type'] == 'page'][0]['webSocketDebuggerUrl']
host, path = ws_url[5:].split('/', 1); h, pt = host.split(':')
s = socket.create_connection((h, int(pt))); key = base64.b64encode(os.urandom(16)).decode()
s.send(f'GET /{path} HTTP/1.1\r\nHost: {host}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n'.encode())
buf = b''
while b'\r\n\r\n' not in buf: buf += s.recv(4096)
rest = buf.split(b'\r\n\r\n', 1)[1]
def send(obj):
    d = json.dumps(obj).encode(); m = os.urandom(4); hdr = bytes([0x81])
    n = len(d); hdr += bytes([0x80 | n]) if n < 126 else (bytes([0x80 | 126]) + struct.pack('>H', n) if n < 65536 else bytes([0x80 | 127]) + struct.pack('>Q', n))
    s.send(hdr + m + bytes(b ^ m[i % 4] for i, b in enumerate(d)))
def recv():
    global rest
    def need(k):
        global rest
        while len(rest) < k: rest += s.recv(1 << 20)
        out, rest = rest[:k], rest[k:]; return out
    data = b''
    while True:
        b0, b1 = need(2); n = b1 & 127
        if n == 126: n = struct.unpack('>H', need(2))[0]
        elif n == 127: n = struct.unpack('>Q', need(8))[0]
        data += need(n)
        if b0 & 0x80: return json.loads(data)
mid = 0
def call(method, **params):
    global mid; mid += 1; send({'id': mid, 'method': method, 'params': params})
    while True:
        r = recv()
        if r.get('id') == mid: return r.get('result', r)
call('Network.enable')
for c in a.cookie:
    nv, dom = c.split('@'); n, v = nv.split('=', 1); call('Network.setCookie', name=n, value=v, domain=dom, path='/', secure=True)
call('Emulation.setDeviceMetricsOverride', width=a.width, height=a.height, deviceScaleFactor=a.scale, mobile=bool(a.mobile))
if a.mobile:
    call('Emulation.setUserAgentOverride', userAgent='Mozilla/5.0 (iPhone; CPU iPhone OS 18_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.5 Mobile/15E148 Safari/604.1', platform='iPhone')
    call('Emulation.setTouchEmulationEnabled', enabled=True, maxTouchPoints=5)
if getattr(a,'transparent',False): call('Emulation.setDefaultBackgroundColorOverride', color={'r':0,'g':0,'b':0,'a':0})
if a.dark or a.light: call('Emulation.setEmulatedMedia', features=[{'name': 'prefers-color-scheme', 'value': 'dark' if a.dark else 'light'}])
call('Page.enable'); call('Page.navigate', url=a.url); time.sleep(a.wait)
if a.js: call('Runtime.evaluate', expression=a.js); time.sleep(a.js_wait)
clip = None
if a.selector:
    r = call('Runtime.evaluate', expression=f"(()=>{{const e=document.querySelector({json.dumps(a.selector)}); if(!e) return null; e.scrollIntoView({{block:'center'}}); const b=e.getBoundingClientRect(); return JSON.stringify([b.x+scrollX,b.y+scrollY,b.width,b.height]);}})()", returnByValue=True)
    v = r['result'].get('value'); time.sleep(1.0)
    if not v: raise SystemExit('selector not found')
    x, y, w, hh = json.loads(v); clip = {'x': x, 'y': y, 'width': w, 'height': hh, 'scale': 1}
r = call('Page.captureScreenshot', format='png', **({'clip': clip, 'captureBeyondViewport': True} if clip else {}))
open(a.out, 'wb').write(base64.b64decode(r['data'])); p.terminate()
print('saved', a.out, clip)

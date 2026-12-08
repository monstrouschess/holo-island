# Holo Island v2 (made by Claude) - a slick Dynamic Island / ledge for Windows.
# A small solid-black ledge hangs from the top edge. It morphs to show live stuff (music, calls, timer,
# volume, caps lock, charging, copied) and springs open on hover into a compact panel:
#   Home · Clipboard · Text (grab text from screen) · Walls (Wallpaper Engine) · Timer · Shelf (drop files)
# Runs locally. Only network use: Open-Meteo weather (approximate coordinates).
# Settings: %APPDATA%\HoloIsland\config.json    Quit: right-click the tray icon > Quit.
import html as _html
import sys, os, re, json, time, math, asyncio, threading, ctypes, ctypes.wintypes as wt, subprocess, winreg, datetime, urllib.request, urllib.parse, winsound

from PySide6.QtCore import (QSizeF, Qt, QTimer, QRect, QRectF, QPointF, QPoint, QPropertyAnimation, QEasingCurve, Signal, QObject, QByteArray,
                            QBuffer, QIODevice, QSize, QUrl, QMimeData, QFileInfo, QParallelAnimationGroup, QVariantAnimation, QEvent)
from PySide6.QtGui import (QFontMetrics, QPainter, QColor, QPainterPath, QFont, QPixmap, QImage, QPen, QIcon, QImageReader, QGuiApplication, QAction,
                           QLinearGradient, QRadialGradient, QConicalGradient, QDrag, QDesktopServices, QRegion)
from PySide6.QtWidgets import (QLineEdit, QFileDialog, QApplication, QWidget, QLabel, QPushButton, QVBoxLayout, QHBoxLayout, QStackedWidget, QScrollArea,
                               QGridLayout, QTextEdit, QFrame, QSystemTrayIcon, QMenu, QGraphicsOpacityEffect, QFileIconProvider, QSizePolicy)

APPDIR = os.path.join(os.environ['APPDATA'], 'HoloIsland'); os.makedirs(APPDIR, exist_ok=True)
import faulthandler                       # if the island ever hard-crashes, write where (all threads) to crash.log
_CRASH_LOG = open(os.path.join(APPDIR, 'crash.log'), 'a', buffering=1); faulthandler.enable(_CRASH_LOG, all_threads=True)
CFG_PATH = os.path.join(APPDIR, 'config.json')
FIRST_RUN = not os.path.exists(CFG_PATH)          # brand-new install: the island runs its quick setup
DEFAULT_CFG = {"city": "", "lat": None, "lon": None, "units": "c", "accent": [[150, 110, 255], [40, 225, 190], [255, 140, 110]],
               "hover_open_ms": 350, "clip_max": 30, "always_show": ["claude.exe", "explorer.exe"],
               "text_hotkey": "<cmd>+<shift>+t",
               "apps": [],                      # filled on first run from your installed apps (edit them in the Apps tab)
               "yt_channel": "", "mirror": True, "fav_friends": []}
def load_cfg():
    try: c = json.load(open(CFG_PATH, encoding='utf-8'))
    except Exception: c = {}
    out = dict(DEFAULT_CFG); out.update(c)
    try: json.dump(out, open(CFG_PATH, 'w', encoding='utf-8'), indent=2)
    except Exception: pass
    return out
CFG = load_cfg()

def migrate_cfg():
    """Upgrade older settings files in place."""
    changed = False
    for a in CFG.get('apps', []):
        if a['name'] == 'VALORANT' and a['launch'].lower().endswith('.url'):
            # straight into VALORANT; Riot Client only appears if an update is needed
            a.update(launch=r"C:\Riot Games\Riot Client\RiotClientServices.exe", args="--launch-product=valorant --launch-patchline=live"); changed = True
    if FIRST_RUN:                                          # new install: none of the old one-time fixes apply
        for k in ('fav_seeded', 'claude_home_restored', 'claude_restored'): CFG[k] = True
        CFG['setup_done'] = False; changed = True
    elif 'setup_done' not in CFG: CFG['setup_done'] = True; changed = True      # existing install: no setup needed
    if 'favorites' not in CFG: CFG['favorites'] = []; changed = True
    if CFG.get('text_hotkey') in (None, '<cmd>+<shift>+t'): CFG['text_hotkey'] = '<ctrl>+<alt>+t'; changed = True   # Win+Shift+T belongs to Snipping Tool
    if 'open_hotkey' not in CFG: CFG['open_hotkey'] = '<ctrl>+<alt>+<space>'; changed = True
    if 'dock' not in CFG: CFG['dock'] = 'top'; changed = True
    if 'top_offset' not in CFG: CFG['top_offset'] = 26; changed = True        # float below a monitor light-bar clamp
    if 'notify_apps' not in CFG: CFG['notify_apps'] = ['Discord']; changed = True
    if not CFG.get('fast_open'):
        if CFG.get('hover_open_ms', 350) >= 300: CFG['hover_open_ms'] = 200
        CFG['fast_open'] = True; changed = True
    if not CFG.get('fav_seeded'): CFG.setdefault('fav_friends', []); CFG['fav_seeded'] = True; changed = True
    if CFG.get('surface', 'solid') != 'solid': CFG['surface'] = 'solid'; changed = True      # glass / liquid blur retired: Windows draws them as a square
    for a in CFG.get('apps', []):
        hq = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'icons', 'valorant_hq.png')
        if a['name'] == 'VALORANT' and os.path.exists(hq) and a.get('icon') != hq:
            a['icon'] = hq; changed = True
        if a['name'] == 'Discord' and a.get('icon') != 'discord:': a['icon'] = 'discord:'; changed = True
    if not CFG.get('claude_home_restored'):                # Claude back in Home's Quick launch (2026-11-30)
        CFG['launch_hidden'] = [x for x in CFG.get('launch_hidden', []) if x != 'Claude']
        CFG['launch_pinned'] = ['Claude'] + [x for x in CFG.get('launch_pinned', []) if x != 'Claude']
        CFG['launch_n'] = max(3, int(CFG.get('launch_n', 3)))
        hw = CFG.get('home_widgets')
        if hw and 'launch' not in hw: CFG['home_widgets'] = hw + ['launch']
        CFG['claude_home_restored'] = True; changed = True
    if not CFG.get('claude_restored'):                     # removed by accident (2026-11-29): put it back once
        if not any(a['name'] == 'Claude' for a in CFG.get('apps', [])):
            CFG['apps'].insert(min(5, len(CFG['apps'])), {"name": "Claude", "launch": "shell:AppsFolder\\Claude_pzs8sxrjxfjjc!Claude", "icon": "appx:Claude"})
        CFG['claude_restored'] = True; changed = True
    if changed:
        try: json.dump(CFG, open(CFG_PATH, 'w', encoding='utf-8'), indent=2)
        except Exception: pass
migrate_cfg()
ICONF = 'Segoe Fluent Icons'   # Windows 11 icon font
G = {'devices': '\uE772', 'home': '\uE80F', 'apps': '\uE71D', 'clip': '\uE77F', 'text': '\uE8D2', 'wall': '\uE771', 'timer': '\uE916', 'shelf': '\uE7B8',
     'prev': '\uE892', 'play': '\uE768', 'pause': '\uE769', 'next': '\uE893', 'settings': '\uE713', 'hub': '\uE9D2', 'notes': '\uE70B'}

# Island themes: aura = glow colour, nav = tab highlight colour(s) (2+ = gradient), ink = icon colour on the highlight, bg = body tint
THEMES = {
    'Midnight':  {'aura': (120, 100, 255), 'nav': [(255, 255, 255)],                                  'ink': (0, 0, 0),       'bg': (0, 0, 0)},
    'Holo':      {'aura': (150, 110, 255), 'nav': [(150, 110, 255), (40, 225, 190), (255, 140, 110)], 'ink': (255, 255, 255), 'bg': (6, 4, 14)},
    'Album':     {'aura': None,            'nav': None,                                                'ink': None,            'bg': (0, 0, 0)},   # follows the song's cover art
    'Sunset':    {'aura': (255, 110, 70),  'nav': [(255, 94, 58), (255, 46, 160)],                     'ink': (255, 255, 255), 'bg': (10, 3, 6)},
    'Toxic':     {'aura': (140, 255, 50),  'nav': [(170, 255, 70), (60, 220, 120)],                    'ink': (0, 0, 0),       'bg': (2, 8, 2)},
    'Ice':       {'aura': (80, 190, 255),  'nav': [(140, 225, 255), (220, 245, 255)],                  'ink': (0, 0, 0),       'bg': (2, 6, 12)},
    'Gold':      {'aura': (255, 185, 50),  'nav': [(255, 214, 102), (201, 150, 40)],                   'ink': (0, 0, 0),       'bg': (8, 6, 0)},
    'Rose':      {'aura': (255, 150, 170), 'nav': [(255, 190, 200), (235, 140, 170)],                  'ink': (0, 0, 0),       'bg': (10, 4, 6)},
    'Crimson':   {'aura': (235, 10, 35),   'nav': [(240, 20, 40), (200, 0, 25)],                       'ink': (255, 255, 255), 'bg': (8, 0, 1)},   # sharp red, not pink
    'RGB Sync':  {'aura': None,            'nav': None,                                                'ink': None,            'bg': (0, 0, 0)},   # matches your keyboard (KeySync)
}
A1, A2, A3 = [QColor(*c) for c in CFG['accent']]
GREEN, ORANGE, RED = QColor(52, 211, 120), QColor(255, 159, 67), QColor(255, 80, 90)

k32, u32 = ctypes.windll.kernel32, ctypes.windll.user32
_mutex = k32.CreateMutexW(None, False, 'Local\\HoloIslandByClaude')
if k32.GetLastError() == 183: sys.exit(0)

WALLPAPER_EXE = r'C:\Program Files (x86)\Steam\steamapps\common\wallpaper_engine\wallpaper64.exe'
WORKSHOP_DIRS = [r'C:\Program Files (x86)\Steam\steamapps\workshop\content\431960', r'D:\SteamLibrary\steamapps\workshop\content\431960',
                 r'C:\Program Files (x86)\Steam\steamapps\common\wallpaper_engine\projects\myprojects']

# ============================================================== async worker (Windows APIs)
class Worker(QObject):
    media = Signal(dict); ocr_done = Signal(str); location = Signal(float, float); message = Signal(dict); icons_ready = Signal()

    def __init__(self):
        super().__init__(); self.loop = asyncio.new_event_loop(); self._last_title = None; self.sleeping = False
        threading.Thread(target=self._run, daemon=True).start()
    def _run(self):
        asyncio.set_event_loop(self.loop); self.loop.create_task(self._media_loop()); self.loop.create_task(self._notif_loop())
        self.loop.create_task(self._make_icons()); self.loop.run_forever()

    async def _notif_loop(self):
        """Read new Windows notifications from chosen apps (Discord) so the island can show them instead.
        Checks every second (in games too: Discord can clear a toast within a few seconds), treats a toast whose text
        changed as new (Discord updates one toast per chat), and one odd toast can never block the others."""
        def log(msg):
            try:
                with open(os.path.join(APPDIR, 'strip_log.txt'), 'a', encoding='utf-8') as f: f.write(time.strftime('%H:%M:%S ') + msg + chr(10))
            except Exception: pass
        lst = None
        while lst is None:                                   # keep asking for access instead of giving up for good
            try:
                from winsdk.windows.ui.notifications.management import UserNotificationListener
                from winsdk.windows.ui.notifications import NotificationKinds, KnownNotificationBindings
                l = UserNotificationListener.current
                if int(await l.request_access_async()) == 1: lst = l; log('notif: listening')
                else: log('notif: no access to notifications, retrying')
            except Exception as e: log(f'notif: listener error {str(e)[:80]}')
            if lst is None: await asyncio.sleep(30)
        seen = None; wanted = [a.lower() for a in CFG.get('notify_apps', [])]
        while True:
            try:
                ns = await lst.get_notifications_async(NotificationKinds.TOAST)
                keys = set(); fresh = []
                for n in ns:
                    try:
                        app = n.app_info.display_info.display_name if n.app_info else ''
                        b = n.notification.visual.get_binding(KnownNotificationBindings.toast_generic)
                        texts = [re.sub('[⁦-⁩]', '', t.text) for t in b.get_text_elements()] if b else []   # drop invisible bidi marks
                        key = f'{n.id}|{hash(tuple(texts))}'; keys.add(key)
                        if seen is None or key in seen: continue
                        fresh.append((app, texts, n.id))
                    except Exception: continue
                for app, texts, nid in fresh:
                    try:
                        if 'zen' in app.lower():                 # Zen browser: web.whatsapp.com / youtube.com notifications ('via <site>' line)
                            site = ' '.join(texts).lower()
                            app = 'WhatsApp' if 'whatsapp' in site else 'YouTube' if 'youtube' in site else ''
                            if not app: continue
                            texts = [t for t in texts if not re.match(r'(?i)^via\s', t.strip()) and 'whatsapp.com' not in t.lower() and 'youtube.com' not in t.lower()]
                        elif not any(w in app.lower() for w in wanted): continue
                        log(f'notif: {app} | {texts[0] if texts else app}')
                        self.message.emit({"app": app, "title": texts[0] if texts else app, "body": " ".join(texts[1:]) if len(texts) > 1 else "", "id": nid})
                    except Exception: continue
                seen = keys
            except Exception as e: log(f'notif: read error {str(e)[:80]}')
            await asyncio.sleep(1.0)

    async def _make_icons(self):
        """Pull sharp 256px icons straight from each app's own .exe (cached in %APPDATA%\\HoloIsland\\icons)."""
        os.makedirs(os.path.join(APPDIR, 'icons'), exist_ok=True)
        try:
            from winsdk.windows.storage import StorageFile
            from winsdk.windows.storage.fileproperties import ThumbnailMode, ThumbnailOptions
            from winsdk.windows.storage.streams import Buffer, InputStreamOptions, DataReader
        except Exception: return
        for a in CFG.get('apps', []):
            out = os.path.join(APPDIR, 'icons', f"{a['name'].lower().replace(' ', '_')}_hi.png")
            if os.path.exists(out): continue
            src = icon_source(a)
            if not src or not src.lower().endswith('.exe') or not os.path.exists(src): continue
            try:
                f = await StorageFile.get_file_from_path_async(src)
                th = await f.get_thumbnail_async(ThumbnailMode.SINGLE_ITEM, 256, ThumbnailOptions.RESIZE_THUMBNAIL)
                buf = Buffer(th.size); await th.read_async(buf, buf.capacity, InputStreamOptions.READ_AHEAD)
                r = DataReader.from_buffer(buf); data = bytearray(buf.length); r.read_bytes(data)
                img = QImage.fromData(bytes(data))
                if not img.isNull() and img.width() >= 64: img.save(out, 'PNG')
            except Exception: pass
        self.icons_ready.emit()
    def submit(self, coro): return asyncio.run_coroutine_threadsafe(coro, self.loop)

    async def _session(self):
        from winsdk.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as M
        return (await M.request_async()).get_current_session()

    async def _media_loop(self):
        while True:
            try:
                s = await self._session()
                if s is None: self.media.emit({"has": False}); self._last_title = None
                else:
                    p = await s.try_get_media_properties_async(); info = s.get_playback_info()
                    d = {"has": True, "title": p.title or "", "artist": p.artist or "", "playing": int(info.playback_status) == 4}
                    try:
                        tl = s.get_timeline_properties()
                        d["pos"] = tl.position.total_seconds() if hasattr(tl.position, 'total_seconds') else tl.position.duration / 1e7
                        d["end"] = tl.end_time.total_seconds() if hasattr(tl.end_time, 'total_seconds') else tl.end_time.duration / 1e7
                    except Exception: pass
                    if p.title != self._last_title: self._last_title = p.title; d["thumb"] = await self._thumb(p)
                    self.media.emit(d)
            except Exception: pass
            await asyncio.sleep(5.0 if self.sleeping else 1.0)

    async def _thumb(self, p):
        try:
            if p.thumbnail is None: return b""
            from winsdk.windows.storage.streams import Buffer, InputStreamOptions, DataReader
            st = await p.thumbnail.open_read_async(); buf = Buffer(st.size)
            await st.read_async(buf, buf.capacity, InputStreamOptions.READ_AHEAD)
            r = DataReader.from_buffer(buf); data = bytearray(buf.length); r.read_bytes(data); return bytes(data)
        except Exception: return b""

    async def media_cmd(self, cmd):
        s = await self._session()
        if not s: return
        await {'toggle': s.try_toggle_play_pause_async, 'next': s.try_skip_next_async, 'prev': s.try_skip_previous_async}[cmd]()

    async def ocr(self, png: bytes):
        try:
            from winsdk.windows.storage.streams import InMemoryRandomAccessStream, DataWriter
            from winsdk.windows.graphics.imaging import BitmapDecoder
            from winsdk.windows.media.ocr import OcrEngine
            st = InMemoryRandomAccessStream(); w = DataWriter(st.get_output_stream_at(0)); w.write_bytes(png)
            await w.store_async(); await w.flush_async(); w.detach_stream(); st.seek(0)
            bmp = await (await BitmapDecoder.create_async(st)).get_software_bitmap_async()
            res = await OcrEngine.try_create_from_user_profile_languages().recognize_async(bmp)
            self.ocr_done.emit("\n".join(l.text for l in res.lines))
        except Exception as e: self.ocr_done.emit(f"(couldn't read text: {e})")

    async def locate(self):
        from winsdk.windows.devices.geolocation import Geolocator
        for _ in range(3):
            try:
                await Geolocator.request_access_async()
                pos = await asyncio.wait_for(Geolocator().get_geoposition_async(), 40)
                pt = pos.coordinate.point.position; self.location.emit(pt.latitude, pt.longitude); return
            except Exception: await asyncio.sleep(60)

# ============================================================== system helpers
class SYSTEM_POWER_STATUS(ctypes.Structure):
    _fields_ = [('ACLineStatus', ctypes.c_byte), ('BatteryFlag', ctypes.c_byte), ('BatteryLifePercent', ctypes.c_byte),
                ('SystemStatusFlag', ctypes.c_byte), ('BatteryLifeTime', wt.DWORD), ('BatteryFullLifeTime', wt.DWORD)]
def battery():
    s = SYSTEM_POWER_STATUS(); k32.GetSystemPowerStatus(ctypes.byref(s))
    pct = s.BatteryLifePercent if 0 <= s.BatteryLifePercent <= 100 else None
    return pct, s.ACLineStatus == 1

CALL_APPS = {'discord': 'Discord', 'teams': 'Teams', 'zoom': 'Zoom', 'whatsapp': 'WhatsApp', 'skype': 'Skype'}
IGNORE_MIC = ('medal', 'nvidia', 'claude', 'obs', 'audiodg', 'hitpaw', 'armourycrate', 'micup')
def active_call():
    base = r'Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\microphone'
    found = None
    def scan(path):
        nonlocal found
        try: k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, path)
        except OSError: return
        i = 0
        while True:
            try: name = winreg.EnumKey(k, i)
            except OSError: break
            i += 1; low = name.lower()
            if name == 'NonPackaged': scan(path + '\\NonPackaged'); continue
            if any(x in low for x in IGNORE_MIC): continue
            app = next((v for key, v in CALL_APPS.items() if key in low), None)
            if not app: continue
            try:
                sk = winreg.OpenKey(k, name)
                stop = winreg.QueryValueEx(sk, 'LastUsedTimeStop')[0]; start = winreg.QueryValueEx(sk, 'LastUsedTimeStart')[0]
            except OSError: continue
            if stop == 0 and start:
                t = (datetime.datetime(1601, 1, 1) + datetime.timedelta(microseconds=start // 10)).replace(tzinfo=datetime.timezone.utc).timestamp()
                if not found or t < found[1]: found = (app, t)
    scan(base); return found

ALWAYS_SHOW = {n.lower() for n in CFG.get('always_show', [])}
def process_name(pid):
    h = k32.OpenProcess(0x1000, False, pid)
    if not h: return ''
    try:
        buf = ctypes.create_unicode_buffer(520); n = wt.DWORD(520)
        return os.path.basename(buf.value).lower() if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)) else ''
    finally: k32.CloseHandle(h)

class MONITORINFO(ctypes.Structure):
    _fields_ = [('cbSize', wt.DWORD), ('rcMonitor', wt.RECT), ('rcWork', wt.RECT), ('dwFlags', wt.DWORD)]
BROWSERS = {'zen.exe', 'firefox.exe', 'chrome.exe', 'msedge.exe', 'brave.exe', 'opera.exe'}
_UIA = {}
def browser_video_fullscreen(h, m):
    """Browsers (Zen fills the whole screen even as a normal window): hide ONLY for a fullscreen YouTube video.
    Reads the active tab's URL + page size through Windows UI Automation (~0.05 s). Shorts and everything else: stay."""
    try:
        if not _UIA:
            import comtypes.client
            comtypes.client.GetModule('UIAutomationCore.dll')
            from comtypes.gen import UIAutomationClient as U
            _UIA['U'] = U; _UIA['ua'] = comtypes.client.CreateObject(U.CUIAutomation, interface=U.IUIAutomation)
        U, ua = _UIA['U'], _UIA['ua']
        t = ctypes.create_unicode_buffer(512); u32.GetWindowTextW(h, t, 512); title = t.value
        docs = ua.ElementFromHandle(h).FindAll(U.TreeScope_Descendants, ua.CreatePropertyCondition(U.UIA_ControlTypePropertyId, U.UIA_DocumentControlTypeId))
        for k in range(docs.Length):
            e = docs.GetElement(k); name = e.CurrentName or ''
            if not name or not title.startswith(name): continue          # the tab you're looking at
            url = e.GetCurrentPattern(U.UIA_ValuePatternId).QueryInterface(U.IUIAutomationValuePattern).CurrentValue or ''
            if not re.search(r'youtube\.com/(watch|live/)', url): return False      # not a YouTube video (Shorts = /shorts/)
            r = e.CurrentBoundingRectangle                                  # a fullscreen video's page covers the whole monitor
            return r.left <= m.left + 2 and r.top <= m.top + 2 and r.right >= m.right - 2 and r.bottom >= m.bottom - 2
    except Exception: pass
    return False

def foreground_fullscreen(own):
    h = u32.GetForegroundWindow()
    if not h or int(h) in own: return False
    cls = ctypes.create_unicode_buffer(64); u32.GetClassNameW(h, cls, 64)
    if cls.value in ('Progman', 'WorkerW', 'Shell_TrayWnd', 'Shell_SecondaryTrayWnd'): return False
    pid = wt.DWORD(); u32.GetWindowThreadProcessId(h, ctypes.byref(pid)); exe = process_name(pid.value)
    if exe in ALWAYS_SHOW: return False
    if exe in GAMES or exe in {k.lower() for k in CFG.get('extra_games', {})}: return True     # in a game: always hide (windowed too)
    mi = MONITORINFO(cbSize=ctypes.sizeof(MONITORINFO)); u32.GetMonitorInfoW(u32.MonitorFromWindow(h, 2), ctypes.byref(mi)); m = mi.rcMonitor
    if exe in BROWSERS: return browser_video_fullscreen(h, m)
    if u32.IsZoomed(h): return False
    r = wt.RECT(); u32.GetWindowRect(h, ctypes.byref(r))
    if r.left < m.left - 2 or r.top < m.top - 2 or r.right > m.right + 2 or r.bottom > m.bottom + 2:
        return False        # spills past the screen edges = a maximised window with borders (Discord, Claude), not fullscreen
    return r.left <= m.left and r.top <= m.top and r.right >= m.right and r.bottom >= m.bottom

def window_screen(h):
    """The QScreen showing window h, or None."""
    try:
        mi = MONITORINFO(cbSize=ctypes.sizeof(MONITORINFO)); u32.GetMonitorInfoW(u32.MonitorFromWindow(h, 2), ctypes.byref(mi)); m = mi.rcMonitor
        for sc in QGuiApplication.screens():
            g = sc.geometry()
            if g.x() == m.left and g.y() == m.top: return sc
    except Exception: pass
    return None

TZ_CITIES = {'Cen. Australia Standard Time': (-34.93, 138.6), 'AUS Eastern Standard Time': (-33.87, 151.21), 'E. Australia Standard Time': (-27.47, 153.03),
             'W. Australia Standard Time': (-31.95, 115.86), 'AUS Central Standard Time': (-12.46, 130.84), 'Tasmania Standard Time': (-42.88, 147.33)}
def tz_fallback():
    try: return TZ_CITIES.get(winreg.QueryValueEx(winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'SYSTEM\CurrentControlSet\Control\TimeZoneInformation'), 'TimeZoneKeyName')[0])
    except OSError: return None

WX = {0: ('Clear', '☀️'), 1: ('Mostly clear', '🌤️'), 2: ('Partly cloudy', '⛅'), 3: ('Cloudy', '☁️'), 45: ('Fog', '🌫️'), 48: ('Fog', '🌫️'),
      51: ('Drizzle', '🌦️'), 53: ('Drizzle', '🌦️'), 55: ('Drizzle', '🌦️'), 61: ('Rain', '🌧️'), 63: ('Rain', '🌧️'), 65: ('Heavy rain', '🌧️'),
      71: ('Snow', '🌨️'), 73: ('Snow', '🌨️'), 75: ('Snow', '❄️'), 80: ('Showers', '🌦️'), 81: ('Showers', '🌧️'), 82: ('Storms', '⛈️'),
      95: ('Thunderstorm', '⛈️'), 96: ('Thunderstorm', '⛈️'), 99: ('Thunderstorm', '⛈️')}

_VOL = {'ep': None, 'n': 0}
def get_volume():
    # keep one connection to the speaker volume; reconnect every ~30s so a changed default device is picked up
    try:
        _VOL['n'] += 1
        if _VOL['ep'] is None or _VOL['n'] % 120 == 0:
            from pycaw.pycaw import AudioUtilities
            _VOL['ep'] = AudioUtilities.GetSpeakers().EndpointVolume
        v = _VOL['ep']
        return round(v.GetMasterVolumeLevelScalar() * 100), bool(v.GetMute())
    except Exception:
        _VOL['ep'] = None; return None, False

def ocr_ready(img: QImage) -> QImage:
    img = img.convertToFormat(QImage.Format_RGB32)
    if min(img.width(), img.height()) < 300:
        f = max(2, min(4, int(300 / max(1, min(img.width(), img.height()))) + 1))
        img = img.scaled(img.width() * f, img.height() * f, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    pad = QImage(img.width() + 40, img.height() + 40, QImage.Format_RGB32); pad.fill(img.pixelColor(0, 0))
    p = QPainter(pad); p.drawImage(20, 20, img); p.end(); return pad

# ---------------- game mode helpers ----------------
GAMES = {'valorant-win64-shipping.exe': 'VALORANT', 'rocketleague.exe': 'Rocket League', 'robloxplayerbeta.exe': 'Roblox',
         'fortniteclient-win64-shipping.exe': 'Fortnite', 'rainbowsix.exe': 'Rainbow Six'}
class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [('dwSize', wt.DWORD), ('cntUsage', wt.DWORD), ('th32ProcessID', wt.DWORD), ('th32DefaultHeapID', ctypes.c_void_p),
                ('th32ModuleID', wt.DWORD), ('cntThreads', wt.DWORD), ('th32ParentProcessID', wt.DWORD), ('pcPriClassBase', ctypes.c_long),
                ('dwFlags', wt.DWORD), ('szExeFile', ctypes.c_wchar * 260)]
def game_t0(pid):
    """When the game process itself started, so the session timer survives Alt+Tab and island restarts."""
    try:
        import psutil; return psutil.Process(pid).create_time()
    except Exception: return time.time()

def running_game():
    """Cheap process scan (one system snapshot) for a known game."""
    snap = k32.CreateToolhelp32Snapshot(2, 0)
    if snap in (0, -1): return None
    try:
        e = PROCESSENTRY32W(); e.dwSize = ctypes.sizeof(e); ok = k32.Process32FirstW(snap, ctypes.byref(e))
        while ok:
            n = GAMES.get(e.szExeFile.lower()) or {k.lower(): v for k, v in CFG.get('extra_games', {}).items()}.get(e.szExeFile.lower())
            if n: return n, e.th32ProcessID
            ok = k32.Process32NextW(snap, ctypes.byref(e))
    finally: k32.CloseHandle(snap)
    return None

class MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [('dwLength', wt.DWORD), ('dwMemoryLoad', wt.DWORD), ('ullTotalPhys', ctypes.c_ulonglong), ('ullAvailPhys', ctypes.c_ulonglong),
                ('ullTotalPageFile', ctypes.c_ulonglong), ('ullAvailPageFile', ctypes.c_ulonglong), ('ullTotalVirtual', ctypes.c_ulonglong),
                ('ullAvailVirtual', ctypes.c_ulonglong), ('ullAvailExtendedVirtual', ctypes.c_ulonglong)]
_CPU = {'last': None}
def sys_stats():
    """CPU % (since last call) and RAM %."""
    idle, kern, user = wt.FILETIME(), wt.FILETIME(), wt.FILETIME(); k32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kern), ctypes.byref(user))
    f = lambda t: (t.dwHighDateTime << 32) | t.dwLowDateTime
    cur = (f(idle), f(kern) + f(user)); cpu = None
    if _CPU['last']:
        di, dt = cur[0] - _CPU['last'][0], cur[1] - _CPU['last'][1]; cpu = max(0, min(100, round(100 * (1 - di / dt)))) if dt else None
    _CPU['last'] = cur
    m = MEMORYSTATUSEX(); m.dwLength = ctypes.sizeof(m); k32.GlobalMemoryStatusEx(ctypes.byref(m))
    return cpu, m.dwMemoryLoad

def gpu_stats():
    try:
        out = subprocess.run([r'C:\Windows\System32\nvidia-smi.exe', '--query-gpu=utilization.gpu,temperature.gpu', '--format=csv,noheader,nounits'],
                             capture_output=True, text=True, creationflags=0x08000000, timeout=4).stdout.strip().split(',')
        return int(out[0]), int(out[1])
    except Exception: return None

def mic_endpoint():
    from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
    from comtypes import CLSCTX_ALL
    return AudioUtilities.GetMicrophone().Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None).QueryInterface(IAudioEndpointVolume)

RGB_FILE = os.path.join(APPDIR, 'rgb.json')   # KeySync writes the keyboard's current colour here

SECRET_RE = re.compile(r'^\s*(AIza[0-9A-Za-z_\-]{30,}|AQ\.[0-9A-Za-z_.\-]{30,}|sk-[A-Za-z0-9_\-]{20,}|ghp_[A-Za-z0-9]{30,}|xox[abp]-[A-Za-z0-9-]{20,})\s*$')
def looks_secret(t): return bool(SECRET_RE.match(t or ''))

def lnk_target(path):
    """Resolve a .lnk shortcut to its .exe (no extra libraries: parse via PowerShell once)."""
    try:
        return subprocess.run(['powershell', '-NoProfile', '-Command', f"(New-Object -ComObject WScript.Shell).CreateShortcut('{path}').TargetPath"],
                              capture_output=True, text=True, creationflags=0x08000000, timeout=10).stdout.strip()
    except Exception: return ''

def discord_exe():
    base = os.path.expandvars(r'%LOCALAPPDATA%\Discord')
    try:
        apps = sorted(d for d in os.listdir(base) if d.startswith('app-'))
        return os.path.join(base, apps[-1], 'Discord.exe') if apps else ''
    except OSError: return ''

def icon_source(a):
    spec = a.get('icon') or a['launch']
    if spec == 'discord:': return discord_exe()
    if spec.lower().endswith('.lnk'): return lnk_target(spec)
    return spec

def png_bytes(img: QImage) -> bytes:
    ba = QByteArray(); b = QBuffer(ba); b.open(QIODevice.WriteOnly); img.save(b, 'PNG'); return bytes(ba.data())

def rounded(pm: QPixmap, size: int, radius: int) -> QPixmap:
    """Rounded icon drawn at the screen's real pixel density, so it stays sharp at 125% / 150% scaling."""
    scr = QGuiApplication.primaryScreen(); dpr = scr.devicePixelRatio() if scr else 1.0
    S = max(1, int(round(size * dpr)))
    pm = pm.scaled(S, S, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
    out = QPixmap(S, S); out.fill(Qt.transparent); p = QPainter(out); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.SmoothPixmapTransform)
    path = QPainterPath(); path.addRoundedRect(0, 0, S, S, radius * dpr, radius * dpr); p.setClipPath(path)
    p.drawPixmap((S - pm.width()) // 2, (S - pm.height()) // 2, pm); p.end(); out.setDevicePixelRatio(dpr); return out

STYLE = """
QWidget { color: #f5f5f7; font-family: 'Segoe UI Variable Text', 'Segoe UI'; background: transparent; }
QPushButton { background: rgba(255,255,255,0.07); border: none; border-radius: 10px; padding: 5px 10px; font-size: 12px; }
QPushButton:hover { background: rgba(255,255,255,0.16); }
QPushButton:pressed { background: rgba(255,255,255,0.26); }
QPushButton#nav { background: transparent; border-radius: 14px; min-height: 28px; max-height: 28px; padding: 0 9px; }
QPushButton#nav:hover { background: rgba(255,255,255,0.10); }
QPushButton#nav:checked { background: rgba(255,255,255,0.92); }
QPushButton#ctl { background: transparent; border-radius: 16px; min-width: 32px; max-width: 32px; min-height: 32px; max-height: 32px; padding: 0;
                  font-family: 'Segoe Fluent Icons'; font-size: 15px; color: #ffffff; }
QPushButton#ctl:hover { background: rgba(255,255,255,0.14); }
QPushButton#play { background: #ffffff; border-radius: 18px; min-width: 36px; max-width: 36px; min-height: 36px; max-height: 36px; padding: 0;
                   font-family: 'Segoe Fluent Icons'; font-size: 15px; color: #000000; }
QPushButton#play:hover { background: #dcdcff; }
QPushButton#fav { border-radius: 14px; padding: 6px 10px; text-align: left;
                  background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 rgba(255,255,255,0.10), stop:1 rgba(255,255,255,0.04)); }
QPushButton#fav:hover { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 rgba(255,255,255,0.20), stop:1 rgba(255,255,255,0.08)); }
QPushButton#chip { border-radius: 12px; padding: 4px 10px; font-size: 11px; font-weight: 600; }
QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; border: none; }
QScrollBar:vertical { width: 4px; background: transparent; } QScrollBar::handle:vertical { background: rgba(255,255,255,0.22); border-radius: 2px; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; }
QTextEdit { background: rgba(255,255,255,0.05); border: none; border-radius: 12px; padding: 6px; font-size: 12px; }
QFrame#card { border-radius: 16px; background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 rgba(255,255,255,0.085), stop:1 rgba(255,255,255,0.035)); }
QLabel#dim { color: rgba(245,245,247,0.55); }
QLabel#title { font-size: 11px; font-weight: 700; color: rgba(245,245,247,0.55); letter-spacing: 1px; }
"""

# ============================================================== small widgets
class Bars(QWidget):
    def __init__(self, n=4, w=22, h=14):
        super().__init__(); self.setFixedSize(w, h); self.n = n; self.on = False; self.t = 0.0
        self.tm = QTimer(self); self.tm.timeout.connect(self._tick); self.tm.start(45)
    def _tick(self):
        if self.on and self.isVisible(): self.t += 1; self.update()
    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); bw = self.width() / (self.n * 1.8)
        src = getattr(self, 'src', None); lvl, col = src() if (src and self.on) else (None, None)
        if not hasattr(self, 'hs'): self.hs = [0.22] * self.n
        import random
        for i in range(self.n):
            if lvl is not None:                     # real level: every bar follows the beat with its own wobble
                tgt = 0.18 + 0.82 * min(1.0, lvl * (0.55 + 0.6 * random.random()) * (1.15 if i in (1, 2) else 0.9))
                self.hs[i] += (tgt - self.hs[i]) * (0.65 if tgt > self.hs[i] else 0.25)
                hh = self.hs[i] * self.height()
            else:
                hh = (0.25 + 0.75 * abs(math.sin(self.t * (0.32 + i * 0.11) + i * 1.7))) * self.height() if self.on else self.height() * 0.22
            g = QLinearGradient(0, self.height(), 0, 0)
            if col is not None: c2 = QColor(col); c1 = QColor(col).darker(160); g.setColorAt(0, c1); g.setColorAt(1, c2.lighter(125))
            else: g.setColorAt(0, A1); g.setColorAt(1, A2)
            p.setBrush(g); p.setPen(Qt.NoPen); p.drawRoundedRect(QRectF(i * bw * 1.8, self.height() - hh, bw, hh), bw / 2, bw / 2)

class Meter(QWidget):
    """Thin animated level bar (volume, battery, timer progress)."""
    def __init__(self, w=70, h=6):
        super().__init__(); self.setFixedSize(w, h); self.val = 0.0; self.shown = 0.0; self.color = QColor(255, 255, 255)
        self.anim = QVariantAnimation(self); self.anim.setDuration(220); self.anim.setEasingCurve(QEasingCurve.OutCubic)
        self.anim.valueChanged.connect(self._v)
    def _v(self, v): self.shown = v; self.update()
    def set(self, v, color=None):
        if color: self.color = color
        self.anim.stop(); self.anim.setStartValue(float(self.shown)); self.anim.setEndValue(float(max(0, min(1, v)))); self.anim.start()
    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); r = self.height() / 2
        p.setPen(Qt.NoPen); p.setBrush(QColor(255, 255, 255, 40)); p.drawRoundedRect(QRectF(self.rect()), r, r)
        p.setBrush(self.color); p.drawRoundedRect(QRectF(0, 0, max(self.height(), self.width() * self.shown), self.height()), r, r)

class Snipper(QWidget):
    def __init__(self, pix: QPixmap, done):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.pix, self.done, self.a, self.b = pix, done, None, None
        self.setGeometry(QGuiApplication.primaryScreen().geometry()); self.setCursor(Qt.CrossCursor); self.showFullScreen(); self.activateWindow()
    def paintEvent(self, e):
        p = QPainter(self); p.drawPixmap(self.rect(), self.pix); p.fillRect(self.rect(), QColor(0, 0, 0, 130)); d = self.pix.devicePixelRatio()
        if self.a and self.b:
            r = QRect(self.a, self.b).normalized()
            p.drawPixmap(r, self.pix, QRect(int(r.x() * d), int(r.y() * d), int(r.width() * d), int(r.height() * d)))
            p.setRenderHint(QPainter.Antialiasing); p.setPen(QPen(QColor(255, 255, 255, 220), 1.5)); p.drawRoundedRect(r, 6, 6)
        p.setPen(QColor(255, 255, 255)); p.setFont(QFont('Segoe UI', 12, QFont.DemiBold))
        p.drawText(self.rect().adjusted(0, 60, 0, 0), Qt.AlignHCenter | Qt.AlignTop, 'Drag around the text you want  ·  Esc to cancel')
    def mousePressEvent(self, e): self.a = self.b = e.position().toPoint(); self.update()
    def mouseMoveEvent(self, e): self.b = e.position().toPoint(); self.update()
    def mouseReleaseEvent(self, e):
        r = QRect(self.a, e.position().toPoint()).normalized(); d = self.pix.devicePixelRatio(); self.close()
        if r.width() > 4 and r.height() > 4: self.done(self.pix.copy(QRect(int(r.x() * d), int(r.y() * d), int(r.width() * d), int(r.height() * d))).toImage())
    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape: self.close()

class ShelfItem(QPushButton):
    """A file on the shelf: click to open, drag it out to drop it somewhere."""
    def __init__(self, path, remove):
        super().__init__(); self.path = path; self.setFixedSize(92, 78); self.setToolTip(path); self._press = None
        lay = QVBoxLayout(self); lay.setContentsMargins(4, 6, 4, 4); lay.setSpacing(2)
        ic = QLabel(); ic.setPixmap(QFileIconProvider().icon(QFileInfo(path)).pixmap(32, 32)); ic.setAlignment(Qt.AlignHCenter); lay.addWidget(ic)
        nm = QLabel(os.path.basename(path)[:14]); nm.setAlignment(Qt.AlignHCenter); nm.setStyleSheet('font-size:10px;'); lay.addWidget(nm)
        x = QPushButton('✕', self); x.setFixedSize(18, 18); x.move(70, 2); x.setStyleSheet('font-size:9px; padding:0; border-radius:9px;')
        x.clicked.connect(lambda: remove(path))
        self.clicked.connect(lambda: os.startfile(path) if os.path.exists(path) else None)
    def mousePressEvent(self, e): self._press = e.position().toPoint(); super().mousePressEvent(e)
    def mouseMoveEvent(self, e):
        if self._press and (e.position().toPoint() - self._press).manhattanLength() > 8 and os.path.exists(self.path):
            md = QMimeData(); md.setUrls([QUrl.fromLocalFile(self.path)])
            dr = QDrag(self); dr.setMimeData(md); dr.setPixmap(QFileIconProvider().icon(QFileInfo(self.path)).pixmap(40, 40))
            self._press = None; self.setDown(False); dr.exec(Qt.CopyAction | Qt.MoveAction)
        else: super().mouseMoveEvent(e)

class ReplyBox(QWidget):
    """The text box for an inline reply. It's an invisible window laid exactly over the reply field the island grows
    (the island itself can't take keyboard focus, so it never steals focus from your games). Looks like one piece."""
    def __init__(self, send, cancel, typed):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground); self.send = send; self.cancel = cancel; self.d = None
        self.setStyleSheet(STYLE + 'QLineEdit { background: transparent; border: none; color: white; font-size: 13px; '
                                   'selection-background-color: rgb(88,101,242); }')
        from PySide6.QtWidgets import QLineEdit
        lay = QHBoxLayout(self); lay.setContentsMargins(14, 2, 4, 2); lay.setSpacing(6)
        self.edit = QLineEdit(); self.edit.returnPressed.connect(self._go); self.edit.textEdited.connect(lambda _: typed())
        lay.addWidget(self.edit, 1)
        self.btn = QPushButton('➤'); self.btn.setObjectName('chip'); self.btn.setFixedSize(30, 30)
        self.btn.setStyleSheet('background: rgb(88,101,242); color:white; border-radius: 15px; font-size: 13px; padding: 0;')
        self.btn.clicked.connect(self._go); lay.addWidget(self.btn)
    def ask(self, d, rect):
        self.d = d; self.edit.clear(); self.edit.setPlaceholderText(f"Reply to {d['title'].split(' (', 1)[0][:28]}…")
        self.setGeometry(rect); self.show(); self.raise_()
        u32.keybd_event(0x12, 0, 0, 0); u32.keybd_event(0x12, 0, 2, 0); u32.SetForegroundWindow(int(self.winId()))   # take the keyboard
        self.activateWindow(); self.edit.setFocus()
    def _go(self):
        t = self.edit.text().strip()
        if t and self.d: self.hide(); self.send(self.d, t)
    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape: self.hide(); self.cancel()
    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(0, 0, 0, 1))       # almost invisible, but keeps clicks on the box

class NoteEditor(QWidget):
    """Small note editor that drops out of the island (the island itself can't take keyboard focus).
    Saves as you type. Esc or clicking away closes it."""
    def __init__(self, isl):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.isl = isl; self.nid = None; self.setAttribute(Qt.WA_TranslucentBackground); self.setFixedSize(420, 230)
        self.setStyleSheet(STYLE + 'QTextEdit { background: transparent; border: none; color: white; font-size: 13px; }')
        v = QVBoxLayout(self); v.setContentsMargins(18, 12, 14, 12); v.setSpacing(6)
        top = QHBoxLayout(); self.lab = QLabel('Note'); self.lab.setObjectName('dim'); self.lab.setStyleSheet('font-size:10px;'); top.addWidget(self.lab, 1)
        d = QPushButton('Delete'); d.setObjectName('chip'); d.setStyleSheet('background: rgba(255,90,90,0.2); color:#ffb4b4;'); d.clicked.connect(self._delete); top.addWidget(d)
        x = QPushButton('Done'); x.setObjectName('chip'); x.clicked.connect(self.hide); top.addWidget(x); v.addLayout(top)
        self.edit = QTextEdit(); self.edit.setPlaceholderText('Type a note…'); self.edit.textChanged.connect(self._save); v.addWidget(self.edit, 1)
    def open_note(self, nid, g):
        notes = self.isl._load_notes()
        if nid is None:
            nid = int(time.time() * 1000); notes.append({'id': nid, 'text': '', 't': time.time()}); self.isl._save_notes(notes)
        self.nid = nid; n = next((x for x in notes if x['id'] == nid), {'text': ''})
        self.edit.blockSignals(True); self.edit.setPlainText(n.get('text', '')); self.edit.blockSignals(False)
        self.move(g.center().x() - self.width() // 2, g.bottom() + 8); self.show(); self.raise_()
        u32.keybd_event(0x12, 0, 0, 0); u32.keybd_event(0x12, 0, 2, 0); u32.SetForegroundWindow(int(self.winId()))
        self.activateWindow(); self.edit.setFocus(); self.edit.moveCursor(self.edit.textCursor().End)
    def _save(self):
        notes = self.isl._load_notes()
        for n in notes:
            if n['id'] == self.nid: n['text'] = self.edit.toPlainText(); n['t'] = time.time()
        self.isl._save_notes(notes); self.lab.setText('Saved ✓')
    def _delete(self):
        self.isl._save_notes([n for n in self.isl._load_notes() if n['id'] != self.nid]); self.hide()
    def hideEvent(self, e):
        notes = self.isl._load_notes()                                     # drop empty notes
        self.isl._save_notes([n for n in notes if n.get('text', '').strip() or n['id'] != self.nid])
        if self.isl.expanded and self.isl.stack.currentIndex() == 9: self.isl._render_notes()
        super().hideEvent(e)
    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape: self.hide()
        else: super().keyPressEvent(e)
    def changeEvent(self, e):
        if e.type() == e.Type.ActivationChange and not self.isActiveWindow(): self.hide()
        super().changeEvent(e)
    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath(); path.addRoundedRect(r, 20, 20); p.fillPath(path, QColor(0, 0, 0, 245))
        p.setPen(QPen(QColor(255, 255, 255, 40), 1)); p.drawPath(path)

class ScheduleBox(QWidget):
    """Pick a posting time: quick chips (+30m, +1h, +2h, 6 PM, 8 PM) or type a time. Clear removes it."""
    def __init__(self, isl):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.isl = isl; self.setAttribute(Qt.WA_TranslucentBackground); self.setFixedWidth(400)
        from PySide6.QtWidgets import QTimeEdit
        v = QVBoxLayout(self); v.setContentsMargins(18, 14, 18, 14); v.setSpacing(8)
        t = QLabel('⏰  When do you want to post?'); t.setStyleSheet('font-size:13px; font-weight:700;'); v.addWidget(t)
        row = QHBoxLayout(); row.setSpacing(6)
        def chip(txt, fn):
            b = QPushButton(txt); b.setObjectName('chip'); b.clicked.connect(fn); row.addWidget(b)
        chip('+30m', lambda: self._set(time.time() + 1800)); chip('+1h', lambda: self._set(time.time() + 3600)); chip('+2h', lambda: self._set(time.time() + 7200))
        chip('6 PM', lambda: self._set(self._today_at(18, 0))); chip('8 PM', lambda: self._set(self._today_at(20, 0))); v.addLayout(row)
        r2 = QHBoxLayout(); self.te = QTimeEdit(); self.te.setDisplayFormat('h:mm AP')
        self.te.setStyleSheet('QTimeEdit{background: rgba(255,255,255,0.08); color:white; border:none; border-radius:8px; padding:4px 8px; font-size:13px;}')
        from PySide6.QtCore import QTime
        self.te.setTime(QTime.currentTime().addSecs(3600)); r2.addWidget(self.te, 1)
        ok = QPushButton('Set'); ok.setObjectName('chip'); ok.setStyleSheet('background: rgba(255,255,255,0.9); color:black; font-weight:700;')
        ok.clicked.connect(lambda: self._set(self._today_at(self.te.time().hour(), self.te.time().minute()))); r2.addWidget(ok)
        cl = QPushButton('Clear'); cl.setObjectName('chip'); cl.clicked.connect(lambda: self._set(None)); r2.addWidget(cl); v.addLayout(r2)
    @staticmethod
    def _today_at(h, m):
        d = datetime.datetime.now().replace(hour=h, minute=m, second=0, microsecond=0)
        if d.timestamp() < time.time(): d += datetime.timedelta(days=1)
        return d.timestamp()
    def _set(self, ts):
        CFG['post_at'] = ts; self.isl._save_cfg(); self.hide(); self.isl.render_pill(); self.isl.morph()
        self.isl.notify('⏰', ('Post at ' + datetime.datetime.fromtimestamp(ts).strftime('%I:%M %p').lstrip('0')) if ts else 'Countdown cleared', None, None, 2000)
    def open_under(self, g):
        self.move(g.center().x() - self.width() // 2, g.bottom() + 8); self.show(); self.raise_()
        u32.keybd_event(0x12, 0, 0, 0); u32.keybd_event(0x12, 0, 2, 0); u32.SetForegroundWindow(int(self.winId())); self.activateWindow()
    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape: self.hide()
    def changeEvent(self, e):
        if e.type() == e.Type.ActivationChange and not self.isActiveWindow(): self.hide()
        super().changeEvent(e)
    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath(); path.addRoundedRect(r, 20, 20); p.fillPath(path, QColor(0, 0, 0, 245)); p.setPen(QPen(QColor(255, 255, 255, 40), 1)); p.drawPath(path)

class TabSearch(QWidget):
    """Ctrl+Alt+Z: a search bar drops out of the island. Type a few letters ('loq', 'fridge'), Enter jumps to that Zen tab.
    Arrow keys pick, Esc or clicking away closes it."""
    def __init__(self, isl):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.isl = isl; self.setAttribute(Qt.WA_TranslucentBackground); self.setFixedWidth(440); self.tabs = []; self.sel = 0
        self.setStyleSheet(STYLE + 'QLineEdit { background: transparent; border: none; color: white; font-size: 14px; font-weight:600; }')
        from PySide6.QtWidgets import QLineEdit
        v = QVBoxLayout(self); v.setContentsMargins(18, 12, 18, 12); v.setSpacing(4)
        self.edit = QLineEdit(); self.edit.setPlaceholderText('Find a tab…'); self.edit.textChanged.connect(self._filter)
        self.edit.returnPressed.connect(self._go); v.addWidget(self.edit)
        self.rows = []
        for _ in range(6):
            r = QLabel(); r.setStyleSheet('font-size:12px; padding:5px 8px; border-radius:9px;'); r.hide(); v.addWidget(r); self.rows.append(r)
    def open_under(self, g):
        try:
            import nova_agent as ag
            self.tabs = ag.tab_titles()
        except Exception: self.tabs = []
        self.edit.clear(); self._filter('')
        self.move(g.center().x() - self.width() // 2, g.bottom() + 8); self.show(); self.raise_()
        u32.keybd_event(0x12, 0, 0, 0); u32.keybd_event(0x12, 0, 2, 0); u32.SetForegroundWindow(int(self.winId()))   # take focus from a hotkey
        self.activateWindow(); self.edit.setFocus()
    def _matches(self, q):
        q = q.lower().strip()
        if not q: return self.tabs[:6]
        words = q.split(); out = []
        for t in self.tabs:
            low = t.lower()
            if all(w in low for w in words): out.append((0 if low.startswith(q) else 1, t))
        if not out:
            import difflib
            out = [(2, t) for t in difflib.get_close_matches(q, self.tabs, n=6, cutoff=0.3)]
        return [t for _, t in sorted(out, key=lambda x: x[0])][:6]
    def _filter(self, q):
        self.found = self._matches(q if isinstance(q, str) else self.edit.text()); self.sel = 0; self._paint_rows()
    def _paint_rows(self):
        for i, r in enumerate(self.rows):
            if i < len(self.found):
                r.setText(r.fontMetrics().elidedText(self.found[i], Qt.ElideRight, 380)); r.show()
                r.setStyleSheet('font-size:12px; padding:5px 8px; border-radius:9px;' + ('background: rgba(255,255,255,0.14); font-weight:700;' if i == self.sel else 'color: rgba(245,245,247,0.75);'))
            else: r.hide()
        if not self.found and self.edit.text(): self.rows[0].setText('No tab like that'); self.rows[0].show()
        self.adjustSize()
    def _go(self):
        if not self.found: return
        title = self.found[self.sel]; self.hide()
        try:
            import nova_agent as ag
            from nova_commands import focus_zen
            hit = next((x for x in ag.zen_tabs() if x[0] == title), None)
            if hit: ag.select_tab(hit[2]); focus_zen(0.05)
        except Exception: self.isl.notify('⚠', "Couldn't switch tab")
    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape: self.hide()
        elif e.key() in (Qt.Key_Down, Qt.Key_Tab): self.sel = min(self.sel + 1, max(0, len(self.found) - 1)); self._paint_rows()
        elif e.key() == Qt.Key_Up: self.sel = max(0, self.sel - 1); self._paint_rows()
    def changeEvent(self, e):
        if e.type() == e.Type.ActivationChange and not self.isActiveWindow(): self.hide()      # clicked away: close
        super().changeEvent(e)
    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath(); path.addRoundedRect(r, 20, 20); p.fillPath(path, QColor(0, 0, 0, 245))
        p.setPen(QPen(QColor(255, 255, 255, 40), 1)); p.drawPath(path)

# Zen browser themes (same colours as the userChrome.css theme switch): (b1, b2, b3, base)
def _zen_profile():
    """Your Zen browser profile folder (the one you used most recently), if you use Zen."""
    import glob
    hits = glob.glob(os.path.expandvars(r'%APPDATA%\zen\Profiles\*'))
    hits = [h for h in hits if os.path.exists(os.path.join(h, 'prefs.js'))]
    hits.sort(key=lambda h: os.path.getmtime(os.path.join(h, 'prefs.js')), reverse=True)   # the one you used last
    return hits[0] if hits else os.path.expandvars(r'%APPDATA%\zen\Profiles\none')
ZEN_PROFILE_DIR = _zen_profile()
ZEN_THEME_COLORS = {
    'holo': ((150, 110, 255), (40, 225, 190), (255, 140, 110), (6, 6, 10)), 'aurora': ((34, 211, 238), (168, 85, 247), (244, 114, 182), (6, 6, 16)),
    'synthwave': ((255, 46, 160), (255, 122, 60), (140, 80, 255), (12, 4, 22)), 'gold': ((245, 197, 66), (184, 134, 11), (255, 236, 170), (10, 8, 2)),
    'luxe': ((255, 214, 102), (255, 248, 225), (201, 150, 40), (12, 9, 3)), 'red': ((255, 70, 85), (180, 20, 40), (255, 140, 100), (14, 4, 6)),
    'ice': ((56, 189, 248), (224, 242, 254), (99, 102, 241), (4, 10, 18)), 'purple': ((168, 85, 247), (34, 211, 238), (124, 58, 237), (10, 6, 20)),
    'emerald': ((34, 197, 94), (16, 185, 129), (187, 247, 208), (3, 14, 8)), 'sakura': ((255, 111, 181), (255, 209, 232), (192, 132, 252), (16, 6, 12)),
    'mono': ((255, 255, 255), (156, 163, 175), (100, 116, 139), (8, 8, 8))}


def make_ui_sounds(folder):
    """Synthesise the island's little sounds (no downloads): open whoosh, close tick, message ding, jelly boing."""
    import wave, numpy as np
    os.makedirs(folder, exist_ok=True); sr = 44100
    def save(name, x):
        x = np.clip(x, -1, 1) * 0.32; w = wave.open(os.path.join(folder, name + '.wav'), 'wb'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((x * 32767).astype(np.int16).tobytes()); w.close()
    def env(n, a=0.005, rel=0.6):
        t = np.arange(n) / sr; e = np.minimum(1, t / a) * np.exp(-t / max(1e-3, rel * n / sr / 3)); return e
    n = int(sr * 0.28); t = np.arange(n) / sr                                   # open: soft rising whoosh + bubble pop
    noise = np.random.randn(n); k = np.exp(-np.linspace(0, 6, 60)); k /= k.sum(); noise = np.convolve(noise, k, 'same')
    save('open', 0.5 * noise * np.sin(np.pi * t / t[-1]) ** 2 + 0.45 * np.sin(2 * np.pi * (500 + 900 * t / t[-1]) * t) * env(n, 0.004, 0.35))
    n = int(sr * 0.12); t = np.arange(n) / sr                                   # close: tiny falling tick
    save('close', 0.6 * np.sin(2 * np.pi * (900 - 500 * t / t[-1]) * t) * env(n, 0.002, 0.25))
    n = int(sr * 0.5); t = np.arange(n) / sr                                    # message: two-note glassy ding
    d1 = np.sin(2 * np.pi * 1318 * t) * env(n, 0.003, 0.5); d2 = np.zeros(n); o = int(sr * 0.09)
    d2[o:] = np.sin(2 * np.pi * 1760 * t[:n - o]) * env(n - o, 0.003, 0.5); save('ding', 0.5 * d1 + 0.45 * d2)
    n = int(sr * 0.35); t = np.arange(n) / sr                                   # jelly boing
    save('boing', 0.7 * np.sin(2 * np.pi * (220 + 160 * np.sin(2 * np.pi * 9 * t) * np.exp(-t * 7)) * t) * env(n, 0.003, 0.6))


class OnlineRow(QWidget):
    """Who's online on Discord. Normal: tiny overlapping avatars with a status dot.
    With favourite friends picked (Settings > FAV FRIENDS): only those, big, side by side - greyed out when offline."""
    COL = {'Online': (60, 210, 110), 'Idle': (250, 180, 40), 'Do Not Disturb': (240, 70, 70), 'Streaming': (150, 90, 255)}
    def __init__(self, isl):
        super().__init__(); self.isl = isl; self.people = []; self.all = []; self.setFixedHeight(36); self.setFixedWidth(10)
    def set(self, people):
        self.all = list(people); favs = CFG.get('fav_friends') or []
        if favs:
            import nova_agent as ag
            on = {ag._squash(n): (n, st) for n, st in people}
            self.people = [on.get(ag._squash(f), (f, 'Offline')) for f in favs[:3]]
            self.setFixedWidth(8 + 36 * len(self.people))
        else:
            self.people = people[:5]; self.setFixedWidth(10 + 17 * len(self.people) + (8 if self.people else 0))
        self.setToolTip('\n'.join(f'{n}  ·  {st}' for n, st in self.people) or ''); self.update()
        bm = getattr(self.isl, 'h_batm', None)
        if bm is not None: bm.setVisible(not favs)                 # make room: battery keeps its %, loses the bar
    def paintEvent(self, e):
        if not self.people: return
        import nova_agent as ag
        big = bool(CFG.get('fav_friends'))
        R, step = (14, 36) if big else (10, 17)
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.SmoothPixmapTransform)
        for i, (name, st) in enumerate(reversed(self.people)):
            x = 4 + step * (len(self.people) - 1 - i); c = QPointF(x + R + 3, 18)
            path = os.path.join(APPDIR, 'avatars', ag._squash(name) + '.png'); pm = QPixmap(path) if os.path.exists(path) else QPixmap()
            off = st == 'Offline'; p.setOpacity(0.72 if off else 1.0)
            rgb = self.COL.get(st, (120, 120, 130) if off else (60, 210, 110))
            if big and not off:                                   # soft glow ring in their status colour
                g = QRadialGradient(c, R + 5); g.setColorAt(0.7, QColor(*rgb, 110)); g.setColorAt(1, QColor(*rgb, 0))
                p.setPen(Qt.NoPen); p.setBrush(g); p.drawEllipse(c, R + 5, R + 5)
            p.setPen(QPen(QColor(10, 10, 14), 2)); p.setBrush(QColor(60, 60, 80)); p.drawEllipse(c, R, R)
            if not pm.isNull():
                clip = QPainterPath(); clip.addEllipse(c, R - 1, R - 1); p.save(); p.setClipPath(clip)
                p.drawPixmap(QRectF(c.x() - R + 1, c.y() - R + 1, 2 * R - 2, 2 * R - 2).toRect(), pm.scaled(64, 64, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)); p.restore()
            else:
                p.setPen(QColor(255, 255, 255, 220)); p.setFont(QFont('Segoe UI', 9 if big else 7, QFont.Bold))
                p.drawText(QRectF(c.x() - R, c.y() - R, 2 * R, 2 * R), Qt.AlignCenter, name[:1].upper())
            d0 = R * 0.72; dr = 3.8 if big else 3.2
            p.setPen(QPen(QColor(10, 10, 14), 1.8)); p.setBrush(QColor(*rgb)); p.drawEllipse(QPointF(c.x() + d0, c.y() + d0), dr, dr)
        p.setOpacity(1.0)

class RollLabel(QLabel):
    """Label whose text can roll like the iOS lock-screen clock: each changed digit slides up and fades out
    while the new one rolls in from below (rightmost digit first)."""
    def __init__(self):
        super().__init__(); self._old = None; self._k = 1.0; self._rolling = False
        self._an = QVariantAnimation(self); self._an.setDuration(560); self._an.setEasingCurve(QEasingCurve.OutCubic)
        self._an.valueChanged.connect(lambda v: (setattr(self, '_k', float(v)), self.update()))
        self._an.finished.connect(lambda: (setattr(self, '_old', None), self.update()))
    def setText(self, t):
        if not self._rolling and t != self.text(): self._old = None; self._an.stop()
        super().setText(t)
    def roll_to(self, t):
        cur = self.text()
        if t == cur: return
        if cur and len(cur) <= 8 and len(t) <= 8 and ':' in cur and ':' in t:
            self._old = cur; self._k = 0.0; self._an.stop(); self._an.setStartValue(0.0); self._an.setEndValue(1.0); self._an.start()
        self._rolling = True; super().setText(t); self._rolling = False
    def paintEvent(self, e):
        if self._old is None: return super().paintEvent(e)
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.TextAntialiasing)
        p.setFont(self.font()); fm = p.fontMetrics(); p.setClipRect(self.rect())
        new, old = self.text(), self._old; n = max(len(new), len(old)); newp, oldp = new.rjust(n), old.rjust(n)
        x = (self.width() - fm.horizontalAdvance(new)) / 2.0
        xs = []                                                     # x of each slot, laid out on the new text
        for ch in newp:
            xs.append(x); x += fm.horizontalAdvance(ch) if ch != ' ' or new.startswith(' ') else 0
        base = (self.height() + fm.ascent() - fm.descent()) / 2.0; hgt = fm.height() * 0.85
        changed = [i for i in range(n) if newp[i] != oldp[i]]
        for i in range(n):
            if i in changed:
                order = len(changed) - 1 - changed.index(i)               # rightmost rolls first
                k = max(0.0, min(1.0, (self._k - 0.13 * order) / max(0.2, 1.0 - 0.13 * order)))
                if oldp[i] != ' ':
                    ox = xs[i] if newp[i] != ' ' else xs[i] - fm.horizontalAdvance(oldp[i])
                    p.setPen(QColor(245, 245, 247, int(255 * (1 - k)))); p.drawText(QPointF(ox, base - hgt * k), oldp[i])
                if newp[i] != ' ':
                    p.setPen(QColor(245, 245, 247, int(255 * k))); p.drawText(QPointF(xs[i], base + hgt * (1 - k)), newp[i])
            elif newp[i] != ' ':
                p.setPen(QColor(245, 245, 247)); p.drawText(QPointF(xs[i], base), newp[i])

class DeviceCard(QFrame):
    """One gadget on the Devices tab: icon, name, and a battery ring (green / yellow / red, bolt while charging),
    or a short note when the device doesn't share its battery with Windows."""
    def __init__(self, glyph, name):
        super().__init__(); self.setObjectName('card'); self.setFixedHeight(80)
        self.glyph, self.name = glyph, name; self.pct = None; self.charging = False; self.state = 'Looking…'; self.shown = 0.0
        self.an = QVariantAnimation(self); self.an.setDuration(900); self.an.setEasingCurve(QEasingCurve.OutCubic)
        self.an.valueChanged.connect(lambda v: (setattr(self, 'shown', float(v)), self.update()))
        self.fx = QTimer(self); self.fx.timeout.connect(lambda: self.isVisible() and self.update())
    def set(self, pct, charging=False, state=''):
        self.charging, self.state = charging, state
        if charging and not self.fx.isActive(): self.fx.start(40)
        elif not charging: self.fx.stop()
        if pct is not None and pct != self.pct:
            self.an.stop(); self.an.setStartValue(float(self.shown)); self.an.setEndValue(float(pct)); self.an.start()
        self.pct = pct; self.update()
    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.TextAntialiasing)
        H = self.height(); ring = QRectF(12, (H - 54) / 2, 54, 54); c = ring.center()
        p.setPen(QPen(QColor(255, 255, 255, 28), 5)); p.setBrush(Qt.NoBrush); p.drawEllipse(ring.adjusted(3, 3, -3, -3))
        if self.pct is not None:
            v = self.shown
            col = QColor(110, 230, 150) if (v >= 50 or self.charging) else QColor(255, 205, 100) if v >= 20 else QColor(255, 110, 110)
            if self.charging:                                         # charging: soft breathing glow behind the ring
                br = 0.5 + 0.5 * math.sin(time.time() * 3.2)
                gl = QRadialGradient(c, 36); gl.setColorAt(0.55, QColor(col.red(), col.green(), col.blue(), int(40 + 70 * br))); gl.setColorAt(1, QColor(col.red(), col.green(), col.blue(), 0))
                p.setPen(Qt.NoPen); p.setBrush(gl); p.drawEllipse(c, 36, 36); p.setBrush(Qt.NoBrush)
            pen = QPen(col, 5); pen.setCapStyle(Qt.RoundCap); p.setPen(pen)
            p.drawArc(ring.adjusted(3, 3, -3, -3), 90 * 16, -int(360 * 16 * max(0.01, min(1.0, v / 100))))
            if self.charging:                                         # ...and a bright spark running round the filled part
                span = 360 * max(0.05, min(1.0, v / 100)); a = (time.time() * 140) % span
                sp = QPen(QColor(255, 255, 255, 230), 5); sp.setCapStyle(Qt.RoundCap); p.setPen(sp)
                p.drawArc(ring.adjusted(3, 3, -3, -3), int((90 - a) * 16), -int(14 * 16))
            p.setPen(QColor(255, 255, 255)); p.setFont(QFont('Segoe UI Variable Display', 11, QFont.Bold))
            p.drawText(ring, Qt.AlignCenter, f'{int(round(v))}%')
            if self.charging:
                p.setPen(col); p.setFont(QFont('Segoe UI Symbol', 9, QFont.Bold)); p.drawText(QRectF(c.x() - 8, ring.bottom() - 19, 16, 14), Qt.AlignCenter, '⚡')
        else:
            p.setPen(QColor(255, 255, 255, 200)); p.setFont(QFont(ICONF, 18)); p.drawText(ring, Qt.AlignCenter, self.glyph)
        tx = ring.right() + 14; tw = self.width() - tx - 12
        p.setPen(QColor(255, 255, 255)); p.setFont(QFont('Segoe UI', 10, QFont.Bold))
        p.drawText(QRectF(tx, H / 2 - 20, tw, 20), Qt.AlignLeft | Qt.AlignVCenter, p.fontMetrics().elidedText(self.name, Qt.ElideRight, int(tw)))
        p.setPen(QColor(245, 245, 247, 140)); p.setFont(QFont('Segoe UI', 8, QFont.DemiBold))
        p.drawText(QRectF(tx, H / 2 + 1, tw, 34), Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, self.state)


class StatTile(QFrame):
    """A big live number that counts up, with a small label and a green '+N today'."""
    def __init__(self, label):
        super().__init__(); self.setObjectName('card'); self.setFixedHeight(54)
        self.label = label; self.val = None; self.shown = 0.0; self.delta = None; self.sub = ''
        self.an = QVariantAnimation(self); self.an.setDuration(900); self.an.setEasingCurve(QEasingCurve.OutCubic)
        self.an.valueChanged.connect(lambda v: (setattr(self, 'shown', float(v)), self.update()))
    def set(self, val, delta=None, animate=False, sub=''):
        self.delta, self.sub = delta, sub
        if val is None: self.update(); return
        start = 0.0 if (animate or self.val is None) else float(self.shown)
        self.val = val; self.an.stop(); self.an.setStartValue(start); self.an.setEndValue(float(val)); self.an.start()
    @staticmethod
    def _fmt(v):
        v = int(round(v))
        return f'{v / 1e6:.2f}M' if v >= 1_000_000 else f'{v / 1e3:.1f}K' if v >= 100_000 else f'{v:,}'
    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.TextAntialiasing); r = self.rect().adjusted(12, 7, -10, -7)
        p.setPen(QColor(245, 245, 247, 125)); p.setFont(QFont('Segoe UI', 7, QFont.Bold))
        p.drawText(r, Qt.AlignLeft | Qt.AlignTop, p.fontMetrics().elidedText(self.label.upper(), Qt.ElideRight, r.width() - 40))
        if self.delta:                                                   # small +today chip, top-right
            up = self.delta > 0; txt = f"{'+' if up else '−'}{abs(self.delta):,}"
            p.setFont(QFont('Segoe UI', 7, QFont.Bold)); tw = p.fontMetrics().horizontalAdvance(txt) + 10
            chip = QRectF(r.right() - tw, r.top() - 1, tw, 14); c = QColor(80, 230, 140) if up else QColor(255, 120, 120)
            bgc = QColor(c); bgc.setAlpha(38); p.setPen(Qt.NoPen); p.setBrush(bgc); p.drawRoundedRect(chip, 7, 7)
            p.setPen(c); p.drawText(chip, Qt.AlignCenter, txt)
        p.setPen(QColor(255, 255, 255)); p.setFont(QFont('Segoe UI Variable Display', 18, QFont.Bold))
        p.drawText(r, Qt.AlignLeft | Qt.AlignBottom, '…' if self.val is None else self._fmt(self.shown))

class StatsChart(QFrame):
    """Glowing bars = views on your latest Shorts (oldest -> newest, hover for the title). The line = your total views
    growing over time, sampled every 5 min (it fills in the longer the island runs)."""
    def __init__(self, theme_fn):
        super().__init__(); self.setObjectName('card'); self.setMinimumHeight(70); self.setMouseTracking(True)
        self.theme_fn = theme_fn; self.bars = []; self.hist = []; self.t = 1.0; self.hover = -1
        self.an = QVariantAnimation(self); self.an.setDuration(900); self.an.setEasingCurve(QEasingCurve.OutBack)
        self.an.valueChanged.connect(lambda v: (setattr(self, 't', float(v)), self.update()))
    def set(self, bars, hist, animate=False):
        self.bars, self.hist = bars, hist
        if animate: self.an.stop(); self.an.setStartValue(0.0); self.an.setEndValue(1.0); self.an.start()
        else: self.update()
    def _area(self): return QRectF(self.rect()).adjusted(12, 8, -12, -8)
    def mouseMoveEvent(self, e):
        a = self._area(); n = len(self.bars)
        i = int((e.position().x() - a.left()) / (a.width() / n)) if n and a.left() <= e.position().x() <= a.right() else -1
        if i != self.hover:
            self.hover = i; self.update()
            if 0 <= i < n: self.setToolTip(f'{self.bars[i][0]}\n{self.bars[i][1]:,} views')
    def leaveEvent(self, e): self.hover = -1; self.update()
    def paintEvent(self, e):
        """One smooth glowing area chart: views on your latest Shorts, oldest -> newest. Hover a point for the title."""
        super().paintEvent(e)
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); a = self._area().adjusted(4, 14, -4, -4)
        aura, navc, _, _ = self.theme_fn(); c1 = QColor(navc[0]); c2 = QColor(navc[-1] if len(navc) > 1 else aura)
        p.setPen(QColor(245, 245, 247, 140)); p.setFont(QFont('Segoe UI', 7, QFont.DemiBold))
        p.drawText(QRectF(a.left(), a.top() - 13, a.width(), 12), Qt.AlignLeft, 'LATEST UPLOADS · VIEWS')
        if not self.bars:
            p.drawText(a, Qt.AlignCenter, 'Loading your channel…' if CFG.get('yt_channel') else 'No channel yet: add yours ("yt_channel" in config)'); return
        vals = [v for _, v in self.bars]; mx = max(vals) or 1; n = len(vals)
        pts = [QPointF(a.left() + a.width() * (i / max(1, n - 1)), a.bottom() - (a.height() - 20) * (v / mx) * min(1.0, self.t)) for i, v in enumerate(vals)]
        line = QPainterPath(pts[0])
        for i in range(1, n):                                           # smooth curve through the points
            p0, p1 = pts[i - 1], pts[i]; cx = (p0.x() + p1.x()) / 2
            line.cubicTo(QPointF(cx, p0.y()), QPointF(cx, p1.y()), p1)
        area = QPainterPath(line); area.lineTo(pts[-1].x(), a.bottom()); area.lineTo(pts[0].x(), a.bottom()); area.closeSubpath()
        fill = QLinearGradient(0, a.top(), 0, a.bottom()); f1 = QColor(c1); f1.setAlpha(120); f2 = QColor(c2); f2.setAlpha(0)
        fill.setColorAt(0, f1); fill.setColorAt(1, f2); p.fillPath(area, fill)
        grad = QLinearGradient(a.left(), 0, a.right(), 0); grad.setColorAt(0, c2); grad.setColorAt(1, c1)
        glow = QColor(c1); glow.setAlpha(70); p.setPen(QPen(glow, 6, Qt.SolidLine, Qt.RoundCap)); p.setBrush(Qt.NoBrush); p.drawPath(line)
        p.setPen(QPen(grad, 2.2, Qt.SolidLine, Qt.RoundCap)); p.drawPath(line)
        for i, pt in enumerate(pts):                                    # dots: biggest + newest + hovered get labels
            hot = i == self.hover or i == n - 1 or vals[i] == mx
            p.setPen(QPen(QColor(10, 10, 14), 1.5)); p.setBrush(QColor(255, 255, 255) if hot else QColor(c1)); p.drawEllipse(pt, 3.6 if hot else 2.4, 3.6 if hot else 2.4)
            if hot:
                v = vals[i]; lab = f'{v / 1000:.1f}K' if v >= 1000 else str(v)
                p.setPen(QColor(255, 255, 255, 230)); p.setFont(QFont('Segoe UI', 7, QFont.Bold))
                lx = min(max(pt.x() - 24, a.left() - 6), a.right() - 42); p.drawText(QRectF(lx, pt.y() - 16, 48, 12), Qt.AlignCenter, lab)
        if 0 <= self.hover < n:                                         # hover guide line
            gx = pts[self.hover].x(); p.setPen(QPen(QColor(255, 255, 255, 60), 1, Qt.DashLine)); p.drawLine(QPointF(gx, a.top()), QPointF(gx, a.bottom()))

ANIME_TAGS = {'anime', 'girls', 'mmd'}
ANIME_SCRIPT = re.compile('[\u3040-\u30ff\u3400-\u9fff\uf900-\ufaff\uac00-\ud7af\uff66-\uff9f]')   # Japanese / Chinese / Korean titles
def looks_anime(title, tags):
    return bool(ANIME_SCRIPT.search(title or '')) or any(str(t).strip().lower() in ANIME_TAGS for t in (tags or []))

class WallTile(QPushButton):
    """Wallpaper preview: cropped to fill (never stretched), rounded, with the name on a soft shade."""
    def __init__(self, img: QImage, title):
        super().__init__(); self.setFixedSize(132, 80); self.setToolTip(title); self.title = title; self.hov = False
        pm = QPixmap.fromImage(img) if not img.isNull() else QPixmap()
        self.pm = pm.scaled(132, 80, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation) if not pm.isNull() else pm
    hide_me = None
    def contextMenuEvent(self, e):
        if self.hide_me: self.hide_me()
    def set_image(self, img):
        pm = QPixmap.fromImage(img) if img is not None and not img.isNull() else QPixmap()
        self.pm = pm.scaled(132, 80, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation) if not pm.isNull() else pm; self.update()
    def enterEvent(self, e): self.hov = True; self.update()
    def leaveEvent(self, e): self.hov = False; self.update()
    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.SmoothPixmapTransform)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1); path = QPainterPath(); path.addRoundedRect(r, 12, 12); p.setClipPath(path)
        if not self.pm.isNull(): p.drawPixmap((self.width() - self.pm.width()) // 2, (self.height() - self.pm.height()) // 2, self.pm)
        else: p.fillRect(r, QColor(30, 30, 36))
        sh = QLinearGradient(0, r.bottom() - 30, 0, r.bottom()); sh.setColorAt(0, QColor(0, 0, 0, 0)); sh.setColorAt(1, QColor(0, 0, 0, 200)); p.fillRect(r, sh)
        p.setPen(QColor(255, 255, 255)); f = QFont('Segoe UI', 8, QFont.DemiBold); p.setFont(f)
        p.drawText(r.adjusted(8, 0, -8, -5), Qt.AlignLeft | Qt.AlignBottom, p.fontMetrics().elidedText(self.title, Qt.ElideRight, int(r.width()) - 16))
        p.setClipping(False); p.setPen(QPen(QColor(255, 255, 255, 170 if self.hov else 40), 1.5 if self.hov else 1)); p.drawPath(path)


def paint_flame(p, fx, fy, sz, t, alpha=1.0):
    """The streak flame: three flickering layers (red -> orange -> pale yellow core) + a warm glow. (fx, fy) = base centre."""
    p.save(); p.setOpacity(alpha)
    glow = QRadialGradient(QPointF(fx, fy - 6 * sz), 14 * sz); glow.setColorAt(0, QColor(255, 130, 40, 120)); glow.setColorAt(1, QColor(255, 130, 40, 0))
    p.setPen(Qt.NoPen); p.setBrush(glow); p.drawEllipse(QPointF(fx, fy - 6 * sz), 14 * sz, 14 * sz)
    for scale, c0, c1 in ((1.0, QColor(255, 60, 30), QColor(255, 150, 40)), (0.68, QColor(255, 140, 30), QColor(255, 210, 80)), (0.38, QColor(255, 230, 150), QColor(255, 255, 230))):
        hh = 15 * sz * scale * (1 + 0.10 * math.sin(t * 13 + scale * 5) + 0.07 * math.sin(t * 7.3)); ww = 5.2 * sz * scale
        tip = 1.6 * math.sin(t * 5.2 + scale * 3) * scale
        fl = QPainterPath(); fl.moveTo(fx - ww, fy - ww * 0.6)
        fl.cubicTo(fx - ww * 1.1, fy - hh * 0.55, fx + tip - ww * 0.2, fy - hh * 0.75, fx + tip, fy - hh)
        fl.cubicTo(fx + tip + ww * 0.3, fy - hh * 0.7, fx + ww * 1.15, fy - hh * 0.5, fx + ww, fy - ww * 0.6)
        fl.cubicTo(fx + ww, fy + ww * 0.3, fx - ww, fy + ww * 0.3, fx - ww, fy - ww * 0.6)
        gg = QLinearGradient(0, fy, 0, fy - hh); gg.setColorAt(0, c0); gg.setColorAt(1, c1); p.setBrush(gg); p.drawPath(fl)
    p.restore()


class HomeStatusCard(QFrame):
    """Home's right-hand card (replaces the music card): posting streak + next post on the left, Claude usage on the right.
    Tap the left half to schedule a post, the right half to jump to Claude."""
    def __init__(self, isl, part='both'):
        super().__init__(); self.setObjectName('card'); self.isl = isl; self.part = part; self.setCursor(Qt.PointingHandCursor)
        self.tm = QTimer(self); self.tm.timeout.connect(lambda: self.isVisible() and self.update()); self.tm.start(60)   # flame flicker + live numbers
    def mouseReleaseEvent(self, e):
        if getattr(self.isl, 'home_editing', False): return
        left = self.part == 'streak' or (self.part == 'both' and e.position().x() < self.width() / 2)
        if left: self.isl.open_schedule()
        else: self.isl._focus_running('claude.exe')
    def paintEvent(self, e):
        super().paintEvent(e)
        isl = self.isl; p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.TextAntialiasing)
        W, H = self.width(), self.height(); half = W / 2; t = time.time(); now = time.time()
        if self.part == 'both':
            p.setPen(QPen(QColor(255, 255, 255, 22), 1)); p.drawLine(QPointF(half, 14), QPointF(half, H - 14))
            L = QRectF(12, 10, half - 20, H - 20); R = QRectF(half + 11, 10, half - 20, H - 20)
        else: L = R = QRectF(12, 10, W - 24, H - 20)
        def label(r, txt):
            p.setPen(QColor(245, 245, 247, 125)); p.setFont(QFont('Segoe UI', 7, QFont.Bold)); p.drawText(r, Qt.AlignLeft | Qt.AlignTop, txt)
        def small(r, txt, col=QColor(245, 245, 247, 150), align=Qt.AlignLeft | Qt.AlignBottom):
            p.setPen(col)
            for pt in (8, 7, 6.5):                                   # shrink a little before ever cutting the text off
                f = QFont('Segoe UI'); f.setPointSizeF(pt); f.setWeight(QFont.DemiBold); p.setFont(f)
                if p.fontMetrics().horizontalAdvance(txt) <= r.width(): break
            p.drawText(r, align, p.fontMetrics().elidedText(txt, Qt.ElideRight, int(r.width())))
        cy = L.top() + L.height() * 0.55
        if self.part != 'claude': self._streak(p, L, cy, t, now, label, small)
        if self.part != 'streak': self._claude(p, R, cy, now, label, small)
    def _streak(self, p, L, cy, t, now, label, small):
        isl = self.isl
        # ---- streak + next post
        label(L, 'POSTING STREAK')
        n, today = isl._streak_count()
        paint_flame(p, L.left() + 11, cy + 9, 1.05, t, 1.0 if n > 0 else 0.28)
        p.setPen(QColor(255, 255, 255) if n else QColor(255, 255, 255, 110)); p.setFont(QFont('Segoe UI Variable Display', 20, QFont.Bold))
        nr = QRectF(L.left() + 28, cy - 16, 60, 30); p.drawText(nr, Qt.AlignLeft | Qt.AlignVCenter, str(n))
        nw = p.fontMetrics().horizontalAdvance(str(n))
        p.setPen(QColor(245, 245, 247, 150)); p.setFont(QFont('Segoe UI', 8, QFont.DemiBold))
        p.drawText(QRectF(nr.left() + nw + 6, cy - 16, 90, 30), Qt.AlignLeft | Qt.AlignVCenter, 'day streak' if n == 1 else 'days')
        at = CFG.get('post_at')
        if at and at > now:
            left = int(at - now); hh, mm, ss = left // 3600, left % 3600 // 60, left % 60
            small(L, f"⏰ {hh}h {mm}m left" if hh else f"⏰ {mm}:{ss:02d} left", QColor(255, 217, 138))
        elif today: small(L, '✓ Posted today', QColor(110, 230, 150))
        else: small(L, 'Post today!' if n else 'Plan a post')
    def _claude(self, p, R, cy, now, label, small):
        isl = self.isl
        # ---- Claude usage + status
        label(R, 'CLAUDE')
        cu = getattr(isl, 'claude_usage', None)
        pct = cu['pct'] if cu else None
        p.setPen(QColor(255, 255, 255) if pct is not None else QColor(255, 255, 255, 110)); p.setFont(QFont('Segoe UI Variable Display', 20, QFont.Bold))
        pr = QRectF(R.left(), cy - 22, R.width(), 30); p.drawText(pr, Qt.AlignLeft | Qt.AlignVCenter, f'{pct}%' if pct is not None else '—')
        pw = p.fontMetrics().horizontalAdvance(f'{pct}%' if pct is not None else '—')
        p.setPen(QColor(245, 245, 247, 150)); room = R.width() - pw - 5
        for pt in (8, 7, 6.5):                                       # 'used' shrinks to fit, and is left out if there's no room
            f = QFont('Segoe UI'); f.setPointSizeF(pt); f.setWeight(QFont.DemiBold); p.setFont(f)
            if p.fontMetrics().horizontalAdvance('used') <= room: p.drawText(QRectF(R.left() + pw + 5, cy - 22, room, 30), Qt.AlignLeft | Qt.AlignVCenter, 'used'); break
        bar = QRectF(R.left(), cy + 10, R.width(), 5); p.setPen(Qt.NoPen); p.setBrush(QColor(255, 255, 255, 30)); p.drawRoundedRect(bar, 2.5, 2.5)
        if pct is not None:
            fill = QRectF(bar.left(), bar.top(), bar.width() * max(0.02, min(1.0, pct / 100)), bar.height())
            g = QLinearGradient(fill.left(), 0, fill.right(), 0); g.setColorAt(0, QColor(255, 154, 92)); g.setColorAt(1, QColor(255, 110, 70) if pct > 80 else QColor(255, 190, 120))
            p.setBrush(g); p.drawRoundedRect(fill, 2.5, 2.5)
        if cu:                                                       # when the 5-hour window resets, under the bar
            p.setPen(QColor(245, 245, 247, 120)); p.setFont(QFont('Segoe UI', 7, QFont.DemiBold))
            p.drawText(QRectF(R.left(), cy + 17, R.width(), 14), Qt.AlignLeft | Qt.AlignVCenter, p.fontMetrics().elidedText(f"resets {cu['reset']}", Qt.ElideRight, int(R.width())))
        cs = getattr(isl, 'claude', None)
        if cs and cs['state'] == 'needs': st, col = 'Needs you', QColor(255, 154, 92)
        elif cs and cs['state'] == 'working':
            el = int(now - cs['t']); st, col = f'Working {el // 60}:{el % 60:02d}', QColor(110, 230, 150)
        else: st, col = 'Idle', QColor(245, 245, 247, 120)
        dot = QPointF(R.left() + 4, R.bottom() - 6); p.setBrush(col); p.drawEllipse(dot, 3, 3)
        small(R.adjusted(11, 0, 6, 0), st, col)


HOME_W = {   # Home widgets: key -> (name, icon, size, height)
    'clock': ('Clock & weather', '🕒', 'half', 118), 'streak': ('Posting streak', '🔥', 'quarter', 118), 'claude': ('Claude', '✳', 'quarter', 118),
    'launch': ('Quick launch', '🚀', 'full', 46), 'music': ('Now playing', '🎵', 'half', 118),
    'youtube': ('YouTube', '▶', 'half', 118), 'screen': ('Screen time', '⏳', 'half', 118),
    'devices': ('Devices', '🎧', 'half', 118), 'pc': ('PC stats', '🌡', 'half', 118),
    'note': ('Newest note', '📝', 'half', 118), 'clip': ('Last copied', '📋', 'half', 118),
    'timer': ('Quick timer', '⏱', 'half', 118)}
HOME_DEFAULT = ['clock', 'streak', 'claude', 'launch']
HOME_UNITS = {'quarter': 1, 'half': 2, 'full': 4}
HOME_MAX_ROWS = 4

def home_rows(keys):
    """Cards fill rows 4 units wide: quarter = 1, half = 2, full = 4."""
    rows, cur, used = [], [], 0
    for k in keys:
        u = HOME_UNITS[HOME_W[k][2]]
        if used + u > 4: rows.append(cur); cur, used = [], 0
        cur.append(k); used += u
        if used == 4: rows.append(cur); cur, used = [], 0
    if cur: rows.append(cur)
    return rows


class MiniCard(QFrame):
    """A Home widget you can add in edit mode: YouTube, screen time, devices, PC stats, newest note, last copied, quick timer."""
    def __init__(self, isl, kind):
        super().__init__(); self.setObjectName('card'); self.isl = isl; self.kind = kind; self.setCursor(Qt.PointingHandCursor)
        self.data = {}; self.n = 0
        self.tm = QTimer(self); self.tm.timeout.connect(self._tick); self.tm.start(1000)
    def showEvent(self, e):
        super().showEvent(e); self.n = 0; self._tick()
    def _tick(self):
        if not self.isVisible(): return
        k = self.kind; self.n += 1
        if k == 'pc' and self.n % 2 == 1:
            cpu, ram = sys_stats(); self.data.update(cpu=cpu, ram=ram)
            def job():
                gp = gpu_stats()
                if gp: self.data['gpu'] = gp
            threading.Thread(target=job, daemon=True).start()
        if k == 'screen' and (self.n == 1 or self.n % 300 == 0):
            def job():
                try:
                    import importlib, scolect; importlib.reload(scolect); self.data['sc'] = scolect.day()
                except Exception: self.data['sc'] = None
            threading.Thread(target=job, daemon=True).start()
        if k == 'youtube' and self.n == 1 and not self.isl.yt and time.time() - getattr(self.isl, '_stats_t', 0) > 120:
            try: self.isl._refresh_stats(force=True)
            except Exception: pass
        self.update()
    def mouseReleaseEvent(self, e):
        isl = self.isl; k = self.kind
        if getattr(isl, 'home_editing', False): return
        if k == 'youtube': isl.go(8)
        elif k == 'devices': isl.go(10)
        elif k == 'note': isl.go(9)
        elif k == 'clip':
            c = next((c for c in isl.clips if isinstance(c, str)), None)
            if c: isl.copy_text(c)
        elif k == 'timer':
            if isl.timer_end: isl.go(4); return
            for r, secs in self._timer_btns():
                if r.contains(e.position()): isl.start_timer(secs); return
        elif k == 'screen':
            try: subprocess.Popen(['explorer.exe', 'shell:AppsFolder\\Harmanita.TimeMark-TrackScreenTimeAppUsage_8vxcr9v64k7x0!App'])
            except Exception: pass
    def _timer_btns(self):
        W, H = self.width(), self.height(); bw = (W - 24 - 12) / 3
        return [(QRectF(12 + i * (bw + 6), H - 44, bw, 32), m * 60) for i, m in enumerate((5, 10, 25))]
    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.TextAntialiasing)
        W, H = float(self.width()), float(self.height()); isl = self.isl; k = self.kind
        L = QRectF(13, 10, W - 26, H - 20)
        def label(txt):
            p.setPen(QColor(245, 245, 247, 125)); p.setFont(QFont('Segoe UI', 7, QFont.Bold)); p.drawText(L, Qt.AlignLeft | Qt.AlignTop, txt)
        def big(txt, y, col=QColor(255, 255, 255), size=20, unit=''):
            p.setPen(col); p.setFont(QFont('Segoe UI Variable Display', size, QFont.Bold))
            p.drawText(QRectF(L.left(), y, L.width(), 32), Qt.AlignLeft | Qt.AlignVCenter, txt); w = p.fontMetrics().horizontalAdvance(txt)
            if unit:
                p.setPen(QColor(245, 245, 247, 150)); p.setFont(QFont('Segoe UI', 8, QFont.DemiBold))
                p.drawText(QRectF(L.left() + w + 6, y, L.width() - w - 6, 32), Qt.AlignLeft | Qt.AlignVCenter, unit)
        def small(txt, y, col=QColor(245, 245, 247, 150), bold=False):
            p.setPen(col); p.setFont(QFont('Segoe UI', 8, QFont.Bold if bold else QFont.DemiBold))
            p.drawText(QRectF(L.left(), y, L.width(), 16), Qt.AlignLeft | Qt.AlignVCenter, p.fontMetrics().elidedText(txt, Qt.ElideRight, int(L.width())))
        def meter(x, y, w, frac, col):
            p.setPen(Qt.NoPen); p.setBrush(QColor(255, 255, 255, 30)); p.drawRoundedRect(QRectF(x, y, w, 5), 2.5, 2.5)
            if frac is not None:
                p.setBrush(col); p.drawRoundedRect(QRectF(x, y, max(5.0, w * max(0.0, min(1.0, frac))), 5), 2.5, 2.5)
        def row(y, name, frac, txt, col):
            p.setPen(QColor(245, 245, 247, 200)); p.setFont(QFont('Segoe UI', 8, QFont.DemiBold))
            p.drawText(QRectF(L.left(), y - 7, 64, 14), Qt.AlignLeft | Qt.AlignVCenter, name)
            p.drawText(QRectF(L.right() - 52, y - 7, 52, 14), Qt.AlignRight | Qt.AlignVCenter, txt)
            meter(L.left() + 66, y - 2.5, L.width() - 66 - 58, frac, col)
        if k == 'youtube':
            label('YOUTUBE'); y = isl.yt
            if not y: small('Loading your channel…' if CFG.get('yt_channel') else 'Add your channel in the YouTube tab', H / 2 - 8); return
            subs = y.get('subs'); big(f'{subs:,}' if subs is not None else '—', 26, unit='subscribers')
            midnight = datetime.datetime.combine(datetime.date.today(), datetime.time()).timestamp()
            first = next((h for h in getattr(isl, 'yt_hist', []) if h[0] >= midnight), None)
            if first and subs is not None and first[1] is not None and subs - first[1]:
                d = subs - first[1]; small(f"{'+' if d > 0 else ''}{d} today", 58, QColor(110, 230, 150) if d > 0 else QColor(255, 120, 120), True)
            if y.get('shorts'):
                t, v = y['shorts'][0]; small(f'Latest · {v:,} views', H - 42, QColor(245, 245, 247, 200), True); small(t, H - 26)
        elif k == 'screen':
            label('SCREEN TIME TODAY'); sc = self.data.get('sc')
            if not sc: small('Open Scolect to start tracking' if 'sc' in self.data else 'Reading Scolect…', H / 2 - 8); return
            big(isl._fmt_dur(sc['total']), 26)
            if sc.get('top'): small(f"Most used · {sc['top'][0]} {isl._fmt_dur(sc['top'][1])}", 58, QColor(245, 245, 247, 200), True)
            apps = [a for a in sc['apps'] if a[1] > 60][:4]; tot = max(1.0, sum(a[1] for a in apps)); x = L.left(); bw = L.width()
            cols = [QColor(150, 120, 255), QColor(110, 200, 255), QColor(255, 190, 90), QColor(110, 230, 150)]
            for i, a in enumerate(apps):                                 # where the time went, as one split bar
                w = bw * a[1] / tot; p.setPen(Qt.NoPen); p.setBrush(cols[i]); p.drawRoundedRect(QRectF(x, H - 36, max(3.0, w - 3), 6), 3, 3); x += w
            p.setFont(QFont('Segoe UI', 7, QFont.DemiBold)); x = L.left()
            for i, a in enumerate(apps[:3]):
                p.setBrush(cols[i]); p.drawEllipse(QPointF(x + 3, H - 19), 3, 3); p.setPen(QColor(245, 245, 247, 170))
                nm = p.fontMetrics().elidedText(a[0], Qt.ElideRight, 54); p.drawText(QRectF(x + 9, H - 26, 60, 14), Qt.AlignLeft | Qt.AlignVCenter, nm)
                x += 9 + p.fontMetrics().horizontalAdvance(nm) + 10; p.setPen(Qt.NoPen)
        elif k == 'devices':
            label('DEVICES'); st = getattr(isl, 'dev_state', {}) or {}; y0 = 38
            for i, kind in enumerate(('Headset', 'Mouse', 'Controller')):
                v = st.get(kind) if (getattr(isl, 'dev_conn', {}) or {}).get(kind, True) or kind == 'Mouse' else None
                pct = v['pct'] if v else None; ch = bool(v and v.get('charging'))
                col = GREEN if ch else (RED if pct is not None and pct <= 15 else QColor(255, 255, 255))
                row(y0 + i * 24, ('⚡ ' if ch else '') + kind, None if pct is None else pct / 100, f'{pct}%' if pct is not None else ('—' if not st else 'off'), col)
        elif k == 'pc':
            label('PC'); d = self.data; gp = d.get('gpu'); y0 = 38
            row(y0, 'CPU', None if d.get('cpu') is None else d['cpu'] / 100, f"{d['cpu']}%" if d.get('cpu') is not None else '—', QColor(110, 200, 255))
            row(y0 + 24, 'RAM', None if d.get('ram') is None else d['ram'] / 100, f"{d['ram']}%" if d.get('ram') is not None else '—', QColor(150, 120, 255))
            row(y0 + 48, 'GPU', None if not gp else gp[0] / 100, f'{gp[0]}% · {gp[1]}°' if gp else '—', QColor(110, 230, 150) if not gp or gp[1] < 80 else RED)
        elif k == 'note':
            label('NEWEST NOTE'); notes = [n for n in isl._load_notes() if isinstance(n, dict) and n.get('text', '').strip()]
            if not notes: small('No notes yet · tap to write one', H / 2 - 8); return
            txt = max(notes, key=lambda n: n.get('t', 0))['text'].strip()
            p.setPen(QColor(255, 255, 255, 230)); p.setFont(QFont('Segoe UI', 9, QFont.DemiBold))
            ls = p.fontMetrics().lineSpacing(); p.drawText(QRectF(L.left(), 28, L.width(), ls * int((H - 38) // ls)), Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, txt[:220])
        elif k == 'clip':
            label('LAST COPIED  ·  TAP TO COPY'); c = next((c for c in isl.clips if isinstance(c, str)), None)
            if not c: small('Nothing copied yet', H / 2 - 8); return
            p.setPen(QColor(255, 255, 255, 230)); p.setFont(QFont('Segoe UI', 9, QFont.DemiBold))
            ls = p.fontMetrics().lineSpacing(); p.drawText(QRectF(L.left(), 28, L.width(), ls * int((H - 38) // ls)), Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, c.strip()[:200])
        elif k == 'timer':
            label('QUICK TIMER')
            if isl.timer_end:
                left = max(0, isl.timer_end - time.time()); m, sec = divmod(int(left + 0.99), 60)
                big(f'{m}:{sec:02d}', 34, ORANGE, 24, 'left'); meter(L.left(), H - 30, L.width(), left / max(1, isl.timer_total), ORANGE); return
            p.setFont(QFont('Segoe UI', 10, QFont.Bold))
            for r, secs in self._timer_btns():
                p.setPen(Qt.NoPen); p.setBrush(QColor(255, 255, 255, 22)); p.drawRoundedRect(r, 11, 11)
                p.setPen(QColor(255, 255, 255)); p.drawText(r, Qt.AlignCenter, f'{secs // 60}m')
            small('Tap to start', 34, QColor(245, 245, 247, 150))


class HomeEditor(QWidget):
    """Edit mode for Home: the cards wiggle like an iPhone home screen; tap the red minus to remove one, drag to reorder."""
    def __init__(self, isl, page):
        super().__init__(page); self.isl = isl; self.page = page; self.tiles = []; self.pix = {}; self.drag = None; self.t0 = time.time()
        self.tm = QTimer(self); self.tm.timeout.connect(self.update); self.hide()
    def start(self):
        self.pix = {}; self.snap(); self.t0 = time.time(); self.show(); self.raise_(); self.tm.start(33)
    def stop(self):
        self.tm.stop(); self.hide(); self.drag = None
        for wd in list(self.isl.home_widgets.values()) + getattr(self, '_faded', []):
            try: wd.setGraphicsEffect(None)
            except RuntimeError: pass
        self._faded = []
    def forget_launch(self):
        self.pix = {k: v for k, v in self.pix.items() if not k.startswith('launch')}
    def snap(self):
        """Lay the real cards out, picture each one, then hide the real ones behind the wiggling pictures."""
        self.page.layout().activate(); self.setGeometry(self.page.rect()); self.tiles = []
        for wd in getattr(self, '_faded', []):
            try: wd.setGraphicsEffect(None)
            except RuntimeError: pass
        self._faded = []
        isl = self.isl; parts = []
        for k in isl.home_keys():
            wd = isl._home_widget(k)
            if not wd.isVisible(): continue
            if k == 'launch' and isl.favs_w.isVisible():
                for j in range(isl.fav_row.count()):
                    b = isl.fav_row.itemAt(j).widget()
                    if b is not None and b.isVisible(): parts.append(('launch:' + getattr(b, 'app_name', str(j)), b))
            else: parts.append((k, wd))
        for k, wd in parts:
            if k not in self.pix:
                wd.setGraphicsEffect(None); self.pix[k] = wd.grab()
            fx = QGraphicsOpacityEffect(wd); fx.setOpacity(0.0); wd.setGraphicsEffect(fx); self._faded.append(wd)
            self.tiles.append((k, QRectF(QPointF(wd.mapTo(self.page, QPoint(0, 0))), QSizeF(wd.size()))))
        self.update()
    def _badge(self, r): return QRectF(r.left() + 3, r.top() + 3, 18, 18)
    def mousePressEvent(self, e):
        pos = e.position()
        for k, r in self.tiles:
            if self._badge(r).adjusted(-4, -4, 4, 4).contains(pos):
                if k.startswith('launch:'): self.isl.home_launch_hide(k[7:])
                else: self.isl.home_remove(k)
                return
        for k, r in self.tiles:
            if r.contains(pos):
                k = 'launch' if k.startswith('launch:') else k                 # the Quick launch row moves as one
                rr = QRectF(r) if k != 'launch' else self._launch_rect()
                self.drag = {'k': k, 'off': pos - rr.topLeft(), 'pos': pos}; return
    def mouseMoveEvent(self, e):
        if not self.drag: return
        pos = e.position(); self.drag['pos'] = pos
        for k, r in self.tiles:
            k = 'launch' if k.startswith('launch:') else k
            if k != self.drag['k'] and r.contains(pos):
                keys = self.isl.home_keys(); i_to = keys.index(k); keys.remove(self.drag['k']); keys.insert(i_to, self.drag['k'])
                self.isl.home_set(keys); break
        self.update()
    def mouseReleaseEvent(self, e): self.drag = None; self.update()
    def _launch_rect(self):
        rs = [r for k, r in self.tiles if k.startswith('launch:')]
        if not rs: return QRectF()
        u = QRectF(rs[0])
        for r in rs[1:]: u = u.united(r)
        return u
    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.SmoothPixmapTransform)
        t = time.time() - self.t0; dk = self.drag['k'] if self.drag else None
        for i, (k, r) in enumerate(self.tiles):
            pm = self.pix.get(k)
            if pm is None: continue
            if k == dk or (dk == 'launch' and k.startswith('launch:')):
                p.setOpacity(0.25); p.drawPixmap(r.toRect(), pm); p.setOpacity(1.0); continue
            ang = math.sin(t * 17 + i * 1.9) * (0.7 if r.width() > 300 else 1.1)
            p.save(); p.translate(r.center()); p.rotate(ang); p.translate(-r.center()); p.drawPixmap(r.toRect(), pm)
            b = self._badge(r); p.setPen(Qt.NoPen); p.setBrush(QColor(255, 69, 58)); p.drawEllipse(b)
            p.setPen(QPen(QColor(255, 255, 255), 2, Qt.SolidLine, Qt.RoundCap)); p.drawLine(QPointF(b.left() + 5, b.center().y()), QPointF(b.right() - 5, b.center().y()))
            p.restore()
        if self.drag:
            if dk == 'launch':
                lr = self._launch_rect(); o = self.drag['pos'] - self.drag['off'] - lr.topLeft()
                for k, r in self.tiles:
                    if k.startswith('launch:') and k in self.pix: p.drawPixmap(r.translated(o).toRect(), self.pix[k])
                return
            r = next((r for k, r in self.tiles if k == dk), None)
            if r is not None and dk in self.pix:
                d = QRectF(self.drag['pos'] - self.drag['off'], r.size()); d = d.adjusted(-d.width() * 0.03, -d.height() * 0.03, d.width() * 0.03, d.height() * 0.03)
                sh = QPainterPath(); sh.addRoundedRect(d.translated(0, 6), 16, 16); p.fillPath(sh, QColor(0, 0, 0, 90))
                p.drawPixmap(d.toRect(), self.pix[dk])


class PromptBox(QWidget):
    """A one-line text box that drops out of the island (the island itself can't take the keyboard): rename, set minutes."""
    def __init__(self, isl):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.isl = isl; self.cb = None; self.setAttribute(Qt.WA_TranslucentBackground); self.setFixedSize(360, 56)
        self.setStyleSheet(STYLE + 'QLineEdit { background: rgba(255,255,255,0.10); border: none; border-radius: 10px; padding: 6px 10px; color: white; font-size: 12px; }')
        h = QHBoxLayout(self); h.setContentsMargins(16, 10, 12, 10); h.setSpacing(8)
        self.lab = QLabel(''); self.lab.setStyleSheet('font-size:11px; font-weight:700; background:transparent;'); h.addWidget(self.lab)
        self.edit = QLineEdit(); self.edit.returnPressed.connect(self._ok); h.addWidget(self.edit, 1)
        ok = QPushButton('Save'); ok.setObjectName('chip'); ok.setStyleSheet('background: rgba(255,255,255,0.92); color:black;'); ok.clicked.connect(self._ok); h.addWidget(ok)
    def ask(self, label, text, cb, placeholder=''):
        self.cb = cb; self.lab.setText(label); self.edit.setText(text); self.edit.setPlaceholderText(placeholder); self.edit.selectAll()
        g = self.isl.geometry(); self.move(g.center().x() - self.width() // 2, g.bottom() + 8); self.show(); self.raise_()
        u32.keybd_event(0x12, 0, 0, 0); u32.keybd_event(0x12, 0, 2, 0); u32.SetForegroundWindow(int(self.winId()))
        self.activateWindow(); self.edit.setFocus()
    def _ok(self):
        cb, self.cb = self.cb, None; t = self.edit.text().strip(); self.hide()
        if cb: cb(t)
    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape: self.cb = None; self.hide()
        else: super().keyPressEvent(e)
    def changeEvent(self, e):
        if e.type() == e.Type.ActivationChange and not self.isActiveWindow() and self.isVisible(): self.cb = None; self.hide()
        super().changeEvent(e)
    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath(); path.addRoundedRect(r, 18, 18); p.fillPath(path, QColor(0, 0, 0, 245))
        p.setPen(QPen(QColor(255, 255, 255, 40), 1)); p.drawPath(path)


class TileEditor(QWidget):
    """Edit mode for Apps / Devices / Timer / Settings: the tab's tiles wiggle; red minus removes (or hides), green plus brings
    back, drag to reorder, tap to rename. What the tiles are and what happens is up to the tab's 'src'."""
    def __init__(self, isl, page, src):
        super().__init__(page); self.isl = isl; self.page = page; self.src = src; self.tiles = []; self.pix = {}; self.drag = None
        self.t0 = time.time(); self._faded = []
        self.tm = QTimer(self); self.tm.timeout.connect(self.update); self.hide()
    def start(self): self.pix = {}; self.t0 = time.time(); self.show(); self.raise_(); self.refresh(); self.tm.start(33)
    def stop(self):
        self.tm.stop(); self.hide(); self.drag = None; self._unfade()
    def _unfade(self):
        for wd in self._faded:
            try: wd.setGraphicsEffect(None)
            except RuntimeError: pass
        self._faded = []
    def forget(self, k=None):
        if k is None: self.pix = {}
        else: self.pix.pop(k, None)
    def later(self): QTimer.singleShot(0, self.refresh)
    def refresh(self):
        if not self.isVisible(): return
        lay = self.page.layout()
        if lay is not None: lay.activate()
        self.setGeometry(self.page.rect()); self._unfade(); self.tiles = []
        for t in self.src.tiles():
            k = t['key']; wd = t.get('w')
            if t.get('pix') is not None: pm = t['pix']
            else:
                if k not in self.pix: self.pix[k] = wd.grab()
                pm = self.pix[k]
            if wd is not None:
                fx = QGraphicsOpacityEffect(wd); fx.setOpacity(0.0); wd.setGraphicsEffect(fx); self._faded.append(wd)
                r = QRectF(QPointF(wd.mapTo(self.page, QPoint(0, 0))), QSizeF(wd.size()))
            else: r = QRectF(t['rect'])
            self.tiles.append({'k': k, 'r': r, 'pm': pm, 'badge': t.get('badge', '-'), 'dim': t.get('dim', False), 'fixed': t.get('fixed', False)})
        self.update()
    def _badge(self, r):
        if r.height() < 40: return QRectF(r.left() - 6, r.top() - 6, 14, 14)        # small chips: badge sits on the corner
        return QRectF(r.left() + 2, r.top() + 2, 16, 16)
    def _at(self, pos):
        clip = self.src.clip() if hasattr(self.src, 'clip') else None
        if clip is not None and not clip.contains(pos): return None
        return next((t for t in reversed(self.tiles) if t['r'].contains(pos)), None)
    def mousePressEvent(self, e):
        pos = e.position(); t = self._at(pos)
        hit = next((x for x in reversed(self.tiles) if x['badge'] and self._badge(x['r']).adjusted(-4, -4, 4, 4).contains(pos)), None)
        if hit is not None: t = hit
        if t is None: return
        if t['badge'] and self._badge(t['r']).adjusted(-4, -4, 4, 4).contains(pos):
            (self.src.restore if t['badge'] == '+' else self.src.remove)(t['k']); self.later(); QTimer.singleShot(0, self.isl._edit_btns); return
        self.drag = {'k': t['k'], 'off': pos - t['r'].topLeft(), 'pos': pos, 'p0': pos, 'moved': False, 'fixed': t['fixed']}
    def mouseMoveEvent(self, e):
        d = self.drag
        if not d: return
        pos = e.position(); d['pos'] = pos
        if not d['moved'] and (abs(pos.x() - d['p0'].x()) + abs(pos.y() - d['p0'].y())) > 6: d['moved'] = True
        if d['moved'] and hasattr(self.src, 'move') and not d['fixed']:
            t = self._at(pos)
            if t is not None and t['k'] != d['k'] and not t['fixed'] and self.src.move(d['k'], t['k']): self.refresh()
        self.update()
    def mouseReleaseEvent(self, e):
        d, self.drag = self.drag, None
        if d and not d['moved'] and hasattr(self.src, 'tap'): self.src.tap(d['k'])
        self.update()
    def wheelEvent(self, e):
        if hasattr(self.src, 'wheel') and self.src.wheel(e.angleDelta().y()): self.refresh()
    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.SmoothPixmapTransform)
        if hasattr(self.src, 'paint_bg'): self.src.paint_bg(p, QRectF(self.rect()))
        clip = self.src.clip() if hasattr(self.src, 'clip') else None
        if clip is not None: p.setClipRect(clip.adjusted(-2, -2, 2, 2))
        tt = time.time() - self.t0; dk = self.drag['k'] if self.drag and self.drag['moved'] else None
        for i, t in enumerate(self.tiles):
            r = t['r']
            if t['k'] == dk: p.setOpacity(0.25); p.drawPixmap(r.toRect(), t['pm']); p.setOpacity(1.0); continue
            ang = 0.0 if t['dim'] else math.sin(tt * 17 + i * 1.9) * (1.6 if r.width() < 140 else 1.0)
            p.save(); p.translate(r.center()); p.rotate(ang); p.translate(-r.center())
            if t['dim']: p.setOpacity(0.38)
            p.drawPixmap(r.toRect(), t['pm']); p.setOpacity(1.0)
            if t['badge']:
                b = self._badge(r); p.setPen(Qt.NoPen); p.setBrush(QColor(52, 199, 89) if t['badge'] == '+' else QColor(255, 69, 58)); p.drawEllipse(b)
                p.setPen(QPen(QColor(255, 255, 255), 2, Qt.SolidLine, Qt.RoundCap)); c = b.center()
                p.drawLine(QPointF(b.left() + 4.5, c.y()), QPointF(b.right() - 4.5, c.y()))
                if t['badge'] == '+': p.drawLine(QPointF(c.x(), b.top() + 4.5), QPointF(c.x(), b.bottom() - 4.5))
            p.restore()
        if dk:
            t = next((t for t in self.tiles if t['k'] == dk), None)
            if t is not None:
                d = QRectF(self.drag['pos'] - self.drag['off'], t['r'].size()); d = d.adjusted(-d.width() * 0.04, -d.height() * 0.04, d.width() * 0.04, d.height() * 0.04)
                sh = QPainterPath(); sh.addRoundedRect(d.translated(0, 5), 12, 12); p.fillPath(sh, QColor(0, 0, 0, 90)); p.drawPixmap(d.toRect(), t['pm'])


def tile_pix(w, h, glyph, text, glyph_font=None, color=QColor(255, 255, 255)):
    """A simple rounded tile picture (icon + label) for editors that don't have a real widget to show."""
    pm = QPixmap(w * 2, h * 2); pm.setDevicePixelRatio(2); pm.fill(Qt.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.TextAntialiasing)
    path = QPainterPath(); path.addRoundedRect(QRectF(0.5, 0.5, w - 1, h - 1), 12, 12); p.fillPath(path, QColor(255, 255, 255, 22))
    p.setPen(QPen(QColor(255, 255, 255, 30), 1)); p.drawPath(path)
    p.setPen(color); p.setFont(glyph_font or QFont('Segoe UI Emoji', 13)); p.drawText(QRectF(0, 6, w, h * 0.55), Qt.AlignCenter, glyph)
    p.setFont(QFont('Segoe UI', 8, QFont.DemiBold)); p.setPen(QColor(245, 245, 247, 210))
    p.drawText(QRectF(2, h * 0.58, w - 4, h * 0.36), Qt.AlignHCenter | Qt.AlignVCenter, p.fontMetrics().elidedText(text, Qt.ElideRight, w - 6))
    p.end(); return pm


class AppsEdit:
    """Apps tab: remove, drag to reorder, tap to rename, + adds an app."""
    def __init__(self, isl): self.isl = isl
    def tiles(self):
        out = []
        for j in range(self.isl.apps_grid.count()):
            b = self.isl.apps_grid.itemAt(j).widget()
            if b is not None and b.isVisible() and hasattr(b, 'app_ref'): out.append({'key': b.app_ref['name'], 'w': b})
        return out
    def clip(self):
        vp = self.isl.apps_sa.viewport(); return QRectF(QPointF(vp.mapTo(self.isl.apps_page, QPoint(0, 0))), QSizeF(vp.size()))
    def _find(self, k): return next((a for a in CFG['apps'] if a['name'] == k), None)
    def remove(self, k):
        a = self._find(k)
        if a: self.isl._remember_removed(a); CFG['apps'] = [x for x in CFG['apps'] if x is not a]; self.isl._render_apps(); self.isl._fit_tab(6)
    def move(self, k, target):
        apps = CFG['apps']; a = self._find(k); b = self._find(target)
        if a is None or b is None: return False
        i = apps.index(b); apps.remove(a); apps.insert(i, a); self.isl._render_apps(); return True
    def tap(self, k):
        a = self._find(k)
        if not a: return
        def done(t):
            if t and t != a['name']:
                old = a['name']; a['name'] = t[:20]; self.isl._editor_for(6).forget(old); self.isl._render_apps(); self.isl._editor_for(6).later()
        self.isl.prompt.ask('Rename', a['name'], done)
    def wheel(self, dy):
        sb = self.isl.apps_sa.verticalScrollBar(); sb.setValue(sb.value() - dy // 2); return True
    def has_plus(self): return True
    def plus(self):
        if not hasattr(self.isl, 'apps_picker'): self.isl.apps_picker = AppsPicker(self.isl, self.isl.apps_page)
        pk = self.isl.apps_picker
        if pk.isVisible(): pk.hide()
        else: pk.open()
        self.isl._fit_tab(6); QTimer.singleShot(320, lambda: pk.isVisible() and pk.setGeometry(pk.parentWidget().rect()))
    def done(self):
        self.isl.apps_hint.setText(self.isl.APPS_HINT)
        if getattr(self.isl, 'apps_picker', None) is not None: self.isl.apps_picker.hide()
    def begin(self): self.isl.apps_hint.setText('Tap to rename  ·  drag to reorder  ·  red minus removes  ·  + adds')


class DevicesEdit:
    """Devices tab: hide gear you don't own (green + brings it back), drag to reorder, tap to rename."""
    def __init__(self, isl): self.isl = isl
    def tiles(self):
        out = []; hid = CFG.get('dev_hidden', [])
        for k in self.isl._dev_order():
            c = self.isl.dev_cards[k]
            if k in hid: continue
            out.append({'key': k, 'w': c})
        return out
    def remove(self, k):
        if len([x for x in self.isl._dev_order() if x not in CFG.get('dev_hidden', [])]) <= 1: self.isl.notify('🎧', 'Keep at least one device', None, None, 1600); return
        CFG.setdefault('dev_hidden', []).append(k); self.isl._dev_layout(); self.isl._fit_tab(10)
    def move(self, k, target):
        o = self.isl._dev_order(); i = o.index(target); o.remove(k); o.insert(i, k); CFG['dev_order'] = o; self.isl._dev_layout(); return True
    def tap(self, k):
        def done(t):
            names = CFG.setdefault('dev_names', {})
            if t: names[k] = t[:22]
            else: names.pop(k, None)
            self.isl.dev_cards[k].name = names.get(k, k); self.isl.dev_cards[k].update(); self.isl._editor_for(10).forget(k); self.isl._editor_for(10).later()
        self.isl.prompt.ask('Name', CFG.get('dev_names', {}).get(k, ''), done, f'{k} (leave empty for the real name)')
    def has_plus(self): return bool(CFG.get('dev_hidden'))
    def plus(self):
        m = QMenu(); m.setStyleSheet('QMenu { background: rgb(20,20,24); color: white; border: 1px solid rgba(255,255,255,0.12); border-radius: 10px; padding: 4px; }'
                                     ' QMenu::item { padding: 6px 16px; border-radius: 6px; } QMenu::item:selected { background: rgba(255,255,255,0.14); }')
        for k in CFG.get('dev_hidden', []): m.addAction(f'Show {k}', lambda k=k: self.restore(k))
        from PySide6.QtGui import QCursor
        m.exec(QCursor.pos())
    def restore(self, k):
        CFG['dev_hidden'] = [x for x in CFG.get('dev_hidden', []) if x != k]; self.isl._dev_layout(); self.isl._fit_tab(10); self.isl._editor_for(10).later(); self.isl._edit_btns()
    def done(self): pass
    def begin(self): pass


class TimerEdit:
    """Timer tab: your quick-start times. Remove, drag to reorder, tap to change, + adds one."""
    def __init__(self, isl): self.isl = isl
    def tiles(self):
        out = []
        for b in self.isl.t_chips:
            if not b.isVisible(): continue
            w, h = b.width(), b.height(); pm = QPixmap(w * 2, h * 2); pm.setDevicePixelRatio(2); pm.fill(Qt.transparent)
            p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing); p.setPen(Qt.NoPen); p.setBrush(QColor(255, 255, 255, 34))
            p.drawRoundedRect(QRectF(0, 0, w, h), h / 2, h / 2); p.setPen(QColor(255, 255, 255)); p.setFont(QFont('Segoe UI', 9, QFont.DemiBold))
            p.drawText(QRectF(0, 0, w, h), Qt.AlignCenter, b.text()); p.end()
            out.append({'key': str(b.mins), 'w': b, 'pix': pm})
        return out
    def remove(self, k):
        pr = self.isl._presets()
        if len(pr) <= 1: return
        pr.remove(int(k)); CFG['timer_presets'] = pr; self.isl._render_presets()
    def move(self, k, target):
        pr = self.isl._presets(); i = pr.index(int(target)); pr.remove(int(k)); pr.insert(i, int(k)); CFG['timer_presets'] = pr; self.isl._render_presets(); return True
    def _ask(self, label, cur, cb):
        def done(t):
            try: m = int(float(t.lower().replace('m', '').replace('min', '').strip()))
            except ValueError: self.isl.notify('⏱', 'Type minutes, like 20', None, None, 1600); return
            if not 1 <= m <= 600: return
            cb(m); self.isl._render_presets(); self.isl._editor_for(4).forget(); self.isl._editor_for(4).later()
        self.isl.prompt.ask(label, cur, done, 'minutes')
    def tap(self, k):
        def setm(m):
            pr = self.isl._presets()
            if m not in pr: pr[pr.index(int(k))] = m; CFG['timer_presets'] = pr
        self._ask('Minutes', k, setm)
    def has_plus(self): return len(self.isl._presets()) < 8
    def plus(self):
        def add(m):
            pr = self.isl._presets()
            if m not in pr: pr.append(m); CFG['timer_presets'] = pr
        self._ask('New timer', '', add)
    def done(self): pass
    def begin(self): pass


TAB_NAMES = {0: 'Home', 6: 'Apps', 8: 'YouTube', 3: 'Walls', 9: 'Notes', 1: 'Clipboard', 2: 'Text', 4: 'Timer', 10: 'Devices', 7: 'Settings'}

class TabsEdit:
    """Settings tab: arrange the tabs along the top. Drag to reorder, red minus hides one, green plus brings it back.
    Home and Settings always stay."""
    W, H, GAP = 80, 58, 8
    def __init__(self, isl): self.isl = isl; self.pm = {}
    def _pix(self, i):
        if i not in self.pm:
            g = next(gl for ii, gl, _ in self.isl.tab_defs if ii == i); self.pm[i] = tile_pix(self.W, self.H, g, TAB_NAMES.get(i, ''), QFont(ICONF, 13))
        return self.pm[i]
    def tiles(self):
        order = self.isl._tab_order(); hid = set(CFG.get('tab_hidden', [])); out = []
        allk = [i for i in order if i not in hid] + [i for i in order if i in hid]
        page = self.isl.stack.widget(7); W = page.width(); per = 5; x0 = (W - (per * self.W + (per - 1) * self.GAP)) / 2
        for n, i in enumerate(allk):
            r = QRectF(x0 + (n % per) * (self.W + self.GAP), 34 + (n // per) * (self.H + self.GAP), self.W, self.H)
            fixed = i in (0, 7)
            out.append({'key': str(i), 'rect': r, 'pix': self._pix(i), 'badge': '' if fixed else ('+' if i in hid else '-'), 'dim': i in hid, 'fixed': i in hid})
        return out
    def paint_bg(self, p, r):
        bg = QColor(self.isl.theme_colors()[3]); p.fillRect(r, bg)
        p.setPen(QColor(255, 255, 255)); p.setFont(QFont('Segoe UI', 11, QFont.Bold)); p.drawText(QRectF(4, 2, r.width(), 22), Qt.AlignLeft | Qt.AlignVCenter, 'Your tabs')
        p.setPen(QColor(245, 245, 247, 140)); p.setFont(QFont('Segoe UI', 8, QFont.DemiBold))
        p.drawText(QRectF(80, 2, r.width() - 84, 22), Qt.AlignRight | Qt.AlignVCenter, 'drag to reorder  ·  minus hides  ·  plus brings back')
    def remove(self, k):
        i = int(k)
        if i in (0, 7): return
        CFG.setdefault('tab_hidden', []).append(i); self.isl._apply_tabs()
    def restore(self, k):
        CFG['tab_hidden'] = [x for x in CFG.get('tab_hidden', []) if x != int(k)]; self.isl._apply_tabs()
    def move(self, k, target):
        o = self.isl._tab_order(); i = o.index(int(target)); o.remove(int(k)); o.insert(i, int(k)); CFG['tab_order'] = o; self.isl._apply_tabs(); return True
    def has_plus(self): return False
    def done(self): pass
    def begin(self): pass


class AppsPicker(QFrame):
    """+ on the Apps tab: put back an app you removed, pick any installed app (Store apps too), or browse for a file."""
    _start_apps = None
    def __init__(self, isl, page):
        super().__init__(page); self.isl = isl; self.setObjectName('card'); self.query = ''
        self.setStyleSheet('QFrame#card { background: rgb(18,18,22); border-radius: 18px; border: 1px solid rgba(255,255,255,0.10); }')
        v = QVBoxLayout(self); v.setContentsMargins(14, 10, 14, 12); v.setSpacing(8)
        top = QHBoxLayout(); t = QLabel('Add an app'); t.setStyleSheet('font-size:13px; font-weight:800; background:transparent;'); top.addWidget(t, 1)
        self.sbtn = QPushButton('Search'); self.sbtn.setObjectName('chip'); self.sbtn.clicked.connect(self._search); top.addWidget(self.sbtn)
        br = QPushButton('Browse…'); br.setObjectName('chip'); br.setToolTip('Pick an .exe or shortcut'); br.clicked.connect(self._browse); top.addWidget(br)
        x = QPushButton('✕'); x.setObjectName('chip'); x.setFixedWidth(30); x.clicked.connect(self.hide); top.addWidget(x)
        v.addLayout(top)
        sa = QScrollArea(); sa.setWidgetResizable(True); sa.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        sa.setStyleSheet('QScrollArea { background: transparent; border: none; }'); host = QWidget(); host.setStyleSheet('background: transparent;')
        self.lay = QVBoxLayout(host); self.lay.setContentsMargins(0, 0, 4, 0); self.lay.setSpacing(6); sa.setWidget(host); v.addWidget(sa, 1); self.hide()
    def open(self):
        self.query = ''; self.sbtn.setText('Search'); self.setGeometry(self.parentWidget().rect()); self.show(); self.raise_(); self.render()
        if AppsPicker._start_apps is None:
            def job():
                try:
                    out = subprocess.run(['powershell', '-NoProfile', '-Command', 'Get-StartApps | ConvertTo-Json -Compress'], capture_output=True, text=True,
                                         creationflags=0x08000000, timeout=30).stdout
                    data = json.loads(out or '[]'); data = data if isinstance(data, list) else [data]
                    AppsPicker._start_apps = sorted({d['Name']: d['AppID'] for d in data if d.get('Name') and d.get('AppID')}.items(), key=lambda kv: kv[0].lower())
                except Exception: AppsPicker._start_apps = []
                self.isl.ui.emit(lambda: self.isVisible() and self.render())
            threading.Thread(target=job, daemon=True).start()
    def _section(self, title):
        l = QLabel(title); l.setObjectName('title'); l.setStyleSheet('background:transparent;'); self.lay.addWidget(l)
    def _grid(self, items):
        g = QGridLayout(); g.setSpacing(6)
        for i, (label, fn) in enumerate(items):
            b = QPushButton(label); b.setFixedHeight(30); b.setCursor(Qt.PointingHandCursor); b.setMinimumWidth(0); b.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            b.setStyleSheet('QPushButton { text-align:left; padding:0 10px; font-size:11px; font-weight:700; border-radius:10px; background: rgba(255,255,255,0.08); }'
                            ' QPushButton:hover { background: rgba(255,255,255,0.16); }')
            b.setToolTip(label); b.clicked.connect(fn); g.addWidget(b, i // 3, i % 3)
        for c in range(3): g.setColumnStretch(c, 1)
        self.lay.addLayout(g)
    def render(self):
        def clear(l):
            while l.count():
                it = l.takeAt(0)
                if it.widget(): it.widget().hide(); it.widget().deleteLater()
                elif it.layout(): clear(it.layout()); it.layout().deleteLater()
        clear(self.lay); q = self.query.lower(); have = {a['name'].lower() for a in CFG['apps']}
        rem = [a for a in CFG.get('apps_removed', []) if a['name'].lower() not in have and q in a['name'].lower()]
        if rem:
            self._section('REMOVED  ·  PUT BACK'); self._grid([('↺  ' + a['name'], lambda _=False, a=a: self._add(dict(a))) for a in rem])
        sa = AppsPicker._start_apps
        self._section('ALL APPS' + (f'  ·  "{self.query}"' if q else ''))
        if sa is None: l = QLabel('Loading your apps…'); l.setObjectName('dim'); l.setStyleSheet('background:transparent;'); self.lay.addWidget(l)
        else:
            items = [(n, lambda _=False, n=n, aid=aid: self._add_start(n, aid)) for n, aid in sa if q in n.lower() and n.lower() not in have]
            if not items: l = QLabel('Nothing found'); l.setObjectName('dim'); l.setStyleSheet('background:transparent;'); self.lay.addWidget(l)
            self._grid(items[:150])
        self.lay.addStretch(1)
    def _search(self):
        if not hasattr(self.isl, 'prompt'): self.isl.prompt = PromptBox(self.isl)
        def done(t): self.query = t; self.sbtn.setText(f'Search: {t[:10]}' if t else 'Search'); self.render()
        self.isl.prompt.ask('Search', self.query, done, 'app name')
    def _add_start(self, name, aid): self._add(AppsPicker.entry(name, aid))
    @staticmethod
    def entry(name, aid):
        icon = ''
        if '!' in aid: icon = 'appx:' + aid.split('_')[0]
        elif os.path.exists(aid): icon = aid
        else:
            for root in (os.path.expandvars(r'%APPDATA%\Microsoft\Windows\Start Menu\Programs'), r'C:\ProgramData\Microsoft\Windows\Start Menu\Programs'):
                for dp, _, fs in os.walk(root):
                    if name + '.lnk' in fs: icon = os.path.join(dp, name + '.lnk'); break
                if icon: break
        return {'name': name[:16], 'launch': 'shell:AppsFolder\\' + aid, 'icon': icon or ('shell:AppsFolder\\' + aid)}
    def _browse(self):
        f, _ = QFileDialog.getOpenFileName(None, 'Add an app to Holo Island', os.path.join(os.path.expanduser('~'), 'Desktop'), 'Apps (*.exe *.lnk *.url)')
        if f: self._add({"name": os.path.splitext(os.path.basename(f))[0][:16], "launch": f, "icon": f})
    def _add(self, a):
        isl = self.isl
        if any(x['name'].lower() == a['name'].lower() for x in CFG['apps']): return
        CFG['apps'].append(a); CFG['apps_removed'] = [x for x in CFG.get('apps_removed', []) if x['name'] != a['name']]
        if str(a.get('icon', '')).startswith('appx:'): threading.Thread(target=isl._find_appx_logos, daemon=True).start()
        isl._save_cfg(); isl._render_apps(); isl._fit_tab(6); self.hide(); isl.notify('🚀', f"{a['name']} added", None, None, 1400)
        if getattr(isl, 'tile_edit_i', None) == 6: isl._editor_for(6).later()


HOME_CATS = [('Apps', None), ('Basics', ['clock', 'streak', 'claude', 'launch']), ('Playing', ['music']), ('YouTube', ['youtube']),
             ('Stats', ['screen', 'devices', 'pc']), ('Tools', ['note', 'clip', 'timer'])]

class HomePicker(QFrame):
    """+ in Home's edit mode, sorted into tabs: Apps (pin an app to Quick launch), Basics, Playing, YouTube, Stats, Tools."""
    def __init__(self, isl, page):
        super().__init__(page); self.isl = isl; self.setObjectName('card'); self.cat = 'Apps'
        self.setStyleSheet('QFrame#card { background: rgb(18,18,22); border-radius: 18px; border: 1px solid rgba(255,255,255,0.10); }')
        v = QVBoxLayout(self); v.setContentsMargins(14, 10, 14, 12); v.setSpacing(8)
        top = QHBoxLayout(); t = QLabel('Add to Home'); t.setStyleSheet('font-size:13px; font-weight:800; background:transparent;'); top.addWidget(t, 1)
        rs = QPushButton('Reset'); rs.setObjectName('chip'); rs.setToolTip('Back to the original Home'); rs.clicked.connect(isl.home_reset); top.addWidget(rs)
        x = QPushButton('✕'); x.setObjectName('chip'); x.setFixedWidth(30); x.clicked.connect(self.close_picker); top.addWidget(x)
        v.addLayout(top)
        tabs = QHBoxLayout(); tabs.setSpacing(4); self.tab_btns = {}
        for name, _ in HOME_CATS:
            b = QPushButton(name); b.setCheckable(True); b.setCursor(Qt.PointingHandCursor); b.setFixedHeight(24)
            b.setStyleSheet('QPushButton { padding: 0 10px; border-radius: 12px; font-size: 11px; font-weight: 700; background: rgba(255,255,255,0.06); color: rgba(245,245,247,0.7); }'
                            ' QPushButton:hover { background: rgba(255,255,255,0.12); } QPushButton:checked { background: rgba(255,255,255,0.92); color: black; }')
            b.clicked.connect(lambda _, n=name: self.show_cat(n)); tabs.addWidget(b); self.tab_btns[name] = b
        tabs.addStretch(1); v.addLayout(tabs)
        sa = QScrollArea(); sa.setWidgetResizable(True); sa.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        sa.setStyleSheet('QScrollArea { background: transparent; border: none; }'); host = QWidget(); host.setStyleSheet('background: transparent;')
        self.grid = QGridLayout(host); self.grid.setContentsMargins(0, 0, 4, 0); self.grid.setSpacing(6); self.grid.setAlignment(Qt.AlignTop)
        sa.setWidget(host); v.addWidget(sa, 1); self.hide()
    def close_picker(self): self.hide(); self.isl._fit_tab(0)
    def open(self):
        self.setGeometry(self.parentWidget().rect()); self.show(); self.raise_(); self.show_cat(self.cat)
    def _btn(self, text, tip, fn, on=False, pix=None):
        b = QPushButton(('✓  ' if on else '') + text); b.setFixedHeight(32); b.setCursor(Qt.ArrowCursor if on else Qt.PointingHandCursor)
        b.setMinimumWidth(0); b.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed); b.setToolTip(tip)
        if pix is not None and not pix.isNull(): b.setIcon(QIcon(rounded(pix, 18, 5))); b.setIconSize(QSize(18, 18))
        b.setStyleSheet('QPushButton { text-align:left; padding:0 10px; font-size:11px; font-weight:700; border-radius:10px; background: rgba(255,255,255,%s); color: %s; }'
                        ' QPushButton:hover { background: rgba(255,255,255,%s); }' % (('0.04', 'rgba(245,245,247,0.45)', '0.04') if on else ('0.08', 'white', '0.16')))
        if not on: b.clicked.connect(fn)
        return b
    def show_cat(self, name):
        self.cat = name
        for n, b in self.tab_btns.items(): b.setChecked(n == name)
        while self.grid.count():
            it = self.grid.takeAt(0)
            if it.widget(): it.widget().hide(); it.widget().deleteLater()
        items = []
        if name == 'Apps':                                   # pin any of your apps to Quick launch
            shown = set(self.isl.launch_names()) if 'launch' in self.isl.home_keys() else set()
            for a in CFG['apps']:
                on = a['name'] in shown
                items.append(self._btn(a['name'], 'Already in Quick launch' if on else 'Add to Quick launch', lambda _=False, n=a['name']: self.isl.home_pin_app(n), on, self.isl._app_icon(a)))
        else:
            have = set(self.isl.home_keys())
            for k in dict(HOME_CATS)[name]:
                nm, icon, size, _ = HOME_W[k]; on = k in have
                items.append(self._btn(f'{icon}  {nm}', 'Already on Home' if on else {'full': 'Full width', 'half': 'Half width', 'quarter': 'Quarter width'}[size],
                                       lambda _=False, k=k: self.isl.home_add(k), on))
        for i, b in enumerate(items): self.grid.addWidget(b, i // 3, i % 3)
        for c in range(3): self.grid.setColumnStretch(c, 1)


class GameBar(QWidget):
    """In a game the island shrinks into a slim strip fused to the top edge of the screen (like a Mac menu-bar notch).
    Left: FPS · CPU · GPU · session time. Right: tiny 2-second pings (Discord, WhatsApp, Claude, downloads).
    Fully click-through and never takes focus, so it can't get in the way of the game."""
    W, H = 460, 24
    def __init__(self, isl):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground); self.setAttribute(Qt.WA_ShowWithoutActivating); self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.isl = isl; self.stats = {}; self.ping = None; self.ping_t = 0.0; self.running = False; self.procs = []; self.t0 = time.time(); self.pid = None
        self.rec = {}                              # this game session: every FPS reading, CPU peak, GPU temperature peak (for the recap card)
        self.tm = QTimer(self); self.tm.timeout.connect(self._tick)
        self.slide = QPropertyAnimation(self, b'pos', self); self.slide.setDuration(280); self.slide.setEasingCurve(QEasingCurve.OutCubic)
        self.cur_w = None
    PING_S = 5.0                                   # a ping stays 5 s, then the strip tucks back in
    def _seg_w(self, val, lab):
        fv = QFontMetrics(QFont('Segoe UI', 8, QFont.Bold)); fl = QFontMetrics(QFont('Segoe UI', 7, QFont.DemiBold))
        return fv.horizontalAdvance(val) + 3 + fl.horizontalAdvance(lab) + 3 + 9
    def _texts(self):
        st = self.stats; fps = st.get('fps'); el = int(time.time() - self.t0)
        return [(str(fps) if fps else '—', 'FPS'), (f"{st['cpu']}%" if 'cpu' in st else '—', 'CPU'),
                (f"{st['gpu']}%" if 'gpu' in st else '—', 'GPU'), (f'{el // 3600}:{el % 3600 // 60:02d}' if el >= 3600 else f'{el // 60}m', '')]
    def _stats_w(self, texts):
        return 7 + 12 + sum(self._seg_w(v, l) for v, l in texts) - 9 + 12 + 7
    def _base_w(self):
        """Fixed width: fits the widest the stats ever get (999 FPS, 100% CPU/GPU, 9:59), so it never stretches."""
        if not hasattr(self, '_bw'): self._bw = float(self._stats_w([('999', 'FPS'), ('100%', 'CPU'), ('100%', 'GPU'), ('59m', '')]))
        return self._bw
    PING_IN, PING_OUT = 0.2, 0.25                  # quick snap open, message fades in after; fades out, then snaps closed
    def _target_w(self):
        w = self._base_w()
        if self.ping and time.time() - self.ping_t < self.PING_S - self.PING_OUT:
            fm = QFontMetrics(QFont('Segoe UI', 8, QFont.DemiBold)); gm = QFontMetrics(QFont('Segoe UI Symbol', 8, QFont.Bold))
            if self.ping[3]:
                nm = QFontMetrics(QFont('Segoe UI', 8, QFont.Bold))
                w += 14 + min(110, nm.horizontalAdvance(self.ping[3])) + fm.horizontalAdvance('  ·  ') + min(220, fm.horizontalAdvance(self.ping[1]))
            else: w += 14 + gm.horizontalAdvance(self.ping[0]) + 6 + min(220, fm.horizontalAdvance(self.ping[1]))
        return float(w)
    def _fit(self, snap=False):
        t = self._target_w(); g = self._g()
        if getattr(self, '_goal', None) == t and not snap: return
        self._goal = t
        if not hasattr(self, 'wan'):
            self.wan = QVariantAnimation(self); self.wan.setEasingCurve(QEasingCurve.OutCubic)
            def setw(v):
                w = int(round(float(v))); gg = self._g(); self.setGeometry(gg.x() + (gg.width() - w) // 2, self.y(), w, self.H)
            self.wan.valueChanged.connect(setw)
        self.wan.stop()
        if snap: self.setGeometry(g.x() + (g.width() - int(t)) // 2, self.y(), int(t), self.H); return
        self.wan.setDuration(int(self.PING_IN * 1000)); self.wan.setStartValue(float(self.width())); self.wan.setEndValue(t); self.wan.start()
    def _g(self):
        sc = getattr(self, 'scr', None)
        return (sc if sc in QGuiApplication.screens() else QGuiApplication.primaryScreen()).geometry()
    def start(self, game):
        name, pid = game; sc = getattr(self.isl, '_fs_scr', None)     # the screen the game is on (None = main screen)
        if self.isVisible() and self.pid == pid and sc is getattr(self, 'scr', None): return
        self.stop(); self.pid = pid; self.scr = sc; self.t0 = self.isl.game_start or time.time(); self.stats = {}
        if self.rec.get('pid') != pid: self.rec = {'pid': pid, 'name': name, 'fps': [], 'cpu': 0, 'gtemp': 0}
        g = self._g(); bw = int(self._base_w()); self._goal = float(bw); x = g.x() + (g.width() - bw) // 2
        self.setGeometry(x, g.y() - self.H, bw, self.H); self.show()
        try:
            hwnd = int(self.winId()); ex = u32.GetWindowLongW(hwnd, -20); u32.SetWindowLongW(hwnd, -20, ex | 0x20 | 0x80000 | 0x08000000)   # click-through, no-activate
        except Exception: pass
        self.slide.stop(); self.slide.setStartValue(QPoint(x, g.y() - self.H)); self.slide.setEndValue(QPoint(x, g.y())); self.slide.start()
        self.running = True; threading.Thread(target=self._sample, args=(pid,), daemon=True).start(); self.tm.start(100)
    def stop(self):
        self.running = False; self.tm.stop(); self.hide(); self.pid = None
        for pr in self.procs:
            try: pr.kill()
            except Exception: pass
        self.procs = []
    def show_ping(self, glyph, text, color=None, name=None):
        """name given: 'Name · message' (name in their colour). Otherwise a coloured glyph + text."""
        self.ping = (glyph, text, QColor(color) if color is not None else QColor(255, 255, 255), name); self.ping_t = time.time(); self.update()
        try:
            with open(os.path.join(APPDIR, 'strip_log.txt'), 'a', encoding='utf-8') as f: f.write(time.strftime('%H:%M:%S ') + f'{name or glyph} | {text}' + chr(10))
        except Exception: pass
    def _tick(self):
        try: u32.SetWindowPos(int(self.winId()), -1, 0, 0, 0, 0, 0x0013)      # stay above the game
        except Exception: pass
        if self.slide.state() != QPropertyAnimation.Running: self._fit()
        self.update()
    def _sample(self, pid):
        import psutil, collections
        frames = collections.deque(maxlen=400)
        def fps_reader():                         # AMD's PresentMon (already on this PC): frame times of the game, no admin needed
            pm = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'presentmon', 'PresentMon-2.6.0-x64.exe')   # Intel's official 2.6
            if not os.path.exists(pm): return
            while self.running and self.pid == pid:      # if it gets closed (Free up, an AMD update...), start it again
                try:
                    # capture every app and keep this game's rows by process ID: games running as admin (Rocket League via
                    # Epic / anti-cheat) can't be targeted by name or ID without admin, but their frames still show up here
                    pr = subprocess.Popen([pm, '--process_id', str(pid), '--output_stdout', '--no_console_stats', '--v1_metrics', '--no_track_display', '--no_track_gpu',
                                           '--no_track_input', '--session_name', 'HoloIslandFPS', '--stop_existing_session'],
                                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, creationflags=0x08000000)
                except Exception: return
                self.procs.append(pr); col = pcol = None; want = str(pid)
                for line in pr.stdout:
                    if not self.running: break
                    parts = line.strip().split(',')
                    if col is None:
                        if 'msBetweenPresents' in parts: col = parts.index('msBetweenPresents'); pcol = parts.index('ProcessID') if 'ProcessID' in parts else None
                        continue
                    try:
                        if pcol is not None and parts[pcol] != want: continue
                        frames.append((time.time(), float(parts[col])))
                    except Exception: pass
                try: pr.kill()
                except Exception: pass
                if not self.running or self.pid != pid: break
                try:
                    import psutil
                    if not psutil.pid_exists(pid): break
                except Exception: pass
                time.sleep(2)
        def gpu_reader():                         # NVIDIA's own tool, streaming once a second
            try:
                pr = subprocess.Popen([r'C:\Windows\System32\nvidia-smi.exe', '--query-gpu=utilization.gpu,temperature.gpu', '--format=csv,noheader,nounits', '-lms', '1000'],
                                      stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, creationflags=0x08000000)
            except Exception: return
            self.procs.append(pr)
            for line in pr.stdout:
                if not self.running: break
                try:
                    u, tc = [int(x) for x in line.strip().split(',')[:2]]
                    self.stats['gpu'] = u; self.rec['gtemp'] = max(self.rec.get('gtemp', 0), tc)
                except Exception: pass
        # main FPS source: Windows' own graphics-driver events (works for Rocket League too, which PresentMon can't see)
        try:
            if getattr(GameBar, '_etw', None) is None or not GameBar._etw.ok:
                import etw_fps; GameBar._etw = etw_fps.EtwFps(); GameBar._etw.start()
        except Exception: GameBar._etw = None
        threading.Thread(target=fps_reader, daemon=True).start(); threading.Thread(target=gpu_reader, daemon=True).start()
        psutil.cpu_percent(None)
        while self.running:
            time.sleep(1.0)
            self.stats['cpu'] = round(psutil.cpu_percent(None))
            now = time.time(); recent = [ms for tt, ms in list(frames) if now - tt < 1.5 and ms > 0]
            et = getattr(GameBar, '_etw', None); ev = et.get(pid) if et is not None and et.ok else None
            self.stats['fps'] = ev or (round(1000.0 / (sum(recent) / len(recent))) if recent else None)
            if self.stats['fps'] is None:                  # admin games: the FPS helper (admin startup task) writes fps.json
                try:
                    fj = json.load(open(os.path.join(APPDIR, 'fps.json')))
                    if now - fj.get('t', 0) < 3: self.stats['fps'] = fj.get('fps', {}).get(str(pid))
                except Exception: pass
            if self.rec.get('pid') == pid:
                self.rec['cpu'] = max(self.rec.get('cpu', 0), self.stats['cpu'])
                if self.stats['fps'] and len(self.rec['fps']) < 30000: self.rec['fps'].append(self.stats['fps'])
    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.TextAntialiasing)
        W, H = float(self.width()), float(self.height()); ear, rad = 7.0, 10.0
        path = QPainterPath(); path.moveTo(0, 0)                       # notch: flat top fused to the screen edge, flared ears, round bottom
        path.quadTo(ear, 0, ear, ear); path.lineTo(ear, H - rad); path.quadTo(ear, H, ear + rad, H)
        path.lineTo(W - ear - rad, H); path.quadTo(W - ear, H, W - ear, H - rad); path.lineTo(W - ear, ear); path.quadTo(W - ear, 0, W, 0); path.closeSubpath()
        p.fillPath(path, QColor(0, 0, 0, 242))
        p.setPen(QPen(QColor(255, 255, 255, 26), 1)); p.drawLine(QPointF(ear + rad, H - 0.5), QPointF(W - ear - rad, H - 0.5))
        st = self.stats; x = ear + 12 + max(0.0, (self._base_w() - self._stats_w(self._texts())) / 2); mid = H / 2 + 0.5
        def seg(val, lab, val_first, col=QColor(255, 255, 255)):
            nonlocal x
            fv = QFont('Segoe UI', 8, QFont.Bold); fl = QFont('Segoe UI', 7, QFont.DemiBold)
            parts = [(val, fv, col), (lab, fl, QColor(245, 245, 247, 130))] if val_first else [(lab, fl, QColor(245, 245, 247, 130)), (val, fv, col)]
            for txt, f, c in parts:
                p.setFont(f); p.setPen(c); w = p.fontMetrics().horizontalAdvance(txt)
                p.drawText(QRectF(x, 0, w + 2, H), Qt.AlignLeft | Qt.AlignVCenter, txt); x += w + 3
            x += 9
        fps = st.get('fps')
        fcol = QColor(110, 230, 150) if (fps or 0) >= 100 else QColor(255, 210, 110) if (fps or 0) >= 50 else QColor(255, 120, 120) if fps else QColor(255, 255, 255, 120)
        seg(str(fps) if fps else '—', 'FPS', True, fcol)
        seg(f"{st['cpu']}%" if 'cpu' in st else '—', 'CPU', False)
        seg(f"{st['gpu']}%" if 'gpu' in st else '—', 'GPU', False)
        el = int(time.time() - self.t0); seg(f'{el // 3600}:{el % 3600 // 60:02d}' if el >= 3600 else f'{el // 60}m', '', True, QColor(245, 245, 247, 200))
        if self.ping:                                                  # right: the strip grows out for a ping (5 s), then tucks back in
            age = time.time() - self.ping_t; L = self.PING_S
            if age > L: self.ping = None
            else:
                a = max(0.0, min(1.0, (age - self.PING_IN) / 0.12)) * max(0.0, min(1.0, (L - self.PING_OUT - age) / 0.2))
                glyph, text, col, name = self.ping; right = W - ear - 12; left = self._base_w() - 12
                p.setClipRect(QRectF(left, 0, max(0.0, right - left + 12), H))   # revealed as the strip widens, never over the stats
                p.setOpacity(a); p.setFont(QFont('Segoe UI', 8, QFont.DemiBold)); fm = p.fontMetrics()
                txt = fm.elidedText(text, Qt.ElideRight, 220); tw = fm.horizontalAdvance(txt)
                p.setPen(QColor(245, 245, 247)); p.drawText(QRectF(right - tw, 0, tw + 2, H), Qt.AlignLeft | Qt.AlignVCenter, txt)
                if name:                                                  # Name · message
                    dot = '  ·  '; dw = fm.horizontalAdvance(dot); p.setPen(QColor(245, 245, 247, 120))
                    p.drawText(QRectF(right - tw - dw, 0, dw + 2, H), Qt.AlignLeft | Qt.AlignVCenter, dot)
                    p.setFont(QFont('Segoe UI', 8, QFont.Bold)); nfm = p.fontMetrics(); nt = nfm.elidedText(name, Qt.ElideRight, 110); nw = nfm.horizontalAdvance(nt)
                    p.setPen(col); p.drawText(QRectF(right - tw - dw - nw, 0, nw + 2, H), Qt.AlignLeft | Qt.AlignVCenter, nt)
                else:
                    p.setPen(col); p.setFont(QFont('Segoe UI Symbol', 8, QFont.Bold)); gw = p.fontMetrics().horizontalAdvance(glyph)
                    p.drawText(QRectF(right - tw - gw - 6, 0, gw + 2, mid * 2), Qt.AlignLeft | Qt.AlignVCenter, glyph)
                p.setOpacity(1.0)


class PillMirror(QWidget):
    """A copy of the island's pill on your other screen. It only redraws when the island itself redraws, at most
    10 times a second, and stops completely when there's one screen or a game is on. Click it to bring the island over."""
    def __init__(self, isl):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground); self.setAttribute(Qt.WA_ShowWithoutActivating); self.setCursor(Qt.PointingHandCursor)
        self.isl = isl; self.dirty = True; self.scr = None; self._busy = False; self.n = 0
        isl.installEventFilter(self)
        self.tm = QTimer(self); self.tm.timeout.connect(self._step); self.tm.start(100)
    def eventFilter(self, o, e):
        if e.type() == QEvent.Paint and not self._busy: self.dirty = True
        return False
    def _target(self):
        isl = self.isl; scrs = QGuiApplication.screens()
        if len(scrs) < 2 or not CFG.get('mirror', True) or isl.hidden_for_fs or not isl.isVisible(): return None
        home = isl._scr(); others = [x for x in scrs if x is not home]
        return others[0] if others else None
    def _step(self):
        sc = self._target()
        if sc is None:
            if self.isVisible(): self.hide()
            return
        self.scr = sc
        if self.isl.expanded and self.isVisible(): return            # island opened on the other screen: keep showing the pill
        w, h = self.isl.width(), self.isl.height(); g = sc.geometry(); off = int(CFG.get('top_offset', 26))
        y = g.y() + g.height() - h - off if self.isl.bottom else g.y() + off
        r = QRect(g.x() + (g.width() - w) // 2, y, w, h)
        if r != self.geometry() or (self.windowHandle() and self.windowHandle().screen() is not sc):
            if self.windowHandle() and self.windowHandle().screen() is not sc: self.windowHandle().setScreen(sc)
            self.setGeometry(r); self.dirty = True
        if not self.isVisible(): self.show(); self.dirty = True
        self.n += 1
        if self.n % 10 == 0:
            try: u32.SetWindowPos(int(self.winId()), -1, 0, 0, 0, 0, 0x0013)    # stay on top
            except Exception: pass
        if self.dirty: self.dirty = False; self.update()
    def paintEvent(self, e):
        p = QPainter(self); p.setCompositionMode(QPainter.CompositionMode_Source); p.fillRect(self.rect(), Qt.transparent)
        p.setCompositionMode(QPainter.CompositionMode_SourceOver); self._busy = True
        try: self.isl.render(p, QPoint(0, 0), QRegion(0, 0, self.width(), self.height()), QWidget.RenderFlag.DrawChildren)
        finally: self._busy = False
    def mousePressEvent(self, e):                                     # bring the real island to this screen
        if self.scr is None: return
        self.isl.home_scr = self.scr; self.hide(); self.isl._place(); self.isl.set_expanded(True)


class PressBounce(QObject):
    """iOS-style 'haptic' feel: every button squishes a touch when pressed and springs back when let go."""
    def __init__(self):
        super().__init__(); self.base = {}
    def eventFilter(self, o, e):
        t = e.type()
        if t in (QEvent.MouseButtonPress, QEvent.MouseButtonRelease) and isinstance(o, QPushButton):
            try:
                if e.button() == Qt.LeftButton: self._bounce(o, t == QEvent.MouseButtonPress)
            except Exception: pass
        return False
    def _bounce(self, b, down):
        if down:
            g0 = self.base.get(id(b)) or b.geometry(); self.base[id(b)] = g0
            dx = max(1, round(g0.width() * 0.045)); dy = max(1, round(g0.height() * 0.07))
            self._anim(b, g0.adjusted(dx, dy, -dx, -dy), 90, QEasingCurve(QEasingCurve.OutCubic))
        else:
            g0 = self.base.pop(id(b), None)
            if g0 is None: return
            c = QEasingCurve(QEasingCurve.OutBack); c.setOvershoot(3.2); self._anim(b, g0, 420, c)
    def _anim(self, b, end, ms, curve):
        old = getattr(b, '_bounce_an', None)
        if old is not None: old.stop()
        an = QPropertyAnimation(b, b'geometry', b); an.setDuration(ms); an.setEasingCurve(curve)
        an.setStartValue(b.geometry()); an.setEndValue(end); an.start(); b._bounce_an = an


class StatCard(QWidget):
    """A slick card that drops in just under the island for a few seconds: a title and up to 4 big numbers.
    Used for the game recap and the nightly summary. Click it to dismiss."""
    W, H = 404, 132
    def __init__(self, isl):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground); self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.isl = isl; self.data = None; self.k = 0.0; self.t0 = 0.0; self.ms = 6000; self.x0 = self.y0 = 0
        self.setFixedSize(self.W, self.H); self.setCursor(Qt.PointingHandCursor)
        self.hide_t = QTimer(self, singleShot=True); self.hide_t.timeout.connect(self.dismiss)
        self.tick = QTimer(self); self.tick.timeout.connect(self.update)
        self.an = QVariantAnimation(self); self.an.valueChanged.connect(self._step); self.an.finished.connect(self._done)
    def show_card(self, icon, title, sub, tiles, accent, ms=6000, pix=None):
        self.data = (icon, title, sub, [t for t in tiles if t][:4], QColor(accent), pix); self.ms = ms; self.t0 = time.time()
        g = self.isl._scr().geometry(); r = self.isl.geometry()
        self.x0 = g.x() + (g.width() - self.W) // 2
        self.y0 = (r.top() - 10 - self.H) if self.isl.bottom else (r.bottom() + 10)
        self.setWindowOpacity(0.0); self.move(self.x0, self.y0 - 16); self.show(); self.raise_()
        self.an.stop(); self.an.setDuration(460); self.an.setEasingCurve(QEasingCurve.OutBack)
        self.an.setStartValue(0.0); self.an.setEndValue(1.0); self.an.start()
        self.hide_t.start(ms); self.tick.start(40)
    def _step(self, v):
        self.k = float(v); self.setWindowOpacity(max(0.0, min(1.0, self.k)))
        self.move(self.x0, int(self.y0 - 16 * (1 - self.k)))
    def _done(self):
        if self.an.endValue() == 0.0: self.tick.stop(); self.hide()
    def dismiss(self):
        if not self.isVisible(): return
        self.hide_t.stop(); self.an.stop(); self.an.setDuration(240); self.an.setEasingCurve(QEasingCurve.InCubic)
        self.an.setStartValue(self.k); self.an.setEndValue(0.0); self.an.start()
    def mousePressEvent(self, e): self.dismiss()
    def paintEvent(self, e):
        if not self.data: return
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.TextAntialiasing)
        W, H = float(self.width()), float(self.height()); r = QRectF(1, 1, W - 2, H - 2)
        path = QPainterPath(); path.addRoundedRect(r, 24, 24); p.fillPath(path, QColor(0, 0, 0, 246))
        p.setPen(QPen(QColor(255, 255, 255, 30), 1)); p.setBrush(Qt.NoBrush); p.drawPath(path)
        paint_stat(p, path, W, H, self.data, self.t0, self.ms)


def paint_stat(p, path, W, H, data, t0, ms, k=1.0):
    """The recap / summary card's content: accent tint, header, up to 4 number tiles, a shrinking time line.
    k = how far in it is (0..1): the content fades and settles in as the island grows into the card."""
    if True:
        icon, title, sub, tiles, acc, pix = data
        p.save(); p.setOpacity(max(0.0, min(1.0, k)))
        tint = QLinearGradient(0, 0, 0, H); ta = QColor(acc); ta.setAlpha(58); tint.setColorAt(0, ta); tb = QColor(acc); tb.setAlpha(0); tint.setColorAt(0.75, tb)
        p.fillPath(path, tint)
        p.translate(0, 6 * (1 - k))
        # header: icon, title, subtitle
        x = 18.0
        if pix is not None and not pix.isNull():
            p.drawPixmap(int(x), 13, rounded(pix, 26, 8)); x += 34
        else:
            p.setFont(QFont('Segoe UI Emoji', 13)); p.setPen(QColor(255, 255, 255)); p.drawText(QRectF(x, 10, 28, 30), Qt.AlignCenter, icon); x += 32
        p.setFont(QFont('Segoe UI', 11, QFont.Bold)); p.setPen(QColor(255, 255, 255)); fm = p.fontMetrics()
        t = fm.elidedText(title, Qt.ElideRight, 190); tw = fm.horizontalAdvance(t)
        p.drawText(QRectF(x, 10, tw + 4, 30), Qt.AlignLeft | Qt.AlignVCenter, t)
        if sub:
            p.setFont(QFont('Segoe UI', 9, QFont.DemiBold)); p.setPen(QColor(245, 245, 247, 150)); fm = p.fontMetrics()
            st = fm.elidedText(sub, Qt.ElideRight, int(W - x - tw - 30))
            p.drawText(QRectF(x + tw + 10, 10, W - x - tw - 28, 30), Qt.AlignRight | Qt.AlignVCenter, st)
        # tiles: big number + small label
        n = max(1, len(tiles)); gap = 8.0; tx0 = 14.0; tw_ = (W - 2 * tx0 - gap * (n - 1)) / n; ty = 48.0; th = H - ty - 16
        for i, (lab, val) in enumerate(tiles):
            tr = QRectF(tx0 + i * (tw_ + gap), ty, tw_, th)
            tp = QPainterPath(); tp.addRoundedRect(tr, 14, 14); p.fillPath(tp, QColor(255, 255, 255, 16))
            p.setFont(QFont('Segoe UI Variable Display', 17 if n < 4 else 14, QFont.Bold)); p.setPen(QColor(acc).lighter(135) if i == 0 else QColor(255, 255, 255))
            fm = p.fontMetrics(); v = fm.elidedText(str(val), Qt.ElideRight, int(tw_ - 10))
            p.drawText(QRectF(tr.x(), tr.y() + 6, tr.width(), tr.height() * 0.6), Qt.AlignHCenter | Qt.AlignBottom, v)
            p.setFont(QFont('Segoe UI', 8, QFont.DemiBold)); p.setPen(QColor(245, 245, 247, 140)); fm = p.fontMetrics()
            p.drawText(QRectF(tr.x(), tr.y() + tr.height() * 0.62, tr.width(), tr.height() * 0.36), Qt.AlignHCenter | Qt.AlignTop, fm.elidedText(lab, Qt.ElideRight, int(tw_ - 8)))
        # time left: a thin accent line that shrinks along the bottom
        left = max(0.0, 1 - (time.time() - t0) * 1000 / max(1, ms)); lw = (W - 60) * left
        if lw > 1:
            p.setPen(QPen(acc, 2.4, Qt.SolidLine, Qt.RoundCap)); p.drawLine(QPointF(W / 2 - lw / 2, H - 7), QPointF(W / 2 + lw / 2, H - 7))
        p.restore()


class IslandCard:
    """self.card: the recap / summary now lives inside the island (the pill grows into the card, then shrinks back)."""
    def __init__(self, isl): self.isl = isl
    def show_card(self, icon, title, sub, tiles, accent, ms=6000, pix=None): self.isl.show_recap(icon, title, sub, tiles, accent, ms, pix)
    def dismiss(self): self.isl.end_recap()


class FxLayer(QWidget):
    """Click-through overlay around the island where particle bursts fly. Only runs while sparks are alive."""
    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground); self.setAttribute(Qt.WA_ShowWithoutActivating); self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.parts = []; self.tm = QTimer(self); self.tm.timeout.connect(self._step)
    def burst(self, island_rect: QRect, colors, n=46):
        import random
        pad = 170; self.setGeometry(island_rect.adjusted(-pad, -20, pad, pad + 60)); self.show()
        hwnd = int(self.winId()); ex = u32.GetWindowLongW(hwnd, -20); u32.SetWindowLongW(hwnd, -20, ex | 0x20 | 0x80000)   # truly click-through
        o = island_rect.topLeft() - self.geometry().topLeft()
        for _ in range(n):
            x = o.x() + random.uniform(0.1, 0.9) * island_rect.width(); y = o.y() + island_rect.height() * random.uniform(0.55, 1.0)
            ang = random.uniform(math.radians(15), math.radians(165)); sp = random.uniform(2.2, 6.5)
            self.parts.append([x, y, math.cos(ang) * sp * random.choice((-1, 1)), math.sin(ang) * sp, random.uniform(2, 4.2), 1.0, random.choice(colors)])
        if not self.tm.isActive(): self.tm.start(16)
    def _step(self):
        for p in self.parts: p[0] += p[2]; p[1] += p[3]; p[3] += 0.16; p[2] *= 0.985; p[5] -= 0.018
        self.parts = [p for p in self.parts if p[5] > 0]
        if not self.parts: self.tm.stop(); self.hide()
        self.update()
    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        for x, y, vx, vy, s, life, c in self.parts:
            col = QColor(c); col.setAlpha(int(255 * life)); g = QRadialGradient(QPointF(x, y), s * 2.6)
            g.setColorAt(0, col); col2 = QColor(c); col2.setAlpha(0); g.setColorAt(1, col2)
            p.setPen(Qt.NoPen); p.setBrush(g); p.drawEllipse(QPointF(x, y), s * 2.6, s * 2.6)
            p.setBrush(QColor(255, 255, 255, int(220 * life))); p.drawEllipse(QPointF(x, y), s * 0.45, s * 0.45)

class ThemeSwatch(QPushButton):
    """A mini preview of the island in a theme: its glow, tab highlight and name."""
    def __init__(self, name, colors, selected):
        super().__init__(); self.name = name; self.c = colors; self.sel = selected; self.hov = False
        self.setFixedSize(134, 54); self.setCursor(Qt.PointingHandCursor); self.setToolTip(f'{name} theme')
    def enterEvent(self, e): self.hov = True; self.update()
    def leaveEvent(self, e): self.hov = False; self.update()
    def paintEvent(self, e):
        aura, navc, ink, bg = self.c
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        path = QPainterPath(); path.addRoundedRect(r, 14, 14); p.fillPath(path, QColor(bg).lighter(160) if bg.lightness() > 0 else QColor(8, 8, 10))
        a = QColor(aura); a.setAlpha(120 if self.hov or self.sel else 80)
        g = QRadialGradient(QPointF(r.center().x(), r.top()), r.width() * 0.7); g.setColorAt(0, a); g.setColorAt(1, QColor(0, 0, 0, 0)); p.fillPath(path, g)
        pill = QRectF(r.left() + 10, r.top() + 10, 46, 16)
        if len(navc) > 1:
            fill = QLinearGradient(pill.left(), 0, pill.right(), 0)
            for n, c in enumerate(navc): fill.setColorAt(n / (len(navc) - 1), c)
            p.setBrush(fill)
        else: p.setBrush(navc[0])
        p.setPen(Qt.NoPen); p.drawRoundedRect(pill, 8, 8)
        p.setBrush(ink); p.drawEllipse(QPointF(pill.left() + 9, pill.center().y()), 3, 3)
        for k in range(3):   # the other "tabs"
            p.setBrush(QColor(255, 255, 255, 120)); p.drawEllipse(QPointF(pill.right() + 12 + k * 12, pill.center().y()), 2.2, 2.2)
        p.setPen(QColor(255, 255, 255)); p.setFont(QFont('Segoe UI Variable Text', 9, QFont.DemiBold))
        p.drawText(r.adjusted(10, 0, -8, -7), Qt.AlignLeft | Qt.AlignBottom, self.name)
        if self.sel:
            p.setFont(QFont(ICONF, 9)); p.drawText(r.adjusted(0, 0, -9, -8), Qt.AlignRight | Qt.AlignBottom, '')
        p.setBrush(Qt.NoBrush); p.setPen(QPen(QColor(255, 255, 255, 230 if self.sel else 150 if self.hov else 35), 2 if self.sel else 1)); p.drawPath(path)

def card():
    f = QFrame(); f.setObjectName('card'); return f

class NavBar(QWidget):
    """Icon-only tabs with a white highlight that slides (and stretches like liquid) to the tab you pick."""
    picked = Signal(int)
    SLOT, GAP = 38, 4

    def __init__(self, items):
        super().__init__(); self.items = items; self.cur = 0; self.hov = -1
        self.setFixedSize(len(items) * (self.SLOT + self.GAP), 30); self.setMouseTracking(True); self.setCursor(Qt.PointingHandCursor)
        self.L = 0.0; self.R = float(self.SLOT); self.glyph_font = QFont(ICONF, 11); self.theme_fn = None
        self.aL = QVariantAnimation(self); self.aR = QVariantAnimation(self)
        self.aL.valueChanged.connect(lambda v: (setattr(self, 'L', v), self.update())); self.aR.valueChanged.connect(lambda v: (setattr(self, 'R', v), self.update()))
        self.tips = [t for _, _, t in items]

    def slot_of(self, stack_index): return next((k for k, (i, _, _) in enumerate(self.items) if i == stack_index), 0)

    def select(self, stack_index, animate=True):
        k = self.slot_of(stack_index); x = k * (self.SLOT + self.GAP)
        moving_right = k > self.cur; self.cur = k
        if not animate: self.L, self.R = float(x), float(x + self.SLOT); self.update(); return
        lead, trail = (self.aR, self.aL) if moving_right else (self.aL, self.aR)
        for an, end, ms, curve in ((lead, x + (self.SLOT if lead is self.aR else 0), 230, QEasingCurve.OutCubic),
                                   (trail, x + (self.SLOT if trail is self.aR else 0), 460, QEasingCurve.OutBack)):
            an.stop(); an.setStartValue(self.R if an is self.aR else self.L); an.setEndValue(float(end)); an.setDuration(ms); an.setEasingCurve(curve); an.start()

    def mouseMoveEvent(self, e):
        k = int(e.position().x() // (self.SLOT + self.GAP))
        if k != self.hov: self.hov = k if 0 <= k < len(self.items) else -1; self.setToolTip(self.tips[self.hov] if self.hov >= 0 else ''); self.update()
    def leaveEvent(self, e): self.hov = -1; self.update()
    def mousePressEvent(self, e):
        k = int(e.position().x() // (self.SLOT + self.GAP))
        if 0 <= k < len(self.items): self.picked.emit(self.items[k][0])

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); h = self.height()
        if 0 <= self.hov != self.cur:
            x = self.hov * (self.SLOT + self.GAP); p.setPen(Qt.NoPen); p.setBrush(QColor(255, 255, 255, 26)); p.drawRoundedRect(QRectF(x, 0, self.SLOT, h), h / 2, h / 2)
        _, navc, ink, _ = self.theme_fn() if self.theme_fn else (None, [QColor(255, 255, 255)], QColor(0, 0, 0), None)
        gcol = QColor(navc[0]); gcol.setAlpha(90)
        glow = QRadialGradient(QPointF((self.L + self.R) / 2, h / 2), (self.R - self.L) * 0.9); glow.setColorAt(0, gcol); glow.setColorAt(1, QColor(0, 0, 0, 0))
        p.setPen(Qt.NoPen); p.setBrush(glow); p.drawRoundedRect(QRectF(self.L - 8, -6, self.R - self.L + 16, h + 12), h, h)
        if len(navc) > 1:
            fill = QLinearGradient(self.L, 0, self.R, h)
            for n, c in enumerate(navc): fill.setColorAt(n / (len(navc) - 1), c)
            p.setBrush(fill)
        else: p.setBrush(navc[0])
        p.drawRoundedRect(QRectF(self.L, 0, self.R - self.L, h), h / 2, h / 2)
        p.setFont(self.glyph_font)
        for k, (_, glyph, _) in enumerate(self.items):
            x = k * (self.SLOT + self.GAP); cx = x + self.SLOT / 2
            inside = self.L - 2 <= cx <= self.R + 2
            p.setPen(ink if inside else QColor(255, 255, 255, 255 if k == self.hov else 190))
            p.drawText(QRectF(x, 0, self.SLOT, h), Qt.AlignCenter, glyph)

# ============================================================== the island
class Island(QWidget):
    weather_ready = Signal(str)
    appx_ready = Signal()
    game_stats_ready = Signal(str)
    ui = Signal(object)              # run a function on the GUI thread (from background threads)
    brain_done = Signal(str)
    key_checked = Signal(bool)
    announce = Signal(str)
    brain_relay = Signal(str)
    H = 32                       # ledge height
    PANEL = QSize(480, 238)

    def __init__(self, worker):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground); self.setAttribute(Qt.WA_ShowWithoutActivating); self.setAcceptDrops(True)
        self.setStyleSheet(STYLE)
        self.w = worker; self.expanded = False; self.music = {"has": False}; self.call = None; self.toast = None; self.hover = 0.0
        self.clips = []; self._self_clip = False; self.walls_built = False; self.hidden_for_fs = False; self.glow = 0.0
        self.timer_end = None; self.timer_total = 0; self.sw_start = None; self.sw_acc = 0.0
        self.shelf = self._load_json('shelf.json', []); self._load_clips()
        self.last_vol = None; self.last_caps = bool(u32.GetKeyState(0x14) & 1); self.last_ac = battery()[1]; self.art = QPixmap()
        self.art_color = None; self.bottom = CFG.get('dock', 'top') == 'bottom'; self.theme_name = CFG.get('theme', 'Midnight')
        self.game = None; self.game_start = 0; self.rgb = QColor(120, 100, 255); self.rgb_target = QColor(self.rgb); self.border_ang = 0.0; self.shine = -1.0; self.charge = -1.0
        self.recap = None; self._recap_out = None
        self.msg = None; self.reply_box = None; self._self_clip_n = 0; self.nova_listening = False; self.nova_thinking = False; self.confirm = None
        self.msg_timer = QTimer(self, singleShot=True); self.msg_timer.timeout.connect(self._end_msg)
        QTimer.singleShot(9000, lambda: (self._icon_cache.clear(), self._render_favs()))   # pick up freshly extracted sharp icons

        self.anim = QPropertyAnimation(self, b'geometry', self); self.anim.finished.connect(self._anim_done)
        self.hover_anim = QVariantAnimation(self); self.hover_anim.setDuration(180); self.hover_anim.valueChanged.connect(self._hover_v)

        self._build_pill(); self._build_panel()
        self.setGeometry(self.pill_rect()); self._layout_children()

        self.open_timer = QTimer(self, singleShot=True); self.open_timer.timeout.connect(lambda: self.set_expanded(True))
        self.close_timer = QTimer(self, singleShot=True); self.close_timer.timeout.connect(lambda: self.set_expanded(False))
        self.toast_timer = QTimer(self, singleShot=True); self.toast_timer.timeout.connect(self._end_toast)
        t = QTimer(self); t.timeout.connect(self._tick); t.start(1000)
        f = QTimer(self); f.timeout.connect(self._fast); f.start(250)
        self.g_timer = QTimer(self); self.g_timer.timeout.connect(self._glow); self.g_timer.start(40)
        self.border_ang = 0.0; self.shine = -1.0; self.charge = -1.0; self.tick_n = 0
        self.card = IslandCard(self); self.recap = None; self._recap_out = None
        self.recap_timer = QTimer(self, singleShot=True); self.recap_timer.timeout.connect(self.end_recap)
        mt = QTimer(self); mt.timeout.connect(self._minute); mt.start(60000); self._minute_t = mt
        self.rgb = QColor(120, 100, 255); self.rgb_target = QColor(self.rgb); self._rgb_mtime = 0
        self.game = None; self.game_start = 0; self.gstats = ''; self.fx = FxLayer(); self.gamebar = GameBar(self); self.setMouseTracking(True)

        self.shine_anim = QVariantAnimation(self); self.shine_anim.setDuration(750); self.shine_anim.setEasingCurve(QEasingCurve.InOutCubic)
        self.shine_anim.valueChanged.connect(lambda v: (setattr(self, 'shine', v), self.update())); self.shine_anim.finished.connect(lambda: setattr(self, 'shine', -1.0))
        self.charge_anim = QVariantAnimation(self); self.charge_anim.setDuration(1300); self.charge_anim.setEasingCurve(QEasingCurve.OutCubic)
        self.charge_anim.valueChanged.connect(lambda v: (setattr(self, 'charge', v), self.update())); self.charge_anim.finished.connect(lambda: setattr(self, 'charge', -1.0))
        q = QTimer(self); q.timeout.connect(self._keep_on_top); q.start(1000)
        rg = QTimer(self); rg.timeout.connect(self._ring_check); rg.start(500)
        threading.Thread(target=self._discord_call_watch, daemon=True).start()
        sc = QTimer(self); sc.timeout.connect(self._screens_check); sc.start(4000)
        wx = QTimer(self); wx.timeout.connect(self.fetch_weather); wx.start(20 * 60 * 1000)

        worker.media.connect(self.on_media); worker.ocr_done.connect(self.on_ocr); worker.location.connect(self.on_location)
        self.key_checked.connect(self._on_key_checked); self.announce.connect(self.on_announce); self.brain_relay.connect(self.on_brain_relay)
        worker.message.connect(self.on_message); self.game_stats_ready.connect(self.g_stats.setText)
        worker.icons_ready.connect(lambda: (self._icon_cache.clear(), self._render_favs(), self.stack.currentIndex() == 6 and self._render_apps()))
        self.weather_ready.connect(self.h_wx.setText)
        QApplication.clipboard().dataChanged.connect(self.on_clip)
        if CFG.get('lat') is None and not CFG.get('city'):
            fb = tz_fallback()
            if fb: CFG['lat'], CFG['lon'] = fb
            worker.submit(worker.locate())
        self.fetch_weather(); self._tick(); self.show()

    # ---------------------------------------------------------- geometry
    def pill_width(self):
        if self.nova_listening or self.nova_thinking: return 260
        if self.msg or self.confirm: return 400
        if self.recap: return StatCard.W
        f = self._focus()
        if f: return self.LIVE_W[f]
        if getattr(self, 'uploading', None): return 330
        if getattr(self, 'rendering', None): return 320
        if getattr(self, 'download', None): return 330
        if getattr(self, 'claude', None) and self.claude['state'] in ('needs', 'working'): return 300
        if self.toast: return 300
        if self.call: return 270
        if self.timer_end or self.sw_start: return 230
        if self.game: return 230
        if self.music.get('playing'): return 250
        at = CFG.get('post_at')
        if at and 0 < at - time.time() < 6 * 3600: return 200
        return 150

    # ---- several live things at once: swipe sideways on the pill (or scroll sideways) to flip between them
    LIVE_W = {'claude': 300, 'download': 330, 'countdown': 200, 'render': 320, 'upload': 330, 'call': 270, 'timer': 230, 'game': 230}
    def _live_keys(self):
        k = []; cs = getattr(self, 'claude', None)
        if cs and cs['state'] in ('needs', 'working'): k.append('claude')
        if getattr(self, 'download', None): k.append('download')
        at = CFG.get('post_at')
        if at and 0 < at - time.time() < 6 * 3600: k.append('countdown')
        if getattr(self, 'rendering', None): k.append('render')
        if getattr(self, 'uploading', None): k.append('upload')
        if self.call: k.append('call')
        if self.timer_end or self.sw_start: k.append('timer')
        if self.game: k.append('game')
        return k
    def _focus(self):
        f = getattr(self, 'live_focus', None)
        return f if f and f in self._live_keys() else None
    def _show(self, key):
        f = self._focus(); return f is None or f == key
    def cycle_live(self, step):
        ks = self._live_keys()
        if len(ks) < 2: return False
        cur = self._focus() or getattr(self, '_shown_key', None) or ks[0]
        i = ks.index(cur) if cur in ks else 0
        self.live_focus = ks[(i + step) % len(ks)]
        self.render_pill(); self.morph(); self._slide_from(self.p_row, 60 * step); return True

    def pill_height(self):
        if self.msg and getattr(self, 'replying', False): return 132      # grows a reply field under the message
        if self.msg and self._stack_peek(): return 86 + self._stack_peek()    # older messages peek out underneath
        return 86 if self.msg else 72 if self.confirm else StatCard.H if self.recap else self.H

    def _scr(self):
        """The screen the island lives on: your main screen (or the one you last clicked its copy on).
        While a game / fullscreen video fills one screen, the island moves to another screen."""
        scrs = QGuiApplication.screens(); home = getattr(self, 'home_scr', None); fs = getattr(self, '_fs_scr', None)
        if home not in scrs: home = QGuiApplication.primaryScreen()
        if fs is not None and len(scrs) > 1 and home is fs:
            others = [x for x in scrs if x is not fs]; p = QGuiApplication.primaryScreen()
            return p if p in others else others[0]
        return home
    def _place(self):
        self.anim.stop(); self.setGeometry(self.panel_rect() if self.expanded else self.pill_rect()); self._layout_children()
    def _edge_y(self, h):
        g = self._scr().geometry(); off = int(CFG.get('top_offset', 26))
        return g.y() + g.height() - h - off if self.bottom else g.y() + off

    def pill_rect(self):
        g = self._scr().geometry(); w = int(self.pill_width() * (1 + 0.05 * self.hover)); h = int(self.pill_height() + 3 * self.hover)
        return QRect(g.x() + (g.width() - w) // 2, self._edge_y(h), w, h)

    def panel_rect(self):
        g = self._scr().geometry(); s = self.PANEL
        return QRect(g.x() + (g.width() - s.width()) // 2, self._edge_y(s.height()), s.width(), s.height())

    def morph(self):
        """Smoothly resize the pill when what it's showing changes."""
        if self.expanded or self.anim.state() == QPropertyAnimation.Running and self.anim.endValue() == self.panel_rect(): return
        target = self.pill_rect()
        if target == self.geometry(): return
        self.anim.stop(); self.anim.setDuration(640 if CFG.get('motion', 'classic') == 'liquid' else 420); self.anim.setEasingCurve(self._ease(True))
        self.anim.setStartValue(self.geometry()); self.anim.setEndValue(target); self.anim.start()

    def play_sound(self, name):
        """Tiny soft UI sounds (made by the island itself, stored in HoloIsland\\sounds). Off in Settings > STYLE."""
        return                                     # sound effects scrapped (user asked: silent island)
        try:
            d = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'sounds'); f = os.path.join(d, name + '.wav')
            if not os.path.exists(f): make_ui_sounds(d)
            winsound.PlaySound(f, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        except Exception: pass

    def set_expanded(self, on):
        if on == self.expanded: return
        self.play_sound('open' if on else 'close')
        self.expanded = on; self.anim.stop()
        if on and (self.recap or self._recap_out): self.recap_timer.stop(); self.recap = None; self._recap_out = None
        if on:
            self.pill.hide(); liquid = CFG.get('motion', 'classic') == 'liquid'; self._revealed = False
            dur = 560 if liquid else 300
            self.anim.setDuration(dur); self.anim.setEasingCurve(self._ease(True)); end = self.panel_rect()
            QTimer.singleShot(int(dur * 0.5), self._reveal)          # content appears while the island is still growing
        else:
            if self._editing(): self.tab_done()
            self.panel.hide(); liquid = CFG.get('motion', 'classic') == 'liquid'
            self.anim.setDuration(460 if liquid else 220); self.anim.setEasingCurve(self._ease(False)); self.hover = 0.0; end = self.pill_rect()
        self.anim.setStartValue(self.geometry()); self.anim.setEndValue(end); self.anim.start()

    def boot_intro(self):
        if self.hidden_for_fs: return
        end = self.pill_rect(); start = QRect(end.center().x() - 3, end.y() + end.height() // 2 - 1, 6, 2)
        self.boot_t = time.time(); self.setGeometry(start)
        self.anim.stop(); self.anim.setDuration(1300); e = QEasingCurve(QEasingCurve.OutElastic); e.setAmplitude(1.0); e.setPeriod(0.45)
        self.anim.setEasingCurve(e); self.anim.setStartValue(start); self.anim.setEndValue(end); self.anim.start()
        h = datetime.datetime.now().hour
        hello = 'Good morning' if 5 <= h < 12 else 'Good afternoon' if h < 17 else 'Good evening' if h < 22 else 'Late night grind'
        QTimer.singleShot(900, lambda: (self.burst(*self.theme_colors()[1], QColor(255, 255, 255), n=60), self.play_sound('open')))
        QTimer.singleShot(1400, lambda: self.notify('✨', hello, None, None, 2600))

    # ---- daily numbers (screen time, Claude tasks, uploads) + which apps you use at which hour
    def _daily_add(self, key, n=1):
        d = self._load_json('daily.json', {}); day = datetime.date.today().isoformat()
        d.setdefault(day, {}); d[day][key] = d[day].get(key, 0) + n
        keep = (datetime.date.today() - datetime.timedelta(days=30)).isoformat()
        self._save_json('daily.json', {k: v for k, v in d.items() if k >= keep})

    def _usage_add(self, name, n=1):
        u = self._load_json('usage.json', {}); h = datetime.datetime.now().hour
        v = u.get(name) if isinstance(u.get(name), list) and len(u.get(name)) == 24 else [0] * 24
        v[h] += n; u[name] = v; self._save_json('usage.json', u)
        day = datetime.date.today().isoformat(); t = self._load_json('today_apps.json', {})
        if t.get('day') != day: t = {'day': day, 'min': {}}
        t['min'][name] = t['min'].get(name, 0) + n; self._save_json('today_apps.json', t)

    def _today_usage(self):
        """Seconds each of your apps has been used today: Holo Island's own count, topped up from Scolect (cached 1 min)."""
        day = datetime.date.today().isoformat(); t = self._load_json('today_apps.json', {})
        own = {k: v * 60 for k, v in t.get('min', {}).items()} if t.get('day') == day else {}
        c = getattr(self, '_sc_today', None)
        if c is None or time.time() - c[0] > 60 or c[1] != day:
            sc = {}
            try:
                import importlib, scolect; importlib.reload(scolect); r = scolect.day()
                norm = lambda x: re.sub(r'[^a-z0-9]', '', x.lower())
                names = {norm(a['name']): a['name'] for a in CFG['apps']}
                for nm, secs, _cat in (r or {}).get('apps', []):
                    k = names.get(norm(nm))
                    if k: sc[k] = sc.get(k, 0) + secs
            except Exception: pass
            c = self._sc_today = (time.time(), day, sc)
        out = dict(own)
        for k, v in c[2].items(): out[k] = max(out.get(k, 0), v)
        return out

    def _launch_picks(self):
        """Quick launch: your most used apps today, most used first (falls back to what you usually open at this hour).
        Apps you pinned from the picker always stay in the row; ones you removed never come back."""
        apps = [a['name'] for a in CFG['apps']]; hid = set(CFG.get('launch_hidden', [])); cnt = max(1, min(4, int(CFG.get('launch_n', 3))))
        h = datetime.datetime.now().hour; u = self._load_json('usage.json', {})
        hour = {n: v[h] + 0.5 * (v[(h - 1) % 24] + v[(h + 1) % 24]) for n, v in u.items() if isinstance(v, list) and len(v) == 24}
        today = self._today_usage(); pinned = [n for n in CFG.get('launch_pinned', []) if n in apps and n not in hid]
        favs = CFG.get('favorites', [])
        key = lambda n: (-today.get(n, 0), -hour.get(n, 0), n not in pinned, favs.index(n) if n in favs else 99, apps.index(n))
        ranked = sorted([n for n in apps if n not in hid], key=key)
        picks = ranked[:cnt]
        for pn in pinned[:cnt]:                                        # pinned apps always make the cut
            if pn not in picks:
                drop = next((x for x in reversed(picks) if x not in pinned), None)
                if drop: picks[picks.index(drop)] = pn
        picks.sort(key=key); self._launch_today = today
        return picks

    def _app_for_exe(self, exe):
        """Which of your apps a running .exe belongs to (shortcuts resolved, games matched by name)."""
        if getattr(self, '_exe_map_n', -1) != len(CFG['apps']):
            m = {}
            names = {a['name'].lower(): a['name'] for a in CFG['apps']}
            for a in CFG['apps']:
                for f in (a.get('icon'), a.get('launch')):
                    f = str(f or '')
                    if f.lower().endswith('.lnk'):
                        try: f = QFileInfo(f).symLinkTarget()
                        except Exception: f = ''
                    b = os.path.basename(f).lower()
                    if b.endswith('.exe') and b not in ('update.exe', 'explorer.exe', 'riotclientservices.exe', 'steam.exe', 'launcher.exe'): m.setdefault(b, a['name'])
            for gexe, gname in GAMES.items():
                if str(gname).lower() in names: m.setdefault(gexe, names[str(gname).lower()])
            self._exe_map, self._exe_map_n, self._app_names = m, len(CFG['apps']), names
        exe = (exe or '').lower()
        if exe in self._exe_map: return self._exe_map[exe]
        stem = exe[:-4].replace(' ', '') if exe.endswith('.exe') else ''
        return next((nm for k, nm in self._app_names.items() if stem and k.replace(' ', '') == stem), None)

    def _minute(self):
        """Once a minute: count screen time (you touched the mouse/keyboard in the last 5 min, or a game is on),
        note which of your apps is in front (for Home suggestions), and at 11 pm show the day's summary."""
        try:
            class LII(ctypes.Structure): _fields_ = [('cbSize', wt.UINT), ('dwTime', wt.DWORD)]
            li = LII(); li.cbSize = ctypes.sizeof(LII); u32.GetLastInputInfo(ctypes.byref(li))
            idle = ((k32.GetTickCount() & 0xFFFFFFFF) - li.dwTime) & 0xFFFFFFFF
            if idle < 300000 or self.game: self._daily_add('screen', 60)
            if idle < 300000:
                h = u32.GetForegroundWindow(); pid = wt.DWORD(); u32.GetWindowThreadProcessId(h, ctypes.byref(pid))
                nm = self._app_for_exe(process_name(pid.value))
                if nm: self._usage_add(nm)
        except Exception: pass
        if time.time() - CFG.get('tidy_last', 0) > 7 * 86400 and not self.hidden_for_fs and not getattr(self, '_tidying', False):
            self._tidying = True; threading.Thread(target=self._tidy_downloads, daemon=True).start()
        self._min_n = getattr(self, '_min_n', 0) + 1
        if self._min_n % 10 == 1: self._check_storage()
        now = datetime.datetime.now()
        if now.hour >= 21 and not self.hidden_for_fs:
            d = self._load_json('daily.json', {}); day = now.date().isoformat()
            if not d.get(day, {}).get('shown'):
                self._daily_add('shown'); self.show_daily_summary()

    TIDY = {'Videos': ('.mp4', '.mov', '.mkv', '.webm', '.avi', '.m4v'), 'Images': ('.png', '.jpg', '.jpeg', '.gif', '.webp', '.bmp', '.heic', '.svg'),
            'Installers': ('.exe', '.msi', '.msix', '.appx', '.msixbundle'), 'Documents': ('.pdf', '.doc', '.docx', '.txt', '.xlsx', '.xls', '.pptx', '.csv', '.md', '.rtf', '.odt'),
            'Archives': ('.zip', '.rar', '.7z', '.tar', '.gz'), 'Audio': ('.mp3', '.wav', '.flac', '.m4a', '.ogg', '.aac')}

    def _downloads_dir(self):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders') as k:
                return os.path.expandvars(winreg.QueryValueEx(k, '{374DE290-123F-4565-9164-39C4925E467B}')[0])
        except OSError: return os.path.expandvars(r'%USERPROFILE%\Downloads')

    def _tidy_downloads(self):
        """Once a week: loose files in Downloads go into Videos / Images / Installers / Documents / Archives / Audio.
        Leaves alone: folders, anything changed in the last day (could still be downloading), unfinished downloads,
        and videos that have a caption file (they're waiting to be posted). Never overwrites; every move is logged."""
        moved = []
        try:
            dl = self._downloads_dir(); now = time.time()
            for f in os.listdir(dl):
                src = os.path.join(dl, f); low = f.lower()
                if not os.path.isfile(src) or low.endswith(('.crdownload', '.part', '.tmp', '.!qb', '.download', '.partial')) or low == 'desktop.ini': continue
                if low.endswith('.caption.txt') or os.path.exists(os.path.splitext(src)[0] + '.caption.txt'): continue
                try:
                    if now - os.path.getmtime(src) < 86400: continue
                except OSError: continue
                ext = os.path.splitext(low)[1]
                cat = next((c for c, exts in self.TIDY.items() if ext in exts), None)
                if not cat: continue
                dst_dir = os.path.join(dl, cat); os.makedirs(dst_dir, exist_ok=True)
                dst = os.path.join(dst_dir, f); n = 2
                while os.path.exists(dst):
                    stem, e = os.path.splitext(f); dst = os.path.join(dst_dir, f'{stem} ({n}){e}'); n += 1
                try: os.replace(src, dst); moved.append([src, dst])
                except OSError: pass
        except Exception: pass
        if moved:
            log = self._load_json('tidy_log.json', []); log.append({'t': time.strftime('%Y-%m-%d %H:%M'), 'moves': moved}); self._save_json('tidy_log.json', log[-20:])
        def done():
            self._tidying = False; CFG['tidy_last'] = time.time(); self._save_cfg()
            if moved:
                cats = sorted({os.path.basename(os.path.dirname(d)) for _, d in moved})
                self.notify('🧹', f"Downloads tidied · {len(moved)} file{'s' if len(moved) != 1 else ''} sorted", None, None, 3600)
        self.ui.emit(done)

    def _check_storage(self):
        """C: or D: under 20 GB free: a heads-up (once a day per drive)."""
        import shutil
        warned = getattr(self, '_disk_warned', {}); self._disk_warned = warned; today = datetime.date.today().isoformat()
        for drv in ('C:\\', 'D:\\'):
            try: free = shutil.disk_usage(drv).free / 1024 ** 3
            except Exception: continue
            if free < 20 and warned.get(drv) != today:
                warned[drv] = today
                if not self.game_ping('💾', f'{drv[:2]} only {free:.0f} GB free', ORANGE):
                    self.notify('💾', f'{drv[:2]} only {free:.0f} GB free', min(1.0, free / 20), ORANGE, 4500)

    def _fmt_dur(self, x):
        x = int(x); return f'{x // 3600}h {x % 3600 // 60}m' if x >= 3600 else f'{x // 60}m'

    def show_daily_summary(self):
        """9 pm: your day in one card. Screen time and most used app come from Scolect (falls back to Holo Island's own count)."""
        day = datetime.date.today().isoformat(); d = self._load_json('daily.json', {}).get(day, {})
        play = self._load_json('playtime.json', {}).get(day, 0)
        try:
            import importlib, scolect; importlib.reload(scolect); sc = scolect.day()
        except Exception: sc = None
        screen = sc['total'] if sc and sc['total'] > 60 else d.get('screen', 0)
        if sc: play = max(play, sc['gaming'])
        n, posted = self._streak_count()
        top = sc.get('top') if sc else None
        sub = f"Most used: {top[0][:14]} {self._fmt_dur(top[1])}" if top else ''
        self.card.show_card('🌙', 'Your day', sub, [('Screen time', self._fmt_dur(screen)), ('Gaming', self._fmt_dur(play)),
                            ('Uploads', str(d.get('uploads', 0))), ('Streak', (f'{n} day' + ('s' if n != 1 else '')) if n else '–')], QColor(150, 120, 255), 10000)
        self.burst(QColor(150, 120, 255), QColor(120, 200, 255), QColor(255, 255, 255), n=40)

    def _game_log(self, msg):
        try:
            with open(os.path.join(APPDIR, 'game_log.txt'), 'a', encoding='utf-8') as f: f.write(time.strftime('%Y-%m-%d %H:%M:%S ') + msg + '\n')
        except Exception: pass
    def _game_over(self, old, started):
        secs = time.time() - started; self._game_log(f'end {old[0]} after {int(secs)}s (hidden={self.hidden_for_fs})')
        try: self.session_wrap(old[0], secs)
        except Exception as e:
            import traceback; self._game_log('recap failed: ' + traceback.format_exc().replace('\n', ' | '))
    def session_wrap(self, name, secs):
        """Game closed: GG card with this session's length and today's total (kept in HoloIsland\\playtime.json)."""
        if secs < 120: return
        f = os.path.join(APPDIR, 'playtime.json'); day = datetime.date.today().isoformat()
        try: pt = json.load(open(f, encoding='utf-8'))
        except Exception: pt = {}
        pt[day] = pt.get(day, 0) + secs
        try: json.dump({k: v for k, v in pt.items() if k >= (datetime.date.today() - datetime.timedelta(days=30)).isoformat()}, open(f, 'w'))
        except Exception: pass
        fmt = self._fmt_dur
        rec = self.gamebar.rec if self.gamebar.rec.get('name') == name else {}; self.gamebar.rec = {}
        fps = rec.get('fps') or []
        tiles = [('Played', fmt(secs))]
        if fps: tiles.append(('Avg FPS', str(round(sum(fps) / len(fps)))))
        if rec.get('gtemp'): tiles.append(('GPU peak', f"{rec['gtemp']}°C"))
        if rec.get('cpu') and len(tiles) < 3: tiles.append(('CPU peak', f"{rec['cpu']}%"))
        tiles.append(('Today', fmt(pt[day])))
        ga = next((x for x in CFG['apps'] if x['name'].lower() == name.lower()), None)
        pix = self._app_icon(ga) if ga else None
        sub = 'time for a break?' if pt[day] > 3 * 3600 else 'session recap'
        self.card.show_card('🎮', f'GG · {name[:16]}', sub, tiles, QColor(255, 190, 80), 6500, pix)
        self.burst(QColor(255, 210, 90), QColor(255, 120, 80), QColor(120, 200, 255), n=70)

    def _ease(self, opening):
        """Classic = smooth overshoot. Liquid = a gooey wobble that settles, like a drop of water."""
        if CFG.get('motion', 'classic') != 'liquid':
            return QEasingCurve(QEasingCurve.OutBack) if opening else QEasingCurve(QEasingCurve.InOutCubic)
        e = QEasingCurve(QEasingCurve.OutElastic); e.setAmplitude(1.0); e.setPeriod(0.42 if opening else 0.6); return e

    def apply_surface(self):
        """Glass: Windows blurs whatever is behind the island (acrylic) and the island turns see-through."""
        glass = CFG.get('surface', 'solid') == 'glass'; liquid = CFG.get('surface', 'solid') == 'liquid'
        try:   # liquid: hide the island from screen captures so it can capture what's BEHIND it (WDA_EXCLUDEFROMCAPTURE)
            u32.SetWindowDisplayAffinity(int(self.winId()), 0x11 if liquid else 0)
        except Exception: pass
        if liquid:
            if not getattr(self, '_bg_timer', None):
                self._bg_timer = QTimer(self); self._bg_timer.timeout.connect(self._grab_backdrop)
            self._bg_timer.start(70)
        elif getattr(self, '_bg_timer', None): self._bg_timer.stop(); self._backdrop = None
        # Windows composition tricks ONLY for Glass blur. Calling them in Solid / Liquid mode (even to say 'off') can make
        # newer Windows 11 builds stop honouring the island's see-through corners and fill the whole rectangle.
        if glass or getattr(self, '_accent_on', False):
            try:
                class ACCENT(ctypes.Structure): _fields_ = [('AccentState', ctypes.c_int), ('AccentFlags', ctypes.c_int), ('GradientColor', ctypes.c_uint), ('AnimationId', ctypes.c_int)]
                class WCAD(ctypes.Structure): _fields_ = [('Attribute', ctypes.c_int), ('Data', ctypes.c_void_p), ('SizeOfData', ctypes.c_size_t)]
                acc = ACCENT(3 if glass else 0, 0, 0, 0)          # 3 = blur-behind (acrylic, 4, draws black with see-through Qt windows)
                data = WCAD(19, ctypes.cast(ctypes.pointer(acc), ctypes.c_void_p), ctypes.sizeof(acc))
                u32.SetWindowCompositionAttribute(int(self.winId()), ctypes.byref(data))
                if not glass: u32.SetWindowRgn(int(self.winId()), None, True)
            except Exception: pass
            self._accent_on = glass
        self._update_region(); self.update()

    def _grab_backdrop(self):
        """~14x a second: copy the bit of screen behind the island (the island itself is excluded from captures)."""
        if self.hidden_for_fs or not self.isVisible(): return
        try:
            g = self.geometry(); scr = self.screen() or QGuiApplication.primaryScreen(); sg = scr.geometry()
            pm = scr.grabWindow(0, g.x() - sg.x(), g.y() - sg.y(), g.width(), g.height())
            if pm.isNull(): return
            img = pm.toImage(); w, h = max(1, img.width()), max(1, img.height())
            small = img.scaled(max(1, w // 10), max(1, h // 10), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)   # cheap blur
            self._backdrop = (QPixmap.fromImage(img), QPixmap.fromImage(small.scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)))
            self.update()
        except Exception: pass

    def _update_region(self):
        """Clip the window to the island's own rounded shape (1px outside the drawn edge, so the anti-aliased rim stays
        smooth). Without this, Windows can paint a faint square behind the rounded ends."""
        if CFG.get('surface', 'solid') != 'glass': return
        try:
            g32 = ctypes.windll.gdi32; dpr = self.devicePixelRatioF(); w = int(round(self.width() * dpr))
            peek = self._stack_peek() if (self.msg and not self.expanded) else 0
            bh = self.height() - peek
            rad = 26 if self.expanded else min(bh / 2, 22); d = int(rad * 2 * dpr) + 3
            rgn = g32.CreateRoundRectRgn(0, 0, w + 1, int(round(bh * dpr)) + 1, d, d)
            if peek:                                                       # the stacked cards peeking out underneath
                r2 = g32.CreateRoundRectRgn(int(12 * dpr), int((bh - 26) * dpr), int((self.width() - 12) * dpr) + 1, int(round(self.height() * dpr)) + 1, int(26 * dpr), int(26 * dpr))
                g32.CombineRgn(rgn, rgn, r2, 2); g32.DeleteObject(r2)
            u32.SetWindowRgn(int(self.winId()), rgn, True)
        except Exception: pass

    def _reveal(self):
        if not self.expanded or getattr(self, '_revealed', True): return
        self._revealed = True
        if not getattr(self, 'home_editing', False) and self._launch_picks() != self.launch_names(): self._render_favs()   # most used today, first
        self._layout_children(); self.panel.show(); self._slide_in()
        if self.stack.currentIndex() == 0: self._cascade(0)
        self.shine_anim.stop(); self.shine_anim.setStartValue(0.0); self.shine_anim.setEndValue(1.0); self.shine_anim.start()

    def _anim_done(self):
        self._layout_children()
        if self.expanded:
            self._reveal()
        else:
            if self._recap_out:
                self._recap_out = None; self.render_pill()
                if getattr(self, '_toast_q', None): QTimer.singleShot(350, self._flush_toasts)
            self.pill.show(); self._pulse(self.p_msgw if self.msg else self.p_row)
            if self.stack.currentIndex() != 0: self.go(0, animate=False)   # always reopen on Home

    def _fade(self, fx, a, b, ms):
        an = QPropertyAnimation(fx, b'opacity', self); an.setDuration(ms); an.setStartValue(a); an.setEndValue(b)
        an.setEasingCurve(QEasingCurve.OutCubic); an.start(QPropertyAnimation.DeleteWhenStopped)

    def _slide_in(self):
        st = self.stack; end = st.pos(); an = QPropertyAnimation(st, b'pos', self); an.setDuration(200)
        an.setStartValue(end + QPoint(0, 10 if self.bottom else -10)); an.setEndValue(end); an.setEasingCurve(QEasingCurve.OutCubic); an.start(QPropertyAnimation.DeleteWhenStopped)

    def resizeEvent(self, e): self._layout_children(); self._update_region()      # glass mode: keep the rounded blur shape
    def _layout_children(self):
        self.pill.setGeometry(0, 0, self.width(), self.height())
        if hasattr(self, 'home_editing'): QTimer.singleShot(0, self._edit_btns)
        if self.expanded and not getattr(self, '_drag', None):     # the panel keeps its full size while the island grows (no squashed reflow)
            s = self.PANEL; y = (self.height() - s.height()) if self.bottom else 0
            self.panel.setGeometry((self.width() - s.width()) // 2, y, s.width(), s.height())
        else: self.panel.setGeometry(0, 0, self.width(), self.height())

    def _hover_v(self, v):
        self.hover = v
        if not self.expanded and self.anim.state() != QPropertyAnimation.Running: self.setGeometry(self.pill_rect())

    def _hover_to(self, v):
        self.hover_anim.stop(); self.hover_anim.setStartValue(self.hover); self.hover_anim.setEndValue(float(v)); self.hover_anim.start()

    # ---------------------------------------------------------- mouse / drop
    def enterEvent(self, e):
        self.close_timer.stop()
        if self.msg: self.msg_timer.start(6000); return          # keep the message up while you look at it
        if self.confirm: return                                    # Send/Cancel card up: don't pop the island open
        if self.recap: self.recap_timer.start(max(self.recap_timer.remainingTime(), 3500)); return   # looking at the card: keep it up
        if not self.expanded: self._hover_to(1); self.open_timer.start(int(CFG['hover_open_ms']))
    def leaveEvent(self, e):
        self.open_timer.stop()
        if self.expanded and not self._editing() and not (hasattr(self, 'prompt') and self.prompt.isVisible()): self.close_timer.start(600)
        else: self._hover_to(0)
    def mousePressEvent(self, e):
        if getattr(self, 'power_t', None) is not None: self.power_cancel(); return
        if self.msg: self._press_at = e.position().toPoint(); return          # decided on release: tap = reply, swipe = dismiss
        if self.confirm: return                                    # clicks go to the card's Send/Cancel buttons only
        if self.recap and not self.expanded: self._drag = None; self.end_recap(); return       # tap the card: it melts back into the pill
        if getattr(self, 'claude', None) and self.claude['state'] == 'needs' and not self.expanded:
            self.claude = None; self.render_pill(); self.morph(); self._focus_running('claude.exe'); return
        if not self.expanded:
            from PySide6.QtGui import QCursor
            self.open_timer.stop(); self._drag = {'g0': QCursor.pos(), 'geo': self.geometry(), 'moved': False}   # click or drag? decided on move/release
    def mouseMoveEvent(self, e):
        import random
        d = getattr(self, '_drag', None)
        if not d or self.expanded: return
        from PySide6.QtGui import QCursor
        dp = QCursor.pos() - d['g0']
        if not d['moved'] and abs(dp.x()) + abs(dp.y()) < 7: return
        d['moved'] = True
        if d.get('swipe') or len(self._live_keys()) >= 2:
            d['swipe'] = True; g = d['geo']; self.setGeometry(QRect(int(g.x() + dp.x() * 0.12), g.y(), g.width(), g.height())); return
        self.anim.stop()
        g = d['geo']; dx, dy = dp.x() * 0.55, max(-10, dp.y()) * 0.55              # rubber band: follows, but resists
        sw, sh = abs(dx) * 0.18, abs(dy) * 0.12                                      # jelly stretch
        self.setGeometry(QRect(int(g.x() + dx - sw / 2), int(g.y() + dy), int(g.width() + sw), int(g.height() + sh)))
    def mouseReleaseEvent(self, e):
        d = getattr(self, '_drag', None); self._drag = None
        if d and not self.msg:
            if d.get('swipe'):                                                       # swipe: flip to the next live thing
                from PySide6.QtGui import QCursor
                dx = QCursor.pos().x() - d['g0'].x(); self.setGeometry(d['geo'])
                if abs(dx) > 28: self.cycle_live(1 if dx < 0 else -1)
            elif d['moved']:                                                         # fling: spring back like jelly
                self.anim.stop(); self.anim.setDuration(900); ee = QEasingCurve(QEasingCurve.OutElastic); ee.setAmplitude(1.1); ee.setPeriod(0.32)
                self.anim.setEasingCurve(ee); self.anim.setStartValue(self.geometry()); self.anim.setEndValue(self.pill_rect()); self.anim.start()
                self.play_sound('boing'); self.burst(*self.theme_colors()[1], n=18)
            elif (getattr(self, 'download', None) or {}).get('done'):
                f = self.download.get('final', ''); self.download = None; self.render_pill(); self.morph()
                if f and os.path.exists(f): subprocess.Popen(['explorer', '/select,', f])
            elif not self.expanded: self.set_expanded(True)
            return
        pt = getattr(self, '_press_at', None); self._press_at = None
        if not self.msg or pt is None: return
        dx = e.position().x() - pt.x()
        if abs(dx) > 45 and not self.msg.get('call'): self.next_msg(1 if dx > 0 else -1); return       # swipe it away
        if self._stack_peek() and e.position().y() > self.height() - self._stack_peek() - 4: self.next_msg(); return   # tap the stack
        if self.msg.get('app') in ('WhatsApp', 'YouTube'): self.open_web_msg(self.msg['app']); return
        self.open_msg_app() if self.msg.get('call') else self.open_reply()

    def wheelEvent(self, e):
        """On the pill: scroll up/down = volume, scroll sideways (or Shift+scroll) = next/previous song."""
        if self.expanded and self.stack.currentIndex() != 0: return super().wheelEvent(e)   # other tabs scroll normally
        self.open_timer.stop()                                       # scrolling the pill shouldn't pop it open
        dx, dy = e.angleDelta().x(), e.angleDelta().y()
        if (abs(dx) > abs(dy) or e.modifiers() & Qt.ShiftModifier) and not self.music.get('playing') and len(self._live_keys()) >= 2:
            d = dx or dy
            if abs(d) >= 60 and time.time() - getattr(self, '_last_skip', 0) > 0.45: self._last_skip = time.time(); self.cycle_live(1 if d < 0 else -1)
        elif abs(dx) > abs(dy) or e.modifiers() & Qt.ShiftModifier:
            d = dx or dy
            if abs(d) >= 60 and time.time() - getattr(self, '_last_skip', 0) > 0.6:
                self._last_skip = time.time(); fwd = d < 0
                self.w.submit(self.w.media_cmd('next' if fwd else 'prev')); self.notify('⏭' if fwd else '⏮', 'Next song' if fwd else 'Previous song', None, None, 1000)
        elif dy:
            try:
                ep = _VOL['ep'] or get_volume() and _VOL['ep']
                cur = ep.GetMasterVolumeLevelScalar(); ep.SetMasterVolumeLevelScalar(max(0.0, min(1.0, cur + (0.02 if dy > 0 else -0.02) * max(1, abs(dy) // 120))), None)
            except Exception: pass
        e.accept()

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction(); self.close_timer.stop()
            if not (self.expanded and self.stack.currentIndex() == 6): self.go(6)   # dropping an app on the island adds it to Apps
            self.set_expanded(True)
    def dragMoveEvent(self, e): e.acceptProposedAction()
    def dropEvent(self, e):
        added = 0
        for u in e.mimeData().urls():
            p = u.toLocalFile()
            if p and p.lower().endswith(('.exe', '.lnk', '.url')):
                CFG['apps'].append({"name": os.path.splitext(os.path.basename(p))[0][:16], "launch": p, "icon": p}); added += 1
        if added: self._save_cfg(); self._render_apps(); self.notify('🚀', 'App added' if added == 1 else f'{added} apps added'); return
        self.notify('📦', 'Drop an app (.exe or shortcut) to add it', None, None, 1800); return
        for u in e.mimeData().urls():
            p = u.toLocalFile()
            if p and p not in self.shelf: self.shelf.insert(0, p)
        self._save_json('shelf.json', self.shelf); self._render_shelf(); self.notify('📦', f'{len(self.shelf)} on shelf')

    # ---------------------------------------------------------- painting
    def _glow(self):
        live = self.call or self.music.get('playing') or self.timer_end or self.toast or self.msg or self.nova_listening or self.nova_thinking or self.confirm
        target = 1.0 if live and not self.expanded else 0.0
        self.glow += (target - self.glow) * 0.15
        lvl = 0.0
        if self.music.get('playing') and not self.hidden_for_fs:            # real speaker level (Windows' peak meter), 25x a second
            try:
                if getattr(self, '_meter', None) is None:
                    from pycaw.pycaw import AudioUtilities, IAudioMeterInformation
                    from comtypes import CLSCTX_ALL
                    dev = AudioUtilities.GetSpeakers(); raw = getattr(dev, '_dev', dev)
                    self._meter = ctypes.cast(raw.Activate(IAudioMeterInformation._iid_, CLSCTX_ALL, None), ctypes.POINTER(IAudioMeterInformation))
                lvl = float(self._meter.GetPeakValue())
            except Exception: self._meter = None
        pk = getattr(self, '_beat_peak', 0.05) * 0.995; pk = max(pk, lvl, 0.05); self._beat_peak = pk  # auto-gain: quiet songs still pulse
        b = min(1.0, (lvl / pk) ** 1.6)
        self.beat = getattr(self, 'beat', 0.0); self.beat = b if b > self.beat else self.beat * 0.86        # snap up on a hit, ease down
        rl = getattr(self, 'rain_level', 0.0)
        if rl > 0 and self.isVisible() and not self.hidden_for_fs:     # raindrops: spawn, fall, splash
            import random
            drops = getattr(self, 'drops', [])
            if not self.expanded:                                   # pill: a light, soft drizzle
                if random.random() < rl * 0.55:
                    drops.append([random.random(), -0.1, 0.03 + 0.025 * random.random(), 0.12 + 0.12 * random.random()])
                for d in drops: d[1] += d[2]
                self.drops = [d for d in drops if d[1] < 1.15][-40:]
            beads = getattr(self, 'beads', [])                      # open: round droplets bead up on the glass and slide
            if self.expanded:
                if len(beads) < int(8 + 22 * rl) and random.random() < 0.25 + rl * 0.4:
                    beads.append([random.random(), random.random() * 0.9, 1.6 + 3.2 * random.random() ** 2, 0.0, 0.0])   # x, y, radius, speed, age
                for b in beads:
                    b[4] += 1
                    if b[2] > 3.4 and random.random() < 0.02: b[3] = 0.004 + 0.006 * random.random()   # heavy ones start to slide
                    b[1] += b[3]
                self.beads = [b for b in beads if b[1] < 1.05 and b[4] < 900][-40:]
            else: self.beads = []
        self.border_ang = (self.border_ang - (5.0 if live or self.expanded else 2.4)) % 360      # living border travels round the edge
        if self.theme_name == 'RGB Sync':   # glide smoothly to the keyboard's colour
            c, t = self.rgb, self.rgb_target
            self.rgb = QColor(int(c.red() + (t.red() - c.red()) * 0.12), int(c.green() + (t.green() - c.green()) * 0.12), int(c.blue() + (t.blue() - c.blue()) * 0.12))
            if self.expanded: self.navbar.update()
        self.update()

    def _read_rgb(self):
        try:
            m = os.path.getmtime(RGB_FILE)
            if m != self._rgb_mtime:
                self._rgb_mtime = m; c = json.load(open(RGB_FILE))['rgb']
                h, s, v, _ = QColor(*c).getHsv(); self.rgb_target = QColor.fromHsv(h, max(s, 140), max(v, 190))   # vivid version
        except Exception: pass

    def burst(self, *colors, n=46):
        if self.hidden_for_fs: return                                  # never throw sparks over a game / fullscreen video
        if self.hidden_for_fs or not self.isVisible(): return
        cols = [QColor(c) for c in colors] or [self.theme_colors()[0]]
        self.fx.burst(self.geometry(), cols + [QColor(255, 255, 255)], n)

    # ---------------------------------------------------------- themes
    def theme_colors(self):
        """(aura, [nav colours], ink, bg) for the current theme. 'Album' follows the playing song's cover."""
        t = THEMES.get(self.theme_name, THEMES['Midnight'])
        if self.theme_name == 'RGB Sync':
            c = QColor(self.rgb); ink = QColor(0, 0, 0) if c.lightness() > 150 else QColor(255, 255, 255)
            return c, [c, c.lighter(135)], ink, QColor(0, 0, 0)
        if self.theme_name == 'Album':
            c = self.art_color or QColor(120, 100, 255)
            ink = QColor(0, 0, 0) if c.lightness() > 150 else QColor(255, 255, 255)
            return c, [c, c.lighter(130)], ink, QColor(0, 0, 0)
        return QColor(*t['aura']), [QColor(*c) for c in t['nav']], QColor(*t['ink']), QColor(*t['bg'])

    def set_theme(self, name):
        self.theme_name = name; CFG['theme'] = name; self._save_cfg()
        self.update(); self.navbar.update(); self._render_settings(); self.notify('🎨', f'{name} theme', None, None, 1200)
        a, navc, _, _ = self.theme_colors(); self.burst(a, *navc, n=34)

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        peek = self._stack_peek() if (self.msg and not self.expanded) else 0
        if peek:                                    # stacked notifications: older cards peek out underneath, smaller + dimmer
            r = r.adjusted(0, 0, 0, -peek)
            for i in range(peek // 7, 0, -1):
                g = QRectF(r.left() + 14 * i, r.bottom() - 24 + 7 * i, r.width() - 28 * i, 24)
                gp = QPainterPath(); gp.addRoundedRect(g, 12, 12)
                p.fillPath(gp, QColor(18 + 6 * i, 18 + 6 * i, 26 + 6 * i)); p.setPen(QPen(QColor(255, 255, 255, 40 - 10 * i), 1)); p.drawPath(gp)
        rad = 26 if self.expanded else min(r.height() / 2, 22)
        path = QPainterPath(); path.addRoundedRect(r, rad, rad)           # floats below the screen edge, clear of a light-bar clamp
        shape = QPainterPath(); shape.addRoundedRect(r.adjusted(-0.6, -0.6, 0.6, 0.6), rad + 0.6, rad + 0.6)
        p.setClipPath(shape)                                               # every glow / dot / flame stays inside the rounded shape
        aura_c, _, _, bg_c = self.theme_colors()
        glass = CFG.get('surface', 'solid') == 'glass'
        bd = getattr(self, '_backdrop', None) if CFG.get('surface', 'solid') == 'liquid' else None
        if bd:                       # LIQUID GLASS: frosted copy of what's behind + bent (refracted) edges + specular light
            sharp, soft = bd; p.save(); p.setClipPath(path)
            p.drawPixmap(r.toRect(), soft)                                              # frosted body
            tint = QColor(bg_c); tint.setAlpha(150 if self.expanded else 95); p.fillPath(path, tint)   # keep text readable
            inner = QPainterPath(); ir = r.adjusted(7, 7, -7, -7); irad = max(2.0, rad - 7); inner.addRoundedRect(ir, irad, irad)
            p.setClipPath(path.subtracted(inner))                                       # the rim: magnified = light bending
            zx, zy = r.width() * 0.07, r.height() * 0.12
            p.setOpacity(0.85); p.drawPixmap(r.adjusted(-zx, -zy, zx, zy).toRect(), soft); p.setOpacity(1.0)
            p.setClipPath(path)
            spec = QLinearGradient(0, r.top(), 0, r.top() + r.height() * 0.55)         # glossy top highlight
            spec.setColorAt(0, QColor(255, 255, 255, 70)); spec.setColorAt(1, QColor(255, 255, 255, 0)); p.fillPath(path, spec)
            sh = QLinearGradient(0, r.bottom() - r.height() * 0.35, 0, r.bottom())      # soft inner shadow at the bottom
            sh.setColorAt(0, QColor(0, 0, 0, 0)); sh.setColorAt(1, QColor(0, 0, 0, 70)); p.fillPath(path, sh)
            p.restore()
            p.setPen(QPen(QColor(255, 255, 255, 120), 1.0)); p.drawPath(path)          # bright glass rim
        elif glass: gb = QColor(bg_c); gb.setAlpha(95 if self.expanded else 130); p.fillPath(path, gb)      # frosted: the blur shows through
        else: p.fillPath(path, bg_c)
        live_now = self.call or self.music.get('playing') or self.timer_end or self.toast or self.msg or self.confirm or getattr(self, 'claude', None) or self.recap
        if not live_now and not self.expanded:                 # idle: slow breathing glow + a shimmer every ~14 s
            br = 0.5 + 0.5 * math.sin(time.time() * 0.9); ic = QColor(aura_c); ic.setAlpha(int((18 + 40 * br) * (0.4 if ic.lightness() > 170 and ic.hsvSaturation() < 70 else 1.0)))
            ig = QLinearGradient(0, r.top(), 0, r.bottom()); ig.setColorAt(0, QColor(0, 0, 0, 0)); ig.setColorAt(1, ic); p.fillPath(path, ig)
            ph = (time.time() % 14.0) / 1.4
            if ph < 1.0 and not CFG.get('scene', True):
                p.save(); p.setClipPath(path); x = r.left() - 60 + (r.width() + 120) * ph
                sb = QLinearGradient(x - 40, 0, x + 40, 0); sb.setColorAt(0, QColor(255, 255, 255, 0)); sb.setColorAt(0.5, QColor(255, 255, 255, 46)); sb.setColorAt(1, QColor(255, 255, 255, 0))
                p.fillRect(r, sb); p.restore()
        accent = (GREEN if self.call else ORANGE if self.timer_end else
                  self.art_color if (self.art_color and self.music.get('playing') and self.theme_name == 'Album') else
                  QColor(88, 101, 242) if self.msg else aura_c)
        if self.expanded:
            # glow-up: soft colour aura from the top, like light leaking in
            aura = QRadialGradient(QPointF(r.center().x(), r.top()), r.width() * 0.6)
            c1 = QColor(accent); c1.setAlpha(50); aura.setColorAt(0, c1); aura.setColorAt(1, QColor(0, 0, 0, 0)); p.fillPath(path, aura)
        # a near-white colour (RGB Sync on a white screen) would wash the pill out and drown the white text: keep it subtle
        soft = 0.3 if (QColor(accent).lightness() > 170 and QColor(accent).hsvSaturation() < 70) else 1.0
        if self.glow > 0.02:  # live activity: a breathing colour wash from the bottom
            pulse = (0.3 + 1.0 * getattr(self, 'beat', 0.0)) if self.music.get('playing') and not (self.msg or self.call or self.timer_end) \
                    else 0.55 + 0.45 * math.sin(time.time() * 3)
            gr = QLinearGradient(0, r.bottom() - r.height() * 0.7, 0, r.bottom()); cc = QColor(accent); cc.setAlpha(int(80 * self.glow * pulse * soft))
            gr.setColorAt(0, QColor(0, 0, 0, 0)); gr.setColorAt(1, cc); p.fillPath(path, gr)
        # slick outline: bright on top fading down, tinted with whatever's live, so you can always see the island's edges
        edge = QLinearGradient(0, r.top(), 0, r.bottom())
        top = QColor(255, 255, 255, 95); bot = QColor(accent) if (self.glow > 0.1 or self.expanded) else QColor(255, 255, 255, 25)
        bot.setAlpha(110 if self.glow > 0.1 else 40 if self.expanded else 25)
        edge.setColorAt(0, top); edge.setColorAt(0.55, QColor(255, 255, 255, 30)); edge.setColorAt(1, bot)
        p.setPen(QPen(edge, 1.2)); p.setBrush(Qt.NoBrush); p.drawPath(path)
        # living border: a bright comet of light that keeps travelling around the outline
        com = QConicalGradient(r.center(), self.border_ang); hc = QColor(accent).lighter(140); hc.setAlpha(255); fade = QColor(accent); fade.setAlpha(0)
        com.setColorAt(0.0, hc); com.setColorAt(0.06, QColor(255, 255, 255, 230)); com.setColorAt(0.16, fade); com.setColorAt(0.84, fade); com.setColorAt(1.0, hc)
        # animated gradient border: the theme's colours (or the album's) flow slowly round the whole edge
        navc = self.theme_colors()[1]; cols = [QColor(self.art_color)] * 1 if (self.art_color and self.music.get('playing')) else []
        cols = (cols + [QColor(c) for c in navc] + [QColor(aura_c)])[:3] or [QColor(aura_c)]
        flow = QConicalGradient(r.center(), (self.border_ang * 0.35) % 360)
        for k, c in enumerate(cols + [cols[0]]):
            cc = QColor(c); cc.setAlpha(105 if self.expanded else 85); flow.setColorAt(k / len(cols), cc)
        p.setPen(QPen(flow, 1.3)); p.drawPath(path)
        p.setPen(QPen(com, 1.9)); p.drawPath(path)
        bt0 = time.time() - getattr(self, 'boot_t', -99)
        if bt0 < 1.6:                                                    # intro: a bright scan line sweeps across as it opens
            k = bt0 / 1.6; x = r.left() + r.width() * k; sc = QLinearGradient(x - 60, 0, x + 60, 0)
            ac2 = QColor(aura_c).lighter(150); sc.setColorAt(0, QColor(ac2.red(), ac2.green(), ac2.blue(), 0)); sc.setColorAt(0.5, QColor(255, 255, 255, int(200 * (1 - k))))
            sc.setColorAt(1, QColor(ac2.red(), ac2.green(), ac2.blue(), 0)); p.save(); p.setClipPath(path); p.fillRect(r, sc); p.restore()
        if CFG.get('scene', True) and not self.expanded and self.pill_width() == 150 and self.height() <= self.H + 8:
            if not self._wet(): self._paint_scene(p, path, r)              # idle: sun by day, moon + stars by night
            self._paint_streak(p, r)                                       # posting streak flame
        dl = getattr(self, 'download', None)
        if dl and dl.get('done') and not self.expanded:                    # download finished: green wipe + glow
            k = min(1.0, (time.time() - dl.get('done_t', 0)) / 0.45); fade = max(0.0, min(1.0, (time.time() - dl.get('done_t', 0) - 0.8) / 2.5))
            p.save(); p.setClipPath(path); wr = QRectF(r.left(), r.top(), r.width() * k, r.height())
            gw = QLinearGradient(wr.left(), 0, wr.right() + 1, 0); gw.setColorAt(0, QColor(60, 220, 130, int(40 * (1 - fade)))); gw.setColorAt(1, QColor(120, 255, 180, int(110 * (1 - fade))))
            p.fillRect(wr, gw); p.restore()
        ks = self._live_keys() if not (self.expanded or self.msg or self.confirm) else []
        if len(ks) >= 2:                                                   # little page dots: which live thing you're on
            cur = self._shown_key if getattr(self, '_shown_key', None) in ks else ks[0]
            n = len(ks); x0 = r.center().x() - (n - 1) * 3.5; p.setPen(Qt.NoPen)
            for i, k in enumerate(ks):
                p.setBrush(QColor(255, 255, 255, 230 if k == cur else 70)); p.drawEllipse(QPointF(x0 + i * 7, r.bottom() - 4), 1.7, 1.7)
        pv = getattr(self, 'priv', None)
        if pv and (pv['mic'] or pv['cam']) and not self.expanded:          # iPhone-style privacy dot: green camera, orange mic
            dc = QColor(52, 211, 120) if pv['cam'] else QColor(255, 149, 0)
            dx2, dy2 = r.right() - rad + (rad - 7) * 0.62, r.top() + rad - (rad - 7) * 0.62; pul = 0.5 + 0.5 * math.sin(time.time() * 3)
            gl = QRadialGradient(QPointF(dx2, dy2), 5.5); gl.setColorAt(0, QColor(dc.red(), dc.green(), dc.blue(), int(90 + 80 * pul))); gl.setColorAt(1, QColor(dc.red(), dc.green(), dc.blue(), 0))
            p.setPen(Qt.NoPen); p.setBrush(gl); p.drawEllipse(QPointF(dx2, dy2), 5.5, 5.5); p.setBrush(dc); p.drawEllipse(QPointF(dx2, dy2), 2.6, 2.6)
        wc = getattr(self, 'wx_code', None)                                 # weather mood
        if wc is not None and CFG.get('weather_mood', True):
            p.save(); p.setClipPath(path); now_t = time.time()
            if wc in (2, 3, 45, 48):                                       # cloudy / fog: soft mist drifting through
                for k4 in range(3):
                    fx2 = r.left() + ((now_t * (6 + k4 * 3) + k4 * 140) % (r.width() + 160)) - 80; fy2 = r.top() + r.height() * (0.3 + 0.25 * k4)
                    mist = QRadialGradient(QPointF(fx2, fy2), 46 + 10 * k4); mist.setColorAt(0, QColor(220, 225, 235, 26)); mist.setColorAt(1, QColor(220, 225, 235, 0)); p.fillRect(r, mist)
            elif wc in (95, 96, 99):                                         # thunderstorm: a rare lightning flash
                if not getattr(self, '_flash', 0) and (int(now_t) % 23 == 0) and (now_t % 1) < 0.05: self._flash = 1.0
                if getattr(self, '_flash', 0) > 0.02: p.fillPath(path, QColor(220, 230, 255, int(150 * self._flash))); self._flash *= 0.82
                else: self._flash = 0
            p.restore()
        bt = getattr(self, 'beat', 0.0)
        if bt > 0.05 and self.music.get('playing') and not self.expanded and not (self.msg or self.call):
            bc = QColor(self.art_color or aura_c).lighter(115); bc.setAlpha(int(70 + 185 * bt))     # the whole edge flashes on the beat
            p.setPen(QPen(bc, 1.2 + 2.2 * bt)); p.drawPath(path)
        rd = getattr(self, 'rendering', None)
        if rd and not self.expanded and not getattr(self, 'uploading', None):    # rendering: a light bar sweeps along the bottom
            p.save(); p.setClipPath(path); x = r.left() + (r.width() + 120) * ((time.time() * 0.45) % 1.0) - 60
            bar = QLinearGradient(x - 60, 0, x + 60, 0); bar.setColorAt(0, QColor(255, 180, 80, 0)); bar.setColorAt(0.5, QColor(255, 200, 110, 200))
            bar.setColorAt(1, QColor(255, 180, 80, 0)); p.fillRect(QRectF(r.left(), r.bottom() - 3, r.width(), 3), bar); p.restore()
        up = getattr(self, 'uploading', None)
        if up and not self.expanded:                # upload progress ring: fills as each site finishes, with a shimmer running round
            done = sum(1 for v in up['done'].values() if v is not None); total = max(1, len(up['sites']))
            target = 1.0 if up.get('finished') else min(0.92, (done + 0.15 + 0.6 * (0.5 + 0.5 * math.sin(time.time() * 1.3)) * 0.4) / total)
            up['shown'] = up.get('shown', 0.0) + (target - up.get('shown', 0.0)) * 0.12
            f = max(0.02, min(1.0, up['shown'])); spin = (time.time() * 140) % 360
            ring = QConicalGradient(r.center(), 90); c_on = QColor(255, 70, 110); c_hi = QColor(255, 210, 225); off = QColor(255, 70, 110, 0)
            ring.setColorAt(0.0, c_on); ring.setColorAt(max(0.0, 1 - f), c_on.darker(115) if f < 1 else c_on)
            ring.setColorAt(min(0.999, 1 - f + 0.0001), off if f < 1 else c_on); ring.setColorAt(1.0, c_hi)
            p.setPen(QPen(ring, 3.0)); p.drawPath(path)
            sh = QConicalGradient(r.center(), spin); sh.setColorAt(0, QColor(255, 255, 255, 200)); sh.setColorAt(0.05, QColor(255, 255, 255, 0))
            sh.setColorAt(0.95, QColor(255, 255, 255, 0)); sh.setColorAt(1, QColor(255, 255, 255, 200))
            p.setPen(QPen(sh, 1.4)); p.drawPath(path)
        drops = getattr(self, 'drops', None)
        if drops and getattr(self, 'rain_level', 0) > 0:
            p.save(); p.setClipPath(path)
            if not self.expanded:
                for x, y, sp, ln in drops:
                    X = r.left() + r.width() * x; Y = r.top() + r.height() * y
                    p.setPen(QPen(QColor(200, 225, 255, 95), 1.0)); p.drawLine(QPointF(X, Y), QPointF(X - 1.5, Y - r.height() * ln * 0.45))
                    if y > 0.93: p.setPen(QPen(QColor(210, 230, 255, 70), 0.8)); p.drawEllipse(QPointF(X, r.bottom() - 2), 2.2, 0.9)
            p.restore()
        beads = getattr(self, 'beads', None)
        if beads and self.expanded:                                 # water droplets on glass: light rim + shadow + highlight
            p.save(); p.setClipPath(path)
            for x, y, rad, sp, age in beads:
                c = QPointF(r.left() + r.width() * x, r.top() + r.height() * y); fade = min(1.0, age / 20.0)
                if sp > 0:                                           # faint wet trail behind a sliding drop
                    tr = QLinearGradient(c.x(), c.y() - 40, c.x(), c.y()); tr.setColorAt(0, QColor(255, 255, 255, 0)); tr.setColorAt(1, QColor(255, 255, 255, int(28 * fade)))
                    p.setPen(QPen(tr, rad * 0.9)); p.drawLine(QPointF(c.x(), c.y() - 40), c)
                g = QRadialGradient(c, rad); g.setColorAt(0, QColor(255, 255, 255, int(14 * fade))); g.setColorAt(0.75, QColor(255, 255, 255, int(30 * fade)))
                g.setColorAt(1, QColor(0, 0, 0, int(70 * fade))); p.setPen(Qt.NoPen); p.setBrush(g); p.drawEllipse(c, rad, rad)
                p.setBrush(QColor(255, 255, 255, int(170 * fade))); p.drawEllipse(QPointF(c.x() - rad * 0.35, c.y() - rad * 0.35), rad * 0.28, rad * 0.22)
            p.restore()
        # shine sweep when the island opens: a glossy streak of light across it
        if 0 <= self.shine <= 1:
            p.save(); p.setClipPath(path); x = r.left() - 90 + (r.width() + 180) * self.shine
            band = QLinearGradient(x - 50, r.top(), x + 50, r.bottom())
            band.setColorAt(0, QColor(255, 255, 255, 0)); band.setColorAt(0.5, QColor(255, 255, 255, 70)); band.setColorAt(1, QColor(255, 255, 255, 0))
            p.fillRect(r, band); p.restore()
        rc = self.recap or self._recap_out
        if rc and not self.expanded and not self.msg and not self.confirm:          # recap / summary card, inside the island
            k = max(0.0, min(1.0, (r.height() - self.H - 30) / max(1.0, StatCard.H - self.H - 30)))
            if k > 0.01:
                p.save(); p.setClipPath(path); p.translate(r.left() + (r.width() - StatCard.W) / 2, r.top())
                cp = QPainterPath(); cp.addRoundedRect(QRectF(0, 0, StatCard.W, r.height()), rad, rad)
                paint_stat(p, cp, float(StatCard.W), float(StatCard.H), rc, getattr(self, 'recap_t0', 0), getattr(self, 'recap_ms', 1), k)
                p.restore()
        # charging: a green lightning sweep that fills the island
        if 0 <= self.charge <= 1:
            p.save(); p.setClipPath(path); x = r.left() + r.width() * self.charge
            fill = QLinearGradient(r.left(), 0, x + 1, 0); g1 = QColor(GREEN); g1.setAlpha(25); g2 = QColor(GREEN); g2.setAlpha(110)
            fill.setColorAt(0, g1); fill.setColorAt(1, g2); p.fillRect(QRectF(r.left(), r.top(), x - r.left(), r.height()), fill)
            p.setPen(QPen(QColor(200, 255, 220, int(255 * (1 - self.charge * 0.5))), 2)); p.drawLine(QPointF(x, r.top() + 3), QPointF(x - 6, r.bottom() - 3))
            p.restore()

    # ---------------------------------------------------------- pill
    def _build_pill(self):
        self.pill = QWidget(self)
        outer = QVBoxLayout(self.pill); outer.setContentsMargins(0, 0, 0, 0)
        # normal row: time / live activity
        self.p_row = QWidget(); l = QHBoxLayout(self.p_row); l.setContentsMargins(14, 0, 14, 0); l.setSpacing(8)
        self.p_left = QLabel(); self.p_left.setFixedHeight(22); self.p_left.setStyleSheet('font-size:12px; font-weight:700;')
        self.p_mid = RollLabel(); self.p_mid.setAlignment(Qt.AlignCenter); self.p_mid.setStyleSheet('font-size:12px; font-weight:600;')
        self.p_meter = Meter(64, 5); self.p_bars = Bars(5, 28, 15)
        self.p_bars.src = lambda: (getattr(self, 'beat', 0.0) if self.music.get('playing') else 0.0, self.art_color or self.theme_colors()[0])
        l.addWidget(self.p_left); l.addWidget(self.p_mid, 1); l.addWidget(self.p_meter); l.addWidget(self.p_bars)
        outer.addWidget(self.p_row)
        # message card: app icon, who + what, Reply / Open
        self.p_msgw = QWidget(); mv = QVBoxLayout(self.p_msgw); mv.setContentsMargins(0, 0, 0, 0); mv.setSpacing(0)
        row = QWidget(); mv.addWidget(row)
        ml = QHBoxLayout(row); ml.setContentsMargins(20, 10, 18, 10); ml.setSpacing(12)
        # reply field the island grows into (the actual text box floats exactly on top of it: see ReplyBox)
        self.pm_field = QWidget(); self.pm_field.setFixedHeight(36)
        fl = QHBoxLayout(self.pm_field); fl.setContentsMargins(12, 0, 12, 8)
        self.pm_fieldbg = QLabel(); self.pm_fieldbg.setStyleSheet('background: rgba(255,255,255,0.09); border-radius: 14px;')
        fl.addWidget(self.pm_fieldbg); mv.addWidget(self.pm_field); self.pm_field.hide()
        self.pm_icon = QLabel(); self.pm_icon.setFixedSize(44, 44); ml.addWidget(self.pm_icon)
        tv = QVBoxLayout(); tv.setSpacing(2); tv.setContentsMargins(0, 1, 0, 1)
        self.pm_title = QLabel(); self.pm_title.setStyleSheet('font-size:12px; font-weight:700;')
        self.pm_body = QLabel(); self.pm_body.setStyleSheet('font-size:11px; color: rgba(245,245,247,0.78);')   # 2 lines, wrapped by render_pill
        tv.addWidget(self.pm_title); tv.addWidget(self.pm_body); ml.addLayout(tv, 1)
        self.pm_reply = QPushButton('Reply'); self.pm_reply.setObjectName('chip')
        self.pm_reply.setStyleSheet('background: rgb(88,101,242); color:white; border: none; border-radius: 11px; padding: 5px 14px;')
        self.pm_reply.clicked.connect(lambda: self.confirm_yes() if self.confirm else self.call_answer() if (self.msg or {}).get('call') else self.open_reply())
        self.pm_open = QPushButton('Open'); self.pm_open.setObjectName('chip')
        self.pm_open.clicked.connect(lambda: self.confirm_no() if self.confirm else self.call_decline() if (self.msg or {}).get('call') else (self._end_msg() if (self.msg or {}).get('wrap') else
                                     self.open_web_msg(self.msg['app']) if (self.msg or {}).get('app') in ('WhatsApp', 'YouTube') else self.open_msg_app()))
        self.pm_nav = QWidget(); nv = QVBoxLayout(self.pm_nav); nv.setContentsMargins(0, 0, 0, 0); nv.setSpacing(3)
        for glyph, step, tip in (('\uE70E', -1, 'Newer video'), ('\uE70D', 1, 'Older video')):
            b = QPushButton(glyph); b.setFixedSize(24, 20); b.setCursor(Qt.PointingHandCursor); b.setToolTip(tip)
            b.setStyleSheet(f"QPushButton {{ font-family: '{ICONF}'; font-size: 9px; color: white; border: none; border-radius: 8px;"
                            " background: rgba(255,255,255,0.10); padding: 0; } QPushButton:hover { background: rgba(255,255,255,0.24); }")
            b.clicked.connect(lambda _=False, s=step: self.confirm and self.confirm.get('flip') and self.confirm['flip'](s)); nv.addWidget(b)
        self.pm_nav.hide()
        ml.addWidget(self.pm_nav); ml.addWidget(self.pm_reply); ml.addWidget(self.pm_open)
        outer.addWidget(self.p_msgw); self.p_msgw.hide()

    # ---- idle sky scene: grass in the wind, the sun crossing the pill, then the moon, stars and fireflies
    SKY = [(0, (18, 22, 70)), (5.0, (28, 28, 92)), (6.4, (255, 130, 80)), (8.0, (70, 150, 255)), (16.5, (80, 165, 255)),
           (18.2, (255, 110, 120)), (19.4, (110, 60, 170)), (21.0, (24, 26, 80)), (24, (18, 22, 70))]
    def _scene_hour(self):
        h = CFG.get('scene_hour')
        if h is not None: return float(h)
        n = datetime.datetime.now(); return n.hour + n.minute / 60 + n.second / 3600
    def _daylight(self, h=None):
        h = self._scene_hour() if h is None else h
        return max(0.0, min(1.0, (h - 5.8) / 1.4)) * max(0.0, min(1.0, (19.6 - h) / 1.4))
    def _night_eyes(self):
        return False                                   # dragon eyes scrapped (user didn't like them); kept as an off switch
    def _body_xy(self, r, k, R=3.4):
        """Sun / moon position for progress k (0 = rise, 1 = set). Starts in the left corner, ends in the right corner
        (inset from the ends, and clear of the streak flame), vertically centred, and lifts just over the clock as it passes."""
        n, _ = self._streak_count()
        a, b = r.left() + 17, r.right() - (40 if n > 0 else 17)
        x = a + (b - a) * max(0.0, min(1.0, k)); cy = r.center().y()
        try:                                                       # where the clock's digits actually are
            fm = self.p_mid.fontMetrics(); txt = self.p_mid.text() or '88:88'; tl = self.p_mid.mapTo(self, QPoint(0, 0))
            adv = fm.horizontalAdvance(txt); tx0 = tl.x() + (self.p_mid.width() - adv) / 2; tx1 = tx0 + adv
            base = tl.y() + (self.p_mid.height() + fm.ascent() - fm.descent()) / 2; gtop = base + fm.tightBoundingRect(txt).top()
        except Exception: tx0, tx1, gtop = r.center().x() - 20, r.center().x() + 20, cy - 5
        peak = max(r.top() + R + 2.0, gtop - R - 2.4)
        m = R + 6
        if tx0 - m <= x <= tx1 + m: lift = 1.0
        else:
            dd = (tx0 - m - x) if x < tx0 - m else (x - tx1 - m); lift = max(0.0, 1.0 - dd / 18.0); lift = lift * lift * (3 - 2 * lift)
        lift = max(lift, 0.35 * math.sin(math.pi * max(0.0, min(1.0, k))))  # a gentle arc across the day
        return x, cy - (cy - peak) * lift

    def _wet(self):
        """Raining / drizzling / showers / thunderstorm right now: the rain (and lightning) take over the pill."""
        wc = getattr(self, 'wx_code', None)
        return getattr(self, 'rain_level', 0.0) > 0.01 or (wc is not None and (51 <= wc <= 67 or 80 <= wc <= 82 or wc >= 95))
    def _paint_scene(self, p, path, r):
        """Idle pill: sky colour through the day, the sun rising left -> high at noon -> setting right; at night, dragon eyes."""
        h = self._scene_hour(); t = time.time()
        for (h0, c0), (h1, c1) in zip(self.SKY, self.SKY[1:]):
            if h0 <= h <= h1: f = (h - h0) / max(0.01, h1 - h0); sky = [int(c0[i] + (c1[i] - c0[i]) * f) for i in range(3)]; break
        else: sky = list(self.SKY[0][1])
        dl = self._daylight(h)
        p.save(); p.setClipPath(path); p.setPen(Qt.NoPen)
        g = QLinearGradient(0, r.top(), 0, r.bottom()); g.setColorAt(0, QColor(*sky, int(95 * max(dl, 0.35)))); g.setColorAt(1, QColor(*sky, 18)); p.fillRect(r, g)
        if 6.0 <= h < 19.0 and dl > 0.05:                                     # the sun's path across the pill
            k = (h - 6.0) / 13.0
            bx, by = self._body_xy(r, k, 3.2)
            low = 1 - math.sin(math.pi * k)                                    # low = orange sunrise/sunset, high = white-gold
            sc = QColor(255, int(235 - 95 * low), int(160 - 120 * low)); al = min(1.0, dl * 1.5)
            halo = QRadialGradient(QPointF(bx, by), 12); halo.setColorAt(0, QColor(sc.red(), sc.green(), sc.blue(), int(150 * al))); halo.setColorAt(1, QColor(sc.red(), sc.green(), sc.blue(), 0))
            p.setBrush(halo); p.drawEllipse(QPointF(bx, by), 12, 12)
            sc.setAlpha(int(255 * al)); p.setBrush(sc); p.drawEllipse(QPointF(bx, by), 3.2, 3.2)
            import random as _rnd
            slot = int(t // 29); rr = _rnd.Random(slot * 13 + 5)                  # a few birds glide across now and then
            if dl > 0.6 and rr.random() < 0.6:
                t0 = slot * 29 + rr.uniform(1.0, 20.0); u = (t - t0) / 7.5
                if 0.0 <= u <= 1.0:
                    n = rr.choice((2, 3, 3)); yb = r.top() + rr.uniform(7, 11); dirn = rr.choice((1, -1))
                    p.setBrush(Qt.NoBrush)
                    for i in range(n):
                        bxi = (r.left() - 12 + (r.width() + 24) * u if dirn > 0 else r.right() + 12 - (r.width() + 24) * u) - dirn * i * 7
                        byi = yb + (i % 2) * 2.4 + 0.8 * math.sin(t * 1.3 + i)
                        f = 1.7 * math.sin(t * 8.5 + i * 1.9); sz = 3.4 - 0.4 * i
                        wing = QPainterPath(); wing.moveTo(bxi - sz, byi - f * 0.6); wing.quadTo(bxi - sz * 0.45, byi - 1.2 - f * 0.4, bxi, byi)
                        wing.quadTo(bxi + sz * 0.45, byi - 1.2 - f * 0.4, bxi + sz, byi - f * 0.6)
                        a = min(1.0, 4 * min(u, 1 - u) + 0.2)
                        p.setPen(QPen(QColor(20, 30, 50, int(190 * dl * a)), 1.1, Qt.SolidLine, Qt.RoundCap)); p.drawPath(wing)
                    p.setPen(Qt.NoPen)
        if dl < 0.95:                                                            # night: stars + the moon on the same path
            na = 1.0 - dl
            for k3 in range(7):
                sx = r.left() + 12 + (r.width() - 24) * ((k3 * 0.143 + 0.07) % 1.0); sy = r.top() + 6 + (r.height() - 14) * ((k3 * 0.618) % 1.0)
                tw = 0.5 + 0.5 * math.sin(t * (1.1 + k3 * 0.21) + k3 * 2.4)
                p.setBrush(QColor(255, 255, 255, int(na * (40 + 140 * tw)))); p.drawEllipse(QPointF(sx, sy), 0.7 + 0.35 * tw, 0.7 + 0.35 * tw)
            import random as _rnd
            slot = int(t // 17); rr = _rnd.Random(slot * 7 + 1)                  # a shooting star now and then (~every 30 s)
            if na > 0.5 and rr.random() < 0.55:
                t0 = slot * 17 + rr.uniform(1.5, 14.0); u = (t - t0) / 0.85
                if 0.0 <= u <= 1.0:
                    x0 = r.left() + r.width() * rr.uniform(0.35, 0.95); y0 = r.top() + 2
                    ddx, ddy = -r.width() * rr.uniform(0.28, 0.42), r.height() * 0.62
                    hx, hy = x0 + ddx * u, y0 + ddy * u; tu = max(0.0, u - 0.3); tx, ty = x0 + ddx * tu, y0 + ddy * tu
                    fade = math.sin(math.pi * u) * na
                    tg = QLinearGradient(QPointF(tx, ty), QPointF(hx, hy)); tg.setColorAt(0, QColor(255, 255, 255, 0)); tg.setColorAt(1, QColor(255, 255, 255, int(230 * fade)))
                    from PySide6.QtGui import QBrush; p.setPen(QPen(QBrush(tg), 1.3, Qt.SolidLine, Qt.RoundCap)); p.drawLine(QPointF(tx, ty), QPointF(hx, hy)); p.setPen(Qt.NoPen)
                    hg = QRadialGradient(QPointF(hx, hy), 3.5); hg.setColorAt(0, QColor(255, 255, 255, int(255 * fade))); hg.setColorAt(1, QColor(200, 220, 255, 0))
                    p.setBrush(hg); p.drawEllipse(QPointF(hx, hy), 3.5, 3.5)
            if not (6.0 <= h < 19.0):
                k = ((h - 19.0) % 24) / 11.0
                mx, my = self._body_xy(r, k, 3.8)
                halo = QRadialGradient(QPointF(mx, my), 11); halo.setColorAt(0, QColor(210, 220, 255, int(110 * na))); halo.setColorAt(1, QColor(210, 220, 255, 0))
                p.setBrush(halo); p.drawEllipse(QPointF(mx, my), 11, 11)
                moon = QPainterPath(); moon.addEllipse(QPointF(mx, my), 3.8, 3.8); cut = QPainterPath(); cut.addEllipse(QPointF(mx + 2.0, my - 1.3), 3.3, 3.3)
                p.setBrush(QColor(255, 244, 214, int(245 * na))); p.drawPath(moon.subtracted(cut))
        p.restore()

    def _paint_eyes(self, p, path, r, o):
        """Two glowing dragon eyes either side of the time: almond shape, slit pupil, in your theme's colour
        (the keyboard's colour on the RGB Sync theme), with a bright rim so they never melt into the pill."""
        t = time.time(); col = QColor(self.theme_colors()[0])
        if col.lightness() < 70: col = col.lighter(180)
        ph = t % 5.7                                                            # blink every ~6 s (double-blink sometimes)
        blink = 1.0
        for b0 in ((0.0, 0.34) if int(t / 5.7) % 3 == 0 else (0.0,)):
            if b0 <= ph < b0 + 0.18: blink = abs((ph - b0) / 0.09 - 1.0)
        op = o * blink
        try:
            from PySide6.QtGui import QCursor
            mx = self.mapFromGlobal(QCursor.pos()).x(); look = max(-1.0, min(1.0, (mx - r.center().x()) / 400.0))
        except Exception: look = 0.0
        cx, cy = r.center().x(), r.center().y() - 0.5
        A, B = 12.5, 5.8                                                       # half width / half height of each eye
        p.save(); p.setClipPath(path)
        for side in (-1, 1):
            ex = cx + side * 44
            p.save(); p.translate(ex, cy); p.rotate(-side * 14)                  # inner corners dip down: the stare
            if side > 0: p.scale(-1, 1)                                         # mirror the right eye
            halo = QRadialGradient(QPointF(0, 0), A * 1.9); hc = QColor(col); hc.setAlpha(int(175 * o)); halo.setColorAt(0, hc); hc2 = QColor(col); hc2.setAlpha(0); halo.setColorAt(1, hc2)
            p.setPen(Qt.NoPen); p.setBrush(halo); p.drawEllipse(QPointF(0, 0), A * 1.9, A * 1.9)
            if op > 0.04:
                b = B * op
                eye = QPainterPath(); eye.moveTo(-A, 0.6 * b)                   # sharp outer corner (left), pointier inner corner (right)
                eye.cubicTo(-A * 0.55, -b * 1.25, A * 0.45, -b * 1.2, A, 0.2 * b)
                eye.cubicTo(A * 0.5, b * 1.05, -A * 0.5, b * 1.15, -A, 0.6 * b)
                px = look * 3.2 * (1 if side < 0 else -1)                         # mirrored space: flip the look for the right eye
                fill = QRadialGradient(QPointF(px, 0), A * 1.05)
                core = QColor(col); core = QColor(int(core.red() * 0.45 + 255 * 0.55), int(core.green() * 0.45 + 255 * 0.55), int(core.blue() * 0.45 + 255 * 0.55))
                fill.setColorAt(0, core); fill.setColorAt(0.45, col); fill.setColorAt(1, col.darker(175))
                p.setBrush(fill); p.drawPath(eye)
                p.save(); p.setClipPath(eye)
                ring = QRadialGradient(QPointF(px, 0), b * 1.3); ring.setColorAt(0, QColor(0, 0, 0, 90)); ring.setColorAt(1, QColor(0, 0, 0, 0))
                p.setBrush(ring); p.drawEllipse(QPointF(px, 0), b * 1.3, b * 1.3)
                slit = QPainterPath(); sh = b * 1.15; sw = 1.25                 # vertical slit pupil
                slit.moveTo(px, -sh); slit.cubicTo(px + sw, -sh * 0.4, px + sw, sh * 0.4, px, sh); slit.cubicTo(px - sw, sh * 0.4, px - sw, -sh * 0.4, px, -sh)
                p.setBrush(QColor(8, 5, 0)); p.drawPath(slit)
                p.restore()
                rim = QColor(col).lighter(150); rim.setAlpha(int(235 * o))      # bright outline: stays readable on the dark pill
                p.setPen(QPen(rim, 0.9)); p.setBrush(Qt.NoBrush); p.drawPath(eye)
            p.restore()
        p.restore()

    # ---- posting streak: days in a row you've posted (an upload finishing, or a new Short showing up on your channel)
    STREAK = os.path.join(APPDIR, 'streak.json')
    def _streak_data(self):
        try: return json.load(open(self.STREAK, encoding='utf-8'))
        except Exception: return {'days': [], 'last_title': None}
    def _streak_count(self):
        if time.time() - getattr(self, '_streak_t', 0) < 60: return self._streak_n
        days = set(self._streak_data().get('days', [])); d = datetime.date.today(); today = d.isoformat() in days
        if not today: d -= datetime.timedelta(days=1)
        n = 0
        while d.isoformat() in days: n += 1; d -= datetime.timedelta(days=1)
        self._streak_t = time.time(); self._streak_n = (n, today); return self._streak_n
    def mark_posted(self):
        st = self._streak_data(); d = datetime.date.today().isoformat()
        if d in st.get('days', []): return
        st.setdefault('days', []).append(d); st['days'] = st['days'][-400:]
        try: json.dump(st, open(self.STREAK, 'w', encoding='utf-8'))
        except Exception: pass
        self._streak_t = 0; n, _ = self._streak_count()
        self.notify('🔥', f'{n}-day posting streak!' if n > 1 else 'Streak started 🔥', None, None, 2800)
        self.burst(QColor(255, 120, 40), QColor(255, 210, 90), QColor(255, 70, 60), n=55)
    def _paint_streak(self, p, r):
        n, today = self._streak_count()
        if n <= 0: return
        t = time.time(); sz = min(1.25, 0.8 + 0.06 * n) * (1.0 if today else 0.8)
        fx = r.right() - 17; fy = r.bottom() - 6
        p.save(); p.setOpacity(1.0 if today else 0.6)
        glow = QRadialGradient(QPointF(fx, fy - 6 * sz), 14 * sz); glow.setColorAt(0, QColor(255, 130, 40, 120)); glow.setColorAt(1, QColor(255, 130, 40, 0))
        p.setPen(Qt.NoPen); p.setBrush(glow); p.drawEllipse(QPointF(fx, fy - 6 * sz), 14 * sz, 14 * sz)
        for scale, c0, c1 in ((1.0, QColor(255, 60, 30), QColor(255, 150, 40)), (0.68, QColor(255, 140, 30), QColor(255, 210, 80)), (0.38, QColor(255, 230, 150), QColor(255, 255, 230))):
            hh = 15 * sz * scale * (1 + 0.10 * math.sin(t * 13 + scale * 5) + 0.07 * math.sin(t * 7.3)); ww = 5.2 * sz * scale
            tip = 1.6 * math.sin(t * 5.2 + scale * 3) * scale
            fl = QPainterPath(); fl.moveTo(fx - ww, fy - ww * 0.6)
            fl.cubicTo(fx - ww * 1.1, fy - hh * 0.55, fx + tip - ww * 0.2, fy - hh * 0.75, fx + tip, fy - hh)
            fl.cubicTo(fx + tip + ww * 0.3, fy - hh * 0.7, fx + ww * 1.15, fy - hh * 0.5, fx + ww, fy - ww * 0.6)
            fl.cubicTo(fx + ww, fy + ww * 0.3, fx - ww, fy + ww * 0.3, fx - ww, fy - ww * 0.6)
            gg = QLinearGradient(0, fy, 0, fy - hh); gg.setColorAt(0, c0); gg.setColorAt(1, c1); p.setBrush(gg); p.drawPath(fl)
        p.setOpacity(1.0 if today else 0.75); p.setPen(QColor(255, 225, 190)); p.setFont(QFont('Segoe UI', 8, QFont.Black))
        p.drawText(QRectF(fx - 34, r.top(), 24, r.height()), Qt.AlignRight | Qt.AlignVCenter, str(n))
        p.restore()

    def render_pill(self):
        if self.confirm:
            self.p_row.hide(); self.p_msgw.show(); c = self.confirm
            self.pm_nav.setVisible(bool(c.get('flip')))
            room = max(110, self.pill_width() - 20 - 18 - 44 - 12 - (36 if c.get('flip') else 0)
                       - sum(b.sizeHint().width() + 12 for b in (self.pm_reply, self.pm_open)) - 6)
            self.pm_title.setText(self.pm_title.fontMetrics().elidedText('✦ ' + c['title'], Qt.ElideRight, room))
            self.pm_body.setText(self.pm_body.fontMetrics().elidedText(c['body'], Qt.ElideRight, room))
            self.pm_icon.setPixmap(self._confirm_icon(c['title']))
            for b in (self.pm_reply, self.pm_open): b.setMinimumSize(0, 0); b.setMaximumSize(16777215, 16777215); b.setToolTip('')
            self.pm_reply.setStyleSheet('background: rgb(88,101,242); color:white; border: none; border-radius: 11px; padding: 5px 14px;'); self.pm_open.setStyleSheet('border: none; border-radius: 11px; padding: 5px 14px;')
            self.pm_reply.setVisible(True); self.pm_reply.setText(c['btn']); self.pm_open.setText('Cancel')
            return
        self.pm_nav.hide()
        if self.msg:
            self.p_row.hide(); self.p_msgw.show()
            fm = self.pm_title.fontMetrics(); call = self.msg.get('call')
            more = len(getattr(self, 'msg_stack', []))
            kind, where, who = self._msg_source(self.msg['title'])
            col = self._avatar_color(self.msg) or QColor(140, 150, 255)
            name = _html.escape(fm.elidedText(who, Qt.ElideRight, 130))
            place = f" <span style='color:rgba(245,245,247,0.5); font-weight:600;'>in {_html.escape(where[:18])}</span>" if kind != 'dm' else ''
            badge = f" <span style='color:rgba(245,245,247,0.55);'>+{more}</span>" if more else ''
            self.pm_title.setText(f"{'📞 ' if call else ''}<span style='color:{col.name()};'>{name}</span>{place}{badge}")
            self.p_msgw.layout().setContentsMargins(0, 0, 0, self._stack_peek())
            body = self.msg['body'] or ('Calling you' if call else '')
            bfm = self.pm_body.fontMetrics(); bw = sum(b.sizeHint().width() + 12 for b in (self.pm_reply, self.pm_open) if b.isVisibleTo(self.p_msgw) or b is self.pm_open)
            w = max(120, self.pill_width() - 20 - 18 - 44 - 12 - bw - 6); lines = []; rest = body.replace('\n', ' ')
            for i in range(2):                                   # 2-line preview, '…' at the end if it's longer
                if not rest: break
                cut = len(rest)
                while cut > 0 and bfm.horizontalAdvance(rest[:cut]) > w: cut = rest.rfind(' ', 0, cut - 1) if rest.rfind(' ', 0, cut - 1) > 0 else cut - 1
                line, rest = rest[:cut].strip(), rest[cut:].strip()
                if i == 1 and rest: line = bfm.elidedText(line + ' ' + rest, Qt.ElideRight, w)
                lines.append(line)
            self.pm_body.setText('\n'.join(lines))
            pm = self._app_icon({'name': 'Discord', 'launch': 'discord:', 'icon': 'discord:'}) if 'discord' in self.msg['app'].lower() else self._web_badge(self.msg['app'])
            av = self._avatar_for(self.msg) if 'discord' in self.msg['app'].lower() else None
            if self.msg.get('wrap'):
                ga = next((x for x in CFG['apps'] if x['name'].lower() == str(self.msg['wrap']).lower()), None)
                gp = self._app_icon(ga) if ga else QPixmap(); av = rounded(gp, 44, 12) if not gp.isNull() else None
            self.pm_icon.setPixmap(av if av is not None else (rounded(pm, 36, 10) if not pm.isNull() else QPixmap()))
            self.pm_reply.setVisible(call or (not getattr(self, 'replying', False) and not self.msg.get('wrap') and 'discord' in self.msg['app'].lower()))
            if call:                                             # green pick up, red hang up
                for b, bg, g, tip in ((self.pm_reply, 'rgb(48,209,88)', '\uE717', 'Pick up'), (self.pm_open, 'rgb(255,59,48)', '\uE778', 'Decline')):
                    b.setText(g); b.setToolTip(tip); b.setFixedSize(34, 34)
                    b.setStyleSheet(f"QPushButton {{ font-family: '{ICONF}'; font-size: 14px; color: white; background: {bg}; border-radius: 17px; padding: 0; }}"
                                    f" QPushButton:hover {{ background: {bg.replace('rgb', 'rgba').replace(')', ',0.8)')}; }}")
            else:
                for b in (self.pm_reply, self.pm_open): b.setMinimumSize(0, 0); b.setMaximumSize(16777215, 16777215); b.setToolTip('')
                self.pm_reply.setText('Reply'); self.pm_reply.setStyleSheet('background: rgb(88,101,242); color:white; border: none; border-radius: 11px; padding: 5px 14px;'); self.pm_open.setStyleSheet('border: none; border-radius: 11px; padding: 5px 14px;')
                self.pm_open.setText('Nice' if self.msg.get('wrap') else 'Open')
            return
        if (self.recap or self._recap_out) and not self.expanded:
            self.p_msgw.hide(); self.p_row.hide(); return
        self.p_msgw.hide(); self.p_row.show()
        self.p_meter.hide(); self.p_bars.hide(); self.p_left.setPixmap(QPixmap()); self.p_left.setText(''); self.p_left.show()
        cs = getattr(self, 'claude', None)
        self._shown_key = None
        if cs and self._show('claude') and (cs['state'] == 'needs' or self._focus() == 'claude' or (cs['state'] == 'working' and not self.toast and not self.music.get('playing') and not self.timer_end and not self.call)):
            self._shown_key = 'claude'
            el = int(time.time() - cs['t']); proj = f" · {cs['project'][:16]}" if cs.get('project') else ''
            self.p_left.setText('✳'); self.p_left.setStyleSheet('color:#ff9a5c; font-size:15px; font-weight:800;')
            self.p_mid.setText('Claude needs you' if cs['state'] == 'needs' else f'Claude is working  {el // 60}:{el % 60:02d}')   # short: it must fit
            self.p_mid.setToolTip(cs.get('project') or '')
            cu = getattr(self, 'claude_usage', None)
            if cu: self.p_meter.show(); self.p_meter.set(min(1.0, cu['pct'] / 100), QColor(255, 154, 92)); self.p_meter.setToolTip(f"Claude: {cu['pct']}% of your busiest 5-hour window · resets {cu['reset']}")
            return
        dl = getattr(self, 'download', None)
        if dl and self._show('download') and not self.toast:
            self._shown_key = 'download'
            self.p_left.setText('⬇'); self.p_left.setStyleSheet('color:#7cc8ff; font-size:14px; font-weight:800;')
            mb = dl['size'] / 1048576
            if dl.get('done'):
                self.p_left.setText('✓'); self.p_left.setStyleSheet('color:#5dffa0; font-size:15px; font-weight:900;')
                self.p_mid.setText(f"{dl['name'][:24]}  ·  tap to open"); return
            self.p_mid.setText(f"{dl['name'][:20]}  ·  {mb:.0f} MB" + (f"  ·  {dl['speed']:.1f} MB/s" if dl.get('speed') else ''))
            return
        at = CFG.get('post_at')
        if at and 0 < at - time.time() < 6 * 3600 and not self.toast and (self._focus() == 'countdown' or (self._focus() is None and not (self.music.get('playing') or self.timer_end or self.call or getattr(self, 'rendering', None) or getattr(self, 'uploading', None)))):
            self._shown_key = 'countdown'
            left = int(at - time.time()); hh, mm, ss = left // 3600, left % 3600 // 60, left % 60
            self.p_left.setText('⏰'); self.p_left.setStyleSheet('font-size:13px;')
            self.p_mid.setText(f"Post in {hh}:{mm:02d}:{ss:02d}" if hh else f"Post in {mm}:{ss:02d}")
            if left < 600: self.p_meter.show(); self.p_meter.set(1 - left / 600, QColor(255, 200, 90))
            return
        rd = getattr(self, 'rendering', None)
        if rd and self._show('render') and not self.toast and (self._focus() == 'render' or not getattr(self, 'uploading', None)):
            self._shown_key = 'render'
            el = int(time.time() - rd['start']); self.p_left.setText('🎬'); self.p_left.setStyleSheet('font-size:13px;')
            if rd.get('pct') is not None:
                eta = re.sub(r'(\d+)h (\d+)m.*', r'\1h \2m', rd.get('eta') or '')
                self.p_mid.setText(f"{rd['name'][:16]}  {int(rd['pct'] * 100)}%" + (f"  ·  {eta} left" if eta else ''))
                self.p_meter.show(); self.p_meter.set(rd['pct'], QColor(255, 190, 90))
            else:
                self.p_mid.setText(f"Rendering {rd['name'][:22]}  ·  {el // 60}:{el % 60:02d}")
            return
        up = getattr(self, 'uploading', None)
        if up and self._show('upload') and not self.toast:
            self._shown_key = 'upload'
            self.p_left.setText('⬆'); self.p_left.setStyleSheet('color:#ff7aa2; font-size:14px; font-weight:800;')
            marks = {True: '✓', False: '✕', None: '…'}
            short = {'tiktok': 'TT', 'youtube': 'YT', 'instagram': 'IG'}
            self.p_mid.setText(('Posted  ' if up.get('finished') else 'Posting  ') + '   '.join(f"{short[s]} {marks[up['done'].get(s)]}" for s in up['sites']))
            return
        if self.nova_listening or self.nova_thinking:
            self.p_left.setText('✦'); self.p_left.setStyleSheet('color:#b9a6ff; font-size:14px; font-weight:800;')
            if self.nova_thinking:
                self.p_mid.setText('Thinking' + '.' * (1 + int(time.time() * 3) % 3)); self.p_bars.show(); self.p_bars.on = True
            else:
                self.p_mid.setText('Listening…'); self.p_meter.show()
            return
        if self.toast:
            icon, text, level, color = self.toast
            self.p_left.setText(icon); self.p_mid.setText(text)
            if level is not None: self.p_meter.show(); self.p_meter.set(level, color)
        elif self.call and self._show('call'):
            self._shown_key = 'call'
            m, s = divmod(int(time.time() - self.call[1]), 60)
            self.p_left.setText('●'); self.p_left.setStyleSheet('color:#34d378; font-size:12px; font-weight:800;')
            self.p_mid.setText(f"{self.call[0]}  {m}:{s:02d}")
            self.p_bars.show(); self.p_bars.on = True; return
        elif self.timer_end and self._show('timer'):
            self._shown_key = 'timer'
            left = max(0, self.timer_end - time.time()); m, s = divmod(int(left + 0.99), 60)
            self.p_left.setText('⏱'); self.p_mid.setText(f"{m}:{s:02d}"); self.p_meter.show(); self.p_meter.set(left / max(1, self.timer_total), ORANGE)
        elif self.sw_start and self._show('timer'):
            self._shown_key = 'timer'
            el = self.sw_acc + time.time() - self.sw_start; m, s = divmod(int(el), 60)
            self.p_left.setText('⏱'); self.p_mid.setText(f"{m}:{s:02d}")
        elif self.game and self._show('game'):
            self._shown_key = 'game'
            a = next((x for x in CFG['apps'] if x['name'] == self.game[0]), None); pm = self._app_icon(a) if a else QPixmap()
            if not pm.isNull(): self.p_left.setPixmap(rounded(pm, 18, 5))
            mins = int(time.time() - self.game_start) // 60
            self.p_mid.setText(f"{self.game[0]}  ·  {mins // 60}h {mins % 60:02d}m" if mins >= 60 else f"{self.game[0]}  ·  {mins} min")
        elif self.music.get('playing'):
            if not self.art.isNull(): self.p_left.setPixmap(rounded(self.art, 20, 6))
            self.p_mid.setText(self.music.get('title', '')[:24]); self.p_bars.show(); self.p_bars.on = True
        else:
            self.p_mid.roll_to(datetime.datetime.now().strftime('%I:%M').lstrip('0'))
            iw = self.pill_width()
            if getattr(self, '_idle_w', iw) != iw and not self.expanded: QTimer.singleShot(0, self.morph)   # dusk/dawn: widen or shrink
            self._idle_w = iw
        self.p_left.setStyleSheet('font-size:12px; font-weight:700;')
        if self.toast and self.toast[0] == '●' and self.toast[3] is not None:
            self.p_left.setStyleSheet(f'color:{QColor(self.toast[3]).name()}; font-size:12px; font-weight:800;')
        # an empty icon slot still takes up room and nudged the time off-centre, so hide it when there's nothing in it
        pmx = self.p_left.pixmap()
        self.p_left.setVisible(bool(self.p_left.text()) or (pmx is not None and not pmx.isNull()))

    def power_off(self):
        """Red power button: shuts the PC down after a 5-second countdown on the island. Tap the island to cancel."""
        self.power_t = time.time() + 5; self.set_expanded(False)
        if not hasattr(self, 'power_timer'):
            self.power_timer = QTimer(self); self.power_timer.timeout.connect(self._power_tick)
        self.power_timer.start(250); self._power_tick()
    def _power_tick(self):
        t = getattr(self, 'power_t', None)
        if t is None: self.power_timer.stop(); return
        left = t - time.time()
        if left <= 0:
            self.power_timer.stop(); self.power_t = None
            self.notify('⏻', 'Shutting down…', None, RED, 4000)
            subprocess.Popen(['shutdown', '/s', '/t', '0'], creationflags=0x08000000); return
        n = int(left + 0.999)
        if getattr(self, '_power_n', None) != n:
            self._power_n = n; self.toast = None
            self.notify('⏻', f'Shutting down in {n}s  ·  tap to cancel', None, RED, 1300)
    def power_cancel(self):
        self.power_t = None; self._power_n = None
        if hasattr(self, 'power_timer'): self.power_timer.stop()
        self.notify('✓', 'Shutdown cancelled', None, None, 1400)

    def show_recap(self, icon, title, sub, tiles, accent, ms=6000, pix=None):
        """Game recap / nightly summary: the pill itself grows into the card (no separate window), then melts back."""
        if self.expanded: self.set_expanded(False)
        self.recap = (icon, title, sub, [t for t in tiles if t][:4], QColor(accent), pix); self._recap_out = None
        self.recap_t0 = time.time(); self.recap_ms = ms; self.recap_timer.start(ms)
        self.open_timer.stop(); self._hover_to(0); self.render_pill(); self.morph()

    def end_recap(self):
        if not self.recap: return
        self.recap_timer.stop(); self._recap_out = self.recap; self.recap = None
        self.render_pill(); self.morph()
        if self.anim.state() != QPropertyAnimation.Running:
            self._recap_out = None; self.render_pill(); QTimer.singleShot(350, self._flush_toasts)

    def notify(self, icon, text, level=None, color=None, ms=1600):
        """Live-activity pop: the pill stretches to show a message, then shrinks back."""
        if (self.recap or self._recap_out) and not self.expanded:     # a card is up: show this right after it
            q = getattr(self, '_toast_q', []); q.append((icon, text, level, color, ms)); self._toast_q = q[-4:]; return
        self.toast = (icon, text, level, color); self.toast_timer.start(ms); self.render_pill(); self.morph(); self._pulse(self.p_row, 8)
    def _end_toast(self):
        self.toast = None; self.render_pill(); self.morph(); self._pulse(self.p_row, -6)
        if getattr(self, '_toast_q', None): QTimer.singleShot(260, self._flush_toasts)
    def _flush_toasts(self):
        q = getattr(self, '_toast_q', [])
        if q and not self.toast and not self.recap and not self._recap_out: self.notify(*q.pop(0))

    def _pulse(self, wdg, dx=0):
        """Content swap animation: fade up from dim + a small slide, so changes feel alive."""
        if self.expanded or not wdg.isVisible(): return
        fx = QGraphicsOpacityEffect(wdg); wdg.setGraphicsEffect(fx)
        fa = QPropertyAnimation(fx, b'opacity', self); fa.setDuration(280); fa.setStartValue(0.0); fa.setEndValue(1.0); fa.setEasingCurve(QEasingCurve.OutCubic)
        fa.finished.connect(lambda: wdg.setGraphicsEffect(None)); fa.start(QPropertyAnimation.DeleteWhenStopped)
        if dx:
            QTimer.singleShot(0, lambda: self._slide_from(wdg, dx))
    def _slide_from(self, wdg, dx):
        end = wdg.pos(); sa = QPropertyAnimation(wdg, b'pos', self); sa.setDuration(360); sa.setEasingCurve(QEasingCurve.OutBack)
        sa.setStartValue(end + QPoint(dx, 0)); sa.setEndValue(end); sa.start(QPropertyAnimation.DeleteWhenStopped)

    # ---------------------------------------------------------- Nova (voice assistant)
    def nova_woke(self):
        if self.hidden_for_fs: return
        self.nova_listening = True; self.toast = None; self.render_pill(); self.morph(); self._pulse(self.p_row, 8)
        self.burst(QColor(150, 110, 255), QColor(80, 200, 255), n=34)
    def nova_level(self, v):
        if self.nova_listening: self.p_meter.set(v, QColor(185, 166, 255))
    def on_nova_heard(self, text):
        self._chat_turns = 0
        if not re.sub(r'\W', '', text):          # Nova already said "Yeah?" and waited 7 s: you didn't say anything after
            self.nova_listening = False; self.notify('✦', "Didn't catch that", None, None, 1500); return
        self.nova_heard(text, self.nova_cmds.handle, self.nova_reply_say)

    # conversation mode: after Nova answers you, it keeps listening ~6 s so you can reply without "Hey Nova"
    def nova_reply_say(self, text):
        def done():
            asked = text.rstrip().endswith('?')            # Nova asked you something ("Which one?"): hear the answer, no wake word
            if (CFG.get('nova_conversation', False) or asked) and not self.confirm and getattr(self, '_chat_turns', 0) < 4 and getattr(self, 'nova', None):
                self.nova.listen_open()
        self.nova_say(text, on_done=done)
    def on_chat_start(self):
        if self.confirm or self.hidden_for_fs: return
        self.nova_listening = True; self.render_pill(); self.morph()
    def on_chat(self, text):
        self.nova_listening = False
        if self.confirm: self.on_followup(text); return
        if getattr(self, '_await_cmd', False):    # the request after "Hey Nova... (pause)": a normal command
            self._await_cmd = False
            if text.strip(): self.on_nova_heard(text)
            else: self.render_pill(); self.morph()
            return
        if not text.strip(): self.render_pill(); self.morph(); return       # you didn't reply: conversation over
        self._chat_turns = getattr(self, '_chat_turns', 0) + 1
        self.nova_heard(text, lambda t: self.nova_cmds.handle(t, followup=True), self.nova_reply_say)
    def _glyph_tile(self, glyph, bg, fg=QColor(255, 255, 255)):
        pm = QPixmap(72, 72); pm.fill(Qt.transparent); p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.TextAntialiasing)
        p.setPen(Qt.NoPen); p.setBrush(bg); p.drawRoundedRect(QRectF(0, 0, 72, 72), 20, 20)
        p.setPen(fg); p.setFont(QFont(ICONF, 30)); p.drawText(QRectF(0, 0, 72, 72), Qt.AlignCenter, glyph); p.end()
        return rounded(pm, 36, 10)
    def _confirm_icon(self, title):
        """The right picture for a confirm card: Free up = lightning, posting = upload, Claude / Discord = their app icon."""
        t = title.lower()
        def app(name, launch, icon):
            pm = self._app_icon({'name': name, 'launch': launch, 'icon': icon}); return rounded(pm, 36, 10) if not pm.isNull() else None
        if 'background apps' in t or 'free up' in t: return self._glyph_tile('', QColor(40, 225, 190, 60), QColor(143, 245, 220))     # lightning
        if 'post' in t: return self._glyph_tile('', QColor(255, 70, 110, 70), QColor(255, 170, 190))                             # upload
        if 'claude' in t:
            a = next((x for x in CFG['apps'] if x['name'] == 'Claude'), None)
            pm = app(a['name'], a['launch'], a.get('icon', '')) if a else None
            if pm is not None: return pm
        if 'discord' in t or t.startswith('send to') or t.startswith('call '):
            pm = app('Discord', 'discord:', 'discord:')
            if pm is not None: return pm
        if 'shut' in t: return self._glyph_tile('', QColor(255, 59, 48, 70), QColor(255, 140, 130))
        return self._glyph_tile('', QColor(255, 255, 255, 30))                                                             # check mark

    def ask_confirm(self, title, body, btn, fn, done_msg, **extra):
        """Messages / calls: show a card AND ask out loud; you answer by voice (yes/no) or with the buttons.
        extra: flip=fn(step) adds up / down buttons that swap what the card is about (e.g. which video to post)."""
        flipping = bool(self.confirm and extra.get('flip'))
        self.confirm = {'title': title, 'body': body, 'btn': btn, 'fn': fn, 'done': done_msg, **extra}
        if flipping:                                                # same card, next video: just redraw, no new question
            self.render_pill(); self._confirm_timer.start(20000); return
        self.nova_listening = False; self.render_pill(); self.morph(); self._pulse(self.p_msgw, 0)
        q = f"{title.rstrip('?')}: {body.strip('“”')}. Should I?" if body and not body.startswith('Say') else title
        say = getattr(self, 'nova_say', None)
        if say: say(q)
        QTimer.singleShot(int(900 + 75 * len(q)), lambda: self.confirm and getattr(self, 'nova', None) and self.nova.listen_once())
        self._confirm_timer = QTimer(self, singleShot=True); self._confirm_timer.timeout.connect(lambda: self.confirm and self.confirm_no(quiet=True)); self._confirm_timer.start(20000)

    def on_followup(self, text):
        if not self.confirm: return
        t = text.lower()
        if re.search(r"(yes|yeah|yep|yup|sure|send|do it|go ahead|ok|okay|call|confirm|bet)", t): self.confirm_yes()
        elif re.search(r"(no|nah|nope|cancel|don't|stop|wait)", t): self.confirm_no()
        elif not t.strip():                                        # heard nothing yet: keep listening until the card times out
            QTimer.singleShot(300, lambda: self.confirm and getattr(self, 'nova', None) and self.nova.listen_once())
        else:
            self.notify('✦', 'Tap Send or Cancel', None, None, 1600)

    def confirm_yes(self):
        c = self.confirm; self.confirm = None
        if not c: return
        self.render_pill(); self.morph()
        try: c['fn']()
        except Exception: pass
        self.notify('✦', c['done'][:40], None, None, 2000); getattr(self, 'nova_say', lambda x: None)(c['done'])

    def confirm_no(self, quiet=False):
        self.confirm = None; self.render_pill(); self.morph()
        if not quiet: self.notify('✦', 'Cancelled', None, None, 1400); getattr(self, 'nova_say', lambda x: None)('Cancelled.')

    def on_brain_relay(self, prompt):
        key = CFG.get('gemini_key', '')
        if not key: self.on_brain_done(json.dumps({'say': "I need my Gemini key to summarise that.", 'actions': []})); return
        if not self.nova_thinking: self.nova_thinking = True; self.render_pill(); self.morph()
        threading.Thread(target=self.nova_cmds._brain_job, args=(prompt, key), daemon=True).start()

    def on_announce(self, text):
        self.notify('✦', text[:44], None, None, max(3500, 70 * len(text))); getattr(self, 'nova_say', lambda x: None)(text)
        self.burst(QColor(150, 110, 255), QColor(80, 200, 255), n=44)

    def on_nova_dismissed(self):
        self.nova_listening = False; self.render_pill(); self.morph()   # false alarm: quietly stand down
    def on_nova_failed(self, err): self.nova_listening = False; self.notify('⚠', err[:40], None, None, 3000)
    def nova_heard(self, text, reply_fn, say_fn):
        self.nova_listening = False
        if not text: self.notify('✦', "Didn't catch that", None, None, 1500); return
        self.notify('✦', f'“{text[:34]}”', None, None, 1400)
        def act():
            reply = reply_fn(text)
            if reply == '': return
            if reply is None:            # handed to the brain: show "Thinking..." until it answers
                self.nova_thinking = True; self.render_pill(); self.morph()
                self._think_tick = QTimer(self); self._think_tick.timeout.connect(lambda: self.nova_thinking and not self.toast and self.render_pill()); self._think_tick.start(330)
                return
            self.notify('✦', reply[:40], None, None, max(1800, 60 * len(reply))); say_fn(reply)
        QTimer.singleShot(350, act)

    def on_brain_done(self, js):
        self.nova_thinking = False
        if getattr(self, '_think_tick', None): self._think_tick.stop()
        try: d = json.loads(js)
        except Exception: d = {'say': "Sorry, I got confused.", 'actions': []}
        say = str(d.get('say') or '').strip()
        had_confirm = bool(self.confirm)
        try: self.nova_cmds.run_actions(d.get('actions') or [])
        except Exception: pass
        if self.confirm and not had_confirm: return      # an action is asking "should I?" - let that question be heard
        if say:
            self.notify('✦', say[:44], None, None, max(2200, 65 * len(say))); self.nova_reply_say(say)
        else: self.render_pill(); self.morph()

    # ---------------------------------------------------------- Discord messages / calls
    def game_ping(self, glyph, text, color=None):
        if self.hidden_for_fs and self.gamebar.isVisible(): self.gamebar.show_ping(glyph, text, color); return True
        return False

    # ---- Discord calls: Discord's DM list marks a chat with a live call, so Holo Island knows WHO is calling
    # ---- desktop icons: put them back in your category rows whenever the screen setup changes (laptop <-> monitor)
    def _screens_sig(self):
        p = QGuiApplication.primaryScreen(); g = p.geometry() if p else QRect()
        return (len(QGuiApplication.screens()), p.name() if p else '', g.width(), g.height())
    def _screens_check(self):
        sig = self._screens_sig(); old = getattr(self, '_scr_sig', None); self._scr_sig = sig
        if old is not None and sig != old:
            QTimer.singleShot(6000, self.desktop_tidy)          # give Windows a moment to finish moving things
            QTimer.singleShot(1500, self._place)          # give Windows a moment to finish moving things
    def desktop_tidy(self):
        if not os.path.exists(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'desktop_layout.py')): return   # optional add-on
        try:
            here = os.path.dirname(os.path.abspath(__file__))
            pyw = os.path.join(os.path.dirname(sys.executable), 'pythonw.exe')
            subprocess.Popen([pyw if os.path.exists(pyw) else sys.executable, os.path.join(here, 'desktop_layout.py')], cwd=here, creationflags=0x08000000)
            self._game_log('desktop icons re-arranged (screen change)')
        except Exception: pass

    def _discord_call_watch(self):
        import nova_agent as ag
        while True:
            try: res = ag.discord_calls()
            except Exception: res = None
            self.ui.emit(lambda res=res: self._on_discord_calls(res))
            time.sleep(2.5)
    def _on_discord_calls(self, res):
        self._dc_ok = res is not None and time.time()
        if res is None: return
        now = set(res['calls']); prev = getattr(self, '_dc_prev', None); self._dc_prev = now
        m = self.msg if (self.msg or {}).get('call') else None
        if m and (res['in_call'] or (m.get('caller') and m['caller'] not in now)): self._end_msg(); return   # answered / ended
        if prev is None or res['in_call']: return
        seen = getattr(self, '_dc_seen', {})
        for name in now - prev:
            if time.time() - seen.get(name, 0) < 120: continue
            seen[name] = time.time(); self._dc_seen = seen; self._ring_last = time.time()
            self._show_call(name)
    def _show_call(self, name):
        try:
            with open(os.path.join(APPDIR, 'call_log.txt'), 'a', encoding='utf-8') as f: f.write(time.strftime('%Y-%m-%d %H:%M:%S ') + f'call: {name}\n')
        except Exception: pass
        if self.hidden_for_fs and self.gamebar.isVisible():
            self.gamebar.show_ping('●', f'{name} is calling', QColor(48, 209, 88)); return
        self.on_message({'app': 'Discord', 'title': name, 'body': 'Calling you on Discord', 'call': True, 'caller': name, 'id': f'call{int(time.time())}'})
        self.msg_timer.start(30000)
    def call_answer(self):
        name = (self.msg or {}).get('caller'); self._end_msg(); self.notify('📞', f'Joining {name}…' if name else 'Opening Discord…', None, QColor(48, 209, 88), 1800)
        def job():
            ok = False
            try:
                import nova_agent as ag; ok = ag.discord_answer(name)
            except Exception: pass
            # joined in the background: you stay where you are. Only if it couldn't press Join, bring Discord up.
            self.ui.emit(lambda: self.notify('📞', f'In a call with {name}', None, QColor(48, 209, 88), 2200) if ok else (self.open_msg_app(), self.notify('📞', 'Tap Join in Discord', None, None, 2200)))
        threading.Thread(target=job, daemon=True).start()
    def call_decline(self):
        self._end_msg()
        def job():
            try:
                import nova_agent as ag; ag.discord_decline()
            except Exception: pass
        threading.Thread(target=job, daemon=True).start()

    # ---- Discord rings inside its own window (no Windows notification), so listen for the ring itself
    def _discord_peak(self):
        """Loudness of Discord's own sound right now (0..1), straight from Windows' per-app audio meter."""
        try:
            from pycaw.pycaw import AudioUtilities, IAudioMeterInformation
            peak = 0.0
            for ses in AudioUtilities.GetAllSessions():
                pr = ses.Process
                if pr is not None and pr.name().lower() == 'discord.exe':
                    m = ses._ctl.QueryInterface(IAudioMeterInformation); peak = max(peak, float(m.GetPeakValue()))
            return peak
        except Exception: return 0.0
    def _ring_check(self):
        """A ring = Discord making sound for most of 4 seconds while you're not in a Discord call and not looking at Discord
        (message pings are under a second, so they never count)."""
        import collections
        h = getattr(self, '_ring_hist', None)
        if h is None: h = self._ring_hist = collections.deque(maxlen=20)      # last 10 s, twice a second
        h.append(self._discord_peak() > 0.015)
        if len(h) < 20: return
        v = list(h); before, now = v[:12], v[12:]
        # quiet for 6 s, then sound for most of the next 4 s: a call ringing in (voice chat that's already going never matches)
        if sum(before) > 1 or sum(now) < 6 or not (now[0] or now[1]): return
        if time.time() - getattr(self, '_ring_last', 0) < 40: return
        if getattr(self, '_dc_ok', 0) and time.time() - self._dc_ok < 8: return        # Discord's window is readable: the call watcher handles it (with the name)
        try:
            call = active_call()
            if call and call[0] == 'Discord': return                      # already in a call: that's the call audio
            pid = wt.DWORD(); u32.GetWindowThreadProcessId(u32.GetForegroundWindow(), ctypes.byref(pid))
            if process_name(pid.value) == 'discord.exe': return            # you're looking at Discord: you can see it ringing
        except Exception: pass
        self._ring_last = time.time(); h.clear()
        try:
            with open(os.path.join(APPDIR, 'call_log.txt'), 'a', encoding='utf-8') as f: f.write(time.strftime('%Y-%m-%d %H:%M:%S ') + 'Discord ringing\n')
        except Exception: pass
        self.on_message({'app': 'Discord', 'title': 'Discord', 'body': 'Incoming call', 'id': f'ring{int(time.time())}'})
        if self.msg and self.msg.get('call'): self.msg_timer.start(20000)

    def on_message(self, d):
        try:
            with open(os.path.join(APPDIR, 'strip_log.txt'), 'a', encoding='utf-8') as f:
                f.write(time.strftime('%H:%M:%S ') + f"msg in: hidden={self.hidden_for_fs} strip={self.gamebar.isVisible()} game={bool(self.game)} | {d.get('title', '')}" + chr(10))
        except Exception: pass
        if self.hidden_for_fs and self.game and not self.gamebar.isVisible() and CFG.get('game_bar', True): self.gamebar.start(self.game)
        if self.hidden_for_fs and self.gamebar.isVisible():
            app = d.get('app', '')
            try: who = self._msg_source(d['title'])[2] if 'discord' in app.lower() else d['title']
            except Exception: who = d['title']
            col = QColor(37, 211, 102) if app == 'WhatsApp' else QColor(255, 60, 60) if app == 'YouTube' else (self._avatar_color(d) or QColor(140, 150, 255))
            self.gamebar.show_ping('●', d.get('body', '') or 'sent a message', col, name=who); return
        text = (d['title'] + ' ' + d['body']).lower()
        d['call'] = bool(d.get('call')) or any(k in text for k in ('incoming call', 'is calling', 'calling you', 'started a call'))
        d.setdefault('call', False)
        if self.msg and not self.msg.get('call') and not d['call'] and not getattr(self, 'replying', False):
            self.msg_stack = ([self.msg] + getattr(self, 'msg_stack', []))[:4]          # the older one slides behind
        self.msg = d; self.msg_timer.start(15000 if d['call'] else 9000); self.play_sound('ding')
        self.render_pill(); self.morph(); QTimer.singleShot(120, lambda: self._pulse(self.p_msgw, 0))
        bc = {'WhatsApp': (QColor(37, 211, 102), QColor(140, 255, 190)), 'YouTube': (QColor(255, 40, 40), QColor(255, 140, 140))}.get(d.get('app'), (QColor(88, 101, 242), QColor(140, 150, 255)))
        QTimer.singleShot(260, lambda: self.burst(*bc, n=38))

    def _web_badge(self, app):
        """Little app icon for web notifications: green WhatsApp bubble, red YouTube play button."""
        if app not in ('WhatsApp', 'YouTube'): return QPixmap()
        pm = QPixmap(72, 72); pm.fill(Qt.transparent); p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing); p.setPen(Qt.NoPen)
        if app == 'WhatsApp':
            p.setBrush(QColor(37, 211, 102)); p.drawEllipse(QRectF(4, 4, 64, 64))
            p.setPen(QPen(QColor(255, 255, 255), 5)); p.setBrush(Qt.NoBrush); p.drawEllipse(QRectF(17, 17, 38, 38))
            p.setPen(Qt.NoPen); p.setBrush(QColor(255, 255, 255)); tri = QPainterPath(); tri.moveTo(15, 58); tri.lineTo(21, 43); tri.lineTo(30, 52); tri.closeSubpath(); p.drawPath(tri)
        else:
            p.setBrush(QColor(255, 0, 0)); p.drawRoundedRect(QRectF(2, 14, 68, 46), 14, 14)
            p.setBrush(QColor(255, 255, 255)); tri = QPainterPath(); tri.moveTo(29, 26); tri.lineTo(49, 37); tri.lineTo(29, 48); tri.closeSubpath(); p.drawPath(tri)
        p.end(); return pm

    def open_web_msg(self, app):
        """WhatsApp / YouTube message: jump to that tab in Zen (or open it if there isn't one)."""
        want = 'web.whatsapp.com' if app == 'WhatsApp' else 'studio.youtube.com'
        url = 'https://web.whatsapp.com' if app == 'WhatsApp' else 'https://studio.youtube.com'
        self.msg = None; self.render_pill(); self.morph()
        def job():
            try:
                import nova_agent as ag
                hit = next((el for t, u, el in ag.zen_tabs() if want in (u or '').lower() or app.lower() in (t or '').lower()), None)
                if hit is not None:
                    ag.select_tab(hit); self.ui.emit(lambda: self._focus_running('zen.exe')); return
            except Exception: pass
            subprocess.Popen([r'C:\Program Files\Zen Browser\zen.exe', url])
        threading.Thread(target=job, daemon=True).start()

    def set_privacy(self, mic, cam):
        old = getattr(self, 'priv', None) or {'mic': [], 'cam': []}
        self.priv = {'mic': mic, 'cam': cam}
        new_cam = [a for a in cam if a not in old['cam']]; new_mic = [a for a in mic if a not in old['mic']]
        if new_cam: self.notify('📷', f"{new_cam[0]} is using your camera", None, None, 2200)
        elif new_mic: self.notify('🎙', f"{new_mic[0]} is using your mic", None, None, 2200)
        tip = ([f'Camera: {", ".join(cam)}'] if cam else []) + ([f'Mic: {", ".join(mic)}'] if mic else [])
        self.setToolTip('\n'.join(tip)); self.update()

    def _end_msg(self):
        if getattr(self, 'replying', False): self.msg_timer.start(4000); return   # don't vanish while you're replying
        self.msg = None; self.msg_stack = []; self.render_pill(); self.morph()

    # ---- Discord profile pictures on message cards (grabbed from Discord's DM list, cached in HoloIsland\avatars)
    AVATARS = os.path.join(APPDIR, 'avatars')

    @staticmethod
    def _msg_source(title):
        """'Sam' -> ('dm','Sam'); 'Sam (Squad)' -> ('group','Squad'); 'Sam (#general, Server)' -> ('channel','general')."""
        title = re.sub('[⁦-⁩]', '', title).strip(); m = re.match(r'(.+?) \((.+)\)$', title)
        where = m.group(2).strip() if m else ''; who = m.group(1).strip() if m else title
        if where.startswith('#'): return 'channel', where[1:].split(',', 1)[0].strip(), who
        return ('group' if where else 'dm'), (where or title), who

    def _avatar_for(self, d):
        """Round profile picture (group icon for group chats) with a little Discord badge where the status dot was."""
        try:
            import nova_agent as ag
            kind, where, who = self._msg_source(d['title'])
            names = [where, who] if kind == 'group' else [who]
            path = next((os.path.join(self.AVATARS, ag._squash(n) + '.png') for n in names
                         if os.path.exists(os.path.join(self.AVATARS, ag._squash(n) + '.png'))), None)
            if not path:
                self._refresh_avatars(); return None
            src = QPixmap(path)
            if src.isNull(): return None
            S = 88; out = QPixmap(S, S); out.fill(Qt.transparent); p = QPainter(out); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.SmoothPixmapTransform)
            clip = QPainterPath(); clip.addEllipse(QRectF(0, 0, S, S)); p.setClipPath(clip)
            p.drawPixmap(0, 0, src.scaled(S, S, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)); p.setClipping(False)
            b = 30; br = QRectF(S - b + 2, S - b + 2, b - 2, b - 2)                    # badge covers Discord's status dot
            p.setPen(Qt.NoPen); p.setBrush(QColor(0, 0, 0)); p.drawEllipse(br.adjusted(-3, -3, 3, 3))
            p.setBrush(QColor(88, 101, 242)); p.drawEllipse(br)
            p.setPen(QColor(255, 255, 255)); p.setFont(QFont('Segoe UI Emoji', 11)); p.drawText(br, Qt.AlignCenter, '💬'); p.end()
            out.setDevicePixelRatio(2.0); return out
        except Exception: return None

    def _avatar_color(self, d):
        """The sender's colour: the main colour of their profile picture, made bright enough to read."""
        try:
            import nova_agent as ag
            kind, where, who = self._msg_source(d['title'])
            path = os.path.join(self.AVATARS, ag._squash(who) + '.png')
            if not os.path.exists(path): return None
            img = QImage(path).scaled(8, 8, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            best, score = None, -1
            for y in range(1, 7):
                for x in range(1, 6):
                    c = img.pixelColor(x, y); h, sat, v, _ = c.getHsv()
                    if sat * v > score: best, score = c, sat * v
            h, sat, v, _ = best.getHsv()
            return QColor.fromHsv(max(0, h), min(255, max(110, sat)), 255) if sat > 40 else QColor(235, 235, 245)
        except Exception: return None

    def _refresh_avatars(self, force=False):
        """Grab everyone's picture from Discord's DM list in the background (at most once a minute unless forced)."""
        if not force and time.time() - getattr(self, '_av_t', 0) < 60: return
        self._av_t = time.time()
        def job():
            try:
                import nova_agent as ag
                n = ag.discord_avatars(self.AVATARS)
                try:
                    ppl = ag.discord_presence()
                    self.ui.emit(lambda ppl=ppl: (self.online.set(ppl), self._render_fav_chips()))
                except Exception: pass
                if n and self.msg: self.ui.emit(lambda: self.msg and self.render_pill())
            except Exception: pass
        threading.Thread(target=job, daemon=True).start()

    def _watch_discord_restore(self):
        try:
            import nova_agent as ag; h = ag._app_hwnd('discord'); vis = bool(h) and not u32.IsIconic(h)
        except Exception: return
        if vis and not getattr(self, '_dc_vis', True): QTimer.singleShot(2500, lambda: self._refresh_avatars(True))
        self._dc_vis = vis

    def _stack_peek(self):
        n = len(getattr(self, 'msg_stack', []))
        return 0 if (not n or getattr(self, 'replying', False) or self.confirm) else 7 * min(2, n)

    def next_msg(self, direction=1):
        """Swipe: the top message flies off, the next one slides up from the stack."""
        stack = getattr(self, 'msg_stack', [])
        if stack: self.msg = stack.pop(0); self.msg_timer.start(9000)
        else: self.msg = None
        self.render_pill(); self.morph()
        if self.msg: self._slide_from(self.p_msgw, -70 * direction)

    def open_msg_app(self):
        exe = discord_exe()
        @ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)
        def cb(h, l):
            t = ctypes.create_unicode_buffer(256); u32.GetWindowTextW(h, t, 256)
            if u32.IsWindowVisible(h) and t.value.endswith('Discord'):
                u32.keybd_event(0x12, 0, 0, 0); u32.keybd_event(0x12, 0, 2, 0)    # lets us bring the window forward
                u32.ShowWindow(h, 9); u32.SetForegroundWindow(h); found.append(h); return False
            return True
        found = []; u32.EnumWindows(cb, 0)
        if not found and exe: subprocess.Popen([os.path.expandvars(r'%LOCALAPPDATA%\Discord\Update.exe'), '--processStart', 'Discord.exe'], creationflags=0x08000000)
        self.msg = None; self.render_pill(); self.morph()
        return bool(found)

    def open_reply(self):
        """WhatsApp-style: the island stretches down into a reply field. No typing within 10 s = it folds back by itself."""
        if not self.msg or getattr(self, 'replying', False): return
        if not self.reply_box: self.reply_box = ReplyBox(self.send_reply, self.close_reply, self._reply_typed)
        self.replying = True; self.msg_timer.stop(); self.pm_reply.hide(); self.pm_field.show()
        self.render_pill(); self.morph()
        def place():                                        # after the stretch animation: drop the text box on the field
            if not getattr(self, 'replying', False): return
            r = self.pm_fieldbg.geometry(); tl = self.pm_fieldbg.mapToGlobal(QPoint(0, 0))
            self.reply_box.ask(self.msg, QRect(tl.x(), tl.y() - 1, r.width(), r.height() + 2))
        QTimer.singleShot(440, place)
        self._reply_idle = QTimer(self, singleShot=True); self._reply_idle.timeout.connect(self._reply_timeout); self._reply_idle.start(10000)

    def _reply_typed(self):
        if getattr(self, '_reply_idle', None): self._reply_idle.stop()      # you started typing: stay until you send / Esc

    def _reply_timeout(self):
        if self.reply_box and not self.reply_box.edit.text().strip(): self.close_reply()

    def close_reply(self, sent=False):
        if not getattr(self, 'replying', False): return
        self.replying = False
        if getattr(self, '_reply_idle', None): self._reply_idle.stop()
        if self.reply_box: self.reply_box.hide()
        self.pm_field.hide(); self.pm_reply.show()
        if sent: self.msg = None
        else: self.msg_timer.start(2500)
        self.render_pill(); self.morph()

    def send_reply(self, d, text):
        """Send your reply in Discord: DMs open straight from the DM list; server channels via the '#' quick switcher."""
        self.close_reply(sent=True)
        # Discord's notification title says where the message came from:
        #   "Sam"                    -> a DM with Sam
        #   "Sam (Squad)"            -> the group chat "Squad"  (reply goes to the GROUP, not Sam's DM)
        #   "Sam (#general, Server)" -> a server channel
        title = re.sub('[⁦-⁩]', '', d['title']).strip()
        m = re.match(r'(.+?) \((.+)\)$', title)
        where = m.group(2).strip() if m else ''
        if where.startswith('#'): target = where[1:].split(',', 1)[0].strip()                   # server channel
        else: target = where or title                                                            # group chat name, or the DM person
        if not where.startswith('#') and getattr(self, 'nova_cmds', None):    # DM or group: open it straight from the list, send, go back
            self.nova_cmds._discord_send(target, text); self.notify('✓', f'Replied in {target[:18]}', None, None, 1500); return
        old = QApplication.clipboard().text()
        def keys(*vks):
            for v in vks: u32.keybd_event(v, 0, 0, 0)
            for v in reversed(vks): u32.keybd_event(v, 0, 2, 0)
        def paste(s): self._self_clip_n += 1; QApplication.clipboard().setText(s); keys(0x11, 0x56)
        if not self.open_msg_app(): self.notify('⚠', 'Open Discord first, then reply'); return
        steps = [(450, lambda: keys(0x11, 0x4B)),            # Ctrl+K
                 (300, lambda: paste('#' + target)), (700, lambda: keys(0x0D)),      # '#' = channels only
                 (900, lambda: paste(text)), (250, lambda: keys(0x0D)),
                 (400, lambda: (setattr(self, '_self_clip_n', self._self_clip_n + 1), QApplication.clipboard().setText(old)))]
        t = 0
        for delay, fn in steps: t += delay; QTimer.singleShot(t, fn)
        QTimer.singleShot(t + 100, lambda: self.notify('✓', f'Replied to {target[:18]}', None, None, 1500))

    # ---------------------------------------------------------- panel
    def _build_panel(self):
        self.panel = QWidget(self)
        v = QVBoxLayout(self.panel); v.setContentsMargins(16, 10, 16, 14); v.setSpacing(8)
        nav = QHBoxLayout(); nav.setSpacing(3)
        # (stack index, icon, tooltip) in the order they appear
        self.tab_defs = [(0, G['home'], 'Home'), (6, G['apps'], 'Apps'), (8, G['hub'], 'YouTube & posting'), (3, G['wall'], 'Wallpapers'),
                         (9, G['notes'], 'Quick notes'), (1, G['clip'], 'Clipboard'), (2, G['text'], 'Grab text  (Ctrl+Alt+T)'),
                         (4, G['timer'], 'Timer & stopwatch'), (10, G['devices'], 'Devices & batteries'), (7, G['settings'], 'Settings & themes')]
        self.navbar = NavBar(self._tab_items())
        self.navbar.theme_fn = self.theme_colors; self.navbar.picked.connect(self.go); nav.addStretch(1); nav.addWidget(self.navbar); nav.addStretch(1)
        self.n_title = QLabel(); self.n_title.hide()
        self.n_call = QPushButton(''); self.n_call.setObjectName('chip'); self.n_call.hide()
        self.n_call.setStyleSheet('background: rgba(52,211,120,0.18); color:#7dffb0;'); self.n_call.clicked.connect(self.focus_call_app); nav.addWidget(self.n_call)
        v.addLayout(nav)
        self.stack = QStackedWidget(); v.addWidget(self.stack, 1)
        for page in (self._home(), self._clip_page(), self._text_page(), self._walls_page(), self._timer_page(), self._shelf_page(), self._apps_page(), self._settings_page(), self._hub_page(), self._notes_page(), self._devices_page()):
            self.stack.addWidget(page)
        self.go(0, animate=False); self.panel.hide()

    def _tab_order(self):
        allk = [i for i, _, _ in self.tab_defs]; o = [i for i in CFG.get('tab_order', []) if i in allk]
        return o + [i for i in allk if i not in o]
    def _tab_items(self):
        hid = set(CFG.get('tab_hidden', [])) - {0, 7}; d = {i: (i, g, t) for i, g, t in self.tab_defs}
        return [d[i] for i in self._tab_order() if i not in hid]
    def _apply_tabs(self):
        nb = self.navbar; nb.items = self._tab_items(); nb.tips = [t for _, _, t in nb.items]
        nb.setFixedSize(len(nb.items) * (nb.SLOT + nb.GAP), 30); nb.select(self.stack.currentIndex(), False); nb.update()

    # ---- ✎ on every tab that can be edited
    def _editor_for(self, i):
        eds = getattr(self, '_tile_eds', None)
        if eds is None: eds = self._tile_eds = {}
        if i not in eds:
            src = {6: AppsEdit, 10: DevicesEdit, 4: TimerEdit, 7: TabsEdit}[i](self)
            eds[i] = TileEditor(self, self.stack.widget(i), src)
        return eds[i]
    EDITABLE = (0, 6, 10, 4, 7)
    def _editing(self): return getattr(self, 'home_editing', False) or getattr(self, 'tile_edit_i', None) is not None
    def tab_edit(self):
        i = self.stack.currentIndex()
        if i == 0: self.home_edit(); return
        if i not in self.EDITABLE: return
        if not hasattr(self, 'prompt'): self.prompt = PromptBox(self)
        ed = self._editor_for(i); self.tile_edit_i = i; ed.src.begin(); ed.start(); self._edit_btns()
    def tab_plus(self):
        if self.home_editing: self.home_plus(); return
        i = getattr(self, 'tile_edit_i', None)
        if i is not None: self._editor_for(i).src.plus(); self._edit_btns()
    def tab_done(self):
        if getattr(self, 'home_editing', False): self.home_done()
        i = getattr(self, 'tile_edit_i', None)
        if i is not None:
            ed = self._editor_for(i); ed.stop(); ed.src.done(); self.tile_edit_i = None
            if hasattr(self, 'prompt'): self.prompt.hide()
            self._save_cfg(); self._fit_tab(self.stack.currentIndex())
        self._edit_btns()

    def go(self, i, animate=True):
        if self._editing() and i != self.stack.currentIndex(): self.tab_done()
        old_slot = self.navbar.slot_of(self.stack.currentIndex()) if hasattr(self, 'stack') else 0
        self.navbar.select(i, animate)
        if i == 1: self._render_clips()
        if i == 3 and not self.walls_built: self._build_walls()
        if i == 5: self._render_shelf()
        if i == 6: self._render_apps()
        if i == 7: self._render_settings()
        if i == 8: self._render_hub()
        if i == 9: self._render_notes()
        if i == 10: self._refresh_devices(force=True)
        same = self.stack.currentIndex() == i
        self.stack.setCurrentIndex(i)
        self._fit_tab(i, animate)
        if hasattr(self, 'home_editing'): self._edit_btns()
        if animate and not same:
            # slide in from the side you're moving towards, fading up
            w = self.stack.currentWidget(); d = 1 if self.navbar.slot_of(i) > old_slot else -1
            if i != 0:   # Home fades its cards individually (cascade), so never stack two fades
                fx = QGraphicsOpacityEffect(w); w.setGraphicsEffect(fx)
                fa = QPropertyAnimation(fx, b'opacity', self); fa.setDuration(190); fa.setStartValue(0.0); fa.setEndValue(1.0)
                fa.finished.connect(lambda w=w: w.setGraphicsEffect(None)); fa.start(QPropertyAnimation.DeleteWhenStopped)
            end = w.pos(); sa = QPropertyAnimation(w, b'pos', self); sa.setDuration(260); sa.setEasingCurve(QEasingCurve.OutCubic)
            sa.setStartValue(end + QPoint(36 * d, 0)); sa.setEndValue(end); sa.start(QPropertyAnimation.DeleteWhenStopped)
            if i == 0: self._cascade()

    TAB_H = {0: 238, 2: 210, 3: 320, 4: 205, 7: 330, 8: 290, 10: 238}
    FOOT = 22                                                         # strip at the bottom for the power / Edit buttons, clear of the round corners
    def _tab_h(self, i):
        return self._tab_h0(i) + (self.FOOT if i in self.EDITABLE else 0)
    def _tab_h0(self, i):
        if i == 0: return self._home_h()
        if i == 10 and hasattr(self, 'dev_cards'):
            n = len([k for k in self.dev_cards if k not in CFG.get('dev_hidden', [])]); return 238 if n > 2 else 150
        if i == 6:                                                   # Apps: as tall as its rows (4 per row)
            if getattr(self, 'apps_picker', None) is not None and self.apps_picker.isVisible(): return 330
            rows = max(1, -(-len(CFG.get('apps', [])) // 4))
            return max(200, min(330, 62 + 22 + rows * 79 - 7 + 4))
        if i == 1:                                                   # Clipboard: grows with what's in it
            return max(180, min(300, 62 + 34 + len(getattr(self, 'clips', [])) * 38))
        if i == 9:                                                   # Notes: short when empty
            try: n = len(self._load_notes())
            except Exception: n = 0
            return 180 if n == 0 else max(210, min(300, 62 + 40 + n * 46))
        return self.TAB_H.get(i, 238)
    def _fit_tab(self, i, animate=True):
        h = self._tab_h(i)
        try: self.panel.layout().setContentsMargins(16, 10, 16, 14 + (self.FOOT if i in self.EDITABLE else 0))
        except Exception: pass
        if h == self.PANEL.height(): return
        self.PANEL = QSize(self.PANEL.width(), h)
        if not self.expanded: return
        if not animate or self.anim.state() == QPropertyAnimation.Running and not getattr(self, '_revealed', True):
            self.setGeometry(self.panel_rect()) if not animate else None; self._layout_children(); return
        self.anim.stop(); self.anim.setDuration(300); self.anim.setEasingCurve(QEasingCurve.OutCubic)
        self.anim.setStartValue(self.geometry()); self.anim.setEndValue(self.panel_rect()); self.anim.start()

    def _cascade(self, base_delay=0):
        """Home cards pop in one after another: fade + rise + tiny overshoot."""
        items = []
        for k in self._home_shown():
            if k == 'launch':
                items += [self.fav_row.itemAt(j).widget() for j in range(self.fav_row.count()) if self.fav_row.itemAt(j).widget()]
                if self.game_card.isVisible(): items.append(self.game_card)
            else: items.append(self._home_widget(k))
        if self.callbar.isVisible(): items.append(self.callbar)
        items = [x for x in items if x.isVisible()]
        effects = {}
        for wdg in items:                       # hide them all first so nothing flashes before its turn
            fx = QGraphicsOpacityEffect(wdg); fx.setOpacity(0.0); wdg.setGraphicsEffect(fx); effects[id(wdg)] = fx
        for n, wdg in enumerate(items):
            def run(wdg=wdg):
                fx = effects[id(wdg)]
                if wdg.graphicsEffect() is not fx: return
                fa = QPropertyAnimation(fx, b'opacity', self); fa.setDuration(200); fa.setStartValue(0.0); fa.setEndValue(1.0)
                fa.finished.connect(lambda wdg=wdg: wdg.setGraphicsEffect(None)); fa.start(QPropertyAnimation.DeleteWhenStopped)
                end = wdg.pos(); sa = QPropertyAnimation(wdg, b'pos', self); sa.setDuration(300); sa.setEasingCurve(QEasingCurve.OutBack)
                sa.setStartValue(end + QPoint(0, 14)); sa.setEndValue(end); sa.start(QPropertyAnimation.DeleteWhenStopped)
            QTimer.singleShot(base_delay + n * 30, run)

    # ---- Home
    def _home(self):
        w = QWidget(); outer = QVBoxLayout(w); outer.setContentsMargins(0, 0, 0, 0); outer.setSpacing(8); self.home_page = w
        # left: compact clock / weather / battery
        left = card(); self.home_left = left; lv = QVBoxLayout(left); lv.setContentsMargins(14, 8, 14, 9); lv.setSpacing(1)
        trow = QHBoxLayout(); trow.setSpacing(8)
        self.h_time = QLabel(); self.h_time.setStyleSheet("font-family:'Segoe UI Variable Display'; font-size:26px; font-weight:700;")
        self.h_date = QLabel(); self.h_date.setObjectName('dim'); self.h_date.setStyleSheet('font-size:11px;'); self.h_date.setAlignment(Qt.AlignBottom)
        trow.addWidget(self.h_time); trow.addWidget(self.h_date, 1, Qt.AlignBottom)
        self.h_wx = QLabel('…'); self.h_wx.setStyleSheet('font-size:12px; font-weight:600;')
        brow = QHBoxLayout(); self.h_bat = QLabel(); self.h_bat.setStyleSheet('font-size:11px; color: rgba(245,245,247,0.7);'); self.h_batm = Meter(56, 4)
        brow.addWidget(self.h_bat); brow.addWidget(self.h_batm); brow.addStretch(1)
        for text, fn, bg, fg, tip in (('⚡', self.hub_free_up, 'rgba(40,225,190,0.18)', '#8ff5dc', 'Free up: close background bloat before a match (you confirm first)'),
                                      ('GG', self.hub_done_gaming, 'rgba(255,90,90,0.18)', '#ffb4b4', 'GG: close the game + its launcher')):
            q = QPushButton(text); q.setFixedSize(34, 28); q.setCursor(Qt.PointingHandCursor); q.setToolTip(tip)   # Free up / GG live here
            q.setStyleSheet(f'QPushButton{{background:{bg}; color:{fg}; font-size:{14 if text == "⚡" else 11}px; font-weight:800; border-radius:10px; padding:0;}} QPushButton:hover{{background:{bg.replace("0.18", "0.32")};}}')
            q.clicked.connect(fn); brow.addWidget(q); brow.addSpacing(2)
        brow.addSpacing(4)
        self.online = OnlineRow(self); brow.addWidget(self.online)          # who's online on Discord
        lv.addLayout(trow); lv.addWidget(self.h_wx); lv.addStretch(1); lv.addLayout(brow)
        # right: compact now-playing, tinted with the album colour
        self.media_card = card(); right = self.media_card; rv = QVBoxLayout(right); rv.setContentsMargins(10, 8, 10, 7); rv.setSpacing(4)
        top = QHBoxLayout(); top.setSpacing(9)
        self.m_art = QLabel(); self.m_art.setFixedSize(44, 44); self.m_art.setAlignment(Qt.AlignCenter)
        self.m_art.setStyleSheet('background: rgba(255,255,255,0.08); border-radius: 10px; font-size:18px;'); top.addWidget(self.m_art)
        tv = QVBoxLayout(); tv.setSpacing(0)
        self.m_title = QLabel('Nothing playing'); self.m_title.setStyleSheet('font-size:12px; font-weight:700;')
        self.m_artist = QLabel(''); self.m_artist.setStyleSheet('font-size:11px; color: rgba(245,245,247,0.65);')
        tv.addWidget(self.m_title); tv.addWidget(self.m_artist); tv.addStretch(1); top.addLayout(tv, 1)
        rv.addLayout(top)
        self.m_prog = Meter(200, 3); rv.addWidget(self.m_prog)
        btns = QHBoxLayout(); btns.setSpacing(10); btns.addStretch(1)
        prev = QPushButton(G['prev']); prev.setObjectName('ctl'); prev.clicked.connect(lambda: self.w.submit(self.w.media_cmd('prev')))
        self.play_btn = QPushButton(G['play']); self.play_btn.setObjectName('play'); self.play_btn.clicked.connect(lambda: self.w.submit(self.w.media_cmd('toggle')))
        nxt = QPushButton(G['next']); nxt.setObjectName('ctl'); nxt.clicked.connect(lambda: self.w.submit(self.w.media_cmd('next')))
        for b in (prev, self.play_btn, nxt): btns.addWidget(b)
        btns.addStretch(1); rv.addLayout(btns)
        self.music_card = right                                       # "Now playing" widget (add it from Home's edit mode)
        self.media_card = HomeStatusCard(self, 'claude')
        self.home_widgets = {'clock': left, 'streak': HomeStatusCard(self, 'streak'), 'claude': self.media_card, 'music': self.music_card}
        self.home_grid = QVBoxLayout(); self.home_grid.setSpacing(8); outer.addLayout(self.home_grid)
        # call bar (only during calls)
        self.callbar = QPushButton(''); self.callbar.setStyleSheet('background: rgba(52,211,120,0.18); color:#9dffc4; font-weight:700; border-radius:12px; padding:6px;')
        self.callbar.clicked.connect(self.focus_call_app); self.callbar.hide(); outer.addWidget(self.callbar)
        # game mode card (replaces the quick-launch row while a game is running)
        self.game_card = QFrame(); self.game_card.setObjectName('card'); self.game_card.setFixedHeight(46)
        gl = QHBoxLayout(self.game_card); gl.setContentsMargins(10, 0, 8, 0); gl.setSpacing(9)
        self.g_icon = QLabel(); self.g_icon.setFixedSize(28, 28); gl.addWidget(self.g_icon)
        gv = QVBoxLayout(); gv.setSpacing(0)
        self.g_name = QLabel(); self.g_name.setStyleSheet('font-size:12px; font-weight:700;')
        self.g_stats = QLabel('…'); self.g_stats.setStyleSheet('font-size:10px; color: rgba(245,245,247,0.7);')
        gv.addWidget(self.g_name); gv.addWidget(self.g_stats); gl.addLayout(gv, 1)
        self.g_mic = QPushButton(''); self.g_mic.setObjectName('ctl'); self.g_mic.setToolTip('Mute / unmute your mic'); self.g_mic.clicked.connect(self.toggle_mic); gl.addWidget(self.g_mic)
        self.g_go = QPushButton('Back to game'); self.g_go.setObjectName('chip'); self.g_go.setStyleSheet('background: rgba(255,255,255,0.92); color:black;')
        self.g_go.clicked.connect(self.focus_game); gl.addWidget(self.g_go)
        self.g_gg = QPushButton('GG'); self.g_gg.setObjectName('chip'); self.g_gg.setToolTip('Done gaming: close the game + its launcher')
        self.g_gg.setStyleSheet('background: rgba(255,90,90,0.22); color:#ffb4b4;'); self.g_gg.clicked.connect(self.hub_done_gaming); gl.addWidget(self.g_gg)
        # quick launch: your top 3 (the game card takes its place while a game is running)
        self.launch_w = QWidget(); lv2 = QVBoxLayout(self.launch_w); lv2.setContentsMargins(0, 0, 0, 0); lv2.setSpacing(0)
        favs = QWidget(); self.fav_row = QHBoxLayout(favs); self.fav_row.setContentsMargins(0, 0, 0, 0); self.fav_row.setSpacing(8); self.favs_w = favs
        lv2.addWidget(favs); self.game_card.hide(); lv2.addWidget(self.game_card); self.home_widgets['launch'] = self.launch_w
        outer.addStretch(1)
        self.home_editor = HomeEditor(self, w); self.home_picker = HomePicker(self, w); self.home_editing = False
        QTimer.singleShot(0, self._render_favs); QTimer.singleShot(0, self._home_build)
        return w

    # ---- Home edit mode: ✎ bottom-right -> cards wiggle, red minus removes, drag reorders, + adds, Done saves
    def home_keys(self):
        if CFG.get('home_v', 1) < 2:                                   # streak + Claude used to be one card
            ks0 = CFG.get('home_widgets')
            if ks0 and 'claude' in ks0 and 'streak' not in ks0: i = ks0.index('claude'); CFG['home_widgets'] = ks0[:i] + ['streak'] + ks0[i:]
            CFG['home_v'] = 2
        ks = [k for k in CFG.get('home_widgets', HOME_DEFAULT) if k in HOME_W]
        return list(dict.fromkeys(ks))
    def _home_widget(self, k):
        if k not in self.home_widgets: self.home_widgets[k] = MiniCard(self, k)
        return self.home_widgets[k]
    def _home_shown(self):
        ks = self.home_keys()
        if self.game and 'launch' not in ks: ks = ks + ['launch']          # the game card shows up even if Quick launch isn't on Home
        return ks
    def _home_build(self):
        while self.home_grid.count():
            it = self.home_grid.takeAt(0); lay = it.layout()
            if lay is not None:
                while lay.count():
                    i2 = lay.takeAt(0); wd = i2.widget()
                    if wd is not None and wd not in self.home_widgets.values(): wd.deleteLater()
                lay.deleteLater()
        ks = self._home_shown()
        for k, wd in self.home_widgets.items():
            if k not in ks: wd.hide()
        for r in home_rows(ks):
            hl = QHBoxLayout(); hl.setSpacing(8)
            used = 0
            for k in r:
                u = HOME_UNITS[HOME_W[k][2]]; used += u
                wd = self._home_widget(k); wd.setFixedHeight(HOME_W[k][3]); hl.addWidget(wd, u); wd.show()
            if used < 4: hl.addWidget(QWidget(), 4 - used)
            self.home_grid.addLayout(hl)
        self.game_card.setVisible(bool(self.game)); self.favs_w.setVisible(not self.game)
        if self.expanded and self.stack.currentIndex() == 0: self._fit_tab(0)
    def _home_h(self):
        rows = home_rows(self._home_shown())
        hh = sum(max(HOME_W[k][3] for k in r) for r in rows) + 8 * max(0, len(rows) - 1)
        h = 66 + max(hh, 46)
        if getattr(self, 'home_picker', None) is not None and self.home_picker.isVisible(): h = max(h, 300)
        return h
    def home_set(self, keys):
        CFG['home_widgets'] = list(keys); self._home_build()
        if self.home_editing: QTimer.singleShot(0, self.home_editor.snap)
    def home_remove(self, k):
        self.home_set([x for x in self.home_keys() if x != k])
    def home_add(self, k):
        if k == 'launch': CFG['launch_hidden'] = []; CFG['launch_n'] = 3; self._render_favs()
        ks = self.home_keys() + [k]
        if len(home_rows(ks)) > HOME_MAX_ROWS: self.notify('🧩', 'Home is full · remove a widget first', None, None, 2000); return
        self.home_picker.hide(); self.home_set(ks); self._fit_tab(0)
        if not self.home_editing: self.home_edit()
    def home_reset(self):
        CFG['launch_hidden'] = []; CFG['launch_n'] = 3; self._render_favs()
        self.home_picker.hide(); self.home_editor.forget_launch(); self.home_set(list(HOME_DEFAULT)); self._fit_tab(0)
    def launch_names(self):
        return [getattr(self.fav_row.itemAt(j).widget(), 'app_name', '') for j in range(self.fav_row.count()) if self.fav_row.itemAt(j).widget()]
    def home_pin_app(self, name):
        """Apps tab of the Home picker: put this app in Quick launch (up to 4)."""
        keys = self.home_keys(); on = 'launch' in keys
        n = int(CFG.get('launch_n', 3)) if on else 0
        if on and name not in self.launch_names() and n >= 4: self.notify('🚀', 'Quick launch is full · remove an app first', None, None, 2000); return
        CFG['launch_hidden'] = [x for x in CFG.get('launch_hidden', []) if x != name]
        CFG['launch_pinned'] = [name] + [x for x in CFG.get('launch_pinned', []) if x != name]
        if not on: keys = keys + ['launch']; CFG['launch_hidden'] = []
        CFG['launch_n'] = min(4, n + 1) if on else max(1, n + 1)
        self._render_favs(); self.home_editor.forget_launch(); self.home_set(keys); self._fit_tab(0)
        self.home_picker.show_cat('Apps'); self.notify('🚀', f'{name} added to Quick launch', None, None, 1400)
    def home_launch_hide(self, name):
        """Red minus on a Quick launch app: take it off (the row gets one shorter; the last one removes the row)."""
        hid = CFG.setdefault('launch_hidden', [])
        if name not in hid: hid.append(name)
        CFG['launch_pinned'] = [x for x in CFG.get('launch_pinned', []) if x != name]
        n = max(0, int(CFG.get('launch_n', 3)) - 1); keys = self.home_keys()
        if n == 0: keys = [k for k in keys if k != 'launch']; n = 3
        CFG['launch_n'] = n; self._render_favs(); self.home_editor.forget_launch(); self.home_set(keys)
    def home_edit(self):
        if self.stack.currentIndex() != 0: return
        self.home_editing = True; self.home_editor.start(); self._edit_btns()
    def home_done(self):
        if not self.home_editing: return
        self.home_editing = False; self.home_picker.hide(); self.home_editor.stop(); self._save_cfg(); self._edit_btns(); self._fit_tab(0)
    def home_plus(self):
        if self.home_picker.isVisible(): self.home_picker.hide()
        else: self.home_picker.open()
        self._fit_tab(0); QTimer.singleShot(330, lambda: self.home_picker.isVisible() and self.home_picker.setGeometry(self.home_page.rect()))
    def _edit_btns(self):
        """✎ in the bottom-right corner of Home; while editing it becomes  +  Done."""
        if not hasattr(self, 'e_edit'):
            self.e_edit = QPushButton('Edit', self.panel); self.e_plus = QPushButton('+', self.panel); self.e_done = QPushButton('Done', self.panel)
            base = 'QPushButton {{ border-radius:11px; padding:0; font-weight:800; {} }} QPushButton:hover {{ {} }}'
            self.e_edit.setStyleSheet(base.format('background: rgba(255,255,255,0.10); color: rgba(245,245,247,0.8); font-size:10px;', 'background: rgba(255,255,255,0.22); color:white;'))
            self.e_plus.setStyleSheet(base.format('background: rgba(255,255,255,0.16); color:white; font-size:15px;', 'background: rgba(255,255,255,0.28);'))
            self.e_done.setStyleSheet(base.format('background: rgba(255,255,255,0.94); color:black; font-size:11px;', 'background: white;'))
            for b, w in ((self.e_edit, 40), (self.e_plus, 22), (self.e_done, 48)):
                b.setFixedSize(w, 22); b.setCursor(Qt.PointingHandCursor)
            self.e_edit.setToolTip('Edit this tab'); self.e_plus.setToolTip('Add')
            self.e_edit.clicked.connect(self.tab_edit); self.e_plus.clicked.connect(self.tab_plus); self.e_done.clicked.connect(self.tab_done)
            self.e_power = QPushButton('\uE7E8', self.panel); self.e_power.setFixedSize(22, 22); self.e_power.setCursor(Qt.PointingHandCursor)
            self.e_power.setToolTip('Shut down (5 seconds to cancel)')
            self.e_power.setStyleSheet(f"QPushButton {{ font-family: '{ICONF}'; font-size: 10px; border-radius: 11px; padding: 0; background: rgba(255,59,48,0.20); color: #ff6b61; }}"
                                       " QPushButton:hover { background: rgba(255,59,48,0.85); color: white; }")
            self.e_power.clicked.connect(self.power_off)
        i = self.stack.currentIndex(); ok = i in self.EDITABLE; ed = self._editing()
        ti = getattr(self, 'tile_edit_i', None)
        plus = self.home_editing or (ti is not None and self._editor_for(ti).src.has_plus())
        self.e_edit.setVisible(ok and not ed); self.e_plus.setVisible(ed and plus); self.e_done.setVisible(ed)
        self.e_power.setVisible(i == 0 and not ed); self.e_power.move(14, self.panel.height() - 30); self.e_power.raise_()
        W, H = self.panel.width(), self.panel.height()
        self.e_edit.move(W - 54, H - 30); self.e_done.move(W - 62, H - 30); self.e_plus.move(W - 88, H - 30)
        for b in (self.e_edit, self.e_plus, self.e_done): b.raise_()

    # ---- Hub: live YouTube dashboard + quick actions (Nova's reliable parts, as buttons)
    @property
    def YT_CHANNEL(self):
        """Your channel from config ("yt_channel"): '@handle', 'channel/UC...' or the full link."""
        ch = str(CFG.get('yt_channel', '') or '').strip()
        ch = re.sub(r'^(https?://)?(www\.|m\.)?youtube\.com/', '', ch).strip('/')
        return ch
    def ask_yt_channel(self):
        if not hasattr(self, 'prompt'): self.prompt = PromptBox(self)
        def done(t):
            if t.strip(): CFG['yt_channel'] = t.strip(); self._save_cfg(); self._refresh_stats(force=True)
        self.prompt.ask('Your YouTube channel', CFG.get('yt_channel', ''), done, '@yourhandle or channel link')
    YT_HIST = os.path.join(APPDIR, 'yt_history.json')

    def _hub_page(self):
        self.ui.connect(lambda fn: fn())                      # background threads hand UI updates back to the GUI thread
        w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(7)
        # big live numbers
        top = QHBoxLayout(); top.setSpacing(8)
        self.yt_subs = StatTile('Subscribers'); self.yt_views = StatTile('Total views'); self.yt_live = StatTile('Latest Short')
        for t in (self.yt_subs, self.yt_views, self.yt_live): top.addWidget(t, 1)
        v.addLayout(top)
        # graph: latest Shorts' views as glowing bars + your growth line (fills in as the island samples)
        self.yt_chart = StatsChart(self.theme_colors); v.addWidget(self.yt_chart, 1)
        # quick actions
        row = QHBoxLayout(); row.setSpacing(6)
        def chip(text, fn, bg, fg, tip):
            b = QPushButton(text); b.setObjectName('chip'); b.setStyleSheet(f'background:{bg}; color:{fg}; font-weight:700;')
            b.setToolTip(tip); b.clicked.connect(fn); row.addWidget(b); return b
        self.post_btn = chip('⬆ Post', self.hub_post_menu, 'rgba(255,70,110,0.85)', 'white', 'Post your latest video (you pick sites, then confirm)')
        chip('🔎 Tabs', self.open_tab_search, 'rgba(255,255,255,0.12)', 'white', 'Find a Zen tab  (Ctrl+Alt+Z)')
        chip('⏰', self.open_schedule, 'rgba(255,200,90,0.18)', '#ffd98a', 'Upload countdown: pick when you want to post')
        row.addStretch(1)
        self.yt_upd = QLabel(''); self.yt_upd.setObjectName('dim'); self.yt_upd.setStyleSheet('font-size:10px;'); row.addWidget(self.yt_upd)
        v.addLayout(row)
        self._stats_t = 0; self.yt = {}
        try: self.yt_hist = json.load(open(self.YT_HIST, encoding='utf-8'))
        except Exception: self.yt_hist = []
        QTimer.singleShot(3000, self._refresh_stats)
        st = QTimer(self); st.timeout.connect(self._refresh_stats); st.start(5 * 60 * 1000)          # every 5 min
        return w

    def _short_tag(self, title):
        """Short keyword for a Short: 'Day 5' / 'Part 5' / 'Ep 2' (from the title, or from the matching video in your Stories
        folder), else its 2-3 most telling words."""
        m = re.search(r'(?i)\b(day|part|pt|ep|episode)\s*\.?\s*(\d+)', title)
        if m: return f"{'Ep' if m.group(1).lower().startswith('ep') else 'Part' if m.group(1).lower() in ('part', 'pt') else 'Day'} {m.group(2)}"
        stop = {'he', 'she', 'i', 'a', 'an', 'the', 'my', 'his', 'her', 'got', 'gets', 'get', 'is', 'to', 'of', 'and', 'you', 'your', 'what', 'if', 'in', 'on', 'it', 'this', 'that', 'for', 'with'}
        words = [w for w in re.findall(r"[A-Za-z0-9']+", title) if w.lower() not in stop]
        cache = getattr(self, '_tag_cache', {})
        if title in cache: return cache[title]
        tag = ' '.join(words[:3]) or title[:18]
        try:                                                              # match it to your Stories files: '... - Day 5 - Low Taper Fade.mp4'
            root = CFG.get('videos_dir', ''); want = {w.lower() for w in words}
            for dp, _, fs in os.walk(root):
                for f in fs:
                    mm = re.search(r'(?i)-\s*(day|ep|part)\s*(\d+)\s*-\s*(.+?)\.mp4$', f)
                    if mm and len(want & {w.lower() for w in re.findall(r"[A-Za-z0-9']+", mm.group(3))}) >= 2:
                        tag = f"{mm.group(1).title()} {mm.group(2)}"; raise StopIteration
        except StopIteration: pass
        except Exception: pass
        cache[title] = tag; self._tag_cache = cache; return tag

    def _render_hub(self):
        if self.yt: self._show_stats(animate=True)
        if time.time() - self._stats_t > 120: self._refresh_stats(force=True)

    def render_update(self, info):
        """Called by the render watcher: info = {'name','start'} while rendering, {'done': path} when it's finished."""
        if info.get('done'):
            label = (self.rendering or {}).get('name') or 'Video'; start = (self.rendering or {}).get('start', time.time() - 60)
            self.rendering = None; path = info['done']; name = os.path.splitext(os.path.basename(path))[0]
            seen = getattr(self, '_offered', set())
            if path.lower() in seen: return
            seen.add(path.lower()); self._offered = seen
            self.burst(QColor(255, 200, 110), QColor(255, 120, 80), QColor(255, 255, 255), n=56)
            ask = lambda nm: self.ask_confirm(f'{label} is ready: post it?', nm[:40], 'Post',
                             lambda: self._hub_cmd('social_upload', 'post my latest video to tiktok and youtube and instagram'), 'Getting it ready…')
            if name.lower() in ('picture', 'out', 'video', 'render'):
                # series: the render is only the picture; wait for the finished video (sound + caption) to land in Stories
                self.notify('🎬', f'{label} rendered · adding sound', None, None, 3000)
                def wait_final():
                    root = CFG.get('videos_dir', '')
                    for _ in range(80):
                        time.sleep(3)
                        best = None
                        for dp, _, fs in os.walk(root):
                            for f in fs:
                                fp = os.path.join(dp, f)
                                if f.lower().endswith('.mp4') and os.path.getmtime(fp) > start and os.path.exists(os.path.splitext(fp)[0] + '.caption.txt'):
                                    best = fp
                        if best: self.ui.emit(lambda b=best: ask(os.path.splitext(os.path.basename(b))[0])); return
                    self.ui.emit(lambda: self.notify('🎬', f'{label} rendered', None, None, 3000))
                threading.Thread(target=wait_final, daemon=True).start()
            else: ask(name)
        elif info.get('failed'): self.rendering = None; self.notify('🎬', 'Render stopped', None, None, 2200)
        else: self.rendering = info
        self.render_pill(); self.morph()

    def _set_rain(self, lvl, soon_slots):
        was = getattr(self, 'rain_level', 0.0); self.rain_level = lvl
        if lvl > 0 and was == 0:
            self.notify('🌧', 'Raining now' if soon_slots is None else f'Rain in ~{max(5, soon_slots * 15)} min', None, None, 3500)
        if lvl == 0: self.drops = []

    def claude_update(self, st):
        """From the Claude Code hooks (claude_hook.py): working / needs / done."""
        if st['state'] in ('done', 'needs') and (not getattr(self, 'claude', None) or self.claude['state'] != st['state']):
            self.game_ping('✳', 'Claude finished' if st['state'] == 'done' else 'Claude needs you', QColor(255, 154, 92))
        if st['state'] == 'done':
            if getattr(self, 'claude', None): self._daily_add('claude')
            self.claude = None
            self.notify('✳', ('Claude finished' + (f" · {st['project'][:18]}" if st.get('project') else '')), None, None, 3500)
            self.burst(QColor(255, 154, 92), QColor(255, 210, 160), n=30)
        else:
            if st['state'] == 'needs' and (not getattr(self, 'claude', None) or self.claude['state'] != 'needs'):
                self.burst(QColor(255, 120, 60), QColor(255, 220, 180), n=40)
            self.claude = st if st['state'] == 'needs' else {**st, 't': (self.claude['t'] if getattr(self, 'claude', None) and self.claude['state'] == 'working' else st['t'])}
        self.render_pill(); self.morph()

    def upload_update(self, sites=None, site=None, ok=None, finished=False):
        if sites is not None: self.uploading = {'sites': sites, 'done': {s: None for s in sites}}; self.glow = max(self.glow, 0.6)
        up = getattr(self, 'uploading', None)
        if not up: return
        if site: up['done'][site] = ok; self.burst(QColor(80, 230, 140) if ok else QColor(255, 90, 90), QColor(255, 255, 255), n=26)
        if finished:
            up['finished'] = True
            if any(v for v in up['done'].values()): self.mark_posted(); self._daily_add('uploads')
            if all(up['done'].values()): self.burst(QColor(255, 70, 110), QColor(255, 210, 120), QColor(120, 200, 255), n=60)
            QTimer.singleShot(5000, lambda: (setattr(self, 'uploading', None), self.render_pill(), self.morph()))
        self.render_pill(); self.morph()

    def _hub_cmd(self, fn_name, text):
        cmds = getattr(self, 'nova_cmds', None)
        if not cmds: self.notify('⚠', "Island actions didn't load"); return
        m = re.search(r'.*', text)
        try: r = getattr(cmds, fn_name)(m, text)
        except Exception as e: r = f"That didn't work: {str(e)[:40]}"
        self.set_expanded(False)
        if r: self.notify('✦', str(r)[:44], None, None, max(2200, 60 * len(str(r))))

    MEDAL = os.path.expandvars(r'%LOCALAPPDATA%\Medal\current\Medal.exe')
    def _ensure_medal(self):
        """Medal no longer starts with Windows: open it when a game starts (or on Free up) so clips are ready."""
        try:
            import psutil
            if any((pr.info['name'] or '').lower() == 'medal.exe' for pr in psutil.process_iter(['name'])): return
            if os.path.exists(self.MEDAL): subprocess.Popen([self.MEDAL], cwd=os.path.dirname(self.MEDAL), creationflags=0x00000008)
        except Exception: pass
    def hub_free_up(self): self._ensure_medal(); self._hub_cmd('free_up', 'free up for gaming')
    def hub_done_gaming(self): self._hub_cmd('done_gaming', "i'm done gaming")

    def hub_post_menu(self):
        """Pick the sites, then Post (the confirm card still shows the video + caption before anything goes up)."""
        m = QMenu(self); m.setStyleSheet('QMenu{background:#0b0b0f; color:white; border:1px solid rgba(255,255,255,0.15); border-radius:10px; padding:6px;}'
                                         'QMenu::item{padding:6px 18px; border-radius:6px;} QMenu::item:selected{background:rgba(255,255,255,0.12);}')
        self._post_sites = getattr(self, '_post_sites', {'tiktok': True, 'youtube': True, 'instagram': True})
        for key, name in (('tiktok', 'TikTok'), ('youtube', 'YouTube Shorts'), ('instagram', 'Instagram Reels')):
            a = QAction(name, m); a.setCheckable(True); a.setChecked(self._post_sites[key])
            a.toggled.connect(lambda on, k=key: self._post_sites.__setitem__(k, on)); m.addAction(a)
        m.addSeparator(); go = QAction('⬆  Post latest video', m); m.addAction(go)
        go.triggered.connect(lambda: self._hub_cmd('social_upload', 'post my latest video to ' +
                                                   ' and '.join(k for k, on in self._post_sites.items() if on)) if any(self._post_sites.values())
                             else self.notify('⚠', 'Pick at least one site'))
        m.popup(self.post_btn.mapToGlobal(QPoint(0, self.post_btn.height() + 4)))

    def _refresh_stats(self, force=False):
        """Public numbers from your channel page (exact: subs, total views, every Short's views). No AI guessing."""
        if not self.YT_CHANNEL:                              # no channel set yet: ask once when you open the YouTube tab
            if self.expanded and self.stack.currentIndex() == 8 and not getattr(self, '_yt_asked', False): self._yt_asked = True; self.ask_yt_channel()
            return
        if not force and time.time() - self._stats_t < 240: return
        self._stats_t = time.time()
        def job():
            try:
                cmds = self.nova_cmds
                about = cmds._get(f'https://www.youtube.com/{self.YT_CHANNEL}/about')
                num = lambda pat, s: int(re.sub(r'\D', '', re.search(pat, s).group(1))) if re.search(pat, s) else None
                subs = num(r'"subscriberCountText":"([\d,]+) subscribers?"', about) or num(r'([\d,]+) subscribers', about)
                views = num(r'"viewCountText":"([\d,]+) views"', about)
                vids = num(r'"videoCountText":"([\d,]+) videos?"', about)
                sh = cmds._get(f'https://www.youtube.com/{self.YT_CHANNEL}/shorts')
                shorts = []
                for t, n in re.findall(r'"accessibilityText":"((?:[^"\\]|\\.)*?), ([\d.,]+[KM]?) views', sh)[:12]:
                    k = n.upper(); val = float(k[:-1].replace(',', '')) * (1000 if k.endswith('K') else 1e6) if k[-1] in 'KM' else float(k.replace(',', ''))
                    shorts.append((json.loads('"' + t + '"'), int(val)))
                uploads = []                                      # every upload, newest first (normal videos too), from the channel's feed
                try:
                    import xml.etree.ElementTree as ET
                    cid = (re.findall(r'"externalId":"(UC[\w-]{22})"', about) or re.findall(r'"channelId":"(UC[\w-]{22})"', about) or [''])[0]
                    if cid:
                        ns = {'a': 'http://www.w3.org/2005/Atom', 'm': 'http://search.yahoo.com/mrss/'}
                        root = ET.fromstring(cmds._get(f'https://www.youtube.com/feeds/videos.xml?channel_id={cid}').encode('utf-8'))
                        best = {t: v for t, v in shorts}                       # the Shorts page is often fresher than the feed
                        for e in root.findall('a:entry', ns)[:15]:
                            t = e.find('a:title', ns).text or ''; stt = e.find('m:group/m:community/m:statistics', ns)
                            v = int(stt.get('views')) if stt is not None and stt.get('views') else 0
                            uploads.append((t, max(v, best.get(t, 0))))
                except Exception: uploads = []
                if uploads: shorts = uploads
                if subs is None and views is None: raise ValueError('no numbers')
                now = time.time()
                if not self.yt_hist or self.yt_hist[-1][1:] != [subs, views] or now - self.yt_hist[-1][0] > 1800:
                    self.yt_hist.append([now, subs, views]); self.yt_hist = self.yt_hist[-3000:]
                    try: json.dump(self.yt_hist, open(self.YT_HIST, 'w', encoding='utf-8'))
                    except Exception: pass
                self.yt = {'subs': subs, 'views': views, 'videos': vids, 'shorts': shorts, 't': now}
                self.ui.emit(lambda: self._show_stats(animate=self.expanded and self.stack.currentIndex() == 8))
            except Exception:
                self.ui.emit(lambda: self.yt_upd.setText('offline · retrying'))
        threading.Thread(target=job, daemon=True).start()

    def _show_stats(self, animate=False):
        y = self.yt
        if not y: return
        midnight = datetime.datetime.combine(datetime.date.today(), datetime.time()).timestamp()
        first = next((h for h in self.yt_hist if h[0] >= midnight), None)
        d_subs = (y['subs'] - first[1]) if first and y['subs'] is not None and first[1] is not None else None
        d_views = (y['views'] - first[2]) if first and y['views'] is not None and first[2] is not None else None
        self.yt_subs.set(y['subs'], d_subs, animate); self.yt_views.set(y['views'], d_views, animate)
        if y['shorts']:
            self.yt_live.label = 'Latest · ' + self._short_tag(y['shorts'][0][0]); self.yt_live.setToolTip(y['shorts'][0][0])
            self.yt_live.set(y['shorts'][0][1], None, animate)
        if y['shorts']:
            st = self._streak_data(); newest = y['shorts'][0][0]
            if st.get('last_title') != newest:
                first_seen = st.get('last_title') is None; st['last_title'] = newest
                try: json.dump(st, open(self.STREAK, 'w', encoding='utf-8'))
                except Exception: pass
                if not first_seen: self.mark_posted()
        self.yt_chart.set(list(reversed(y['shorts'][:10])), self.yt_hist, animate)
        self.yt_upd.setText('● live · ' + time.strftime('%I:%M %p', time.localtime(y['t'])).lstrip('0'))

    # ---- Devices: battery of your wireless gear (device_battery.py reads them straight from the devices)
    def _devices_page(self):
        w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(0, 2, 0, 0); v.setSpacing(8)
        grid = QGridLayout(); grid.setSpacing(8); self.dev_grid = grid
        self.dev_cards = {'Laptop': DeviceCard('\uE83F', 'Laptop'), 'Controller': DeviceCard('\uE7FC', 'Controller'),
                          'Headset': DeviceCard('\uE7F6', 'Headset'), 'Mouse': DeviceCard('\uE962', 'Mouse')}
        v.addLayout(grid); v.addStretch(1); self._dev_layout()
        self._dev_t = 0
        dt = QTimer(self); dt.timeout.connect(lambda: self.expanded and self.stack.currentIndex() == 10 and self._refresh_devices()); dt.start(30000)
        return w

    def _dev_order(self):
        o = [k for k in CFG.get('dev_order', []) if k in self.dev_cards]
        return o + [k for k in ('Laptop', 'Controller', 'Headset', 'Mouse') if k not in o]
    def _dev_layout(self):
        while self.dev_grid.count(): self.dev_grid.takeAt(0)
        hid = CFG.get('dev_hidden', []); n = 0
        for k in self._dev_order():
            c = self.dev_cards[k]
            if k in hid: c.hide(); continue
            self.dev_grid.addWidget(c, n // 2, n % 2); c.show(); n += 1
    def _dev_label(self, kind, name):
        return CFG.get('dev_names', {}).get(kind) or name
    DEV_ICON = {'Mouse': '🖱', 'Headset': '🎧', 'Controller': '🎮'}
    DEV_NAME = {'Barracuda X': 'Razer Barracuda X', 'DualShock 4': 'DualShock 4'}
    def _track_connect(self, res, full):
        """Headset / controller turned on or plugged in: "● Razer Barracuda X connected · 66%". Off needs two misses in a row
        (one failed reading isn't a disconnect)."""
        conn = getattr(self, 'dev_conn', None); first = conn is None; conn = conn or {}; miss = getattr(self, 'dev_miss', {})
        names = {kind: name for (kind, name) in res}
        for kind in ('Headset', 'Controller'):
            val = next((v for (k, _), v in res.items() if k == kind), None); there = kind in names
            if not there and not full: continue
            if val:
                miss[kind] = 0
                if not first and conn.get(kind) is False: self.device_connected(kind, names[kind], val['pct'])
                conn[kind] = True
            else:
                miss[kind] = miss.get(kind, 0) + 1
                if first or miss[kind] >= 2: conn[kind] = False
        self.dev_conn = conn; self.dev_miss = miss

    def device_connected(self, kind, name, pct):
        nm = self.DEV_NAME.get(name, name)
        if self.game_ping('●', f'{nm} connected · {pct}%', GREEN): return
        self.notify('●', f'{nm} connected · {pct}%', None, GREEN, 3200)

    def _on_devices(self, res, full=True):
        """Fresh readings from the background watcher: update the Devices cards and celebrate a device starting to charge."""
        self._track_connect(res, full)
        st = getattr(self, 'dev_state', None); first = st is None; st = st or {}
        streak = getattr(self, 'dev_charge_streak', {})
        for (kind, name), val in res.items():
            if not val: continue
            card = getattr(self, 'dev_cards', {}).get(kind)
            if card: card.name = self._dev_label(kind, name); card.set(val['pct'], val.get('charging', False), 'Charging' if val.get('charging') else 'Connected')
            was = st.get(kind)
            ch = bool(val.get('charging'))
            streak[kind] = streak.get(kind, 0) + 1 if ch else 0
            need = 2 if kind == 'Headset' else 1                      # the headset's charging guess needs two readings in a row
            low = getattr(self, 'dev_low', set()); self.dev_low = low
            if not ch and val['pct'] <= 15 and kind not in low:
                low.add(kind); self.device_low(kind, val['pct'])
            elif ch or val['pct'] >= 25: low.discard(kind)
            if not first and ch and streak[kind] == need: self.device_charging(kind, name, val['pct'])
            elif not first and was and was.get('charging') and val['pct'] >= 100 and was['pct'] < 100:
                self.notify('✓', f'{kind} fully charged', 1.0, GREEN, 2600)
            st[kind] = val
        self.dev_state = st; self.dev_charge_streak = streak

    def device_low(self, kind, pct):
        if self.game_ping('🪫', f'{kind} battery low · {pct}%', RED): return
        self.notify(self.DEV_ICON.get(kind, '🪫'), f'{kind} battery low  {pct}%', pct / 100, RED, 3600)

    def device_charging(self, kind, name, pct):
        label = {'Mouse': 'Mouse', 'Headset': 'Headset', 'Controller': 'Controller'}.get(kind, name)
        if self.game_ping('⚡', f'{label} charging · {pct}%', GREEN): return
        self.notify(self.DEV_ICON.get(kind, '⚡'), f'{label} charging  {pct}%', pct / 100, GREEN, 2800)
        self.charge_anim.stop(); self.charge_anim.setStartValue(0.0); self.charge_anim.setEndValue(1.0); self.charge_anim.start()
        QTimer.singleShot(250, lambda: self.burst(GREEN, QColor(180, 255, 200), n=40))

    def _refresh_devices(self, force=False):
        pct, ac = battery()
        self.dev_cards['Laptop'].set(pct, bool(ac) and (pct or 0) < 100, 'Charging' if ac and (pct or 0) < 100 else 'Plugged in' if ac else 'On battery')
        if not force and time.time() - self._dev_t < 20: return
        self._dev_t = time.time()
        def job():
            try:
                import importlib, device_battery as db; importlib.reload(db)
                res = {}; th = threading.Thread(target=lambda: res.update(db.read_all()), daemon=True); th.start(); th.join(6)
            except Exception: res = {}
            def show():
                found = {kind: (name, val) for (kind, name), val in res.items()}
                notes = {'Headset': 'Headset off or out of range', 'Mouse': 'Asleep · move it to update', 'Controller': 'Connected'}
                for kind in ('Controller', 'Headset', 'Mouse'):
                    card = self.dev_cards[kind]
                    if kind not in found: card.name = self._dev_label(kind, kind); card.set(None, False, 'Not connected'); continue
                    name, val = found[kind]; card.name = self._dev_label(kind, name)
                    if val: card.set(val['pct'], val.get('charging', False), 'Charging' if val.get('charging') else 'Connected')
                    else: card.set(None, False, notes.get(kind, 'Connected'))
            self.ui.emit(show)
        threading.Thread(target=job, daemon=True).start()

    # ---- Quick notes (saved in HoloIsland\notes.json). Typing happens in a small editor that drops out of the island.
    NOTES = os.path.join(APPDIR, 'notes.json')

    def _notes_page(self):
        w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(6)
        top = QHBoxLayout(); t = QLabel('NOTES'); t.setObjectName('title'); top.addWidget(t, 1)
        nb = QPushButton('＋ New'); nb.setObjectName('chip'); nb.setStyleSheet('background: rgba(255,255,255,0.9); color:black; font-weight:700;')
        nb.clicked.connect(lambda: self.open_note(None)); top.addWidget(nb); v.addLayout(top)
        sa = QScrollArea(); sa.setWidgetResizable(True); host = QWidget(); self.notes_box = QVBoxLayout(host)
        self.notes_box.setContentsMargins(0, 0, 4, 0); self.notes_box.setSpacing(6); sa.setWidget(host); v.addWidget(sa, 1)
        return w

    def _load_notes(self):
        try: return json.load(open(self.NOTES, encoding='utf-8'))
        except Exception: return []

    def _save_notes(self, notes):
        try: json.dump(notes, open(self.NOTES, 'w', encoding='utf-8'), ensure_ascii=False)
        except Exception: pass

    def _render_notes(self):
        while self.notes_box.count():
            it = self.notes_box.takeAt(0)
            if it.widget(): it.widget().deleteLater()
        notes = sorted(self._load_notes(), key=lambda n: -n.get('t', 0))
        if not notes:
            e = QLabel('No notes yet. Hit ＋ New and jot something down.'); e.setObjectName('dim'); e.setStyleSheet('font-size:11px; padding:8px;'); self.notes_box.addWidget(e)
        for n in notes[:30]:
            b = QPushButton(); b.setObjectName('card'); b.setCursor(Qt.PointingHandCursor); b.setMinimumHeight(40)
            first = (n.get('text', '').strip().splitlines() or [''])[0]
            when = datetime.datetime.fromtimestamp(n.get('t', 0)).strftime('%d %b, %I:%M %p').replace(' 0', ' ')
            b.setText(f"  {b.fontMetrics().elidedText(first or '(empty)', Qt.ElideRight, 300)}    ·  {when}")
            b.setStyleSheet('QPushButton{text-align:left; font-size:12px; font-weight:600; padding:8px; border-radius:12px; background: rgba(255,255,255,0.06);}'
                            'QPushButton:hover{background: rgba(255,255,255,0.12);}')
            b.clicked.connect(lambda _, nid=n['id']: self.open_note(nid)); self.notes_box.addWidget(b)
        self.notes_box.addStretch(1)

    def open_note(self, nid):
        if not getattr(self, '_note_editor', None): self._note_editor = NoteEditor(self)
        self._note_editor.open_note(nid, self.geometry())

    def open_schedule(self):
        if not getattr(self, '_sched', None): self._sched = ScheduleBox(self)
        self.set_expanded(False); self._sched.open_under(self.geometry())

    def schedule_tick(self):
        at = CFG.get('post_at')
        if not at: return
        left = at - time.time()
        if left <= 0:
            CFG['post_at'] = None; self._save_cfg(); self.play_sound('ding'); self.burst(QColor(255, 200, 90), QColor(255, 90, 130), n=60)
            self.ask_confirm("It's posting time!", 'Post your latest video to TikTok, YouTube and Instagram?', 'Post',
                             lambda: self._hub_cmd('social_upload', 'post my latest video to tiktok and youtube and instagram'), 'Getting it ready…')
        self.render_pill()

    def open_tab_search(self):
        if not getattr(self, '_tab_search', None): self._tab_search = TabSearch(self)
        self.set_expanded(False); self._tab_search.open_under(self.geometry())

    # ---- game mode
    def _update_game_card(self):
        on = bool(self.game)
        self._home_build()
        if on:
            name = self.game[0]; a = next((x for x in CFG['apps'] if x['name'] == name), {'name': name, 'launch': '', 'icon': ''})
            pm = self._app_icon(a); self.g_icon.setPixmap(rounded(pm, 28, 7) if not pm.isNull() else QPixmap())
            self._refresh_game_stats(); self._update_mic_btn()

    def _refresh_game_stats(self):
        if not self.game: return
        mins = int(time.time() - self.game_start) // 60
        self.g_name.setText(f"{self.game[0]}  ·  {mins // 60}h {mins % 60:02d}m" if mins >= 60 else f"{self.game[0]}  ·  {mins} min")
        cpu, ram = sys_stats()
        def job():
            gp = gpu_stats(); txt = f"CPU {cpu if cpu is not None else '–'}%   RAM {ram}%" + (f"   GPU {gp[0]}%  {gp[1]}°C" if gp else '')
            self.game_stats_ready.emit(txt)
        threading.Thread(target=job, daemon=True).start()

    def _update_mic_btn(self):
        try: muted = bool(mic_endpoint().GetMute())
        except Exception: muted = False
        self.g_mic.setText('' if not muted else '')
        self.g_mic.setStyleSheet('' if not muted else 'background: rgba(255,80,90,0.85);')

    def toggle_mic(self):
        try:
            ep = mic_endpoint(); new = not bool(ep.GetMute()); ep.SetMute(new, None)
            self.notify('\U0001F507' if new else '🎙', 'Mic muted' if new else 'Mic on', None, None, 1300)
        except Exception: self.notify('⚠', "Couldn't reach your mic")
        self._update_mic_btn()

    def focus_game(self):
        if not self.game: return
        pid = self.game[1]
        @ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)
        def cb(h, l):
            p = wt.DWORD(); u32.GetWindowThreadProcessId(h, ctypes.byref(p))
            if p.value == pid and u32.IsWindowVisible(h):
                u32.keybd_event(0x12, 0, 0, 0); u32.keybd_event(0x12, 0, 2, 0); u32.ShowWindow(h, 9); u32.SetForegroundWindow(h); return False
            return True
        u32.EnumWindows(cb, 0); self.set_expanded(False)

    def _render_favs(self):
        while self.fav_row.count():
            it = self.fav_row.takeAt(0)
            wd = it.widget()
            if wd is not None: wd.hide(); wd.deleteLater()
        apps = {a['name']: a for a in CFG['apps']}
        self._fav_hour = datetime.datetime.now().hour
        picks = self._launch_picks(); today = getattr(self, '_launch_today', {})
        smart = {n for n in picks if today.get(n, 0) >= 600}             # 10+ minutes today
        for name in picks:
            a = apps.get(name)
            if not a: continue
            b = QPushButton(); b.setObjectName('fav'); b.setFixedHeight(46); b.setCursor(Qt.PointingHandCursor); b.setToolTip(name); b.app_name = name
            b.setMinimumWidth(0); b.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)          # share the row evenly, never overflow
            lay = QHBoxLayout(b); lay.setContentsMargins(9, 0, 8, 0); lay.setSpacing(8)
            ic = QLabel(); pm = self._app_icon(a)
            if not pm.isNull(): ic.setPixmap(rounded(pm, 26, 7))
            else: ic.setText(name[:1]); ic.setStyleSheet('font-size:16px; font-weight:800;')
            nm = QLabel(name); nm.setStyleSheet('font-size:11px; font-weight:700; background:transparent;')
            nm.setMinimumWidth(0); nm.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            lay.addWidget(ic); lay.addWidget(nm, 1)
            if name in smart:                                   # one of your most used today
                sp = QLabel('✦'); sp.setStyleSheet('font-size:10px; color: rgba(180,160,255,0.95); background:transparent;'); lay.addWidget(sp)
                b.setToolTip(f"{name} · {self._fmt_dur(today.get(name, 0))} today")
            b.clicked.connect(lambda _, a=a: self.launch(a)); self.fav_row.addWidget(b, 1)

    # ---- Clipboard
    def _clip_page(self):
        w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(6)
        top = QHBoxLayout(); t = QLabel('Click to copy again'); t.setObjectName('dim'); top.addWidget(t); top.addStretch(1)
        cb = QPushButton('Clear'); cb.clicked.connect(self.clear_clips); top.addWidget(cb); v.addLayout(top)
        sa = QScrollArea(); sa.setWidgetResizable(True); sa.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); self.clip_host = QWidget(); self.clip_lay = QVBoxLayout(self.clip_host)
        self.clip_lay.setContentsMargins(0, 0, 4, 0); self.clip_lay.setSpacing(4); sa.setWidget(self.clip_host); v.addWidget(sa, 1); return w

    # ---- Text
    def _text_page(self):
        w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(6)
        row = QHBoxLayout()
        b1 = QPushButton('✂  From screen'); b1.clicked.connect(self.start_snip); row.addWidget(b1)
        b2 = QPushButton('🖼  From copied image'); b2.clicked.connect(self.ocr_clipboard_image); row.addWidget(b2)
        row.addStretch(1); cp = QPushButton('Copy'); cp.clicked.connect(lambda: self.copy_text(self.ocr_out.toPlainText())); row.addWidget(cp)
        v.addLayout(row)
        self.ocr_out = QTextEdit(); self.ocr_out.setPlaceholderText('Grab text from anywhere on screen. It gets copied automatically.'); v.addWidget(self.ocr_out, 1)
        return w

    # ---- Walls
    def _walls_page(self):
        w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(6)
        top = QHBoxLayout(); top.setSpacing(5)
        css = 'QPushButton{background:rgba(255,255,255,0.08); color:rgba(255,255,255,0.65);} QPushButton:checked{background:rgba(255,255,255,0.92); color:black; font-weight:700;}'
        self.wall_tabs = []
        for i, name in enumerate(('Mine', 'Browse')):
            b = QPushButton(name); b.setObjectName('chip'); b.setCheckable(True); b.setStyleSheet(css); b.clicked.connect(lambda _, i=i: self._wall_tab(i))
            top.addWidget(b); self.wall_tabs.append(b)
        top.addSpacing(12); self.ws_sorts = []
        for key, name in (('trend', 'Trending'), ('toprated', 'Top'), ('mostrecent', 'New')):
            b = QPushButton(name); b.setObjectName('chip'); b.setCheckable(True); b.setStyleSheet(css); b.clicked.connect(lambda _, k=key: self._ws_load(k, reset=True))
            top.addWidget(b); self.ws_sorts.append((key, b))
        top.addStretch(1); self.ws_status = QLabel(''); self.ws_status.setObjectName('dim'); self.ws_status.setStyleSheet('font-size:10px;'); top.addWidget(self.ws_status)
        v.addLayout(top)
        self.wall_stack = QStackedWidget()
        sa = QScrollArea(); sa.setWidgetResizable(True); self.walls_host = QWidget(); self.walls_grid = QGridLayout(self.walls_host)
        self.walls_grid.setSpacing(6); self.walls_grid.setContentsMargins(0, 0, 4, 0); sa.setWidget(self.walls_host); self.wall_stack.addWidget(sa)
        sb = QScrollArea(); sb.setWidgetResizable(True); wh = QWidget(); self.ws_grid = QGridLayout(wh)
        self.ws_grid.setSpacing(6); self.ws_grid.setContentsMargins(0, 0, 4, 0); self.ws_grid.setAlignment(Qt.AlignTop); sb.setWidget(wh); self.wall_stack.addWidget(sb)
        self.ws_scroll = sb; sb.verticalScrollBar().valueChanged.connect(self._ws_maybe_more)
        v.addWidget(self.wall_stack, 1); self.ws_items = []; self.ws_busy = False; self._wall_tab(0, first=True)
        return w

    def _wall_tab(self, i, first=False):
        for k, b in enumerate(self.wall_tabs): b.setChecked(k == i)
        for _, b in self.ws_sorts: b.setVisible(i == 1)
        self.ws_status.setText('Tap one to get it in Steam' if i == 1 and self.ws_items else '')
        self.wall_stack.setCurrentIndex(i)
        if i == 0 and not first and getattr(self, 'walls_built', False): self._build_walls()        # picks up new subscriptions
        if i == 1 and not self.ws_items: self._ws_load('trend', reset=True)

    def _ws_load(self, sort, reset=False):
        """Browse Wallpaper Engine's Steam Workshop (public listing, 'Everyone' rated only). Thumbnails cached in wscache."""
        if self.ws_busy: return
        if reset:
            self.ws_sort = sort; self.ws_page = 0; self.ws_items = []
            while self.ws_grid.count():
                it = self.ws_grid.takeAt(0)
                if it.widget(): it.widget().deleteLater()
            for k, b in self.ws_sorts: b.setChecked(k == sort)
        self.ws_busy = True; self.ws_page += 1; page = self.ws_page; sort = self.ws_sort; self.ws_status.setText('Loading…')
        def job():
            out, err = [], None
            try:
                cdir = os.path.join(APPDIR, 'wscache'); os.makedirs(cdir, exist_ok=True)
                hidden = set(CFG.get('ws_hidden', [])); pg = page
                while True:
                    q = [('appid', 431960), ('browsesort', sort), ('actualsort', sort), ('section', 'readytouseitems'), ('requiredtags[]', 'Everyone'),
                         ('excludedtags[]', 'Anime'), ('excludedtags[]', 'Girls'), ('excludedtags[]', 'MMD'), ('p', pg)]
                    if sort == 'trend': q.append(('days', 7))
                    req = urllib.request.Request('https://steamcommunity.com/workshop/browse/?' + urllib.parse.urlencode(q), headers={'User-Agent': 'Mozilla/5.0', 'Accept-Language': 'en'})
                    t = urllib.request.urlopen(req, timeout=20).read().decode('utf-8', 'replace')
                    found = []; seen = set()
                    for m in re.finditer(r'filedetails/\?id=(\d+)"[^>]*>\s*<img src="([^"]+)" alt="([^"]*)"', t):
                        wid = m.group(1)
                        if wid in seen: continue
                        seen.add(wid); found.append((wid, _html.unescape(m.group(3)), _html.unescape(m.group(2))))
                    tags = {}
                    try:                                                       # each item's real tags (public, no key)
                        data = {'itemcount': len(found)}
                        for i, (wid, _, _) in enumerate(found): data[f'publishedfileids[{i}]'] = wid
                        resp = json.load(urllib.request.urlopen(urllib.request.Request('https://api.steampowered.com/ISteamRemoteStorage/GetPublishedFileDetails/v1/',
                                                                                         data=urllib.parse.urlencode(data).encode()), timeout=20))
                        for it in resp['response'].get('publishedfiledetails', []): tags[it.get('publishedfileid')] = [tg.get('tag') for tg in it.get('tags', [])]
                    except Exception: pass
                    for wid, title, img in found:
                        if wid in hidden or looks_anime(title, tags.get(wid)): continue
                        out.append((wid, title or 'Wallpaper', os.path.join(cdir, wid + '.jpg'), img))
                    if len(out) >= 15 or not found or pg - page >= 4: break
                    pg += 1
                self.ws_page = pg
            except Exception as e: err = str(e)
            self.ui.emit(lambda: self._ws_show(out, err))
        threading.Thread(target=job, daemon=True).start()

    def _ws_show(self, items, err):
        self.ws_busy = False
        if err and not items: self.ws_status.setText("Couldn't reach Steam"); return
        self.ws_status.setText('Tap one to get it in Steam'); todo = []
        for wid, title, fp, url in items:
            n = len(self.ws_items); self.ws_items.append(wid)
            b = WallTile(QImageReader(fp).read() if os.path.exists(fp) else QImage(), title)
            b.clicked.connect(lambda _, wid=wid: self._ws_open(wid)); self.ws_grid.addWidget(b, n // 3, n % 3)
            b.hide_me = (lambda wid=wid, b=b: self._ws_hide(wid, b))
            if not os.path.exists(fp): todo.append((b, fp, url))
        if todo:
            from concurrent.futures import ThreadPoolExecutor
            def fetch(job):
                b, fp, url = job
                for u in (url.split('?')[0] + '?imw=400&imh=240&ima=fit&impolicy=Letterbox&imcolor=%23000000&letterbox=false', url):
                    try:
                        data = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=15).read()
                        if len(data) > 500:
                            open(fp, 'wb').write(data); self.ui.emit(lambda b=b, fp=fp: b.set_image(QImageReader(fp).read())); return
                    except Exception: pass
            pool = ThreadPoolExecutor(max_workers=8)
            for j in todo: pool.submit(fetch, j)
            pool.shutdown(wait=False)

    def _ws_hide(self, wid, tile):
        """Right-click a wallpaper in Browse: never show it again."""
        CFG['ws_hidden'] = (CFG.get('ws_hidden', []) + [wid])[-2000:]; self._save_cfg()
        tile.hide(); self.notify('🚫', 'Hidden: won\'t show again', None, None, 1400)

    def _ws_maybe_more(self, val):
        sb = self.ws_scroll.verticalScrollBar()
        if self.ws_items and not self.ws_busy and val >= sb.maximum() - 60: self._ws_load(self.ws_sort)   # endless scroll

    def _ws_open(self, wid):
        """Open it in the Steam app: you hit Subscribe there, Wallpaper Engine downloads it, and it shows up under Mine."""
        url = f'https://steamcommunity.com/sharedfiles/filedetails/?id={wid}'
        try: os.startfile('steam://openurl/' + url)
        except Exception: subprocess.Popen([r'C:\Program Files\Zen Browser\zen.exe', url])
        self.notify('🖼', 'Opened in Steam: hit Subscribe', None, None, 2400)

    # ---- Timer
    def _timer_page(self):
        w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(8)
        self.t_big = QLabel('0:00'); self.t_big.setAlignment(Qt.AlignCenter); self.t_big.setStyleSheet('font-size:40px; font-weight:700;')
        self.t_meter = Meter(300, 5); v.addWidget(self.t_big); v.addWidget(self.t_meter, 0, Qt.AlignHCenter)
        row = QHBoxLayout(); self.t_row = row; self.t_chips = []; v.addLayout(row); self._render_presets()
        row2 = QHBoxLayout(); row2.addStretch(1)
        self.sw_btn = QPushButton('Stopwatch'); self.sw_btn.clicked.connect(self.toggle_stopwatch); row2.addWidget(self.sw_btn)
        st = QPushButton('Stop'); st.clicked.connect(self.stop_timers); row2.addWidget(st); row2.addStretch(1); v.addLayout(row2)
        v.addStretch(1); return w

    def _presets(self):
        pr = [int(m) for m in CFG.get('timer_presets', [1, 5, 10, 15, 25, 45]) if str(m).isdigit()]
        return pr or [5]
    def _render_presets(self):
        while self.t_row.count():
            it = self.t_row.takeAt(0); wd = it.widget()
            if wd is not None: wd.hide(); wd.deleteLater()
        self.t_chips = []; self.t_row.addStretch(1)
        for mins in self._presets():
            lab = f'{mins // 60}h' + (f'{mins % 60}' if mins % 60 else '') if mins >= 60 else f'{mins}m'
            b = QPushButton(lab); b.setObjectName('chip'); b.mins = mins; b.clicked.connect(lambda _, m=mins: self.start_timer(m * 60)); self.t_row.addWidget(b); self.t_chips.append(b)
        self.t_row.addStretch(1)

    # ---- Shelf
    def _shelf_page(self):
        w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(6)
        top = QHBoxLayout(); t = QLabel('Drop files on the island to keep them here. Drag them out when you need them.'); t.setObjectName('dim')
        t.setStyleSheet('font-size:11px;'); top.addWidget(t, 1); c = QPushButton('Clear'); c.clicked.connect(self.clear_shelf); top.addWidget(c); v.addLayout(top)
        sa = QScrollArea(); sa.setWidgetResizable(True); self.shelf_host = QWidget(); self.shelf_grid = QGridLayout(self.shelf_host)
        self.shelf_grid.setSpacing(6); self.shelf_grid.setContentsMargins(0, 0, 4, 0); sa.setWidget(self.shelf_host); v.addWidget(sa, 1); return w

    # ---------------------------------------------------------- ticks
    def _tick(self):
        if self.hidden_for_fs:                 # asleep during a fullscreen game: skip the per-second checks
            self._sleep_n = getattr(self, '_sleep_n', 0) + 1
            if self.isVisible() and self._sleep_n % 10 == 0 and not self.toast: self.render_pill()   # pill on the other screen
            return
        now = datetime.datetime.now()
        self.h_time.setText(now.strftime('%I:%M').lstrip('0')); self.h_date.setText(now.strftime('%A %d %B'))
        pct, ac = battery()
        if pct is not None:
            self.h_bat.setText(f"{'⚡' if ac else '🔋'} {pct}%"); self.h_batm.set(pct / 100, GREEN if ac else (RED if pct < 20 else QColor(255, 255, 255)))
        if ac != self.last_ac and pct is not None:
            self.notify('⚡' if ac else '🔌', f"{'Charging' if ac else 'On battery'}  {pct}%", pct / 100, GREEN if ac else QColor(255, 255, 255), 2400)
            if ac:   # plugged in: lightning sweep + green sparks
                self.charge_anim.stop(); self.charge_anim.setStartValue(0.0); self.charge_anim.setEndValue(1.0); self.charge_anim.start()
                QTimer.singleShot(250, lambda: self.burst(GREEN, QColor(180, 255, 200), n=40))
        self.last_ac = ac
        # game mode: spot a running game every 3 seconds (one cheap system snapshot)
        self.tick_n += 1
        if self.tick_n % 3 == 0:
            g = running_game()
            if bool(g) != bool(self.game):
                old, started = self.game, self.game_start
                self.game = g; self.game_start = game_t0(g[1]) if g else 0; self.morph(); self._update_game_card()
                if g: self._game_log(f'start {g[0]} pid {g[1]}'); threading.Thread(target=self._ensure_medal, daemon=True).start()
                if old and not g and started: self._game_over(old, started)
                if g: self.notify('🎮', f'{g[0]} detected · game mode', None, None, 1800)
        if self.game and self.expanded and self.stack.currentIndex() == 0: self._refresh_game_stats()
        try: call = active_call()
        except Exception: call = None
        if bool(call) != bool(self.call):
            self.call = call; self.morph()
            if call: self.notify('📞', f'{call[0]} call started', None, None, 1500)
        self.call = call
        if call:
            m, s = divmod(int(time.time() - call[1]), 60); txt = f"● {call[0]}  {m}:{s:02d}"
            self.n_call.setText(txt); self.n_call.show(); self.callbar.setText(f'🎧  {call[0]} call · {m}:{s:02d}   ·   Open'); self.callbar.show()
        else: self.n_call.hide(); self.callbar.hide()
        if self.music.get('end'): self.m_prog.set(self.music.get('pos', 0) / max(1, self.music['end']), self.theme_colors()[1][0])
        if not self.toast: self.render_pill()

    def _fast(self):
        if self.hidden_for_fs:          # asleep during fullscreen games: only keep a running timer counting
            if self.timer_end and self.timer_end - time.time() <= 0:
                self.timer_end = None; threading.Thread(target=lambda: [winsound.MessageBeep(0x30) or time.sleep(0.4) for _ in range(3)], daemon=True).start()
            return
        if self.theme_name == 'RGB Sync': self._read_rgb()
        v, mute = get_volume()
        if v is not None:
            if self.last_vol is not None and (v, mute) != self.last_vol:
                self.notify('🔇' if mute or v == 0 else '🔈' if v < 34 else '🔉' if v < 67 else '🔊', f'Volume  {0 if mute else v}%', 0 if mute else v / 100, QColor(255, 255, 255), 1300)
            self.last_vol = (v, mute)
        caps = bool(u32.GetKeyState(0x14) & 1)
        if caps != self.last_caps: self.notify('⇪', 'Caps Lock on' if caps else 'Caps Lock off', None, None, 1100); self.last_caps = caps
        if self.timer_end:
            left = self.timer_end - time.time()
            m, s = divmod(int(max(0, left) + 0.99), 60); self.t_big.setText(f'{m}:{s:02d}'); self.t_meter.set(max(0, left) / max(1, self.timer_total), ORANGE)
            if left <= 0:
                self.timer_end = None; self.notify('⏰', "Time's up!", None, None, 4000); QTimer.singleShot(200, lambda: self.burst(ORANGE, QColor(255, 220, 120), n=60))
                threading.Thread(target=lambda: [winsound.MessageBeep(0x30) or time.sleep(0.4) for _ in range(3)], daemon=True).start()
            elif not self.toast: self.render_pill()
        elif self.sw_start:
            el = self.sw_acc + time.time() - self.sw_start; m, s = divmod(int(el), 60); self.t_big.setText(f'{m}:{s:02d}.{int(el * 10) % 10}')
            if not self.toast: self.render_pill()

    def _game_focused(self):
        """Is a game the window you're using right now? (windowed, borderless or fullscreen: just in focus)"""
        try:
            pid = wt.DWORD(); u32.GetWindowThreadProcessId(u32.GetForegroundWindow(), ctypes.byref(pid))
            if self.game and pid.value == self.game[1]: return True
            nm = process_name(pid.value)
            if nm and (nm in GAMES or nm in {k.lower() for k in CFG.get('extra_games', {})}):
                if not self.game: self.game = (GAMES.get(nm) or CFG['extra_games'].get(nm, nm), pid.value); self.game_start = game_t0(pid.value); self._update_game_card()
                return True
        except Exception: pass
        return False

    def _keep_on_top(self):
        fg = u32.GetForegroundWindow(); pid = wt.DWORD(); u32.GetWindowThreadProcessId(fg, ctypes.byref(pid))
        if pid.value == os.getpid():                                   # you're using the island itself: leave everything where it is
            if self.isVisible(): u32.SetWindowPos(int(self.winId()), -1, 0, 0, 0, 0, 0x0013)
            return
        if self.isVisible() and not self.expanded and self.anim.state() != QPropertyAnimation.Running and self.hover_anim.state() != QVariantAnimation.Running:
            want = self.pill_rect()
            if abs(self.x() - want.x()) > 3 or abs(self.y() - want.y()) > 3: self._place()       # knocked out of place: back to the top
        fs = foreground_fullscreen({int(self.winId())}) or self._game_focused()      # a game in focus counts too
        fsc = window_screen(fg) if fs and len(QGuiApplication.screens()) > 1 else None
        if fs and not self.hidden_for_fs:
            # game/video fullscreen: go to sleep - no animations, no extra checks. One screen: hide. Two: the pill moves to the other screen.
            self.hidden_for_fs = True; self.g_timer.stop(); self.fx.hide(); self.fx.parts = []; self.w.sleeping = True
            self.close_reply()
            if fsc is None: self.hide()
            else: self.set_expanded(False); self._fs_scr = fsc; self._place(); self.render_pill()
        elif fs and fsc is not getattr(self, '_fs_scr', None):        # game moved screens / screens changed
            self._fs_scr = fsc
            if fsc is None: self.hide()
            else: self.show(); self._place()
        elif not fs and self.hidden_for_fs:
            self.hidden_for_fs = False; self._fs_scr = None; self.g_timer.start(40); self.w.sleeping = False
            self._place(); self.show()
        if self.hidden_for_fs and not self.game:                      # game went straight to fullscreen: still spot it
            g = running_game()
            if g:
                self.game = g; self.game_start = game_t0(g[1]); self._update_game_card(); self._game_log(f'start {g[0]} pid {g[1]} (fullscreen)')
                threading.Thread(target=self._ensure_medal, daemon=True).start()
        elif self.game and not running_game():                         # game closed (even if something else is fullscreen now)
            old, started = self.game, self.game_start; self.game = None; self.game_start = 0; self.morph(); self._update_game_card()
            if started: self._game_over(old, started)
        if self.hidden_for_fs and self.game and CFG.get('game_bar', True): self.gamebar.start(self.game)
        elif self.gamebar.isVisible() and not getattr(self, '_gb_test', False): self.gamebar.stop()
        if self.isVisible(): u32.SetWindowPos(int(self.winId()), -1, 0, 0, 0, 0, 0x0013)

    # ---------------------------------------------------------- music / call
    def on_media(self, d):
        was = self.music.get('playing'); self.music = d
        if not d.get('has'):
            self.m_title.setText('Nothing playing'); self.m_artist.setText(''); self.m_art.setPixmap(QPixmap()); self.m_art.setText('🎵'); self.art = QPixmap()
            self.art_color = None; self.music_card.setStyleSheet('')
        else:
            fm = self.m_title.fontMetrics()
            self.m_title.setText(fm.elidedText(d['title'], Qt.ElideRight, 150)); self.m_artist.setText(fm.elidedText(d['artist'], Qt.ElideRight, 150))
            if 'thumb' in d:
                pm = QPixmap()
                if d['thumb'] and pm.loadFromData(d['thumb']):
                    self.art = pm; self.m_art.setPixmap(rounded(pm, 44, 10)); self.m_art.setText('')
                    c = pm.toImage().scaled(1, 1, Qt.IgnoreAspectRatio, Qt.SmoothTransformation).pixelColor(0, 0)
                    h, s, v, _ = c.getHsv(); self.art_color = QColor.fromHsv(h, max(120, s), max(170, v))   # punchy version of the cover's colour
                    ac = self.art_color
                    self.music_card.setStyleSheet(f'QFrame#card {{ border-radius:16px; background: qlineargradient(x1:0,y1:0,x2:1,y2:1, '
                                                  f'stop:0 rgba({ac.red()},{ac.green()},{ac.blue()},0.38), stop:1 rgba(255,255,255,0.03)); }}')
                else:
                    self.art = QPixmap(); self.m_art.setPixmap(QPixmap()); self.m_art.setText('🎵'); self.art_color = None; self.music_card.setStyleSheet('')
                if d.get('playing'): self.notify('🎵', d['title'][:30], None, None, 1800)
        self.play_btn.setText(G['pause'] if d.get('playing') else G['play'])
        if bool(d.get('playing')) != bool(was): self.morph()
        self.p_bars.on = bool(d.get('playing'))
        if not self.toast: self.render_pill()

    def focus_call_app(self):
        if not self.call: return
        name = self.call[0].lower()
        @ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)
        def cb(h, l):
            t = ctypes.create_unicode_buffer(256); u32.GetWindowTextW(h, t, 256)
            if u32.IsWindowVisible(h) and name in t.value.lower(): u32.ShowWindow(h, 9); u32.SetForegroundWindow(h); return False
            return True
        u32.EnumWindows(cb, 0)

    # ---------------------------------------------------------- first run: your apps + your city
    POPULAR_APPS = ['Discord', 'Spotify', 'Steam', 'Claude', 'VALORANT', 'Riot Client', 'Epic Games Launcher', 'Roblox Player', 'Minecraft Launcher', 'Fortnite',
                    'Rocket League', 'Battle.net', 'EA', 'Ubisoft Connect', 'Xbox', 'OBS Studio', 'Medal', 'WhatsApp', 'Visual Studio Code', 'Notion']
    POPULAR_BROWSERS = ['Zen', 'Google Chrome', 'Brave', 'Opera GX Browser', 'Firefox', 'Microsoft Edge']   # only the first one you have
    def first_run_setup(self):
        """New install: find your apps (the popular ones you actually have), ask your city for the weather, say hi."""
        self.notify('👋', 'Welcome to Holo Island · setting up', None, None, 2600)
        def scan():
            try:
                out = subprocess.run(['powershell', '-NoProfile', '-Command', 'Get-StartApps | ConvertTo-Json -Compress'], capture_output=True, text=True,
                                     creationflags=0x08000000, timeout=40).stdout
                data = json.loads(out or '[]'); data = data if isinstance(data, list) else [data]
            except Exception: data = []
            have = {}
            for d in data:
                n, aid = d.get('Name'), d.get('AppID')
                for want in self.POPULAR_APPS + self.POPULAR_BROWSERS:
                    if n and aid and n.lower() == want.lower() and want not in have: have[want] = (n, aid)
            picks = [have[w] for w in self.POPULAR_APPS if w in have][:9]
            picks += [have[w] for w in self.POPULAR_BROWSERS if w in have][:1]
            self.ui.emit(lambda: self._setup_apps(picks))
        threading.Thread(target=scan, daemon=True).start()
    def _setup_apps(self, picks):
        if not CFG.get('apps'):
            CFG['apps'] = [AppsPicker.entry(n, aid) for n, aid in picks]
            if any(str(a.get('icon', '')).startswith('appx:') for a in CFG['apps']): threading.Thread(target=self._find_appx_logos, daemon=True).start()
        CFG['setup_done'] = True; self._save_cfg(); self._render_apps(); self._fit_tab(6)
        if not hasattr(self, 'prompt'): self.prompt = PromptBox(self)
        def city(t):
            if t.strip(): CFG['city'] = t.strip(); CFG['lat'] = CFG['lon'] = None; self._save_cfg(); self.fetch_weather()
            self.notify('✨', f"All set · {len(CFG['apps'])} apps found · edit anything with Edit", None, None, 3200)
        self.prompt.ask('Your city (for the weather)', CFG.get('city', ''), city, 'e.g. London')

    # ---------------------------------------------------------- weather
    def on_location(self, lat, lon): CFG['lat'], CFG['lon'] = round(lat, 2), round(lon, 2); self.fetch_weather()
    def fetch_weather(self):
        def job():
            txt = None
            try:
                lat, lon = CFG.get('lat'), CFG.get('lon')
                if lat is None and CFG.get('city'):
                    g = json.load(urllib.request.urlopen('https://geocoding-api.open-meteo.com/v1/search?' + urllib.parse.urlencode({'name': CFG['city'], 'count': 1}), timeout=10))
                    lat, lon = g['results'][0]['latitude'], g['results'][0]['longitude']
                if lat is not None:
                    q = urllib.parse.urlencode({'latitude': lat, 'longitude': lon, 'current': 'temperature_2m,weather_code,precipitation,wind_speed_10m,is_day',
                                                'minutely_15': 'precipitation', 'forecast_minutely_15': 5,
                                                'daily': 'temperature_2m_max,temperature_2m_min', 'forecast_days': 1,
                                                'temperature_unit': 'fahrenheit' if CFG.get('units') == 'f' else 'celsius', 'timezone': 'auto'})
                    d = json.load(urllib.request.urlopen('https://api.open-meteo.com/v1/forecast?' + q, timeout=10))
                    c = d['current']; desc, icon = WX.get(int(c['weather_code']), ('', '🌡️'))
                    txt = f"{icon} {round(c['temperature_2m'])}° {desc}   ↑{round(d['daily']['temperature_2m_max'][0])}° ↓{round(d['daily']['temperature_2m_min'][0])}°"
                    code = int(c['weather_code']); now_mm = float(c.get('precipitation') or 0)
                    self.wind = float(c.get('wind_speed_10m') or 0); self.wx_code = code; self.is_day = int(c.get('is_day', 1))
                    raining = code in (51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82, 95, 96, 99) or now_mm > 0.05
                    soon = next((k for k, v in enumerate((d.get('minutely_15') or {}).get('precipitation') or []) if (v or 0) > 0.1), None)
                    lvl = (0.35 + 0.15 * (code in (63, 81, 95, 96)) + 0.35 * (code in (65, 82, 99))) if raining else (0.12 if soon is not None else 0.0)
                    self.ui.emit(lambda lvl=lvl, soon=soon, raining=raining: self._set_rain(lvl, None if raining else soon))
            except Exception: pass
            self.weather_ready.emit(txt or 'Weather unavailable')
        threading.Thread(target=job, daemon=True).start()

    # ---------------------------------------------------------- clipboard
    def _load_json(self, name, default):
        try: return json.load(open(os.path.join(APPDIR, name), encoding='utf-8'))
        except Exception: return default
    def _save_json(self, name, data):
        try: json.dump(data, open(os.path.join(APPDIR, name), 'w', encoding='utf-8'))
        except Exception: pass
    def _load_clips(self): self.clips = [c for c in self._load_json('clips.json', []) if isinstance(c, str) and not looks_secret(c)]
    def _save_clips(self): self._save_json('clips.json', [c for c in self.clips if isinstance(c, str)])

    def on_clip(self):
        if self._self_clip: self._self_clip = False; return
        if self._self_clip_n > 0: self._self_clip_n -= 1; return
        md = QApplication.clipboard().mimeData(); item = None
        if md.hasImage():
            img = QApplication.clipboard().image(); item = img if not img.isNull() else None
        elif md.hasText() and md.text().strip(): item = md.text()
        if item is None: return
        if isinstance(item, str) and looks_secret(item): return      # never keep API keys / tokens in history
        if isinstance(item, str): self.clips = [c for c in self.clips if c != item]
        self.clips.insert(0, item); del self.clips[int(CFG['clip_max']):]; self._save_clips()
        self.notify('📋', 'Copied ' + ('image' if not isinstance(item, str) else f'"{item.strip()[:18]}"'), None, None, 1200)
        if self.stack.currentIndex() == 1: self._render_clips()

    def _render_clips(self):
        while self.clip_lay.count():
            it = self.clip_lay.takeAt(0)
            if it.widget(): it.widget().deleteLater()
        if not self.clips: l = QLabel('Nothing copied yet'); l.setObjectName('dim'); self.clip_lay.addWidget(l)
        for c in self.clips:
            b = QPushButton(); b.setStyleSheet('text-align:left; padding:7px 10px;'); b.setMinimumWidth(0); b.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            if isinstance(c, str):
                one = c.strip().replace('\n', ' ⏎ '); b.setToolTip(c[:400])
                b.setText(b.fontMetrics().elidedText(one, Qt.ElideRight, 400)); b.clicked.connect(lambda _, c=c: self.copy_text(c))
            else:
                b.setIcon(QIcon(QPixmap.fromImage(c).scaled(90, 44, Qt.KeepAspectRatio, Qt.SmoothTransformation))); b.setIconSize(QSize(90, 44))
                b.setText(f'  Image {c.width()}×{c.height()}'); b.clicked.connect(lambda _, c=c: self.copy_image(c))
            self.clip_lay.addWidget(b)
        self.clip_lay.addStretch(1)

    def clear_clips(self): self.clips = []; self._save_clips(); self._render_clips()
    def copy_text(self, t):
        if t: self._self_clip = True; QApplication.clipboard().setText(t); self.notify('✓', 'Copied', None, None, 1000)
    def copy_image(self, img): self._self_clip = True; QApplication.clipboard().setImage(img); self.notify('✓', 'Image copied', None, None, 1000)

    # ---------------------------------------------------------- OCR
    def start_snip(self):
        self.set_expanded(False); self.hide()
        def grab():
            pix = QGuiApplication.primaryScreen().grabWindow(0); self.show(); self._snip = Snipper(pix, self._snipped)
        QTimer.singleShot(380, grab)
    def _snipped(self, img):
        self.go(2); self.ocr_out.setPlainText('Reading…'); self.set_expanded(True); self.w.submit(self.w.ocr(png_bytes(ocr_ready(img))))
    def ocr_clipboard_image(self):
        img = QApplication.clipboard().image()
        if img.isNull(): self.ocr_out.setPlainText('No image copied. Copy an image first, or use From screen.'); return
        self.ocr_out.setPlainText('Reading…'); self.w.submit(self.w.ocr(png_bytes(ocr_ready(img))))
    def on_ocr(self, text):
        self.ocr_out.setPlainText(text or '(no text found)')
        if text and not text.startswith('(couldn'): self._self_clip = True; QApplication.clipboard().setText(text); self.notify('🔤', 'Text copied', None, None, 1300)

    # ---------------------------------------------------------- wallpapers
    def _build_walls(self):
        self.walls_built = True; items = []
        while self.walls_grid.count():
            it = self.walls_grid.takeAt(0)
            if it.widget(): it.widget().deleteLater()
        for d in WORKSHOP_DIRS:
            if not os.path.isdir(d): continue
            for sub in os.listdir(d):
                pj = os.path.join(d, sub, 'project.json')
                try: meta = json.load(open(pj, encoding='utf-8-sig'))
                except Exception: continue
                if looks_anime(meta.get('title', ''), meta.get('tags', [])): continue      # no anime
                items.append((meta.get('title', sub), pj, os.path.join(d, sub, meta.get('preview', ''))))
        items.sort(key=lambda x: x[0].lower())
        if not items: self.walls_grid.addWidget(QLabel('No Wallpaper Engine wallpapers found'), 0, 0); return
        for i, (title, pj, prev) in enumerate(items):
            img = QImageReader(prev).read()
            b = WallTile(img, title)
            b.clicked.connect(lambda _, pj=pj, t=title: self.set_wall(pj, t)); self.walls_grid.addWidget(b, i // 3, i % 3)
    def set_wall(self, pj, title):
        try: subprocess.Popen([WALLPAPER_EXE, '-control', 'openWallpaper', '-file', pj], creationflags=0x08000000); self.notify('🖼', title[:26], None, None, 1600)
        except Exception: self.notify('⚠', 'Wallpaper Engine not found')

    # ---------------------------------------------------------- timer / stopwatch
    def start_timer(self, secs):
        self.sw_start = None; self.timer_total = secs; self.timer_end = time.time() + secs; self.morph(); self.notify('⏱', f'Timer {secs // 60} min', None, None, 1100)
    def toggle_stopwatch(self):
        self.timer_end = None
        if self.sw_start: self.sw_acc += time.time() - self.sw_start; self.sw_start = None; self.sw_btn.setText('Resume')
        else: self.sw_start = time.time(); self.sw_btn.setText('Pause')
        self.morph()
    def stop_timers(self):
        self.timer_end = None; self.sw_start = None; self.sw_acc = 0; self.sw_btn.setText('Stopwatch'); self.t_big.setText('0:00'); self.t_meter.set(0); self.morph(); self.render_pill()

    # ---------------------------------------------------------- shelf
    def _render_shelf(self):
        while self.shelf_grid.count():
            it = self.shelf_grid.takeAt(0)
            if it.widget(): it.widget().deleteLater()
        self.shelf = [p for p in self.shelf if os.path.exists(p)]
        if not self.shelf: l = QLabel('Shelf is empty  ·  drop files on the island'); l.setObjectName('dim'); l.setAlignment(Qt.AlignCenter); self.shelf_grid.addWidget(l, 0, 0)
        for i, p in enumerate(self.shelf): self.shelf_grid.addWidget(ShelfItem(p, self.remove_shelf), i // 4, i % 4)
    def remove_shelf(self, p): self.shelf = [x for x in self.shelf if x != p]; self._save_json('shelf.json', self.shelf); self._render_shelf()
    def clear_shelf(self): self.shelf = []; self._save_json('shelf.json', self.shelf); self._render_shelf()

    def _render_fav_chips(self):
        g = getattr(self, 'fav_grid', None)
        if g is None: return
        while g.count():
            it = g.takeAt(0)
            if it.widget(): it.widget().deleteLater()
        favs = list(CFG.get('fav_friends') or [])
        online = getattr(getattr(self, 'online', None), 'all', [])
        names = favs + [n for n, _ in online if n not in favs]
        names += [n for n in CFG.get('known_friends', []) if n not in names]
        if names[:24] != CFG.get('known_friends'): CFG['known_friends'] = names[:24]; self._save_cfg()
        if not names:
            lab = QLabel('Open Discord once so I can see your friends'); lab.setObjectName('dim'); lab.setStyleSheet('font-size:11px;'); g.addWidget(lab, 0, 0); return
        def toggle(n):
            f = list(CFG.get('fav_friends') or [])
            if n in f: f.remove(n)
            elif len(f) < 3: f.append(n)
            else: self.notify('⭐', 'Max 3 favourites - untap one first', None, None, 1600); self._render_fav_chips(); return
            CFG['fav_friends'] = f; self._save_cfg(); self.online.set(self.online.all); self._render_fav_chips()
        for i, n in enumerate(names[:16]):
            b = QPushButton(('★ ' if n in favs else '') + n[:14]); b.setObjectName('chip'); b.setCheckable(True); b.setChecked(n in favs)
            b.setStyleSheet('QPushButton{background:rgba(255,255,255,0.08); color:rgba(255,255,255,0.65);} QPushButton:checked{background:rgba(255,255,255,0.9); color:black; font-weight:700;}')
            b.clicked.connect(lambda _, n=n: toggle(n)); g.addWidget(b, i // 4, i % 4)

    # ---------------------------------------------------------- settings & themes
    def _settings_page(self):
        from PySide6.QtWidgets import QSlider
        w = QWidget(); outer = QVBoxLayout(w); outer.setContentsMargins(0, 0, 0, 0)
        sa = QScrollArea(); sa.setWidgetResizable(True); host = QWidget(); v = QVBoxLayout(host); v.setContentsMargins(0, 0, 6, 4); v.setSpacing(8)
        t = QLabel('THEME'); t.setObjectName('title'); v.addWidget(t)
        self.theme_grid = QGridLayout(); self.theme_grid.setSpacing(6); v.addLayout(self.theme_grid)
        tz = QLabel('ZEN THEME  ·  Zen restarts, tabs kept'); tz.setObjectName('title'); v.addWidget(tz)
        self.zen_grid = QGridLayout(); self.zen_grid.setSpacing(6); v.addLayout(self.zen_grid)
        ts = QLabel('STYLE'); ts.setObjectName('title'); v.addWidget(ts)
        def seg(label, key, opts):
            row = QHBoxLayout(); lab = QLabel(label); lab.setStyleSheet('font-size:11px;'); lab.setFixedWidth(118); row.addWidget(lab)
            btns = []
            for val, name in opts:
                b = QPushButton(name); b.setObjectName('chip'); b.setCheckable(True); b.setChecked(CFG.get(key, opts[0][0]) == val)
                b.setStyleSheet('QPushButton{background:rgba(255,255,255,0.08); color:rgba(255,255,255,0.6);} QPushButton:checked{background:rgba(255,255,255,0.9); color:black; font-weight:700;}')
                btns.append(b); row.addWidget(b)
            def pick(val, b0):
                for x in btns: x.setChecked(x is b0)
                CFG[key] = val; self._save_cfg(); self.apply_surface()
                self.notify('✨', f'{label}: {dict(opts)[val]}', None, None, 1400)
            for (val, _), b in zip(opts, btns): b.clicked.connect(lambda _, v=val, b=b: pick(v, b))
            row.addStretch(1); v.addLayout(row)
        seg('Animations', 'motion', [('classic', 'Classic'), ('liquid', 'Liquid')])
        seg('Sky scene', 'scene', [(True, 'On'), (False, 'Off')])
        seg('Weather mood', 'weather_mood', [(True, 'On'), (False, 'Off')])
        tf = QLabel('FAV FRIENDS  ·  tap up to 3, they show big on Home'); tf.setObjectName('title'); v.addWidget(tf)
        self.fav_grid = QGridLayout(); self.fav_grid.setSpacing(6); v.addLayout(self.fav_grid); self._render_fav_chips()
        t2 = QLabel('LAYOUT'); t2.setObjectName('title'); v.addWidget(t2)
        style = ('QSlider::groove:horizontal { height: 4px; background: rgba(255,255,255,0.15); border-radius: 2px; }'
                 'QSlider::sub-page:horizontal { background: rgba(255,255,255,0.85); border-radius: 2px; }'
                 'QSlider::handle:horizontal { background: white; width: 14px; height: 14px; margin: -5px 0; border-radius: 7px; }')
        def slider_row(label, lo, hi, val, on_change, fmt):
            row = QHBoxLayout(); lab = QLabel(label); lab.setStyleSheet('font-size:11px;'); lab.setFixedWidth(118); row.addWidget(lab)
            s = QSlider(Qt.Horizontal); s.setRange(lo, hi); s.setValue(int(val)); s.setStyleSheet(style); row.addWidget(s, 1)
            out = QLabel(fmt(val)); out.setFixedWidth(46); out.setObjectName('dim'); out.setStyleSheet('font-size:11px;'); row.addWidget(out)
            s.valueChanged.connect(lambda x: (out.setText(fmt(x)), on_change(x))); v.addLayout(row)
        slider_row('Distance from top', 0, 80, CFG.get('top_offset', 26), self._set_offset, lambda x: f'{x}px')
        slider_row('Open on hover after', 120, 900, CFG.get('hover_open_ms', 350), self._set_hover, lambda x: f'{x}ms')
        t3 = QLabel('NOVA BRAIN  ·  free Google Gemini key'); t3.setObjectName('title'); v.addWidget(t3)
        # the island never takes keyboard focus (so it can't steal it from games), so: copy the key, then one click to grab it
        krow = QHBoxLayout()
        self.key_status = QLabel(); self.key_status.setStyleSheet('font-size:11px;'); krow.addWidget(self.key_status, 1)
        pk = QPushButton('Paste key'); pk.setObjectName('chip'); pk.setStyleSheet('background: rgba(255,255,255,0.92); color: black;')
        pk.setToolTip('Copy your Gemini key first, then click this'); pk.clicked.connect(self._paste_key); krow.addWidget(pk)
        gk = QPushButton('Get a free key'); gk.setObjectName('chip'); gk.clicked.connect(lambda: subprocess.Popen([r'C:\Program Files\Zen Browser\zen.exe', 'https://aistudio.google.com/apikey']))
        krow.addWidget(gk); v.addLayout(krow); self._show_key_status()
        v.addStretch(1); sa.setWidget(host); outer.addWidget(sa)
        return w

    def _show_key_status(self, note=None):
        k = CFG.get('gemini_key', '')
        self.key_status.setText(note or (f'✓ Key added  ({k[:4]}…{k[-4:]})' if k else 'No key yet: copy it, then press Paste key'))

    def _paste_key(self):
        k = QApplication.clipboard().text().strip()
        if not re.fullmatch(r'[A-Za-z0-9_.\-]{30,120}', k):      # old 'AIza…' and new 'AQ.…' key formats
            self._show_key_status("That doesn't look like a key: copy it from AI Studio first"); return
        CFG['gemini_key'] = k; self._save_cfg(); self._scrub_secrets()
        self._self_clip_n += 1; QApplication.clipboard().setText('')      # don't leave the key sitting on the clipboard
        self._show_key_status('Checking key…')
        def check():
            try:
                req = urllib.request.Request('https://generativelanguage.googleapis.com/v1beta/models?pageSize=1', headers={'x-goog-api-key': k})
                urllib.request.urlopen(req, timeout=10); ok = True
            except Exception: ok = False
            self.key_checked.emit(ok)
        threading.Thread(target=check, daemon=True).start()

    def _on_key_checked(self, ok):
        if ok: self._show_key_status(); self.notify('✦', 'Nova brain is on', None, None, 1600); self.burst(QColor(150, 110, 255), QColor(80, 200, 255), n=40)
        else: self._show_key_status("✗ Google rejected that key: copy it again and retry")

    def _scrub_secrets(self):
        """Remove anything that looks like an API key from clipboard history."""
        before = len(self.clips)
        self.clips = [c for c in self.clips if not (isinstance(c, str) and looks_secret(c))]
        if len(self.clips) != before: self._save_clips()

    def _render_settings(self):
        while self.theme_grid.count():
            it = self.theme_grid.takeAt(0)
            if it.widget(): it.widget().deleteLater()
        for n, name in enumerate(THEMES):
            sw = ThemeSwatch(name, self._preview_colors(name), name == self.theme_name)
            sw.clicked.connect(lambda _, nm=name: self.set_theme(nm)); self.theme_grid.addWidget(sw, n // 3, n % 3)
        while self.zen_grid.count():
            it = self.zen_grid.takeAt(0)
            if it.widget(): it.widget().deleteLater()
        cur = self._zen_theme_now()
        for n, (name, (b1, b2, b3, base)) in enumerate(ZEN_THEME_COLORS.items()):
            c1, c2, c3 = QColor(*b1), QColor(*b2), QColor(*b3)
            prev = (c1, [c1, c2, c3], QColor(0, 0, 0) if c1.lightness() > 150 else QColor(255, 255, 255), QColor(*base))
            sw = ThemeSwatch(name.title(), prev, name == cur)
            sw.clicked.connect(lambda _, nm=name: self.set_zen_theme(nm)); self.zen_grid.addWidget(sw, n // 3, n % 3)

    def _zen_theme_now(self):
        try:
            prefs = open(os.path.join(ZEN_PROFILE_DIR, 'prefs.js'), encoding='utf-8').read()
            m = re.search(r'user_pref\("zen\.claude\.theme", "([^"]*)"\);', prefs); return m.group(1) if m else ''
        except Exception: return ''

    def set_zen_theme(self, name):
        if name == self._zen_theme_now(): self.notify('🎨', f'Zen is already {name.title()}', None, None, 1200); return
        cmds = getattr(self, 'nova_cmds', None)
        if not cmds: self.notify('⚠', "Couldn't load the Zen switcher"); return
        threading.Thread(target=cmds._apply_zen_theme, args=(name,), daemon=True).start()
        self.notify('🎨', f'Zen → {name.title()} (reopening…)', None, None, 2600)
        c = ZEN_THEME_COLORS[name]; self.burst(QColor(*c[0]), QColor(*c[1]), QColor(*c[2]), n=40)
        QTimer.singleShot(9000, lambda: self.stack.currentIndex() == 7 and self._render_settings())

    def _preview_colors(self, name):
        keep = self.theme_name; self.theme_name = name; c = self.theme_colors(); self.theme_name = keep; return c

    def _set_offset(self, x):
        CFG['top_offset'] = int(x); self._save_cfg()
        if not self.expanded: self.setGeometry(self.pill_rect())
        else: self.setGeometry(self.panel_rect())
    def _set_hover(self, x):
        CFG['hover_open_ms'] = int(x); self._save_cfg()

    # ---------------------------------------------------------- apps launcher
    APPS_HINT = 'Click to launch  ·  drag a shortcut or .exe here to add  ·  Edit to change'
    def _apps_page(self):
        w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(6)
        t = QLabel(self.APPS_HINT); t.setObjectName('dim'); t.setStyleSheet('font-size:11px;'); t.setAlignment(Qt.AlignHCenter)
        v.addWidget(t); self.apps_hint = t; self.apps_page = w
        sa = QScrollArea(); sa.setWidgetResizable(True); host = QWidget(); self.apps_grid = QGridLayout(host); self.apps_sa = sa
        self.apps_grid.setSpacing(7); self.apps_grid.setContentsMargins(0, 0, 0, 0); self.apps_grid.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
        sa.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); sa.setWidget(host); v.addWidget(sa, 1)
        self._icon_cache = {}; self._appx_logos = {}
        self.appx_ready.connect(lambda: (self._icon_cache.clear(), self.stack.currentIndex() == 6 and self._render_apps()))
        threading.Thread(target=self._find_appx_logos, daemon=True).start()
        return w

    def _find_appx_logos(self):
        """Look up Store-app logo files once, in the background, so the Apps tab opens instantly."""
        for a in CFG['apps']:
            spec = a.get('icon') or ''
            if not spec.startswith('appx:'): continue
            found = ''
            try:
                out = subprocess.run(['powershell', '-NoProfile', '-Command', f"(Get-AppxPackage '{spec[5:]}*' | Select -First 1).InstallLocation"],
                                     capture_output=True, text=True, creationflags=0x08000000, timeout=15).stdout.strip()
                if out:
                    for root, _, files in os.walk(out):
                        hit = next((f for f in files if f.lower().startswith('square150x150logo') and f.lower().endswith('.png')), None)
                        if hit: found = os.path.join(root, hit); break
            except Exception: pass
            self._appx_logos[spec] = found
        self.appx_ready.emit()

    def _app_icon(self, a):
        if isinstance(a, str): a = {'name': a, 'launch': a, 'icon': a}
        spec = a.get('icon') or a['launch']
        if spec in self._icon_cache: return self._icon_cache[spec]
        pm = QPixmap()
        hi = os.path.join(APPDIR, 'icons', f"{a['name'].lower().replace(' ', '_')}_hi.png")
        if spec.lower().endswith('.png') and os.path.exists(spec): pm.load(spec)          # downloaded / hand-made icon
        elif os.path.exists(hi): pm.load(hi)                                                # 256px icon pulled from the .exe
        elif spec.startswith('appx:'):
            path = self._appx_logos.get(spec)
            if path is None: return pm            # still being looked up in the background
            if path: pm.load(path)
        elif os.path.exists(spec):
            pm = QFileIconProvider().icon(QFileInfo(spec)).pixmap(48, 48)
        pm = self._trim_icon(pm); self._icon_cache[spec] = pm; return pm
    @staticmethod
    def _trim_icon(pm):
        try:
            if pm.isNull() or not pm.hasAlpha(): return pm
            r = QRegion(pm.mask()).boundingRect()
            if r.isEmpty() or r.width() * r.height() > 0.6 * pm.width() * pm.height(): return pm
            side = int(max(r.width(), r.height()) * 1.08); c = r.center()
            sq = QRect(c.x() - side // 2, c.y() - side // 2, side, side).intersected(pm.rect())
            return pm.copy(sq)
        except Exception: return pm

    def _render_apps(self):
        while self.apps_grid.count():
            it = self.apps_grid.takeAt(0); wd = it.widget()
            if wd is not None: wd.hide(); wd.deleteLater()
        for i, a in enumerate(CFG['apps']):
            b = QPushButton(); b.setFixedSize(102, 72); b.setToolTip(a['name']); b.setContextMenuPolicy(Qt.CustomContextMenu)
            lay = QVBoxLayout(b); lay.setContentsMargins(4, 9, 4, 5); lay.setSpacing(4)
            ic = QLabel(); ic.setAlignment(Qt.AlignHCenter); pm = self._app_icon(a)
            if not pm.isNull(): ic.setPixmap(rounded(pm, 32, 8))
            else: ic.setText(a['name'][:1]); ic.setStyleSheet('font-size:20px; font-weight:800;')
            nm = QLabel(); nm.setAlignment(Qt.AlignHCenter); nm.setStyleSheet('font-size:10px; background:transparent;')
            nm.setText(nm.fontMetrics().elidedText(a['name'], Qt.ElideRight, 94)); lay.addWidget(ic); lay.addWidget(nm)
            b.clicked.connect(lambda _, a=a: self.launch(a)); b.app_ref = a
            b.customContextMenuRequested.connect(lambda _, a=a: self.remove_app(a))
            self.apps_grid.addWidget(b, i // 4, i % 4)

    def _focus_running(self, exe):
        """If the app already has a window open, bring it to the front and return True (don't start a 2nd copy:
        for Zen that made a whole new window, which hid all your tabs behind it)."""
        exe = os.path.basename(exe or '').lower()
        if not exe.endswith('.exe') or exe in ('update.exe', 'explorer.exe'): return False
        found = []
        @ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)
        def cb(h, l):
            if u32.IsWindowVisible(h) and u32.GetWindowTextLengthW(h) > 0 and not u32.GetWindow(h, 4):     # 4 = GW_OWNER
                pid = wt.DWORD(); u32.GetWindowThreadProcessId(h, ctypes.byref(pid))
                if process_name(pid.value) == exe: found.append(h); return False
            return True
        u32.EnumWindows(cb, 0)
        if not found: return False
        h = found[0]
        u32.keybd_event(0x12, 0, 0, 0); u32.keybd_event(0x12, 0, 2, 0)
        if u32.IsIconic(h): u32.ShowWindow(h, 9)
        u32.SetForegroundWindow(h); u32.BringWindowToTop(h)
        return True

    def launch(self, a):
        try:
            if self._focus_running(a.get('icon') if str(a.get('icon', '')).lower().endswith('.exe') else a.get('launch')):
                self.notify('🚀', f"Switched to {a['name']}", None, None, 1200); self.set_expanded(False); return
            self._usage_add(a['name'], 3)
            if a['name'] in GAMES.values(): threading.Thread(target=self._ensure_medal, daemon=True).start()   # Medal ready before the game loads
            target = a['launch']
            if a.get('args'): subprocess.Popen([target] + a['args'].split(), creationflags=0x08000000)
            elif target.startswith('shell:'): subprocess.Popen(['explorer.exe', target])
            else: os.startfile(target)
            self.notify('🚀', f"Opening {a['name']}", None, None, 1500); self.set_expanded(False)
            QTimer.singleShot(380, lambda: self.burst(*self.theme_colors()[1], n=30))
        except Exception: self.notify('⚠', f"Couldn't open {a['name']}")

    def _remember_removed(self, a):
        r = [x for x in CFG.get('apps_removed', []) if x.get('name') != a['name']]; r.insert(0, dict(a)); CFG['apps_removed'] = r[:12]
    def remove_app(self, a):
        self._remember_removed(a); CFG['apps'] = [x for x in CFG['apps'] if x is not a]; self._save_cfg(); self._render_apps(); self.notify('🗑', f"Removed {a['name']}", None, None, 1200)

    def _save_cfg(self):
        try: json.dump(CFG, open(CFG_PATH, 'w', encoding='utf-8'), indent=2)
        except Exception: pass

def tray_icon():
    pm = QPixmap(64, 64); pm.fill(Qt.transparent); p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor(0, 0, 0)); p.setPen(QPen(QColor(255, 255, 255, 180), 3)); p.drawRoundedRect(6, 22, 52, 22, 11, 11)
    p.setBrush(A2); p.setPen(Qt.NoPen); p.drawEllipse(44, 29, 8, 8); p.end(); return QIcon(pm)

def main():
    app = QApplication(sys.argv); app.setQuitOnLastWindowClosed(False)
    worker = Worker(); isl = Island(worker)
    isl._bounce = PressBounce(); app.installEventFilter(isl._bounce)
    isl.mirror = PillMirror(isl)
    def _screens_changed(*_):
        for ms in (800, 3000, 8000): QTimer.singleShot(ms, lambda: (not isl.expanded) and isl._place())
        QTimer.singleShot(7000, isl.desktop_tidy)                # desktop icons back in their blocks too
    app.screenAdded.connect(_screens_changed); app.screenRemoved.connect(_screens_changed); app.primaryScreenChanged.connect(_screens_changed)
    if not CFG.get('setup_done', True): QTimer.singleShot(2500, isl.first_run_setup)
    tray = QSystemTrayIcon(tray_icon()); tray.setToolTip('Holo Island')
    m = QMenu()
    for label, fn in (('Open island', lambda: isl.set_expanded(True)), ('Grab text from screen', isl.start_snip),
                      ('Settings file', lambda: os.startfile(CFG_PATH))):
        a = QAction(label, m); a.triggered.connect(fn); m.addAction(a)
    m.addSeparator(); q = QAction('Quit', m); q.triggered.connect(app.quit); m.addAction(q)
    tray.setContextMenu(m); tray.show()

    def toggle_open():
        if isl.expanded: isl.set_expanded(False)
        else: isl.go(0, animate=False); isl.set_expanded(True); isl.close_timer.start(6000)   # auto-closes if you don't use it
    tray.activated.connect(lambda reason: toggle_open() if reason == QSystemTrayIcon.Trigger else None)

    # global shortcuts: Ctrl+Alt+T = grab text from screen, Ctrl+Alt+Space = open/close the island
    class Hot(QObject):
        text = Signal(); open = Signal(); tabs = Signal()
    hot = Hot(); hot.text.connect(isl.start_snip); hot.open.connect(toggle_open); hot.tabs.connect(isl.open_tab_search)
    # Windows' own hotkey system (RegisterHotKey): reliable in every app, unlike a keyboard hook
    MODS = {'alt': 0x1, 'ctrl': 0x2, 'shift': 0x4, 'cmd': 0x8}
    NAMED = {'space': 0x20, 'enter': 0x0D, 'tab': 0x09}
    def parse(spec):
        mods, key = 0x4000, None          # MOD_NOREPEAT
        for part in spec.lower().split('+'):
            part = part.strip('<>')
            if part in MODS: mods |= MODS[part]
            elif part in NAMED: key = NAMED[part]
            elif len(part) == 1: key = ord(part.upper())
        return mods, key
    combos = {1: (parse(CFG.get('text_hotkey', '<ctrl>+<alt>+t')), hot.text.emit), 2: (parse(CFG.get('open_hotkey', '<ctrl>+<alt>+<space>')), hot.open.emit),
              3: (parse(CFG.get('tabs_hotkey', '<ctrl>+<alt>+z')), hot.tabs.emit)}
    def hotkey_thread():
        for hid, ((mods, key), _) in combos.items():
            if key and not u32.RegisterHotKey(None, hid, mods, key):
                print(f'hotkey {hid} could not be registered (taken by another app)')
        msg = wt.MSG()
        while u32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == 0x0312 and msg.wParam in combos: combos[msg.wParam][1]()
    threading.Thread(target=hotkey_thread, daemon=True).start()

    # testing hook: a JSON {"title","body","app"} dropped at HoloIsland\test_msg.json shows as a message (nothing is sent anywhere)
    def _test_msg():
        p = os.path.join(APPDIR, 'test_msg.json')
        if os.path.exists(p):
            try:
                d = json.load(open(p, encoding='utf-8')); os.remove(p)
                if 'page' in d: isl.set_expanded(True); QTimer.singleShot(500, lambda: isl.go(int(d['page']))); isl.close_timer.start(15000); return
                if 'rain' in d: isl._set_rain(float(d['rain']), None); return          # preview the rain effect
                if 'snapshot' in d: isl.grab().save(d['snapshot']); return
                if 'claude' in d: isl.claude_update({'state': d['claude'], 't': time.time(), 'project': 'my-project'}); return
                if 'style' in d: CFG.update(d['style']); isl.apply_surface(); isl.online.set(isl.online.all); isl._streak_t = 0; return
                if 'roll_snap' in d:
                    isl.p_mid.setText('7:59'); QTimer.singleShot(60, lambda: isl.p_mid.roll_to('8:00'))
                    QTimer.singleShot(60 + int(d.get('ms', 220)), lambda: isl.grab().save(d['roll_snap'])); return
                if 'cycle' in d: isl.cycle_live(int(d['cycle'])); return
                if 'gamebar' in d:                     # preview the in-game bar (pid = any process that draws frames)
                    if d['gamebar']: isl._gb_test = True; isl.game_start = time.time() - 27 * 60; isl.gamebar.start(('VALORANT', int(d['gamebar'])))
                    else: isl._gb_test = False; isl.gamebar.stop()
                    return
                if 'render_t' in d:                      # preview render progress
                    isl.render_update({'name': 'Day 7', 'start': time.time() - 95, 'pct': float(d['render_t']), 'eta': '1m 12s'}); return
                if 'low' in d: isl.device_low(d['low'], int(d.get('pct', 12))); return
                if 'recap' in d:
                    isl.gamebar.rec = {'name': 'VALORANT', 'fps': [141, 155, 162, 149], 'cpu': 58, 'gtemp': 71}
                    pt = os.path.join(APPDIR, 'playtime.json'); isl.session_wrap('VALORANT', int(d['recap'])); return
                if 'daily' in d: isl.show_daily_summary(); return
                if 'card_snap' in d:
                    QTimer.singleShot(700, lambda: isl.grab().save(d['card_snap'])); return
                if 'desk_tidy' in d: isl.desktop_tidy(); return
                if 'post_to' in d: isl._hub_cmd('social_upload', f"post my latest video to {d['post_to']}"); return     # shows the Post card; you press Post
                if 'call_test' in d: isl._show_call(d['call_test']); return
                if 'ring_test' in d:
                    isl._discord_peak = lambda: 0.3; QTimer.singleShot(int(d['ring_test']) * 1000, lambda: setattr(isl, '_discord_peak', lambda: 0.0)); return
                if 'power_test' in d:
                    isl.power_t = time.time() + 5; isl.power_timer = getattr(isl, 'power_timer', None) or QTimer(isl); isl._power_tick(); return
                if 'tab_edit' in d:
                    v = d['tab_edit']
                    if v == 'done': isl.tab_done()
                    else: isl.go(int(v), animate=False); isl.tab_edit()
                    return
                if 'home_edit' in d:
                    v = d['home_edit']
                    if isinstance(v, list): isl.home_set(v); isl._fit_tab(0)
                    elif v == 'on': isl.home_edit()
                    elif v == 'plus': isl.home_plus()
                    else: isl.home_done()
                    return
                if 'dev_conn' in d: isl.device_connected(d['dev_conn'], d.get('name', 'Barracuda X'), int(d.get('pct', 66))); return
                if 'dev_charge' in d:
                    k = d['dev_charge']; isl.device_charging(k, k, int(d.get('pct', 54)))
                    if getattr(isl, 'dev_cards', None) and k in isl.dev_cards: isl.dev_cards[k].set(int(d.get('pct', 54)), True, 'Charging')
                    return
                if 'gping' in d: isl.gamebar.show_ping('●', d['gping'], QColor(120, 135, 255)); return
                if 'gb_snap' in d: isl.gamebar.grab().save(d['gb_snap']); return
                if 'wall_tab' in d: isl._wall_tab(int(d['wall_tab'])); isl.close_timer.start(25000); return
                if 'snaps' in d:                       # a burst of snapshots (to catch short animations)
                    for i in range(int(d.get('n', 40))): QTimer.singleShot(i * int(d.get('ms', 250)), lambda i=i: isl.grab().save(f"{d['snaps']}_{i:03d}.png"))
                    return
                if 'priv' in d: isl.set_privacy(d['priv'].get('mic', []), d['priv'].get('cam', [])); return
                if 'dl_done' in d:
                    isl.download = {'name': d['dl_done'], 'size': 1, 'done': True, 'done_t': time.time(), 'final': ''}; isl.render_pill(); isl.morph()
                    isl.burst(QColor(60, 230, 130), QColor(170, 255, 200), QColor(255, 255, 255), n=44)
                    QTimer.singleShot(7000, lambda: (setattr(isl, 'download', None), isl.render_pill(), isl.morph())); return
                if d.get('upload_demo'):               # shows the upload ring with fake progress - nothing is posted
                    isl.upload_update(sites=['tiktok', 'youtube', 'instagram'])
                    for i, st in enumerate(('tiktok', 'youtube', 'instagram')): QTimer.singleShot(2500 * (i + 1), lambda st=st: isl.upload_update(site=st, ok=True))
                    QTimer.singleShot(8000, lambda: isl.upload_update(finished=True)); return
                isl.on_message(d)
                if d.get('open_reply'): QTimer.singleShot(1200, isl.open_reply)
            except Exception: pass
    tm = QTimer(isl); tm.timeout.connect(_test_msg); tm.start(1000)
    # New-video watcher: any finished video that lands anywhere on your PC (Windows search, once a minute, no folder crawling)
    # -> "ready: post it?" card. Game clips (Medal / OBS / Xbox) are skipped. Off with "video_popups": false.
    def video_watch():
        t0 = time.time(); last = None; size = {}
        while True:
            time.sleep(60)
            try:
                if not CFG.get('video_popups', True) or isl.hidden_for_fs or not hasattr(isl, 'nova_cmds'): continue
                vids = isl.nova_cmds.newest_videos(1)
                if not vids: continue
                p = vids[0]
                if p == last or os.path.getmtime(p) < t0 or isl.rendering: continue
                sz = os.path.getsize(p)
                if size.get(p) != sz: size = {p: sz}; continue           # still being written: check again next minute
                last = p
                if isl.nova_cmds._has_audio(p): isl.ui.emit(lambda p=p: isl.render_update({'done': p}))
            except Exception: pass
    threading.Thread(target=video_watch, daemon=True).start()
    # What If render watcher: spots a Remotion render, shows it on the island, then offers to post the finished video
    def render_watch():
        import psutil
        cur = None
        while True:
            try:
                found = None
                for pr in psutil.process_iter(['name', 'cmdline', 'cwd']):
                    if (pr.info['name'] or '').lower() != 'node.exe': continue
                    cl = pr.info['cmdline'] or []; j = ' '.join(cl).lower()
                    if 'remotion' in j and ' render' in j:
                        outs = [a for a in cl if a.lower().endswith(('.mp4', '.mov', '.webm'))]
                        out = os.path.join(pr.info['cwd'] or '', outs[-1]) if outs else ''
                        found = (pr.pid, out); break
                if found and not cur:
                    nm = os.path.splitext(os.path.basename(found[1]))[0] or 'video'
                    if nm.lower() in ('picture', 'out', 'video', 'render'):            # series renders are all "picture.mp4": use the episode folder
                        par = os.path.basename(os.path.dirname(found[1])); m = re.search(r'(\d+)$', par)
                        nm = f'Day {m.group(1)}' if m and 'interview' in par else par or nm
                    cur = {'pid': found[0], 'out': found[1], 'name': nm, 'start': time.time(), 'pct': None}
                    isl.ui.emit(lambda c=dict(cur): isl.render_update({'name': c['name'], 'start': c['start']}))
                elif found and cur:                         # live % from tools3d/render_progress.py (What If studio)
                    try:
                        st = json.load(open(CFG.get('render_progress', '') or 'none.json', encoding='utf-8'))
                        if st.get('state') == 'rendering' and time.time() - st.get('t', 0) < 20 and st.get('total'):
                            pct = st['done'] / st['total']; stage = st.get('stage', 'rendered')
                            if stage == 'encoded': pct = 0.97 + 0.03 * pct
                            else: pct = 0.97 * pct
                            if cur.get('pct') is None or abs(pct - cur['pct']) >= 0.005 or st.get('eta') != cur.get('eta'):
                                cur['pct'], cur['eta'] = pct, st.get('eta', '')
                                lab = st.get('label') or cur['name']; m = re.search(r'Day\s*\d+', lab)
                                isl.ui.emit(lambda c=dict(cur), lab=(m.group(0) if m else lab): isl.render_update({'name': lab, 'start': c['start'], 'pct': c['pct'], 'eta': c['eta']}))
                    except Exception: pass
                elif cur and not found:
                    ok = cur['out'] and os.path.exists(cur['out']) and os.path.getmtime(cur['out']) > cur['start'] - 5
                    isl.ui.emit(lambda c=dict(cur), ok=ok: isl.render_update({'done': c['out']} if ok else {'failed': True}))
                    cur = None
            except Exception: pass
            time.sleep(3)
    threading.Thread(target=render_watch, daemon=True).start()

    def usage_watch():
        """Claude's token use in the current 5-hour window vs your busiest window so far (read from Claude Code's logs)."""
        base = os.path.join(os.path.expanduser('~'), '.claude', 'projects'); seen = {}; events = []
        while True:
            try:
                for root, _, files in os.walk(base):
                    for f in files:
                        if not f.endswith('.jsonl'): continue
                        fp = os.path.join(root, f); size = os.path.getsize(fp); off = seen.get(fp, 0)
                        if size <= off: continue
                        with open(fp, 'rb') as fh:
                            fh.seek(off); chunk = fh.read(); seen[fp] = off + len(chunk)
                        for line in chunk.splitlines():
                            if b'"usage"' not in line: continue
                            try:
                                o = json.loads(line); u = (o.get('message') or {}).get('usage') or {}
                                tok = sum(int(u.get(k) or 0) for k in ('input_tokens', 'output_tokens', 'cache_creation_input_tokens'))
                                ts = datetime.datetime.fromisoformat(o['timestamp'].replace('Z', '+00:00')).timestamp()
                                if tok: events.append((ts, tok))
                            except Exception: pass
                events.sort(); blocks = []
                for ts, tok in events:
                    if not blocks or ts >= blocks[-1][0] + 5 * 3600: blocks.append([ts - ts % 3600, 0])
                    blocks[-1][1] += tok
                if blocks and time.time() < blocks[-1][0] + 5 * 3600:
                    cur = blocks[-1][1]; peak = max([b[1] for b in blocks[:-1]] + [cur])
                    reset = datetime.datetime.fromtimestamp(blocks[-1][0] + 5 * 3600).strftime('%I:%M %p').lstrip('0')
                    isl.claude_usage = {'pct': int(round(100 * cur / max(1, peak))), 'reset': reset, 'tokens': cur}
                else: isl.claude_usage = None
            except Exception: pass
            time.sleep(90)
    threading.Thread(target=usage_watch, daemon=True).start()

    def download_watch():
        """Zen/Firefox downloads write '<file>.part' while downloading: show progress on the island, then 'Downloaded'."""
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders') as k:
                dl_dir = os.path.expandvars(winreg.QueryValueEx(k, '{374DE290-123F-4565-9164-39C4925E467B}')[0])
        except Exception: dl_dir = os.path.expanduser('~\\Downloads')
        cur = None
        while True:
            try:
                parts = [os.path.join(dl_dir, f) for f in os.listdir(dl_dir) if f.endswith('.part')]
                if parts:
                    fp = max(parts, key=os.path.getmtime); size = os.path.getsize(fp); now = time.time()
                    if not cur or cur['path'] != fp: cur = {'path': fp, 'name': os.path.basename(fp)[:-5], 'size': size, 't': now, 'speed': 0}
                    else:
                        dt = now - cur['t']
                        if dt > 0.5: cur['speed'] = 0.6 * cur['speed'] + 0.4 * ((size - cur['size']) / dt / 1048576); cur['size'] = size; cur['t'] = now
                    isl.ui.emit(lambda c=dict(cur): (setattr(isl, 'download', c), isl.render_pill(), isl.morph()))
                elif cur:
                    final = cur['path'][:-5]; done = dict(cur, done=True, done_t=time.time(), final=final); cur = None
                    if os.path.exists(final):
                        isl.ui.emit(lambda d=done: (setattr(isl, 'download', d), isl.render_pill(), isl.morph(), isl.burst(QColor(60, 230, 130), QColor(170, 255, 200), QColor(255, 255, 255), n=44),
                                                    isl.game_ping('⬇', 'Downloaded ' + d['name'][:40], QColor(124, 200, 255))))
                        for _ in range(14):                       # stays ~7 s, or until you tap it
                            time.sleep(0.5)
                            if not getattr(isl, 'download', None): break
                    isl.ui.emit(lambda: (setattr(isl, 'download', None), isl.render_pill(), isl.morph()))
            except Exception: pass
            time.sleep(1.0)
    threading.Thread(target=download_watch, daemon=True).start()
    def privacy_watch():
        """Which apps are using the mic / webcam right now (Windows' own privacy records: in use = LastUsedTimeStop is 0)."""
        import winreg
        base = r'Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore'
        def nice(key):
            name = key.split('#')[-1] if '#' in key else key.split('_')[0].split('.')[-1]
            return re.sub(r'(?i)\.exe$', '', name)
        def in_use(cap, running):
            out = []
            def scan(path):
                try: k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, path)
                except OSError: return
                i = 0
                while True:
                    try: sub = winreg.EnumKey(k, i)
                    except OSError: break
                    i += 1
                    if sub == 'NonPackaged': scan(path + '\\NonPackaged'); continue
                    try:
                        with winreg.OpenKey(k, sub) as sk:
                            if winreg.QueryValueEx(sk, 'LastUsedTimeStop')[0] == 0 and winreg.QueryValueEx(sk, 'LastUsedTimeStart')[0] > 0:
                                if '#' in sub and sub.split('#')[-1].lower() not in running: continue   # stale record: that app isn't open
                                n = nice(sub)
                                if n.lower() not in ('python', 'pythonw') and n not in out: out.append(n)
                    except OSError: pass
            scan(base + '\\' + cap); return out
        prev = None
        while True:
            try:
                import psutil
                running = {(pr.info['name'] or '').lower() for pr in psutil.process_iter(['name'])}
                mic, cam = in_use('microphone', running), in_use('webcam', running)
                if (mic, cam) != prev: prev = (mic, cam); isl.ui.emit(lambda m=mic, c=cam: isl.set_privacy(m, c))
            except Exception: pass
            time.sleep(2.0)
    threading.Thread(target=privacy_watch, daemon=True).start()

    def claude_watch():
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'claude_status.json'); last = 0
        while True:
            try:
                m = os.path.getmtime(path)
                if m != last:
                    first = last == 0; last = m
                    st = json.load(open(path, encoding='utf-8'))
                    if not first and time.time() - st.get('t', 0) < 60: isl.ui.emit(lambda st=st: isl.claude_update(st))
                c = getattr(isl, 'claude', None)
                if c:
                    if time.time() - getattr(isl, '_claude_proc_t', 0) > 4:     # is Claude (app or Claude Code) still running at all?
                        import psutil
                        isl._claude_proc_t = time.time()
                        isl._claude_alive = any((pr.info['name'] or '').lower() in ('claude.exe', 'claude') for pr in psutil.process_iter(['name']))
                    quiet = time.time() - os.path.getmtime(path)                # hooks fire after every step, so silence = stalled
                    if not getattr(isl, '_claude_alive', True) or (c['state'] == 'working' and quiet > 600):
                        isl.ui.emit(lambda: (setattr(isl, 'claude', None), isl.render_pill(), isl.morph()))
            except Exception: pass
            time.sleep(0.7)
    threading.Thread(target=claude_watch, daemon=True).start()

    def keysync_watch():
        """Keyboard RGB sync (KeySync) keeps dying over sleep / wake: if it's not running, start it again (every 30 s)."""
        ks = os.path.join(os.path.expanduser('~'), 'KeySync', 'keysync.pyw')
        time.sleep(40)                                                 # give the startup task its chance first
        while True:
            try:
                import psutil
                if os.path.exists(ks) and not any('keysync.pyw' in ' '.join(pr.info['cmdline'] or []).lower() for pr in psutil.process_iter(['cmdline'])):
                    subprocess.Popen([os.path.join(os.path.dirname(sys.executable), 'pythonw.exe'), ks], cwd=os.path.dirname(ks),
                                     creationflags=0x00000008 | 0x00000200)        # detached, so it outlives the island
            except Exception: pass
            time.sleep(30)
    threading.Thread(target=keysync_watch, daemon=True).start()

    def device_watch():
        """Once a minute: battery + charging of the mouse, headset and controller (device_battery.py)."""
        time.sleep(20)
        while True:
            try:
                import device_battery as db
                res = db.read_all()
                isl.ui.emit(lambda res=res: isl._on_devices(res))
            except Exception: pass
            for _ in range(7):                       # headset off: look for it every 8 s so switching it on shows up fast
                time.sleep(8)
                try:
                    if getattr(isl, 'dev_conn', {}).get('Headset') is False and not isl.hidden_for_fs:
                        hr = db.read_headset()
                        if any(hr.values()): isl.ui.emit(lambda hr=hr: isl._on_devices(hr, full=False)); break
                except Exception: pass
    threading.Thread(target=device_watch, daemon=True).start()
    try: json.dump(sorted(set(GAMES) | {k.lower() for k in CFG.get('extra_games', {})}), open(os.path.join(APPDIR, 'fps_games.json'), 'w'))   # for the FPS helper
    except Exception: pass

    QTimer.singleShot(500, isl.apply_surface)
    QTimer.singleShot(700, isl.boot_intro)
    sch = QTimer(isl); sch.timeout.connect(isl.schedule_tick); sch.start(1000)

    # Discord profile pictures for message cards: grab them soon after start, then every 10 min (new chats get picked up)
    QTimer.singleShot(9000, lambda: isl._refresh_avatars(True))
    av = QTimer(isl); av.timeout.connect(lambda: isl._refresh_avatars(True)); av.start(10 * 60 * 1000)
    dw = QTimer(isl); dw.timeout.connect(isl._watch_discord_restore); dw.start(5000)

    # Island actions (gaming buttons, posting, tab search): the same reliable commands Nova used, without the voice.
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from nova_commands import Commands
        env = {'CFG': CFG, 'THEMES': THEMES, '_VOL': _VOL, 'get_volume': get_volume, 'mic_endpoint': mic_endpoint, 'WORKSHOP_DIRS': WORKSHOP_DIRS}
        isl.nova_cmds = Commands(isl, env)
        isl.nova_say = lambda text, on_done=None: None          # no voice: replies show on the island instead
    except Exception as e: print('Island actions failed to load:', e)

    # Nova voice assistant: OFF by default now (set "nova_enabled": true in config.json to bring it back - nothing was deleted)
    if CFG.get('nova_enabled', False):
        try:
            from nova import Nova, say, warm_voice
            warm_voice()
            isl.nova = Nova(isl.nova_cmds.vocab(), CFG.get('nova_mics', ['Microphone Array', 'Razer Barracuda']))   # laptop + headset mics
            isl.nova.woke.connect(isl.nova_woke); isl.nova.level.connect(isl.nova_level)
            isl.nova_say = say
            isl.brain_done.connect(isl.on_brain_done)
            isl.nova.followup.connect(isl.on_followup)
            isl.nova.chat_start.connect(isl.on_chat_start); isl.nova.chat.connect(isl.on_chat)
            isl.nova.nudge.connect(lambda: isl.nova_say('Yeah?'))        # "Hey Nova" + pause: answer instantly, keep listening
            isl.nova.heard.connect(isl.on_nova_heard); isl.nova.failed.connect(isl.on_nova_failed); isl.nova.dismissed.connect(isl.on_nova_dismissed)
        except Exception as e:
            print('Nova failed to start:', e)
    sys.exit(app.exec())

if __name__ == '__main__':
    main()

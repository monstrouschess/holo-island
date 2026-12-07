# Nova's hands and eyes (made by Claude): screenshots, clicking, typing, keys, and long-term memory.
# The idea (look at the screen -> decide -> click/type -> look again) comes from open-source "Jarvis" agents
# such as PersonalJarvis (MIT); this is a small Windows-only rewrite of it, not their code.
import os, re, json, time, base64, ctypes, ctypes.wintypes as wt

u32, g32 = ctypes.windll.user32, ctypes.windll.gdi32
NOVA_DIR = os.path.join(os.environ['APPDATA'], 'HoloIsland', 'nova')
MEMORY = os.path.join(NOVA_DIR, 'memory.json')

# ------------------------------------------------------------ screen
def monitors():
    """Each monitor's rectangle in real screen pixels, the one with your mouse on it first."""
    rects = []
    @ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HMONITOR, wt.HDC, ctypes.POINTER(wt.RECT), wt.LPARAM)
    def cb(h, dc, r, l):
        rects.append((r.contents.left, r.contents.top, r.contents.right, r.contents.bottom)); return True
    u32.EnumDisplayMonitors(None, None, cb, 0)
    p = wt.POINT(); u32.GetCursorPos(ctypes.byref(p))
    rects.sort(key=lambda r: not (r[0] <= p.x < r[2] and r[1] <= p.y < r[3]))
    return rects

class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [('biSize', wt.DWORD), ('biWidth', wt.LONG), ('biHeight', wt.LONG), ('biPlanes', wt.WORD), ('biBitCount', wt.WORD),
                ('biCompression', wt.DWORD), ('biSizeImage', wt.DWORD), ('biXPelsPerMeter', wt.LONG), ('biYPelsPerMeter', wt.LONG),
                ('biClrUsed', wt.DWORD), ('biClrImportant', wt.DWORD)]

def grab(rect, max_w=1400):
    """Screenshot one monitor -> JPEG bytes (stays in memory, never saved)."""
    from PySide6.QtGui import QImage
    from PySide6.QtCore import QBuffer, QIODevice, Qt
    l, t, r, b = rect; w, h = r - l, b - t
    sdc = u32.GetDC(0); mdc = g32.CreateCompatibleDC(sdc); bmp = g32.CreateCompatibleBitmap(sdc, w, h)
    old = g32.SelectObject(mdc, bmp)
    g32.BitBlt(mdc, 0, 0, w, h, sdc, l, t, 0x00CC0020 | 0x40000000)
    bi = BITMAPINFOHEADER(ctypes.sizeof(BITMAPINFOHEADER), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
    buf = ctypes.create_string_buffer(w * h * 4)
    g32.GetDIBits(mdc, bmp, 0, h, buf, ctypes.byref(bi), 0)
    g32.SelectObject(mdc, old); g32.DeleteObject(bmp); g32.DeleteDC(mdc); u32.ReleaseDC(0, sdc)
    img = QImage(buf.raw, w, h, w * 4, QImage.Format_RGB32).copy()
    if w > max_w: img = img.scaledToWidth(max_w, Qt.SmoothTransformation)
    qb = QBuffer(); qb.open(QIODevice.WriteOnly); img.save(qb, 'JPG', 72)
    return bytes(qb.data())

def screen_parts():
    """Gemini message parts: one JPEG per monitor (mouse's monitor = screen 0)."""
    parts, rects = [], monitors()
    for i, r in enumerate(rects):
        parts.append({'text': f'Screen {i}:'})
        parts.append({'inline_data': {'mime_type': 'image/jpeg', 'data': base64.b64encode(grab(r)).decode()}})
    return parts, rects

def foreground_title():
    h = u32.GetForegroundWindow(); n = u32.GetWindowTextLengthW(h)
    b = ctypes.create_unicode_buffer(n + 1); u32.GetWindowTextW(h, b, n + 1); return b.value

# ------------------------------------------------------------ mouse + keyboard
def click_at(x, y, button='left', double=False):
    u32.SetCursorPos(int(x), int(y)); time.sleep(0.08)
    down, up = (0x0008, 0x0010) if button == 'right' else (0x0002, 0x0004)
    for _ in range(2 if double else 1):
        u32.mouse_event(down, 0, 0, 0, 0); time.sleep(0.03); u32.mouse_event(up, 0, 0, 0, 0); time.sleep(0.08)

def scroll(amount):
    u32.mouse_event(0x0800, 0, 0, int(amount) * 120, 0)

VK = {'ctrl': 0x11, 'control': 0x11, 'shift': 0x10, 'alt': 0x12, 'win': 0x5B, 'windows': 0x5B, 'enter': 0x0D, 'return': 0x0D,
      'tab': 0x09, 'esc': 0x1B, 'escape': 0x1B, 'space': 0x20, 'backspace': 0x08, 'delete': 0x2E, 'del': 0x2E, 'up': 0x26,
      'down': 0x28, 'left': 0x25, 'right': 0x27, 'home': 0x24, 'end': 0x23, 'pageup': 0x21, 'pagedown': 0x22,
      **{f'f{i}': 0x6F + i for i in range(1, 13)}}

def press(combo):
    """'ctrl+t', 'alt+tab', 'enter', 'ctrl+shift+esc' ..."""
    vks = []
    for k in combo.lower().replace(' ', '').split('+'):
        if k in VK: vks.append(VK[k])
        elif len(k) == 1 and k.isalnum(): vks.append(ord(k.upper()))
        else: raise ValueError(f'unknown key {k!r}')
    for v in vks: u32.keybd_event(v, 0, 0, 0); time.sleep(0.02)
    for v in reversed(vks): u32.keybd_event(v, 0, 2, 0)

class KEYBDINPUT(ctypes.Structure):
    _fields_ = [('wVk', wt.WORD), ('wScan', wt.WORD), ('dwFlags', wt.DWORD), ('time', wt.DWORD), ('dwExtraInfo', ctypes.c_size_t)]
class INPUT(ctypes.Structure):
    class _U(ctypes.Union):
        _fields_ = [('ki', KEYBDINPUT), ('pad', ctypes.c_byte * 32)]
    _anonymous_ = ('u',); _fields_ = [('type', wt.DWORD), ('u', _U)]

def type_text(text):
    """Types like a keyboard would (unicode), without touching your clipboard."""
    for ch in text:
        if ch == '\n': press('shift+enter'); continue
        for flags in (0x0004, 0x0004 | 0x0002):          # KEYEVENTF_UNICODE, then key up
            inp = INPUT(type=1); inp.ki = KEYBDINPUT(0, ord(ch), flags, 0, 0)
            u32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))
        time.sleep(0.006)

# ------------------------------------------------------------ long-term memory
def load_memory():
    try: return json.load(open(MEMORY, encoding='utf-8'))
    except Exception: return []

def remember(fact):
    facts = [f for f in load_memory() if f.lower() != fact.lower()] + [fact.strip()]
    os.makedirs(NOVA_DIR, exist_ok=True)
    json.dump(facts[-60:], open(MEMORY, 'w', encoding='utf-8'), indent=1)

def forget(words):
    w = words.lower(); facts = load_memory(); keep = [f for f in facts if w not in f.lower()]
    json.dump(keep, open(MEMORY, 'w', encoding='utf-8'), indent=1); return len(facts) - len(keep)

# ------------------------------------------------------------ Zen tabs (read + switch through Windows UI Automation)
import threading
_UIA = threading.local()     # one UI Automation client PER THREAD: using one from another thread's COM apartment deadlocks
def _uia():
    if not getattr(_UIA, 'ua', None):
        import comtypes, comtypes.client
        try: comtypes.CoInitializeEx(0 if threading.current_thread() is not threading.main_thread() else 2)   # workers: MTA, no pump needed
        except Exception: pass
        comtypes.client.GetModule('UIAutomationCore.dll')
        from comtypes.gen import UIAutomationClient as U
        _UIA.U = U; _UIA.ua = comtypes.client.CreateObject(U.CUIAutomation, interface=U.IUIAutomation)
    return _UIA.U, _UIA.ua

def _zen_hwnd():
    found = []
    @ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)
    def cb(h, l):
        cls = ctypes.create_unicode_buffer(64); u32.GetClassNameW(h, cls, 64)
        if cls.value == 'MozillaWindowClass' and u32.IsWindowVisible(h) and u32.GetWindowTextLengthW(h) > 0: found.append(h); return False
        return True
    u32.EnumWindows(cb, 0)
    return found[0] if found else None

def zen_tabs():
    """[(title, url or '', tab element)] for Zen's real tabs (not tab-looking buttons inside web pages)."""
    h = _zen_hwnd()
    if not h: return []
    U, ua = _uia(); root = ua.ElementFromHandle(h)
    cond = lambda t: ua.CreatePropertyCondition(U.UIA_ControlTypePropertyId, t)
    urls = {}
    docs = root.FindAll(U.TreeScope_Descendants, cond(U.UIA_DocumentControlTypeId))
    for k in range(docs.Length):
        d = docs.GetElement(k)
        try: urls[d.CurrentName] = d.GetCurrentPattern(U.UIA_ValuePatternId).QueryInterface(U.IUIAutomationValuePattern).CurrentValue or ''
        except Exception: pass
    walker = ua.ControlViewWalker; out = []
    items = root.FindAll(U.TreeScope_Descendants, cond(U.UIA_TabItemControlTypeId))
    for k in range(items.Length):
        e = items.GetElement(k); p = e; in_page = False
        for _ in range(12):                               # inside a web page? then it's not a browser tab
            p = walker.GetParentElement(p)
            if not p: break
            if p.CurrentControlType == U.UIA_DocumentControlTypeId: in_page = True; break
        if not in_page and e.CurrentName: out.append((e.CurrentName, urls.get(e.CurrentName, ''), e))
    return out

def select_tab(el):
    U, _ = _uia()
    try: el.GetCurrentPattern(U.UIA_SelectionItemPatternId).QueryInterface(U.IUIAutomationSelectionItemPattern).Select()
    except Exception:
        el.GetCurrentPattern(U.UIA_InvokePatternId).QueryInterface(U.IUIAutomationInvokePattern).Invoke()

_TAB_STOP = {'the', 'a', 'my', 'tab', 'tabs', 'page', 'one', 'that', 'this', 'open', 'up', 'on', 'in', 'zen', 'pull', 'show', 'me',
             'it', 'to', 'go', 'back', 'other', 'another', 'different', 'switch', 'please', 'bro', 'mate', 'nova', 'hey', 'and', 'of'}

def _spoken_words(words):
    """Words to match, with spelled-out letters joined back up: 'L-O-Q' / 'l o q' / 'L.O.Q.' -> 'loq'."""
    w = re.sub(r'\b([a-z])[\s.\-]+(?=[a-z]\b)', r'\1', words.lower())          # l-o-q -> loq
    return [x for x in re.findall(r'[a-z0-9]+', w) if x not in _TAB_STOP]

def rank_tabs(words):
    """[(score 0-1, title, url, element)] best first, for spoken words like 'the lenovo monitor'."""
    import difflib
    want = _spoken_words(words)
    if not want: return []
    out = []
    for title, url, el in zen_tabs():
        have = re.findall(r'[a-z0-9]+', (title + ' ' + url).lower())
        s = sum(1 if w in have else 0.7 if difflib.get_close_matches(w, have, n=1, cutoff=0.75) else 0 for w in want) / len(want)
        if s >= 0.5: out.append((s, title, url, el))
    return sorted(out, key=lambda x: -x[0])

def find_tab(words):
    """Best Zen tab for spoken words, or None."""
    r = rank_tabs(words)
    return (r[0][1], r[0][2], r[0][3]) if r else None

def active_tab_title():
    h = _zen_hwnd()
    if not h: return ''
    t = ctypes.create_unicode_buffer(512); u32.GetWindowTextW(h, t, 512)
    return re.sub(r'\s+[—-]\s+Zen Browser$', '', t.value)

def tab_titles():
    return [t for t, _, _ in zen_tabs()]

def tab_with_url(url):
    """An open Zen tab already showing this exact page (ignores http/https/www and a trailing slash)."""
    norm = lambda u: re.sub(r'^https?://(www\.)?', '', u or '').rstrip('/').lower()
    for title, u, el in zen_tabs():
        if u and norm(u) == norm(url): return (title, u, el)
    return None
def tab_text(words=''):
    """(title, text) of a Zen tab: the one matching words, else the tab you're on. Read through UI Automation,
    so it gets the WHOLE page (specs further down too), not just what's on screen."""
    U, ua = _uia(); h = _zen_hwnd()
    if not h: return None, ''
    t = ctypes.create_unicode_buffer(512); u32.GetWindowTextW(h, t, 512); active = t.value
    want = find_tab(words)[0] if words and find_tab(words) else None
    docs = ua.ElementFromHandle(h).FindAll(U.TreeScope_Descendants, ua.CreatePropertyCondition(U.UIA_ControlTypePropertyId, U.UIA_DocumentControlTypeId))
    for k in range(docs.Length):
        d = docs.GetElement(k); name = d.CurrentName or ''
        if name and ((want and name == want) or (not want and active.startswith(name))):
            try: txt = d.GetCurrentPattern(U.UIA_TextPatternId).QueryInterface(U.IUIAutomationTextPattern).DocumentRange.GetText(-1)
            except Exception: txt = ''
            txt = re.sub(r'[\ufffc\s]+', ' ', txt).strip()
            return name, txt
    return want, ''       # tab found but Zen has unloaded it (switch to it first)

# ------------------------------------------------------------ run ALL UI Automation work on one background thread
# (on the island's GUI thread a UIA call pumps messages while it waits; the island's own timers can then start another
#  UIA call inside it and the two deadlock. One dedicated MTA worker thread avoids that completely.)
import queue as _queue, functools as _functools
_UIA_JOBS = _queue.Queue(); _UIA_THREAD = {}
def _uia_worker():
    while True:
        fn, args, kw, box, done = _UIA_JOBS.get()
        try: box['r'] = fn(*args, **kw)
        except Exception as e: box['e'] = e
        done.set()
def _on_uia_thread(fn):
    @_functools.wraps(fn)
    def call(*args, **kw):
        t = _UIA_THREAD.get('t')
        if t is None or not t.is_alive():
            t = _UIA_THREAD['t'] = threading.Thread(target=_uia_worker, daemon=True, name='nova-uia'); t.start()
        if threading.current_thread() is t: return fn(*args, **kw)        # already on it (one helper calling another)
        box, done = {}, threading.Event(); _UIA_JOBS.put((fn, args, kw, box, done))
        if not done.wait(8): raise TimeoutError('Zen took too long to answer')
        if 'e' in box: raise box['e']
        return box.get('r')
    return call
for _n in ('zen_tabs', 'find_tab', 'rank_tabs', 'tab_titles', 'select_tab', 'tab_with_url', 'tab_text'):
    globals()[_n] = _on_uia_thread(globals()[_n])

# ------------------------------------------------------------ other apps (Discord etc.) through UI Automation
def _app_hwnd(words):
    """Top-level window whose title or program name matches words ('discord', 'claude')."""
    want = words.lower().strip(); found = []
    @ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)
    def cb(h, l):
        if not u32.IsWindowVisible(h) or u32.GetWindowTextLengthW(h) == 0: return True
        t = ctypes.create_unicode_buffer(300); u32.GetWindowTextW(h, t, 300)
        if want in t.value.lower(): found.append(h); return False
        return True
    u32.EnumWindows(cb, 0)
    return found[0] if found else None

def _wake_accessibility(h):
    """Electron/Chromium apps (Discord, Claude) only build their accessibility tree once asked: ask, then wait a moment."""
    kids = []
    @ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)
    def cb(c, l):
        n = ctypes.create_unicode_buffer(80); u32.GetClassNameW(c, n, 80)
        if 'RenderWidgetHost' in n.value: kids.append(c)
        return True
    u32.EnumChildWindows(h, cb, 0)
    res = wt.DWORD()
    for c in kids: u32.SendMessageTimeoutW(c, 0x003D, 0, 0xFFFFFFE7, 2, 800, ctypes.byref(res))

def _all(root, ctype):
    U, ua = _uia()
    arr = root.FindAll(U.TreeScope_Descendants, ua.CreatePropertyCondition(U.UIA_ControlTypePropertyId, ctype))
    return [arr.GetElement(k) for k in range(arr.Length)]

def app_text(words, limit=6000):
    """Readable text of an app's window (e.g. the open Discord chat: who said what, when)."""
    U, ua = _uia(); h = _app_hwnd(words)
    if not h: return None
    root = ua.ElementFromHandle(h)
    items = _all(root, U.UIA_ListItemControlTypeId)
    if len(items) < 3: _wake_accessibility(h); time.sleep(1.5); items = _all(root, U.UIA_ListItemControlTypeId)
    t = ctypes.create_unicode_buffer(300); u32.GetWindowTextW(h, t, 300)
    lines = [re.sub(r'\s+', ' ', e.CurrentName).strip() for e in items if e.CurrentName]
    lines = [l for l in lines if len(l) > 2]
    return f'WINDOW: {t.value}\n' + '\n'.join(lines)[-limit:]

def _squash(s):
    """'𝕭𝖔𝖇' / 'S A M' -> 'bob' / 'sam' (fancy letters to plain, no spaces/symbols). Names with no letters
    at all (e.g. '✧') get a stable code instead of nothing."""
    import unicodedata, hashlib
    out = re.sub(r'[^a-z0-9]', '', unicodedata.normalize('NFKC', s).lower())
    return out or 'x' + hashlib.md5(s.encode('utf-8')).hexdigest()[:8]

def discord_open_dm(who):
    """Open the DM with `who` straight from Discord's DM list (no searching). Returns the DM name, or None."""
    import difflib
    U, ua = _uia(); h = _app_hwnd('discord')
    if not h: return None
    root = ua.ElementFromHandle(h)
    links = _all(root, U.UIA_HyperlinkControlTypeId)
    if len(links) < 5: _wake_accessibility(h); time.sleep(1.5); links = _all(root, U.UIA_HyperlinkControlTypeId)
    dms = [(e, re.split(r' \((?:direct|group) message\)', e.CurrentName)[0]) for e in links       # DMs AND group chats
           if re.search(r'\((?:direct|group) message\)', e.CurrentName or '')]
    want = _squash(who); best, score = None, 0
    for e, name in dms:
        n = _squash(name)
        s = 1.0 if n == want else 0.9 if want and (want in n or n in want) else difflib.SequenceMatcher(None, want, n).ratio()
        if s > score: best, score = (e, name), s
    if not best or score < 0.75: return None
    e, name = best
    try: e.GetCurrentPattern(U.UIA_InvokePatternId).QueryInterface(U.IUIAutomationInvokePattern).Invoke()
    except Exception: e.GetCurrentPattern(U.UIA_LegacyIAccessiblePatternId).QueryInterface(U.IUIAutomationLegacyIAccessiblePattern).DoDefaultAction()
    return name

def discord_focus_box():
    """Put the cursor in the open chat's message box. True if found."""
    U, ua = _uia(); h = _app_hwnd('discord')
    if not h: return False
    for e in _all(ua.ElementFromHandle(h), U.UIA_EditControlTypeId):
        if (e.CurrentName or '').lower().startswith('message'):
            try: e.SetFocus(); return True
            except Exception: return False
    return False

for _n in ('app_text', 'discord_open_dm', 'discord_focus_box'):
    globals()[_n] = _on_uia_thread(globals()[_n])

# ------------------------------------------------------------ Discord profile pictures (for the island's message cards)
def _grab_window(h):
    """Picture of a whole window even when it's behind other windows (PrintWindow + full-content flag for Chromium apps)."""
    from PySide6.QtGui import QImage
    r = wt.RECT(); u32.GetWindowRect(h, ctypes.byref(r)); w, hh = r.right - r.left, r.bottom - r.top
    if w <= 0 or hh <= 0: return None, r
    hdc = u32.GetWindowDC(h); mdc = g32.CreateCompatibleDC(hdc); bmp = g32.CreateCompatibleBitmap(hdc, w, hh); g32.SelectObject(mdc, bmp)
    ok = u32.PrintWindow(h, mdc, 2)
    class BMI(ctypes.Structure):
        _fields_ = [('biSize', wt.DWORD), ('biWidth', ctypes.c_long), ('biHeight', ctypes.c_long), ('biPlanes', wt.WORD), ('biBitCount', wt.WORD),
                    ('biCompression', wt.DWORD), ('biSizeImage', wt.DWORD), ('biXPelsPerMeter', ctypes.c_long), ('biYPelsPerMeter', ctypes.c_long),
                    ('biClrUsed', wt.DWORD), ('biClrImportant', wt.DWORD)]
    bi = BMI(); bi.biSize = ctypes.sizeof(BMI); bi.biWidth = w; bi.biHeight = -hh; bi.biPlanes = 1; bi.biBitCount = 32
    buf = ctypes.create_string_buffer(w * hh * 4); g32.GetDIBits(mdc, bmp, 0, hh, buf, ctypes.byref(bi), 0)
    g32.DeleteObject(bmp); g32.DeleteDC(mdc); u32.ReleaseDC(h, hdc)
    if not ok: return None, r
    return QImage(buf.raw, w, hh, QImage.Format_RGB32).copy(), r

def discord_avatars(out_dir):
    """Save the avatar of everyone in Discord's DM list (people + group chats) as out_dir/<name>.png. Returns how many.
    Needs Discord open (not minimised) on the DM list; otherwise keeps the old pictures."""
    U, ua = _uia(); h = _app_hwnd('discord')
    if not h or u32.IsIconic(h): return 0
    root = ua.ElementFromHandle(h)
    links = [e for e in _all(root, U.UIA_HyperlinkControlTypeId) if re.search(r'\((?:direct|group) message\)', e.CurrentName or '')]
    if len(links) < 2: _wake_accessibility(h); time.sleep(1.2); links = [e for e in _all(root, U.UIA_HyperlinkControlTypeId) if re.search(r'\((?:direct|group) message\)', e.CurrentName or '')]
    if not links: return 0
    # where the avatar sits inside a row (learned from a row that has a picture), so group icons can be cut out too
    off = None; rows = []
    for e in links:
        lr = e.CurrentBoundingRectangle; name = re.split(r' \((?:direct|group) message\)', e.CurrentName)[0]
        ims = e.FindAll(U.TreeScope_Descendants, ua.CreatePropertyCondition(U.UIA_ControlTypePropertyId, U.UIA_ImageControlTypeId))
        ir = ims.GetElement(0).CurrentBoundingRectangle if ims.Length else None
        if ir and off is None and ir.right > ir.left: off = (ir.left - lr.left, ir.top - lr.top, ir.right - ir.left)
        rows.append((name, lr, ir))
    if off is None: return 0
    img, wr = _grab_window(h)
    if img is None or img.isNull(): return 0
    os.makedirs(out_dir, exist_ok=True); n = 0
    for name, lr, ir in rows:
        if lr.bottom <= lr.top or lr.top < wr.top or lr.bottom > wr.bottom: continue           # scrolled out of view
        x, y, s = (ir.left, ir.top, ir.right - ir.left) if ir and ir.right > ir.left else (lr.left + off[0], lr.top + off[1], off[2])
        crop = img.copy(x - wr.left, y - wr.top, s, s)
        if crop.isNull(): continue
        sm = crop.scaled(6, 6); ls = [sm.pixelColor(i, j).lightness() for i in range(6) for j in range(6)]
        if max(ls) - min(ls) < 6: continue                       # flat single colour = not drawn yet (dark pictures still count)
        crop.save(os.path.join(out_dir, _squash(name) + '.png')); n += 1
    return n

globals()['discord_avatars'] = _on_uia_thread(discord_avatars)

def discord_presence():
    """[(name, status)] for people in Discord's DM list who are online/idle/dnd/streaming (from their accessibility labels)."""
    U, ua = _uia(); h = _app_hwnd('discord')
    if not h: return []
    out = []
    for e in _all(ua.ElementFromHandle(h), U.UIA_HyperlinkControlTypeId):
        n = e.CurrentName or ''
        m = re.match(r'(.+?) \(direct message\), (Online|Idle|Do Not Disturb|Streaming)', n)
        if m: out.append((m.group(1), m.group(2)))
    return out

globals()['discord_presence'] = _on_uia_thread(discord_presence)


# ---- Discord calls (read from Discord's own window: its DM list says ", Ongoing Call" on a chat with a live call)
def discord_calls():
    """{'calls': [chat names with a live call], 'in_call': are you in a Discord call} or None if Discord's window isn't there."""
    U, ua = _uia(); h = _app_hwnd('discord')
    if not h: return None
    root = ua.ElementFromHandle(h)
    calls = []
    for e in _all(root, U.UIA_HyperlinkControlTypeId):
        n = e.CurrentName or ''
        if re.search(r'ongoing call|incoming call|ringing', n, re.I) and re.search(r'\((?:direct|group) message\)', n):
            calls.append(re.split(r' \((?:direct|group) message\)', n)[0].strip())
    in_call = any((b.CurrentName or '') in ('Disconnect', 'Leave Call', 'Hang Up') for b in _all(root, U.UIA_ButtonControlTypeId))
    return {'calls': calls, 'in_call': in_call}

def _press_named(root, U, names):
    for b in _all(root, U.UIA_ButtonControlTypeId):
        if (b.CurrentName or '').strip() in names:
            try: b.GetCurrentPattern(U.UIA_InvokePatternId).QueryInterface(U.IUIAutomationInvokePattern).Invoke()
            except Exception: b.GetCurrentPattern(U.UIA_LegacyIAccessiblePatternId).QueryInterface(U.IUIAutomationLegacyIAccessiblePattern).DoDefaultAction()
            return True
    return False

def discord_answer(who):
    """Pick up: open that chat and press its Join Call button. True if the button was pressed."""
    U, ua = _uia(); h = _app_hwnd('discord')
    if not h: return False
    root = ua.ElementFromHandle(h)
    if _press_named(root, U, ('Accept', 'Join Call', 'Answer')): return True      # ringing popup, if it's showing
    if who: discord_open_dm(who); time.sleep(0.8)
    return _press_named(ua.ElementFromHandle(h), U, ('Join Call', 'Join Voice Call', 'Accept', 'Answer'))

def discord_decline():
    """Hang up on the ring: press Discord's own Decline / Ignore button if it has one. True if pressed."""
    U, ua = _uia(); h = _app_hwnd('discord')
    if not h: return False
    return _press_named(ua.ElementFromHandle(h), U, ('Decline', 'Ignore', 'Dismiss'))

for _f in ('discord_calls', 'discord_answer', 'discord_decline'): globals()[_f] = _on_uia_thread(globals()[_f])

# Reads today's screen time straight from Scolect (the screen time tracker), read-only.
# Scolect keeps its data in Hive boxes in Documents\Scolect:
#   harman_screentime_app_usage_box.hive     key "<app id>:<YYYY-MM-DD>" -> field 1 = time used (microseconds)
#   harman_screentime_app_metadata_box.hive  key "<app id>"              -> field 0 = category, field 8 = display name
# Run directly to print today's numbers:  python scolect.py [YYYY-MM-DD]
import os, struct, datetime

def _dirs():
    home = os.path.expanduser('~')
    return [os.path.join(home, 'OneDrive', 'Documents', 'Scolect'), os.path.join(home, 'Documents', 'Scolect')]

def _val(b, i):
    t = b[i]; i += 1
    if t == 0: return None, i
    if t in (1, 2, 16, 37): return struct.unpack_from('<d', b, i)[0], i + 8
    if t == 18: return struct.unpack_from('<d', b, i)[0], i + 9
    if t == 3: return b[i] != 0, i + 1
    if t == 4:
        n = struct.unpack_from('<I', b, i)[0]; return b[i + 4:i + 4 + n].decode('utf-8', 'replace'), i + 4 + n
    if t == 9:
        n = struct.unpack_from('<I', b, i)[0]; i += 4; out = []
        for _ in range(n):
            s = struct.unpack_from('<I', b, i)[0]; out.append(b[i + 4:i + 4 + s].decode('utf-8', 'replace')); i += 4 + s
        return out, i
    if t == 10:
        n = struct.unpack_from('<I', b, i)[0]; i += 4; out = []
        for _ in range(n): v, i = _val(b, i); out.append(v)
        return out, i
    if t == 11:
        n = struct.unpack_from('<I', b, i)[0]; i += 4; out = {}
        for _ in range(n): k, i = _val(b, i); v, i = _val(b, i); out[k] = v
        return out, i
    if t >= 32:                                   # an app's own object: field count, then (field number, value) pairs
        nf = b[i]; i += 1; o = {}
        for _ in range(nf): f = b[i]; v, i = _val(b, i + 1); o[f] = v
        return o, i
    raise ValueError(t)

def _box(path, want=None):
    """Latest value for each key (Hive appends; a frame with no value = deleted). want(key) filters before decoding."""
    try: b = open(path, 'rb').read()
    except OSError: return {}
    i = 0; out = {}
    while i + 4 <= len(b):
        n = struct.unpack_from('<I', b, i)[0]
        if n < 9 or i + n > len(b): break
        fr = b[i + 4:i + n - 4]
        if fr[0] == 1: kl = fr[1]; key = fr[2:2 + kl].decode('utf-8', 'replace'); j = 2 + kl
        else: key = struct.unpack_from('<I', fr, 1)[0]; j = 5
        if want is None or want(key):
            if j >= len(fr): out.pop(key, None)
            else:
                try: out[key] = _val(fr, j)[0]
                except Exception: pass
        i += n
    return out

SKIP = ('explorer', 'screentime', 'shellexperiencehost', 'python', 'pythonw', 'nvidia overlay', 'searchhost', 'lockapp', 'textinputhost')

def _name(app, meta):
    m = meta.get(app)
    if isinstance(m, dict) and m.get(8): return m[8]
    return app.split('!')[-1]

def day(date=None):
    """{'total': secs, 'gaming': secs, 'top': (name, secs) or None, 'apps': [(name, secs, category)]} or None if Scolect isn't there."""
    d = (date or datetime.date.today()).isoformat() if not isinstance(date, str) else date
    for folder in _dirs():
        up = os.path.join(folder, 'harman_screentime_app_usage_box.hive')
        if not os.path.exists(up): continue
        usage = _box(up, lambda k: isinstance(k, str) and k.endswith(':' + d))
        meta = _box(os.path.join(folder, 'harman_screentime_app_metadata_box.hive'))
        apps = []
        for k, v in usage.items():
            if not isinstance(v, dict) or not isinstance(v.get(1), float): continue
            app = k[:-(len(d) + 1)]; m = meta.get(app) if isinstance(meta.get(app), dict) else {}
            apps.append((_name(app, meta), v[1] / 1e6, m.get(0, ''), app))
        apps.sort(key=lambda a: -a[1])
        real = [a for a in apps if not any(s in a[3].lower() for s in SKIP)]
        top = (real[0][0], real[0][1]) if real else None
        return {'total': sum(a[1] for a in apps), 'gaming': sum(a[1] for a in apps if a[2] == 'Gaming'), 'top': top,
                'apps': [(a[0], a[1], a[2]) for a in apps]}
    return None

if __name__ == '__main__':
    import sys
    r = day(sys.argv[1] if len(sys.argv) > 1 else None)
    if not r: print('Scolect data not found')
    else:
        f = lambda s: f'{int(s) // 3600}h {int(s) % 3600 // 60}m'
        print('total', f(r['total']), '| gaming', f(r['gaming']), '| top', r['top'] and (r['top'][0], f(r['top'][1])))
        for n, s, c in r['apps'][:10]: print(f'  {n[:30]:30} {f(s):>8}  {c}')

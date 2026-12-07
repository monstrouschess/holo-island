# Battery levels of your wireless gear, read straight from the devices with Windows' own HID functions (read-only queries).
#   DualShock 4 (054C:09CC / wireless adapter 0BA0) - battery is in every input report.
#   Razer HyperSpeed devices (VID 1532), e.g. Barracuda X 2.4 - Razer's standard "get battery" feature report (class 0x07, id 0x80).
#   Anything advertising the HID "Battery Strength" usage.
# Run directly to print what it finds:  python device_battery.py
import ctypes, ctypes.wintypes as wt, re, time

hid = ctypes.windll.hid; setupapi = ctypes.windll.setupapi; k32 = ctypes.windll.kernel32
k32.CreateFileW.restype = wt.HANDLE
k32.CreateFileW.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD, ctypes.c_void_p, wt.DWORD, wt.DWORD, wt.HANDLE]
k32.CloseHandle.argtypes = [wt.HANDLE]
k32.ReadFile.argtypes = [wt.HANDLE, ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD), ctypes.c_void_p]
setupapi.SetupDiGetClassDevsW.restype = ctypes.c_void_p
setupapi.SetupDiGetClassDevsW.argtypes = [ctypes.c_void_p, wt.LPCWSTR, wt.HWND, wt.DWORD]
setupapi.SetupDiEnumDeviceInterfaces.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, wt.DWORD, ctypes.c_void_p]
setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD), ctypes.c_void_p]
setupapi.SetupDiDestroyDeviceInfoList.argtypes = [ctypes.c_void_p]
for f in ('HidD_GetAttributes', 'HidD_GetPreparsedData', 'HidD_SetFeature', 'HidD_GetFeature'):
    getattr(hid, f).argtypes = [wt.HANDLE, ctypes.c_void_p] + ([wt.ULONG] if f in ('HidD_SetFeature', 'HidD_GetFeature') else [])
hid.HidP_GetCaps.argtypes = [ctypes.c_void_p, ctypes.c_void_p]; hid.HidD_FreePreparsedData.argtypes = [ctypes.c_void_p]

class GUID(ctypes.Structure):
    _fields_ = [('Data1', wt.DWORD), ('Data2', wt.WORD), ('Data3', wt.WORD), ('Data4', ctypes.c_ubyte * 8)]
class SP_DEVICE_INTERFACE_DATA(ctypes.Structure):
    _fields_ = [('cbSize', wt.DWORD), ('InterfaceClassGuid', GUID), ('Flags', wt.DWORD), ('Reserved', ctypes.c_void_p)]
class HIDD_ATTRIBUTES(ctypes.Structure):
    _fields_ = [('Size', wt.ULONG), ('VendorID', wt.USHORT), ('ProductID', wt.USHORT), ('VersionNumber', wt.USHORT)]
class HIDP_CAPS(ctypes.Structure):
    _fields_ = [('Usage', wt.USHORT), ('UsagePage', wt.USHORT), ('InputReportByteLength', wt.USHORT), ('OutputReportByteLength', wt.USHORT),
                ('FeatureReportByteLength', wt.USHORT), ('Reserved', wt.USHORT * 17), ('NumberLinkCollectionNodes', wt.USHORT),
                ('NumberInputButtonCaps', wt.USHORT), ('NumberInputValueCaps', wt.USHORT), ('NumberInputDataIndices', wt.USHORT),
                ('NumberOutputButtonCaps', wt.USHORT), ('NumberOutputValueCaps', wt.USHORT), ('NumberOutputDataIndices', wt.USHORT),
                ('NumberFeatureButtonCaps', wt.USHORT), ('NumberFeatureValueCaps', wt.USHORT), ('NumberFeatureDataIndices', wt.USHORT)]

INVALID = wt.HANDLE(-1).value

def hid_paths():
    """[(path, vid, pid, usage_page, usage, in_len, feat_len)] for every HID collection."""
    g = GUID(); hid.HidD_GetHidGuid(ctypes.byref(g))
    info = setupapi.SetupDiGetClassDevsW(ctypes.byref(g), None, None, 0x12)   # PRESENT | DEVICEINTERFACE
    out = []; i = 0
    try:
        while True:
            d = SP_DEVICE_INTERFACE_DATA(); d.cbSize = ctypes.sizeof(d)
            if not setupapi.SetupDiEnumDeviceInterfaces(info, None, ctypes.byref(g), i, ctypes.byref(d)): break
            i += 1; need = wt.DWORD()
            setupapi.SetupDiGetDeviceInterfaceDetailW(info, ctypes.byref(d), None, 0, ctypes.byref(need), None)
            buf = ctypes.create_string_buffer(need.value)
            ctypes.cast(buf, ctypes.POINTER(wt.DWORD))[0] = 8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 6
            if not setupapi.SetupDiGetDeviceInterfaceDetailW(info, ctypes.byref(d), buf, need, None, None): continue
            path = ctypes.wstring_at(ctypes.addressof(buf) + 4)
            h = k32.CreateFileW(path, 0, 3, None, 3, 0, None)
            if not h or h == INVALID: continue
            try:
                a = HIDD_ATTRIBUTES(); a.Size = ctypes.sizeof(a); hid.HidD_GetAttributes(h, ctypes.byref(a))
                pp = ctypes.c_void_p(); caps = HIDP_CAPS()
                if hid.HidD_GetPreparsedData(h, ctypes.byref(pp)):
                    hid.HidP_GetCaps(pp, ctypes.byref(caps)); hid.HidD_FreePreparsedData(pp)
                out.append((path, a.VendorID, a.ProductID, caps.UsagePage, caps.Usage, caps.InputReportByteLength, caps.FeatureReportByteLength))
            finally: k32.CloseHandle(h)
    finally: setupapi.SetupDiDestroyDeviceInfoList(info)
    return out

def ds4_battery(path):
    """DualShock 4 over USB: input report 0x01, byte 30 -> low nibble = level (0-10, 11 = full), bit 4 = cable in."""
    h = k32.CreateFileW(path, 0x80000000, 3, None, 3, 0, None)                 # GENERIC_READ
    if not h or h == INVALID: return None
    try:
        buf = (ctypes.c_ubyte * 64)(); n = wt.DWORD()
        for _ in range(3):
            if k32.ReadFile(h, buf, 64, ctypes.byref(n), None) and n.value >= 31 and buf[0] == 0x01:
                lvl = buf[30] & 0x0F; cable = bool(buf[30] & 0x10)
                pct = min(100, lvl * 10) if cable else min(100, lvl * 10 + 5)
                return {'pct': pct, 'charging': cable and lvl < 11}
    finally: k32.CloseHandle(h)
    return None

def razer_battery(path, feat_len):
    """Razer HyperSpeed protocol: 90-byte feature report, command class 0x07 / id 0x80 = battery (0-255).
    Also asks 0x07/0x84 = charging. Tries the transaction ids different Razer devices use."""
    if feat_len < 91: return None
    h = k32.CreateFileW(path, 0xC0000000, 3, None, 3, 0, None)                 # GENERIC_READ | GENERIC_WRITE
    if not h or h == INVALID: return None
    def ask(tid, cls, cid):
        rep = (ctypes.c_ubyte * feat_len)(); rep[0] = 0x00; rep[2] = tid; rep[6] = 0x02; rep[7] = cls; rep[8] = cid
        crc = 0
        for b in range(3, 89): crc ^= rep[b]
        rep[89] = crc
        if not hid.HidD_SetFeature(h, rep, feat_len): return None
        time.sleep(0.06)
        resp = (ctypes.c_ubyte * feat_len)(); resp[0] = 0x00
        if not hid.HidD_GetFeature(h, resp, feat_len): return None
        if resp[1] != 0x02 or resp[7] != cls or resp[8] != cid: return None   # 0x02 = command succeeded
        return resp[10]
    try:
        for tid in (0x1F, 0xFF, 0x3F, 0x08):
            b = ask(tid, 0x07, 0x80)
            if b is not None:
                ch = ask(tid, 0x07, 0x84)
                return {'pct': round(b / 255 * 100), 'charging': bool(ch)}
    finally: k32.CloseHandle(h)
    return None

def x11_battery(path, in_len):
    """Attack Shark X11 (receiver 1d57:fa60): the mouse broadcasts input report 03 55 40 <state> <percent> every ~2 s
    while awake (state 3 = charging). Purely passive: we only listen. Protocol: github.com/MiguelSanzBr/attackshark-x11-linux"""
    import threading
    h = k32.CreateFileW(path, 0x80000000, 3, None, 3, 0, None)
    if not h or h == INVALID: return None
    got = {}
    def listen():
        buf = (ctypes.c_ubyte * in_len)(); n = wt.DWORD()
        for _ in range(8):
            if not k32.ReadFile(h, buf, in_len, ctypes.byref(n), None): return
            r = bytes(buf[:n.value])
            if len(r) >= 5 and r[0] == 0x03 and r[1] == 0x55 and r[2] == 0x40:
                got['v'] = {'pct': min(100, r[4]), 'charging': r[3] == 3}; return
    t = threading.Thread(target=listen, daemon=True); t.start(); t.join(4.5)
    if t.is_alive():
        try: k32.CancelIoEx(h, None)
        except Exception: pass
    k32.CloseHandle(h)
    return got.get('v')                       # None = asleep / off (it only reports while awake)

# ---- Razer Barracuda X 2.4 (dongle 1532:0550, YS-Tech bridge) ----------------------------------------------
# The headset is an Airoha chip; the dongle bridges HID to it. Exchange (as Razer's own tool does, documented at
# github.com/mehdibouchami/razer-barracuda-x-battery): put the dongle in remote mode (RACE group 0x0E: 02 E1 01),
# ask GET_BATTERY (group 0x06: 01 00 31) -> millivolts, then ALWAYS put it back in local mode (02 E1 00).
# Frames: 64-byte output report [02 80 len crcLo crcHi race...] with CRC-16/XMODEM over the whole report;
# the dongle acks via input report 0x02 ('O' ok / 'F' busy); replies arrive as input reports [02 len frames...].
_MV_CURVE = (3300, 3680, 3750, 3790, 3830, 3870, 3910, 3960, 4020, 4080, 4150)    # 0%,10%..100% (Li-ion)

def _crc16_xmodem(data):
    crc = 0
    for b in data:
        crc ^= b << 8
        for _ in range(8): crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc

def _mv_to_pct(mv):
    if mv <= _MV_CURVE[0]: return 0
    for i in range(1, len(_MV_CURVE)):
        if mv < _MV_CURVE[i]: return (i - 1) * 10 + (mv - _MV_CURVE[i - 1]) * 10 // (_MV_CURVE[i] - _MV_CURVE[i - 1])
    return 100

def barracuda_battery(path, out_len=64, in_len=64):
    import threading, queue
    # two handles: a pending read on a (non-overlapped) handle blocks every other call on that same handle
    h = k32.CreateFileW(path, 0xC0000000, 3, None, 3, 0, None)      # writes + ack reads
    if not h or h == INVALID: return None
    hr = k32.CreateFileW(path, 0x80000000, 3, None, 3, 0, None)     # background listener
    if not hr or hr == INVALID: k32.CloseHandle(h); return None
    q = queue.Queue(); alive = [True]
    def reader():                              # everything the dongle sends, into a queue
        buf = (ctypes.c_ubyte * in_len)(); n = wt.DWORD()
        while alive[0]:
            if not k32.ReadFile(hr, buf, in_len, ctypes.byref(n), None): return
            q.put(bytes(buf[:n.value]))
    threading.Thread(target=reader, daemon=True).start()
    seq = [0]
    def race(group, *body):
        seq[0] = seq[0] % 127 + 1; s = seq[0]
        rc = bytes([0x50, 0x41, group, s]) + bytes(body)
        frame = bytearray(out_len); frame[0] = 0x02; frame[1] = 0x80; frame[2] = len(rc); frame[5:5 + len(rc)] = rc
        crc = _crc16_xmodem(frame); frame[3] = crc & 0xFF; frame[4] = crc >> 8
        for attempt in range(5):
            if attempt: time.sleep(0.05)
            w = wt.DWORD(); fb = (ctypes.c_ubyte * out_len)(*frame)
            if not k32.WriteFile(h, fb, out_len, ctypes.byref(w), None): return None
            st = (ctypes.c_ubyte * in_len)(); st[0] = 0x02
            if not hid.HidD_GetInputReport(h, st, in_len): return None
            if st[1] == ord('O'): break
            if st[1] != ord('F'): return None
        else: return None
        deadline = time.time() + 0.8
        while time.time() < deadline:
            try: r = q.get(timeout=max(0.01, deadline - time.time()))
            except queue.Empty: return None
            if len(r) < 2 or r[0] != 0x02 or r[1] > len(r) - 2: continue
            pos, end = 2, 2 + r[1]
            while pos + 10 <= end and r[pos] == 0x50 and r[pos + 1] == 0x49:   # several frames can share a report
                plen = r[pos + 8] | (r[pos + 9] << 8); fr = r[pos:pos + 10 + plen]
                if len(fr) >= 13 and fr[10] == group and fr[11] == (0x80 | s): return fr
                pos += 10 + plen
        return None
    try:
        rep = race(0x0E, 0x02, 0xE1, 0x01)                  # remote mode: dongle forwards to the headset
        if rep is None or rep[12] != 0x00: return None      # headset off / out of range
        samples = []
        try:
            for i in range(5):
                if i: time.sleep(0.35)
                rep = race(0x06, 0x01, 0x00, 0x31)          # GET_BATTERY -> millivolts (little endian)
                if rep is not None and len(rep) >= 15 and rep[12] == 0x00:
                    mv = rep[13] | (rep[14] << 8)
                    if 2500 <= mv <= 4500: samples.append(mv)
        finally:
            race(0x0E, 0x02, 0xE1, 0x00)                    # always back to local mode
        if not samples: return None
        mv = min(samples); charging = (max(samples) - min(samples) >= 12) or mv >= 4180
        return {'pct': _mv_to_pct(mv), 'charging': charging, 'mv': mv}
    finally:
        alive[0] = False
        try: k32.CancelIoEx(hr, None)
        except Exception: pass
        k32.CloseHandle(hr); k32.CloseHandle(h)

for _f in ('HidD_GetInputReport',): getattr(hid, _f).argtypes = [wt.HANDLE, ctypes.c_void_p, wt.ULONG]
k32.WriteFile.argtypes = [wt.HANDLE, ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD), ctypes.c_void_p]
k32.CancelIoEx.argtypes = [wt.HANDLE, ctypes.c_void_p]

NAMES = {(0x054C, 0x09CC): ('Controller', 'DualShock 4'), (0x054C, 0x05C4): ('Controller', 'DualShock 4'), (0x054C, 0x0BA0): ('Controller', 'DualShock 4'),
         (0x054C, 0x0CE6): ('Controller', 'DualSense'), (0x1532, 0x0550): ('Headset', 'Barracuda X'), (0x1D57, 0xFA60): ('Mouse', 'Attack Shark X11')}

import threading as _threading
_LOCK = _threading.Lock()                       # one reader at a time (the headset exchange must not overlap)

def read_all():
    """{(kind, name): {'pct', 'charging'} or None (connected but no reading right now)}"""
    with _LOCK:
        return _read_all()

def _read_all():
    res = {}; paths = hid_paths()
    for path, vid, pid, page, usage, in_len, feat_len in paths:
        key = NAMES.get((vid, pid))
        if not key: continue
        res.setdefault(key, None)
        if res[key] is not None: continue
        try:
            if vid == 0x054C and pid in (0x09CC, 0x05C4, 0x0BA0) and page == 0x01 and usage == 0x05: res[key] = ds4_battery(path)
            elif vid == 0x1532 and pid == 0x0550 and page == 0xFF00 and in_len == 64: res[key] = barracuda_battery(path)
            elif vid == 0x1D57 and pid == 0xFA60 and page == 0x0A and in_len >= 5: res[key] = x11_battery(path, in_len)
        except Exception: pass
    return res

def read_headset():
    """Quick check of just the Barracuda X (used every few seconds while it's off, so turning it on shows up fast).
    {(kind, name): reading or None}, or {} if the dongle isn't plugged in."""
    with _LOCK:
        for path, vid, pid, page, usage, in_len, feat_len in hid_paths():
            if vid == 0x1532 and pid == 0x0550 and page == 0xFF00 and in_len == 64:
                key = NAMES.get((vid, pid))
                try: return {key: barracuda_battery(path)}
                except Exception: return {key: None}
    return {}

if __name__ == '__main__':
    for path, vid, pid, page, usage, in_len, feat_len in hid_paths():
        if (vid, pid) in NAMES: print(f'{vid:04X}:{pid:04X} page {page:04X} usage {usage:02X} in {in_len} feat {feat_len}')
    print(read_all())

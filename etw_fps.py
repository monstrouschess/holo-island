# Live FPS for any app, straight from Windows' graphics-driver events (ETW, provider Microsoft-Windows-DxgKrnl).
# Some games (Rocket League here) send none of the DXGI "present" events PresentMon relies on, but the driver still logs
# one GetDeviceState call (event 182) per frame for them. We only ask Windows for that one event, count it per process,
# and report counts per second. Read-only; needs no admin (just the "Performance Log Users" group, which this PC has).
# Use: fps = EtwFps(); fps.start(); fps.get(pid) -> frames/sec or None; fps.stop()
import ctypes as C, ctypes.wintypes as W, threading, time, collections

adv = C.windll.advapi32

class GUID(C.Structure):
    _fields_ = [('Data1', W.DWORD), ('Data2', W.WORD), ('Data3', W.WORD), ('Data4', C.c_ubyte * 8)]
    @classmethod
    def parse(cls, s):
        s = s.strip('{}').replace('-', ''); g = cls(int(s[0:8], 16), int(s[8:12], 16), int(s[12:16], 16))
        for i in range(8): g.Data4[i] = int(s[16 + 2 * i:18 + 2 * i], 16)
        return g

DXGKRNL = GUID.parse('802EC45A-1E99-4B83-9920-87C98277BA9D')
EVENT_ID = 182                    # DxgKrnl GetDeviceState: once per presented frame
SESSION = 'HoloIslandEtwFps'

class WNODE_HEADER(C.Structure):
    _fields_ = [('BufferSize', W.ULONG), ('ProviderId', W.ULONG), ('HistoricalContext', C.c_uint64), ('TimeStamp', C.c_int64),
                ('Guid', GUID), ('ClientContext', W.ULONG), ('Flags', W.ULONG)]

class EVENT_TRACE_PROPERTIES(C.Structure):
    _fields_ = [('Wnode', WNODE_HEADER), ('BufferSize', W.ULONG), ('MinimumBuffers', W.ULONG), ('MaximumBuffers', W.ULONG),
                ('MaximumFileSize', W.ULONG), ('LogFileMode', W.ULONG), ('FlushTimer', W.ULONG), ('EnableFlags', W.ULONG),
                ('AgeLimit', C.c_long), ('NumberOfBuffers', W.ULONG), ('FreeBuffers', W.ULONG), ('EventsLost', W.ULONG),
                ('BuffersWritten', W.ULONG), ('LogBuffersLost', W.ULONG), ('RealTimeBuffersLost', W.ULONG), ('LoggerThreadId', W.HANDLE),
                ('LogFileNameOffset', W.ULONG), ('LoggerNameOffset', W.ULONG)]

class PropsBuf(C.Structure):
    _fields_ = [('p', EVENT_TRACE_PROPERTIES), ('name', C.c_wchar * 256), ('file', C.c_wchar * 256)]

def _props():
    b = PropsBuf(); b.p.Wnode.BufferSize = C.sizeof(PropsBuf); b.p.Wnode.Flags = 0x00020000      # WNODE_FLAG_TRACED_GUID
    b.p.Wnode.ClientContext = 1                                                                 # QPC clock
    b.p.LogFileMode = 0x00000100                                                                # EVENT_TRACE_REAL_TIME_MODE
    b.p.BufferSize = 64; b.p.MinimumBuffers = 8; b.p.MaximumBuffers = 32; b.p.FlushTimer = 1
    b.p.LoggerNameOffset = C.sizeof(EVENT_TRACE_PROPERTIES); b.p.LogFileNameOffset = 0
    return b

class EVENT_FILTER_DESCRIPTOR(C.Structure):
    _fields_ = [('Ptr', C.c_uint64), ('Size', W.ULONG), ('Type', W.ULONG)]

class EVENT_FILTER_EVENT_ID(C.Structure):
    _fields_ = [('FilterIn', C.c_ubyte), ('Reserved', C.c_ubyte), ('Count', W.USHORT), ('Events', W.USHORT * 1)]

class ENABLE_TRACE_PARAMETERS(C.Structure):
    _fields_ = [('Version', W.ULONG), ('EnableProperty', W.ULONG), ('ControlFlags', W.ULONG), ('SourceId', GUID),
                ('EnableFilterDesc', C.POINTER(EVENT_FILTER_DESCRIPTOR)), ('FilterDescCount', W.ULONG)]

class EVENT_DESCRIPTOR(C.Structure):
    _fields_ = [('Id', W.USHORT), ('Version', C.c_ubyte), ('Channel', C.c_ubyte), ('Level', C.c_ubyte), ('Opcode', C.c_ubyte),
                ('Task', W.USHORT), ('Keyword', C.c_uint64)]

class EVENT_HEADER(C.Structure):
    _fields_ = [('Size', W.USHORT), ('HeaderType', W.USHORT), ('Flags', W.USHORT), ('EventProperty', W.USHORT),
                ('ThreadId', W.ULONG), ('ProcessId', W.ULONG), ('TimeStamp', C.c_int64), ('ProviderId', GUID),
                ('EventDescriptor', EVENT_DESCRIPTOR), ('ProcessorTime', C.c_uint64), ('ActivityId', GUID)]

class EVENT_RECORD(C.Structure):
    _fields_ = [('EventHeader', EVENT_HEADER), ('BufferContext', W.ULONG), ('ExtendedDataCount', W.USHORT), ('UserDataLength', W.USHORT),
                ('ExtendedData', C.c_void_p), ('UserData', C.c_void_p), ('UserContext', C.c_void_p)]

EVENT_RECORD_CALLBACK = C.WINFUNCTYPE(None, C.POINTER(EVENT_RECORD))

class EVENT_TRACE_HEADER(C.Structure):
    _fields_ = [('Size', W.USHORT), ('FieldTypeFlags', W.USHORT), ('Version', W.ULONG), ('ThreadId', W.ULONG), ('ProcessId', W.ULONG),
                ('TimeStamp', C.c_int64), ('Guid', GUID), ('ProcessorTime', C.c_uint64)]

class EVENT_TRACE(C.Structure):
    _fields_ = [('Header', EVENT_TRACE_HEADER), ('InstanceId', W.ULONG), ('ParentInstanceId', W.ULONG), ('ParentGuid', GUID),
                ('MofData', C.c_void_p), ('MofLength', W.ULONG), ('ClientContext', W.ULONG)]

class SYSTEMTIME(C.Structure):
    _fields_ = [(n, W.WORD) for n in ('wYear', 'wMonth', 'wDayOfWeek', 'wDay', 'wHour', 'wMinute', 'wSecond', 'wMilliseconds')]

class TIME_ZONE_INFORMATION(C.Structure):
    _fields_ = [('Bias', C.c_long), ('StandardName', C.c_wchar * 32), ('StandardDate', SYSTEMTIME), ('StandardBias', C.c_long),
                ('DaylightName', C.c_wchar * 32), ('DaylightDate', SYSTEMTIME), ('DaylightBias', C.c_long)]

class TRACE_LOGFILE_HEADER(C.Structure):
    _fields_ = [('BufferSize', W.ULONG), ('Version', W.ULONG), ('ProviderVersion', W.ULONG), ('NumberOfProcessors', W.ULONG),
                ('EndTime', C.c_int64), ('TimerResolution', W.ULONG), ('MaximumFileSize', W.ULONG), ('LogFileMode', W.ULONG),
                ('BuffersWritten', W.ULONG), ('StartBuffers', W.ULONG), ('PointerSize', W.ULONG), ('EventsLost', W.ULONG),
                ('CpuSpeedInMHz', W.ULONG), ('LoggerName', C.c_void_p), ('LogFileName', C.c_void_p), ('TimeZone', TIME_ZONE_INFORMATION),
                ('BootTime', C.c_int64), ('PerfFreq', C.c_int64), ('StartTime', C.c_int64), ('ReservedFlags', W.ULONG), ('BuffersLost', W.ULONG)]

class EVENT_TRACE_LOGFILEW(C.Structure):
    _fields_ = [('LogFileName', C.c_wchar_p), ('LoggerName', C.c_wchar_p), ('CurrentTime', C.c_int64), ('BuffersRead', W.ULONG),
                ('ProcessTraceMode', W.ULONG), ('CurrentEvent', EVENT_TRACE), ('LogfileHeader', TRACE_LOGFILE_HEADER),
                ('BufferCallback', C.c_void_p), ('BufferSize', W.ULONG), ('Filled', W.ULONG), ('EventsLost', W.ULONG),
                ('EventRecordCallback', EVENT_RECORD_CALLBACK), ('IsKernelTrace', W.ULONG), ('Context', C.c_void_p)]

adv.StartTraceW.argtypes = [C.POINTER(C.c_uint64), C.c_wchar_p, C.c_void_p]
adv.ControlTraceW.argtypes = [C.c_uint64, C.c_wchar_p, C.c_void_p, W.ULONG]
adv.EnableTraceEx2.argtypes = [C.c_uint64, C.POINTER(GUID), W.ULONG, C.c_ubyte, C.c_uint64, C.c_uint64, W.ULONG, C.POINTER(ENABLE_TRACE_PARAMETERS)]
adv.OpenTraceW.argtypes = [C.POINTER(EVENT_TRACE_LOGFILEW)]; adv.OpenTraceW.restype = C.c_uint64
adv.ProcessTrace.argtypes = [C.POINTER(C.c_uint64), W.ULONG, C.c_void_p, C.c_void_p]
adv.CloseTrace.argtypes = [C.c_uint64]


class EtwFps:
    def __init__(self):
        self.times = collections.defaultdict(lambda: collections.deque(maxlen=4000)); self.lock = threading.Lock()
        self.handle = C.c_uint64(0); self.trace = None; self.ok = False; self.error = ''
        self._cb = EVENT_RECORD_CALLBACK(self._on_event)

    def _on_event(self, rec):
        try:
            h = rec.contents.EventHeader
            if h.EventDescriptor.Id == EVENT_ID:
                with self.lock: self.times[h.ProcessId].append(h.TimeStamp)      # the frame's own time (QPC ticks)
        except Exception: pass

    def start(self):
        b = _props(); adv.ControlTraceW(0, SESSION, C.byref(b), 1)             # stop a leftover session with our name
        b = _props(); rc = adv.StartTraceW(C.byref(self.handle), SESSION, C.byref(b))
        if rc != 0: self.error = f'StartTrace {rc}'; return False
        flt = EVENT_FILTER_EVENT_ID(1, 0, 1); flt.Events[0] = EVENT_ID          # only GetDeviceState, nothing else
        desc = EVENT_FILTER_DESCRIPTOR(C.addressof(flt), C.sizeof(flt), 0x80000200)   # EVENT_FILTER_TYPE_EVENT_ID
        self._keep = (flt, desc)
        par = ENABLE_TRACE_PARAMETERS(2, 0, 0, GUID(), C.pointer(desc), 1)
        rc = adv.EnableTraceEx2(self.handle.value, C.byref(DXGKRNL), 1, 4, 0x1, 0, 0, C.byref(par))
        if rc != 0:                                                              # filter not accepted: take the provider unfiltered
            rc = adv.EnableTraceEx2(self.handle.value, C.byref(DXGKRNL), 1, 4, 0x1, 0, 0, None)
            if rc != 0: self.error = f'EnableTrace {rc}'; self.stop(); return False
        lf = EVENT_TRACE_LOGFILEW(); lf.LoggerName = SESSION; lf.ProcessTraceMode = 0x00000100 | 0x10000000   # real time | event record
        lf.EventRecordCallback = self._cb; self._lf = lf
        self.trace = adv.OpenTraceW(C.byref(lf))
        if self.trace in (0xFFFFFFFFFFFFFFFF, 0xFFFFFFFF): self.error = 'OpenTrace failed'; self.stop(); return False
        def run():
            t = C.c_uint64(self.trace); adv.ProcessTrace(C.byref(t), 1, None, None)
        threading.Thread(target=run, daemon=True).start(); self.ok = True
        return True

    _freq = None
    def get(self, pid, window=1.5):
        """Frames per second over the last `window` seconds of that app's own frames (events arrive in ~1 s batches,
        so we measure by the frames' timestamps, not by when they reached us). None if it hasn't drawn for 2.5 s."""
        if EtwFps._freq is None:
            f = C.c_int64(); C.windll.kernel32.QueryPerformanceFrequency(C.byref(f)); EtwFps._freq = f.value
        now = C.c_int64(); C.windll.kernel32.QueryPerformanceCounter(C.byref(now)); F = EtwFps._freq
        with self.lock:
            dq = self.times.get(pid)
            if not dq: return None
            last = dq[-1]
            if now.value - last > 2.5 * F: return None
            n = sum(1 for t in dq if t > last - window * F)
        return round(n / window) if n else None

    def stop(self):
        try:
            if self.trace: adv.CloseTrace(self.trace)
        except Exception: pass
        b = _props(); adv.ControlTraceW(0, SESSION, C.byref(b), 1); self.ok = False


if __name__ == '__main__':
    import sys
    f = EtwFps(); print('start', f.start(), f.error)
    pid = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    for _ in range(6):
        time.sleep(1)
        print('pid', pid, '->', f.get(pid), '| others:', {p: f.get(p) for p in list(f.times)[:5]})
    f.stop()

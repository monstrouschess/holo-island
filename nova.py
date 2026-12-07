# Nova (made by Claude) - the voice assistant inside Holo Island.
# Always listening, fully offline: Vosk only listens for "Hey Nova"; when it hears it, Whisper transcribes
# the command that follows. Nothing is recorded to disk or sent anywhere.
import os, json, time, threading, queue, re
import numpy as np
from PySide6.QtCore import QObject, Signal

NOVA_DIR = os.path.join(os.environ['APPDATA'], 'HoloIsland', 'nova')
MODELS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'models')     # big models: next to the code
RATE = 16000
BLOCK = 4000                      # 0.25 s of audio per chunk
WAKE_PHRASES = ('hey nova', 'okay nova', 'yo nova')
# decoys: words that sound a bit like "nova" give normal speech somewhere else to land, so Nova stops waking by accident
DECOYS = ['no', 'now', 'know', 'over', 'nobody', 'novel', 'november', 'not', 'nothing', 'oh', 'hey', 'okay', 'hello', 'no way',
          'hey now', 'so', 'go', 'yo', 'over there', 'the', 'and', 'it', 'what', 'that', 'like', 'bro', 'yeah', 'right', 'nah', 'more']
WAKE = list(WAKE_PHRASES) + DECOYS + ['[unk]']
WAKE_START = re.compile(r'^\W*(?:(?:hey|hi|ok|okay|yo|oi|um|uh|so)\W+){0,2}(?:nova|no va|novah|nava)\b', re.I)   # "Hey Nova," at the START
WAKE_CHECK = re.compile(r'^.{0,24}?\b(nova|no va|nover|noah|nava|novah|nolva)\b', re.I)   # Whisper must hear the name too

class Nova(QObject):
    woke = Signal()               # "Hey Nova" heard -> island shows listening
    level = Signal(float)         # mic loudness while listening (0..1), drives the animation
    heard = Signal(str)           # the command, as text
    dismissed = Signal()          # false alarm: Whisper didn't hear "Nova", so quietly stand down
    followup = Signal(str)        # answer to a question Nova asked (no wake word needed)
    chat_start = Signal()         # conversation mode: listening for a reply right after Nova spoke
    chat = Signal(str)            # what you said in conversation mode ('' = you didn't say anything)
    failed = Signal(str)
    ready = Signal(bool)
    nudge = Signal()              # you only said "Hey Nova": island says "Yeah?" right away (Nova keeps listening)

    def __init__(self, vocab_hint='', mic_name=''):
        super().__init__()
        self.enabled = True; self.paused = False; self.busy = False
        self.vocab_hint = vocab_hint; self.mic_name = mic_name
        self.q = queue.Queue(maxsize=200)
        self._whisper = None; self.vad = None; self._want_followup = None
        threading.Thread(target=self._run, daemon=True).start()

    # ------------------------------------------------------------ audio in (one or more mics, mixed)
    def _make_cb(self, src):
        def cb(indata, frames, t, status):
            if self.enabled and not self.paused and not getattr(self, 'injecting', False):
                try: src.put_nowait(bytes(indata))
                except queue.Full: pass
        return cb

    def _mixer(self, sources):
        """Use ONE mic at a time: whichever has been hearing you better over the last couple of seconds.
        (It used to pick the louder mic every 0.25 s, so one sentence got stitched together from two different mics,
        and Whisper heard 'medieval emblem' for 'monitor, the Lenovo LOQ'.) It only switches between sentences."""
        level = [0.0] * len(sources); better_for = 0
        names = [str(n).lower() for n in getattr(self, 'source_names', [])]
        head = next((i for i, n in enumerate(names) if any(k in n for k in ('razer', 'headset', 'barracuda', 'headphone'))), None)
        pick = head if head is not None and head < len(sources) else 0       # headset first: it's right at your mouth
        while True:
            chunks = [None] * len(sources)
            try: chunks[0] = sources[0].get(timeout=0.6)
            except queue.Empty: pass
            for i, s in enumerate(sources[1:], 1):
                try: chunks[i] = s.get(timeout=0.05)
                except queue.Empty: pass
            for i, c in enumerate(chunks):
                if c is not None: level[i] = 0.85 * level[i] + 0.15 * float(np.abs(np.frombuffer(c, np.int16).astype(np.float32)).mean())
            if chunks[pick] is None:
                alive = [i for i, c in enumerate(chunks) if c is not None]
                if not alive: continue
                pick = alive[0]
            best = max(range(len(sources)), key=lambda i: level[i] if chunks[i] is not None else -1)
            need = 1.6 if best == head else 3.0               # leaving the headset needs a big difference (laptop hears fans too)
            better_for = better_for + 1 if best != pick and level[best] > level[pick] * need else 0
            if better_for >= 8 and not self.busy: pick = best; better_for = 0          # ~2 s clearly better, and not mid-command
            try: self.q.put_nowait(chunks[pick])
            except queue.Full: pass

    def _run(self):
        try:
            import sounddevice as sd
            from vosk import Model, KaldiRecognizer, SetLogLevel
            SetLogLevel(-1)
            model = Model(os.path.join(NOVA_DIR, 'vosk-model-small-en-us-0.15'))
            rec = KaldiRecognizer(model, RATE, json.dumps(WAKE))
            names = self.mic_name if isinstance(self.mic_name, (list, tuple)) else [self.mic_name]
            devices = [d for d in dict.fromkeys(self._pick_mic(sd, n) for n in names) if d is not None] or [None]
            self.streams, sources = [], []
            for dev in devices:
                src = queue.Queue(maxsize=50)
                try:
                    st = sd.RawInputStream(samplerate=RATE, blocksize=BLOCK, dtype='int16', channels=1, callback=self._make_cb(src), device=dev)
                    st.start(); self.streams.append(st); sources.append(src)
                    self.source_names = getattr(self, 'source_names', []) + [sd.query_devices(dev)['name'] if dev is not None else 'default']
                except Exception: pass          # e.g. headset dongle unplugged: keep going with the others
            if not sources: raise RuntimeError('no microphone could be opened')
            print('Nova listening on:', self.source_names, flush=True); _vlog(f'mics: {self.source_names}')
            threading.Thread(target=self._mixer, args=(sources,), daemon=True).start()
            self.ready.emit(True)
        except Exception as e:
            self.ready.emit(False); self.failed.emit(f'Mic/voice engine error: {e}'); return
        threading.Thread(target=self._load_whisper, daemon=True).start()   # warm up in the background
        threading.Thread(target=self._inject_watch, daemon=True).start()
        try:      # Silero VAD (ships with faster-whisper): a small neural net that knows speech from noise
            from faster_whisper.vad import get_vad_model
            self.vad = get_vad_model()
        except Exception: self.vad = None
        import collections
        recent = collections.deque(maxlen=7)    # last ~1.75 s, so Whisper also hears the "Hey Nova" itself
        self._recent = recent
        utt, quiet, checked = None, 0, False     # the bit of speech the VAD+Whisper wake path is listening to
        while True:
            if self._want_followup and not self.busy:
                mode = self._want_followup; self._want_followup = None; self.busy = True
                if mode != 'chat':
                    with self.q.mutex: self.q.queue.clear()
                try: self._capture_followup(mode)
                except Exception: (self.chat if mode == 'chat' else self.followup).emit('')
                finally:
                    with self.q.mutex: self.q.queue.clear()
                    rec.Reset(); self.busy = False
                continue
            try: b = self.q.get(timeout=0.3)
            except queue.Empty: continue
            if self.busy: continue
            recent.append(b)
            if rec.AcceptWaveform(b): text = json.loads(rec.Result()).get('text', '')
            else: text = json.loads(rec.PartialResult()).get('partial', '')
            vosk_woke = any(ph in text for ph in WAKE_PHRASES)
            # wake path 2 (much more reliable): Silero VAD notices you started talking -> the GPU Whisper hears your
            # first ~2 s -> if it starts with "Hey Nova" / "Nova," that's a wake. Vosk alone kept missing you.
            whisper_woke = False
            if not vosk_woke and self.vad is not None and str(getattr(self, 'stt_name', '')).endswith('(GPU)'):
                try: sp = self._is_speech(b)
                except Exception: sp = False
                if sp:
                    if utt is None: utt = list(recent)[-3:]; quiet = 0; checked = False      # includes the start of the word
                    else: utt.append(b); quiet = 0
                elif utt is not None: utt.append(b); quiet += 1
                if utt is not None and not checked and (len(utt) >= 8 or (quiet >= 2 and len(utt) >= 4)):
                    checked = True
                    try: h = self.transcribe(np.frombuffer(b''.join(utt), np.int16).astype(np.float32) / 32768)
                    except Exception: h = ''
                    if WAKE_START.match(h):
                        whisper_woke = True; pre = b''.join(utt); head = h
                if utt is not None and quiet >= 3: utt = None
            if vosk_woke or whisper_woke:
                rec.Reset(); self.busy = True; self._want_followup = None; utt = None
                if vosk_woke:
                    pre = b''.join(recent)
                    # quick check BEFORE lighting up: Whisper listens to just the last ~2 s. Vosk's tiny wake grammar
                    # gets fooled by names like "Jarvis"; if Whisper doesn't hear "Nova" there, stay asleep.
                    try:
                        for _ in range(2):          # + ~0.5 s so the end of the word is in it
                            try: pre += self.q.get(timeout=0.6)
                            except queue.Empty: break
                        head = self.transcribe(np.frombuffer(pre, np.int16).astype(np.float32) / 32768) if self._whisper else 'nova'
                    except Exception as e: head = 'nova'; _vlog(f'quick check error: {str(e)[:100]}')
                recent.clear()
                _vlog(f"wake ({'vosk' if vosk_woke else 'whisper'}): {head[:60]!r}")
                if not re.search(r'\b(nova|no va|nover|noah|nava|novah|nolva)\b', head, re.I):
                    self._log_false(head + '  (quick check)'); rec.Reset(); self.busy = False; continue
                stop_speaking()                 # barge-in: "Hey Nova" cuts Nova off mid-sentence
                self.woke.emit()
                try: self._capture_command(pre)
                except Exception as e: _vlog(f'listening failed: {e!r}'[:200]); self.failed.emit(str(e))
                finally:
                    with self.q.mutex: self.q.queue.clear()
                    rec.Reset(); self.busy = False

    def _pick_mic(self, sd, name):
        """Find a mic by (part of) its name. MME resamples to 16 kHz for us."""
        if not name: return None
        apis = sd.query_hostapis()
        for i, d in enumerate(sd.query_devices()):
            if d['max_input_channels'] > 0 and apis[d['hostapi']]['name'] == 'MME' and name.lower() in d['name'].lower():
                return i
        return None          # not found

    def _inject_watch(self):
        """Testing hook: a 16 kHz mono WAV dropped at nova\\inject.wav is played into Nova as if it were the mic."""
        import wave
        path = os.path.join(NOVA_DIR, 'inject.wav')
        while True:
            time.sleep(1.0)
            dump = os.path.join(NOVA_DIR, 'dump.flag')                # debugging: write every thread's stack to threads.txt
            if os.path.exists(dump):
                try:
                    import faulthandler; os.remove(dump)
                    with open(os.path.join(NOVA_DIR, 'threads.txt'), 'w') as f:
                        f.write(f'busy={self.busy} want={self._want_followup} q={self.q.qsize()}\n'); faulthandler.dump_traceback(f, all_threads=True)
                except Exception: pass
            if not os.path.exists(path): continue
            try:
                w = wave.open(path); data = w.readframes(w.getnframes()); w.close(); os.remove(path)
                data += b'\x00' * (RATE * 2 * 2)          # 2 s of silence after, so the command "ends"
                self.injecting = True                       # mute the real mic so the two don't interleave
                for i in range(0, len(data), BLOCK * 2):
                    self.q.put(data[i:i + BLOCK * 2]); time.sleep(BLOCK / RATE)
            except Exception: pass
            finally: self.injecting = False

    @staticmethod
    def _rms(b):
        a = np.frombuffer(b, np.int16).astype(np.float32) / 32768
        return float(np.sqrt(np.mean(a * a)) + 1e-9)

    def _is_speech(self, b):
        """Silero VAD: is there a human voice in this 0.25 s? (Ignores fans, keyboard, game noise.)"""
        a = np.frombuffer(b, np.int16).astype(np.float32) / 32768
        n = (len(a) // 512) * 512
        if not n: return False
        return float(np.max(self.vad(a[-n:]))) > 0.5

    def _record(self, first, max_s=15.0, wait_s=4.0, quiet_chunks=6, first_spoke=None):
        """Record until you've actually finished talking (~1.5 s with no voice ends it), up to 15 s.
        Uses Silero VAD to tell your voice from background noise; falls back to loudness if VAD isn't available.
        Returns (audio, spoke)."""
        chunks = [first] if first else []
        pre = [first[i:i + BLOCK * 2] for i in range(0, len(first), BLOCK * 2)] if first else []
        floor = min([self._rms(c) for c in pre if len(c) == BLOCK * 2] or [0.004])
        silent = 0; spoke = bool(first) if first_spoke is None else first_spoke; start = time.time(); peak = 0.0
        while time.time() - start < max_s:
            try: b = self.q.get(timeout=1.0)
            except queue.Empty: break
            chunks.append(b); rms = self._rms(b); peak = max(peak, rms)
            if not spoke: floor = min(floor * 1.05, rms) if floor else rms
            self.level.emit(min(1.0, rms / max(peak, 0.02)))
            if self.vad is not None:
                try: voice = self._is_speech(b)
                except Exception: self.vad = None; voice = rms > max(0.0025, floor * 2.0, peak * 0.12)
            else: voice = rms > max(0.0025, floor * 2.0, peak * 0.12)      # relative to this mic + how loud you are
            if voice: spoke = True; silent = 0
            else: silent += 1
            if spoke and silent >= quiet_chunks: break
            if not spoke and time.time() - start > wait_s: break
        return np.frombuffer(b''.join(chunks), np.int16).astype(np.float32) / 32768, spoke

    def _save_wav(self, audio, name):
        """Keep the last command's audio (nova\\last_command.wav) so a bad transcription can be checked."""
        try:
            import wave
            w = wave.open(os.path.join(NOVA_DIR, name), 'wb'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE)
            w.writeframes((np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes()); w.close()
        except Exception: pass

    def _capture_command(self, first):
        audio, _ = self._record(first)
        self._save_wav(audio, 'last_command.wav')
        text = self.transcribe(audio)
        # double-check: if Whisper didn't hear the name at the start, it was a false alarm - stand down quietly
        if not WAKE_CHECK.search(text):
            self._log_false(text); self.dismissed.emit(); return
        # drop the wake phrase (however Whisper spelled it: "Hey Nova", "Hey, no va"...)
        def strip(s):                            # remove one or more leading "Hey Nova"s
            for _ in range(3):
                if not s or not WAKE_START.match(s): break
                s = WAKE_START.sub('', s, count=1).lstrip(' ,.!?').strip()
            return s
        text = strip(WAKE_CHECK.sub('', text, count=1).lstrip(' ,.!?').strip())     # also "Hey Nova... hey Nova, open X"
        if not re.sub(r'\W', '', text):          # "Hey Nova..." + a pause: say "Yeah?" now, keep listening for the request
            self.nudge.emit()
            audio, spoke = self._record(b'', max_s=15.0, wait_s=7.0)
            self._save_wav(audio, 'last_command_2.wav')
            text = strip(self.transcribe(audio).strip()) if spoke else ''
            if re.fullmatch(r"\W*(thank you|thanks for watching|you|\.+)?\W*", text, re.I): text = ''   # Whisper's silence ghosts
        self.heard.emit(text)

    def listen_once(self):
        """Hear one reply WITHOUT the wake word (e.g. Nova asked "send it?" and waits for yes/no)."""
        self._want_followup = 'confirm'

    def listen_open(self):
        """Conversation mode: after Nova answers, listen ~6 s for a reply without needing "Hey Nova" again."""
        if not self._want_followup: self._want_followup = 'chat'

    def _capture_followup(self, mode):
        if mode == 'chat':
            self.chat_start.emit()
            # last ~1 s too, in case you started answering the moment Nova stopped talking
            pre = list(getattr(self, '_recent', []))[-4:]
            try: pre_voice = self.vad is not None and any(self._is_speech(c) for c in pre)
            except Exception: pre_voice = False
            audio, spoke = self._record(b''.join(pre) if pre_voice else b'', max_s=15.0, wait_s=6.0, quiet_chunks=6, first_spoke=pre_voice)
            text = self.transcribe(audio) if spoke else ''
            if re.fullmatch(r"\W*(thank you|thanks for watching|you|bye|\.+)?\W*", text, re.I): text = ''   # Whisper's silence ghosts
            if text and WAKE_CHECK.search(text):          # you said "Hey Nova ..." anyway: treat it as a normal command
                self.heard.emit(WAKE_CHECK.sub('', text, count=1).lstrip(' ,.!?').strip()); return
            self.chat.emit(text); return
        audio, spoke = self._record(b'', max_s=6.0, wait_s=5.0, quiet_chunks=5)
        self.followup.emit(self.transcribe(audio) if spoke or len(audio) > RATE // 2 else '')

    def _log_false(self, text):
        try:
            with open(os.path.join(NOVA_DIR, 'nova.log'), 'a', encoding='utf-8') as f:
                f.write(time.strftime('%H:%M:%S') + f'  ignored (no "Nova" heard): {text!r}\n')
        except Exception: pass

    # ------------------------------------------------------------ speech to text
    _wlock = threading.Lock()
    def _load_whisper(self):
        """Whisper large-v3-turbo on the RTX GPU (near cloud-dictation accuracy, ~0.5 s). Falls back to small.en on the CPU
        if the GPU/CUDA libraries aren't available. Models live in HoloIsland\\models (outside AppData)."""
        with self._wlock:
            if self._whisper is None:
                import sys, glob
                for d in glob.glob(os.path.join(sys.prefix, 'Lib', 'site-packages', 'nvidia', '*', 'bin')):   # cuBLAS + cuDNN
                    try: os.add_dll_directory(d); os.environ['PATH'] = d + os.pathsep + os.environ['PATH']
                    except Exception: pass
                from faster_whisper import WhisperModel
                try:
                    self._whisper = WhisperModel('large-v3-turbo', device='cuda', compute_type='int8_float16', download_root=MODELS_DIR)
                    self._whisper.transcribe(np.zeros(8000, np.float32), language='en')      # proves CUDA really works
                    self.stt_name = 'large-v3-turbo (GPU)'
                except Exception:
                    self._whisper = WhisperModel('small.en', device='cpu', compute_type='int8', cpu_threads=6,
                                                 download_root=os.path.join(NOVA_DIR, 'whisper'))
                    self.stt_name = 'small.en (CPU)'
                print('Nova speech-to-text:', self.stt_name, flush=True); _vlog(f'speech-to-text: {self.stt_name}, voice: {voice_name()}')
        return self._whisper

    def transcribe(self, audio):
        m = self._load_whisper()
        segs, _ = m.transcribe(audio, beam_size=3, language='en', vad_filter=False, condition_on_previous_text=False,
                               initial_prompt=('Hey Nova, ' + self.vocab_hint + ' ' + getattr(self, 'vocab_extra', ''))[:700])
        keep = []
        for s in segs:      # drop Whisper's made-up text over game noise (e.g. a paragraph of Icelandic): low confidence / no speech
            if s.no_speech_prob > 0.6 and s.avg_logprob < -0.8: continue
            if s.avg_logprob < -1.2 or s.compression_ratio > 2.6: continue
            letters = [c for c in s.text if c.isalpha()]
            if letters and sum(not c.isascii() for c in letters) / len(letters) > 0.2: continue
            keep.append(s.text)
        return ' '.join(keep).strip()

# ------------------------------------------------------------ voice out
VOICE_MODEL = os.path.join(NOVA_DIR, 'voice', 'en_GB-alan-medium.onnx')   # Piper neural voice: natural British male
_VOICE = {'piper': None, 'sapi': None, 'gen': 0}

def _piper():
    if _VOICE['piper'] is None:
        from piper import PiperVoice
        _VOICE['piper'] = PiperVoice.load(VOICE_MODEL)
    return _VOICE['piper']

KOKORO_DIR = os.path.join(MODELS_DIR, 'kokoro')

def voice_name():
    """Which voice: config 'nova_voice' = a Kokoro voice (bm_george, bm_fable, bm_lewis, bm_daniel) or 'piper'."""
    try: return json.load(open(os.path.join(os.environ['APPDATA'], 'HoloIsland', 'config.json'), encoding='utf-8')).get('nova_voice', 'bm_george')
    except Exception: return 'bm_george'

def _kokoro():
    if _VOICE.get('kokoro') is None:
        from kokoro_onnx import Kokoro
        _VOICE['kokoro'] = Kokoro(os.path.join(KOKORO_DIR, 'kokoro-v1.0.onnx'), os.path.join(KOKORO_DIR, 'voices-v1.0.bin'))
    return _VOICE['kokoro']

def _audio_chunks(text):
    """Yield (int16 audio, sample rate) sentence by sentence. The next sentence is made while this one plays."""
    v = voice_name()
    if v != 'piper' and os.path.exists(os.path.join(KOKORO_DIR, 'kokoro-v1.0.onnx')):
        try:
            k = _kokoro()
            parts = [s for s in re.split(r'(?<=[.!?])\s+', text.strip()) if s.strip()]
            q = queue.Queue(maxsize=2)
            def make():
                try:
                    for s in parts:
                        a, sr = k.create(s, voice=v, speed=1.05, lang='en-gb'); q.put(((np.clip(a, -1, 1) * 32767).astype(np.int16), sr))
                except Exception as e: q.put(e)
                q.put(None)
            threading.Thread(target=make, daemon=True).start()
            first = True
            while True:
                item = q.get()
                if item is None: return
                if isinstance(item, Exception):
                    if first: raise item
                    return
                first = False; yield item
            return
        except Exception as e: _vlog(f'kokoro failed, using Piper: {str(e)[:80]}')
    for chunk in _piper().synthesize(text): yield chunk.audio_int16_array, chunk.sample_rate

def warm_voice():
    def warm():
        try:
            if voice_name() != 'piper' and os.path.exists(os.path.join(KOKORO_DIR, 'kokoro-v1.0.onnx')): _kokoro().create('Hi.', voice=voice_name(), lang='en-gb')
            elif os.path.exists(VOICE_MODEL): _piper()
        except Exception: pass
    threading.Thread(target=warm, daemon=True).start()

_SD_LOCK = threading.Lock()      # sounddevice's play/stop aren't thread-safe: two threads at once can hard-crash the app
_TALK_LOCK = threading.Lock()    # only one reply plays at a time

def _vlog(line):
    try:
        with open(os.path.join(NOVA_DIR, 'nova.log'), 'a', encoding='utf-8') as f: f.write(time.strftime('%H:%M:%S') + '    voice: ' + line + '\n')
    except Exception: pass

def stop_speaking():
    """Cut Nova off (you said "Hey Nova" while it was talking). Only flips a number: the speaking thread notices
    within ~0.1 s and stops itself. (Calling sounddevice's stop() from this thread while the other one was playing
    is what hard-crashed the whole island.)"""
    _VOICE['gen'] += 1

def _play(sd, audio, sr, me):
    """Play on the speaking thread only, in ~0.1 s blocks, so a barge-in can stop it between blocks. True if cut off."""
    block = max(512, sr // 10)
    with sd.OutputStream(samplerate=sr, channels=1, dtype='int16') as out:
        for i in range(0, len(audio), block):
            if me != _VOICE['gen']: return True
            out.write(np.ascontiguousarray(audio[i:i + block]).reshape(-1, 1))
    return False

def say(text, on_done=None):
    """Speak in Nova's voice without blocking. Starts talking as soon as the first sentence is ready.
    on_done runs when it finished speaking (not if it was cut off)."""
    if not text: return
    _VOICE['gen'] += 1; me = _VOICE['gen']
    def run():
        try:
            import sounddevice as sd
            if not _TALK_LOCK.acquire(timeout=20): _vlog(f'speech BLOCKED: {text[:60]!r}'); return   # older reply stuck
            try:
                for audio, sr in _audio_chunks(text):
                    if me != _VOICE['gen'] or _play(sd, audio, sr, me): _vlog(f'spoke (cut off): {text[:60]!r}'); return
                _vlog(f'spoke: {text[:60]!r}')
            finally: _TALK_LOCK.release()
            if me == _VOICE['gen'] and on_done:
                time.sleep(0.25); on_done()
            return
        except Exception:
            try:   # fallback: Windows' built-in male voice
                import comtypes.client
                if _VOICE['sapi'] is None:
                    s = comtypes.client.CreateObject('SAPI.SpVoice')
                    for tok in s.GetVoices():
                        if 'david' in tok.GetDescription().lower(): s.Voice = tok; break
                    _VOICE['sapi'] = s
                _VOICE['sapi'].Speak(text, 1 | 2)
            except Exception: pass
    threading.Thread(target=run, daemon=True).start()

# Nova's commands (made by Claude). Turns what you said into actions on your PC.
# Each handler returns what Nova should say back. Runs on the island's GUI thread.
import os, re, json, time, random, difflib, subprocess, urllib.parse, urllib.request, urllib.error, ctypes, ctypes.wintypes as wt, colorsys, threading

u32 = ctypes.windll.user32
ZEN_EXE = r'C:\Program Files\Zen Browser\zen.exe'
def _zen_profile():
    """Your Zen browser profile folder (the one you used most recently), if you use Zen."""
    import glob
    hits = glob.glob(os.path.expandvars(r'%APPDATA%\zen\Profiles\*'))
    hits = [h for h in hits if os.path.exists(os.path.join(h, 'prefs.js'))]
    hits.sort(key=lambda h: os.path.getmtime(os.path.join(h, 'prefs.js')), reverse=True)   # the one you used last
    return hits[0] if hits else os.path.expandvars(r'%APPDATA%\zen\Profiles\none')
ZEN_PROFILE = _zen_profile()
ZEN_THEMES = ['aurora', 'gold', 'luxe', 'red', 'ice', 'purple', 'emerald', 'sakura', 'mono', 'synthwave', 'holo']
WORDNUM = {'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10,
           'fifteen': 15, 'twenty': 20, 'thirty': 30, 'forty': 40, 'fifty': 50, 'sixty': 60, 'a': 1, 'an': 1, 'half': 0.5}
SITES = {'youtube shorts': 'https://www.youtube.com/shorts', 'shorts': 'https://www.youtube.com/shorts', 'youtube': 'https://www.youtube.com',
         'twitch': 'https://www.twitch.tv', 'netflix': 'https://www.netflix.com', 'gmail': 'https://mail.google.com', 'tiktok': 'https://www.tiktok.com',
         'instagram': 'https://www.instagram.com', 'tracker': 'https://tracker.gg/valorant'}
STORES = {r'jb ?hi[ -]?fi|jb\b': ('JB Hi-Fi', 'https://www.jbhifi.com.au/search?query='),
          r'amazon': ('Amazon', 'https://www.amazon.com.au/s?k='), r'k ?mart': ('Kmart', 'https://www.kmart.com.au/search/?searchTerm='),
          r'ebay': ('eBay', 'https://www.ebay.com.au/sch/i.html?_nkw='), r'harvey norman': ('Harvey Norman', 'https://www.harveynorman.com.au/catalogsearch/result/?q='),
          r'good guys': ('The Good Guys', 'https://www.thegoodguys.com.au/SearchDisplay?searchTerm='),
          r'officeworks': ('Officeworks', 'https://www.officeworks.com.au/shop/officeworks/search?q='),
          r'bunnings': ('Bunnings', 'https://www.bunnings.com.au/search/products?q='), r'big ?w\b': ('Big W', 'https://www.bigw.com.au/search?text=')}
_SHOP = r'(?:the )?(?:' + '|'.join(STORES) + r')'
STORE_RX = (r'\b(?:search|look up|find|pull up|show me|open)\s+' + _SHOP + r'\s+for\s+(?P<q1>.+)'
            r'|\b(?:search|look up|find|pull up|show me|search for|look for)\s+(?P<q2>.+?)\s+(?:on|at|from|in)\s+' + _SHOP + r'\b')
COLOURS = {'black': None, 'dark': None, 'white': None, 'light': None, 'red': 0, 'orange': 28, 'gold': 45, 'yellow': 55, 'green': 120,
           'teal': 170, 'cyan': 185, 'blue': 220, 'purple': 275, 'violet': 270, 'pink': 320}

def num(word):
    try: return float(word)
    except ValueError: return WORDNUM.get(word)

def focus_zen(delay=0.9):
    """Bring Zen to the front, maximised, so you actually see what Nova opened."""
    def run():
        time.sleep(delay)
        found = []
        @ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)
        def cb(h, l):
            cls = ctypes.create_unicode_buffer(64); u32.GetClassNameW(h, cls, 64)
            if cls.value == 'MozillaWindowClass' and u32.IsWindowVisible(h) and u32.GetWindowTextLengthW(h) > 0: found.append(h); return False
            return True
        u32.EnumWindows(cb, 0)
        if found:
            h = found[0]
            u32.keybd_event(0x12, 0, 0, 0); u32.keybd_event(0x12, 0, 2, 0)   # Alt tap lets us take focus
            u32.ShowWindow(h, 3); u32.SetForegroundWindow(h); u32.BringWindowToTop(h)
    threading.Thread(target=run, daemon=True).start()

def open_url(url):
    """Open a page in Zen - but if it's already open in a tab, just switch to that tab (no duplicate tabs)."""
    try:
        import nova_agent as ag
        hit = ag.tab_with_url(url)
        if not hit and re.fullmatch(r'https?://[^/]+/?', url):          # a site's home page: any tab on that site will do
            host = re.sub(r'^https?://(www\.)?', '', url).strip('/').lower()
            site = host.split('.')[0]                                    # 'youtube' - Zen unloads old tabs (no URL), so
            same = lambda t: (re.sub(r'^https?://(www\.)?', '', t[1]).lower().startswith(host) or   # also match the title's
                              t[0].lower().rsplit(' - ', 1)[-1].replace(' ', '').strip() == site)   # last part: '... - YouTube'
            hit = next((t for t in ag.zen_tabs() if same(t)), None)
        if hit: ag.select_tab(hit[2]); focus_zen(0.1); return
    except Exception: pass
    subprocess.Popen([ZEN_EXE, url] if os.path.exists(ZEN_EXE) else ['explorer.exe', url])
    focus_zen()

def keys(*vks):
    for v in vks: u32.keybd_event(v, 0, 0, 0)
    for v in reversed(vks): u32.keybd_event(v, 0, 2, 0)

class Commands:
    def __init__(self, island, env):
        self.isl = island; self.env = env; self._start_apps = None; self._wall_index = None
        from PySide6.QtCore import QObject, Signal
        class _Invoker(QObject):           # lets the brain's thread run things on the island's GUI thread
            call = Signal(object)
        self._inv = _Invoker(); self._inv.call.connect(lambda job: job())
        threading.Thread(target=self._load_start_apps, daemon=True).start()
        threading.Thread(target=self._tab_vocab_loop, daemon=True).start()

    def _tab_vocab_loop(self):
        """Every 20 s, tell Whisper the words in your open Zen tab titles (e.g. 'Lenovo LOQ'), so it spells them right."""
        import nova_agent as ag
        while True:
            if getattr(self.isl, 'nova', None) is None: time.sleep(20); continue       # voice off: nothing to teach
            try:
                words = []
                for t in ag.tab_titles()[:15]:
                    for w in re.split(r'[\s|,()\-–—]+', re.split(r' [-|–—] ', t)[0])[:4]:
                        if len(w) > 1 and w.lower() not in [x.lower() for x in words] and not w.isdigit(): words.append(w)
                nova = getattr(self.isl, 'nova', None)
                if nova is not None: nova.vocab_extra = ', '.join(words[:40])
            except Exception: pass
            time.sleep(20)

    # ------------------------------------------------------------ dispatcher
    def handle(self, raw, followup=False):
        reply = self._handle(raw, followup=followup)
        self.log(f'heard{" (follow-up)" if followup else ""}: {raw!r}  ->  {reply}')
        return reply

    def log(self, line):
        try:   # small log of what Nova heard and did, for fixing misunderstandings
            with open(os.path.join(os.environ['APPDATA'], 'HoloIsland', 'nova', 'nova.log'), 'a', encoding='utf-8') as f:
                f.write(time.strftime('%H:%M:%S') + '  ' + line + '\n')
        except Exception: pass

    # instant, unambiguous things skip the brain; everything else goes to Gemini, which picks the right tool
    FAST = ('time_now', 'date_now', 'stop_timer', 'timer', 'stopwatch', 'volume', 'play_pause', 'next_song', 'prev_song', 'mic', 'switch_tab', 'close_tab')

    def _handle(self, raw, allow_brain=True, followup=False):
        t = re.sub(r'[^\w\s%.\'-]', ' ', raw.lower()).strip(); t = re.sub(r'\s+', ' ', t)
        if not t: return "I didn't catch that."
        brain = allow_brain and bool(self.env['CFG'].get('gemini_key', '').strip())
        if not followup:
            for pattern, fn in self.routes():
                if brain and fn.__name__ not in self.FAST: continue
                m = re.search(pattern, t)
                if m:
                    try: r = fn(m, t)
                    except Exception as e: r = f"That didn't work: {e}"
                    if brain and fn.__name__ in ('switch_tab', 'close_tab') and not re.match(r'(Switched|Closed|\w+ of those)', str(r)): continue   # unclear: let the brain think
                    if brain and str(r).rstrip().endswith('?'):       # Nova asked something: the brain must know, to read the answer
                        self.history = (getattr(self, 'history', []) + [{'role': 'user', 'parts': [{'text': raw}]},
                                                                        {'role': 'model', 'parts': [{'text': str(r)}]}])[-6:]
                        self._hist_t = time.time()
                    return r
        if not allow_brain: return None
        if not brain and followup: return ''
        return self.ask_brain(raw, followup)

    def routes(self):
        return [
            (r'\b(wallpaper|background)\b', self.wallpaper),
            (r'\bzen\b.*\b(theme|colou?r)\b|\b(theme|colou?r)\b.*\bzen\b|\bzen (?:to )?(?:' + '|'.join(ZEN_THEMES) + r')\b', self.zen_theme),
            (r'\b(island|nova)\b.*\btheme\b|\btheme\b.*\bisland\b', self.island_theme),
            (r'\b(channel|youtube|tik ?tok|socials?|account)\b.*\b(going|doing|stats|views|subs|subscribers|followers|performing|blowing up)\b|'
             r'\b(check|how)\b.*\b(my )?(channel|youtube|tik ?tok)\b', self.channel_stats),
            (r'\b(log ?in|sign ?in|login)\b.*\b(tik ?tok|youtube|insta(gram)?)\b', self.social_login),
            (r'\b(upload|post|put)\b.*\b(tik ?tok|youtube|insta(gram)?|socials?)\b', self.social_upload),
            (r'\b(tell|let|notify|ping|alert) me( know)? (when|once|after)\b.*\b(render|video|videos|done|finish|finished|ready)\b', self.watch_render),
            (r'\b(?:messages?|text|dm|send a message to|send)\b (?P<who>\w+(?: \w+)?)(?: on discord)?,? (?:saying|that says|to say|that|with|and say)\b,? (?P<msg>.+)', self.discord_message),
            (r'\b(call|ring|phone)\b (.+?)(?: on discord)?$', self.discord_call),
            (r'\b(un ?mute|mute)\b.*\b(mic|microphone)\b', self.mic),
            (r'\b(stop|cancel|end|clear|kill) (the |my )?(timer|stopwatch)\b', self.stop_timer),
            (r'\b(timer|countdown)\b|\bremind me in\b|\b(time|timer|clock) for\b|\bfor (\d+|\w+) (minute|second|hour)s?\b', self.timer),
            (r'\bstopwatch\b', self.stopwatch),
            (r'\bvolume\b|\b(louder|quieter|turn it (up|down))\b|^(mute|unmute)( the)?( sound| audio| volume)?$', self.volume),
            (r'^(play|pause|resume|stop)( the)?( music| song| it)?$|\b(pause|resume) (the )?(music|song)\b', self.play_pause),
            (r'\b(next|skip)\b( song| track| this)?', self.next_song),
            (r'\b(previous|last|go back)\b( song| track)?', self.prev_song),
            (r'\bweather\b', self.weather),
            (r"\b(what'?s the time|what time is it|the time)\b", self.time_now),
            (r'\b(date|what day is it)\b', self.date_now),
            (r'\b(grab|copy|read) (the )?text\b|\bread (the )?screen\b', self.grab_text),
            (r'\bsearch youtube (for )?(.+)|\byoutube search (.+)|\b(?:play|find) (.+) on youtube\b', self.youtube_search),
            (r'\bclose (?:the |this |that |my )?(?P<q>[\w\s\-.]*?)\s*(?:tab|page)\b', self.close_tab),
            (r'\b(?:switch|swap|go|jump|flip|change)(?: back)? to (?:the |my )?(?P<q>.+?) (?:tab|page)\b'
             r'|\b(?:pull|bring|show|open)(?: up| me)? (?:the |my )?(?P<q2>.+?) (?:tab|page)\b', self.switch_tab),
            (STORE_RX, self.store_search),
            (r'\b(google|search( the web)?( for)?) (.+)', self.google),
            (r'\bfree up\b|\b(close|kill|end|clear)\b.*\b(unnecessary|unneeded|background|useless|bloat\w*|stuff|junk)\b|'
             r'\b(boost|optimi[sz]e)\b.*\b(pc|game|gaming|fps|performance)\b', self.free_up),
            (r"\b(done|finished|stopped|over|bored|sick) (with |of )?(gaming|playing|the game|games|valorant|rocket league|roblox|fortnite)\b|"
             r"\b(close|quit|exit|kill|shut) (down )?(my |the )?(game|games)\b|\bgaming (is )?(done|over)\b", self.done_gaming),
            (r'\b(close|quit|exit|kill|shut down) (?:the )?(?P<app>[\w .\'-]+?)(?: app| window| for me| please)*$', self.close_app),
            (r'^(open|launch|start|run|go to) (.+)', self.open_thing),
        ]

    # ------------------------------------------------------------ brain (Google Gemini, free tier) with tools
    PERSONA = ("You are Nova, a sharp, friendly British male AI assistant built into the user's Windows gaming PC "
               "(a 'Dynamic Island' at the top of the screen). The user games, uses Discord and browses the web. "
               "Your replies are SPOKEN ALOUD: keep them short and natural, usually one or two sentences, no lists, no markdown, "
               "no emojis. Be casual and a bit witty.\n"
               "You act through TOOLS. Prefer run_command for anything it covers (it's instant and reliable). Commands it knows: "
               "'switch to the <words from its title> tab' (an ALREADY OPEN Zen tab: use it whenever the user says a tab/page is already open or asks to pull one up, never search again; pick the words from the 'Open Zen tabs' list in Context - speech-to-text garbles names, e.g. 'L-O-O-L-O JB' means the Lenovo LOQ JB Hi-Fi tab), 'close this tab' / 'close the <words> tab' (closes ONE Zen tab),  'open <app or site>' (switches to it if it's already open), 'search youtube for X', 'google X', 'search jb hi-fi for X' (also amazon, kmart, ebay, harvey norman, the good guys, officeworks, bunnings, big w: use this whenever the user names a shop),  'volume 30' / 'volume up' / 'mute', 'mute mic', 'pause', "
               "'play', 'skip', 'go back', 'set a timer for 10 minutes', 'cancel the timer', 'start a stopwatch', "
               "'<colours> wallpaper' (e.g. 'black orange wallpaper'), 'island theme <name>', 'zen theme <name>', "
               "'call <name> on discord', 'message <name> saying <text>', 'tell me when the render is done', 'grab text', "
               "'how is my youtube going', 'how is my tiktok going', 'post my latest video to tiktok' (or youtube, instagram, or 'to all my socials'), 'weather', "
               "'done gaming' (closes the running game + its launcher, e.g. VALORANT + Riot Client), 'close valorant', "
               "'free up for gaming' (closes background bloat after the user confirms; use it for 'close unnecessary stuff', "
               "'boost my fps', 'I'm gaming, clean up'), 'close <app>' (only an app the user named). Never close apps yourself "
               "with alt+f4 or ctrl+w; use these commands. "
               "Island themes: {themes}. Zen themes: {zen}. Apps: {apps}.\n"
               "TABS: read_tab reads ANY open tab directly, so never switch tabs just to read one, and never switch through several tabs. Pick the ONE tab that matches (Open Zen tabs list); if two could match, ask which. Speech-to-text often garbles names: map what you heard to the closest real tab/app/person (e.g. 'medieval emblem' could be 'monitor, Lenovo LOQ' if that tab is open) and if it's still unclear, ask a short question instead of guessing. Write numbers as digits (1,420 not 'one thousand...'). NEVER MAKE THINGS UP: numbers, stats, prices and what people said must come from a tool result in this turn; if a tool gave you nothing useful, say so. BE RESOURCEFUL: work things out yourself with your tools instead of saying you can't or asking which command. Examples: 'check my YouTube analytics' -> if a 'Channel insights - YouTube Studio' tab is open read_tab it, else open_url https://studio.youtube.com/ and read_tab -> tell them how it's going in plain words (views, subs, top video, trend). 'What did Sam say' -> read_app app=discord chat=sam -> sum up the latest messages. 'Tell Claude in the What If session that X' -> message_claude. Questions about a web page/product/video the user has open (size, price, specs, what it says): use read_tab, not look_at_screen. For anything else on the PC use your eyes and hands: look_at_screen to see what's open (all monitors), then "
               "click / type_text / press_keys / scroll, then look again to check it worked. Work step by step, at most a few steps. "
               "remember saves a fact about the user for the future (do it when they tell you something worth keeping, or ask you "
               "to remember); forget deletes facts.\n"
               "RULES: Act ONLY on the user's LATEST message. Earlier turns are history and already DONE: never redo a past command (e.g. don't search for the fridge again when they now ask about a monitor) unless the latest message asks for it again. Only act when the user clearly asked. If their words sound garbled or cut off (speech-to-text mistakes), "
               "don't guess: say you didn't catch it. Never pick an app, person or thing they didn't actually name (e.g. 'open, but "
               "I can maximise it' names nothing, so ask what they want opened). Messages, calls and posts are confirmed with the user automatically, and so "
               "are clicks on send/post/buy/delete-type buttons. Only message or call a person whose name is in the user's LATEST message, never someone from memory or history; 'Claude' isn't a Discord person: to tell Claude something use message_claude. Don't use click/type/press_keys to copy or gather text for a message. For confirmations: when a tool says it's WAITING for the user, stop and say nothing more. "
               "Never pay for anything, enter passwords, or delete things. "
               "When the user asks for several things at once (e.g. 'I'm done gaming, close valorant and open youtube'), do ALL of them, "
               "one tool call each. Posting to several sites is ONE command ('post my latest video to youtube and instagram'). "
               "'search youtube for X' already opens YouTube, so don't also open it. "
               "BE HONEST: you can't read Instagram stats, and can't see the screen while a "
               "fullscreen game hides it from capture. If you can't do something, say what you can't do AND the closest thing you can.\n"
               "If the message is marked FOLLOW-UP it was heard without the wake word right after you spoke: if it isn't clearly "
               "meant for you (talking to someone else, background audio), reply with an empty message and use no tools.\n"
               "Things you remember about the user: {memory}")

    TOOLS = [{'functionDeclarations': [
        {'name': 'run_command', 'description': "Run ONE of Nova's built-in commands from the list (e.g. 'switch to the fridge tab', 'volume 30'). "
                                               "Not for reading pages/apps or opening URLs: those are the other tools.",
         'parameters': {'type': 'OBJECT', 'properties': {'command': {'type': 'STRING'}}, 'required': ['command']}},
        {'name': 'open_url', 'description': "Open any web page in Zen (switches to it if already open) and wait for it to load. "
                                            "Then use read_tab to read it. E.g. YouTube Studio: https://studio.youtube.com/",
         'parameters': {'type': 'OBJECT', 'properties': {'url': {'type': 'STRING'}}, 'required': ['url']}},
        {'name': 'read_app', 'description': "Read the text of a desktop app's window, e.g. app='discord' (with chat='<person>' to open "
                                            "that DM first) to see what people said. Use for 'what did X say', 'any new messages'.",
         'parameters': {'type': 'OBJECT', 'properties': {'app': {'type': 'STRING'}, 'chat': {'type': 'STRING'}}, 'required': ['app']}},
        {'name': 'message_claude', 'description': "Send a message into one of the user's Claude (AI assistant) app sessions, e.g. "
                                                  "session='What If', message='The vote is in: option B won. Make a video about it.' "
                                                  "Write the message clearly from the user's words. The user confirms before it's sent.",
         'parameters': {'type': 'OBJECT', 'properties': {'session': {'type': 'STRING'}, 'message': {'type': 'STRING'}}, 'required': ['session', 'message']}},
        {'name': 'read_tab', 'description': "Read the full text of a Zen browser tab (whole page, incl. specs/prices below the fold). "
                                            "Use for questions about a page/product/article the user has open. tab = the PRODUCT/topic words from its title (e.g. 'monitor arm', 'fridge'), not just the shop name (several tabs can be JB Hi-Fi); empty = the current tab.",
         'parameters': {'type': 'OBJECT', 'properties': {'tab': {'type': 'STRING'}}}},
        {'name': 'look_at_screen', 'description': "Screenshot all monitors and answer a question about what's on them.",
         'parameters': {'type': 'OBJECT', 'properties': {'question': {'type': 'STRING'}}, 'required': ['question']}},
        {'name': 'click', 'description': 'Find something on screen by description and click it.',
         'parameters': {'type': 'OBJECT', 'properties': {'target': {'type': 'STRING', 'description': "e.g. 'the Subscribe button', 'the search box in Zen'"},
                                                         'button': {'type': 'STRING', 'enum': ['left', 'right']},
                                                         'double': {'type': 'BOOLEAN'}}, 'required': ['target']}},
        {'name': 'type_text', 'description': 'Type text into whatever is focused (click a box first).',
         'parameters': {'type': 'OBJECT', 'properties': {'text': {'type': 'STRING'}}, 'required': ['text']}},
        {'name': 'press_keys', 'description': "Press a key or shortcut, e.g. 'enter', 'ctrl+t', 'alt+tab', 'ctrl+w'.",
         'parameters': {'type': 'OBJECT', 'properties': {'keys': {'type': 'STRING'}}, 'required': ['keys']}},
        {'name': 'scroll', 'description': 'Scroll the window under the mouse.',
         'parameters': {'type': 'OBJECT', 'properties': {'direction': {'type': 'STRING', 'enum': ['up', 'down']}, 'amount': {'type': 'INTEGER'}},
                        'required': ['direction']}},
        {'name': 'remember', 'description': 'Save a fact about the user for future conversations.',
         'parameters': {'type': 'OBJECT', 'properties': {'fact': {'type': 'STRING'}}, 'required': ['fact']}},
        {'name': 'forget', 'description': 'Delete remembered facts containing these words.',
         'parameters': {'type': 'OBJECT', 'properties': {'words': {'type': 'STRING'}}, 'required': ['words']}},
    ]}]
    MODELS = ('gemini-3.5-flash-lite', 'gemini-flash-lite-latest', 'gemini-3.1-flash-lite')   # ~1 s; bigger models took 15-20 s
    RISKY = re.compile(r'\b(send|post|publish|upload|share|buy|pay|purchase|checkout|order|delete|remove|uninstall|submit|confirm|'
                       r'unsubscribe|log ?out|sign ?out|accept|transfer|reply|call)\b', re.I)
    CHAT_APPS = re.compile(r'discord|whatsapp|messenger|teams|telegram|instagram|slack|outlook|gmail|mail|tiktok|snapchat', re.I)

    def ask_brain(self, raw, followup=False):
        key = self.env['CFG'].get('gemini_key', '').strip()
        if not key: return "I need a free Gemini key to think. Paste one in the island settings and I'm all yours."
        threading.Thread(target=self._brain_job, args=(raw, key, followup), daemon=True).start()
        return None      # answer comes back later through the island (it shows "Thinking...")

    def on_gui(self, fn, timeout=25):
        """Run fn on the island's GUI thread from the brain's thread, and wait for its result."""
        if not hasattr(self, '_inv'): return fn()
        ev = threading.Event(); box = {}
        def job():
            try: box['r'] = fn()
            except Exception as e: box['r'] = f'error: {e}'
            ev.set()
        self._inv.call.emit(job); ev.wait(timeout); return box.get('r')

    def _gemini(self, key, body, timeout=20):
        """POST to Gemini, trying the fast Flash-Lite models in turn. Returns the response JSON."""
        import urllib.request as ur
        if getattr(self, '_last_good', None) != self.MODELS[0] and time.time() - getattr(self, '_good_t', 0) > 600:
            self._last_good = None                        # every 10 min, try the smart model again
        models = [self._last_good] if getattr(self, '_last_good', None) else []
        models += [m for m in self.MODELS if m not in models]
        err = None
        for model in models:
            try:
                req = ur.Request(f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent', data=json.dumps(body).encode(),
                                 headers={'Content-Type': 'application/json', 'x-goog-api-key': key})
                resp = json.load(ur.urlopen(req, timeout=timeout))
                if model != getattr(self, '_last_good', None): self._good_t = time.time()
                self._last_good = model; return resp
            except urllib.error.HTTPError as e:
                err = e
                if e.code in (401, 403): break
            except Exception as e: err = e
        raise err or RuntimeError('no model')

    def _vision(self, key, prompt, as_json=False):
        from nova_agent import screen_parts
        parts, rects = screen_parts()
        cfg = {'temperature': 0.2, 'maxOutputTokens': 300, 'thinkingConfig': {'thinkingLevel': 'minimal'}}
        if as_json: cfg['responseMimeType'] = 'application/json'
        resp = self._gemini(key, {'contents': [{'role': 'user', 'parts': parts + [{'text': prompt}]}], 'generationConfig': cfg}, timeout=30)
        return ''.join(p.get('text', '') for p in resp['candidates'][0]['content']['parts']).strip(), rects

    def _tool(self, key, name, a):
        """Run one tool the brain asked for. Returns a short text result for the brain."""
        import nova_agent as ag
        if name == 'run_command':
            cmd = str(a.get('command', ''))
            first = cmd.strip().split(' ')[0].lower() if cmd.strip() else ''
            if first in ('read_tab', 'open_url', 'read_app', 'look_at_screen', 'message_claude'):    # wrong tool: route it
                rest = cmd.strip()[len(first):].strip(' :')
                arg = {'read_tab': 'tab', 'open_url': 'url', 'read_app': 'app', 'look_at_screen': 'question'}.get(first)
                return self._tool(key, first, {arg: rest} if arg and rest else {})
            block = self._guard(cmd)
            if block: return block
            had = bool(self.isl.confirm)
            r = self.on_gui(lambda: self._handle(cmd, allow_brain=False))
            if self.isl.confirm and not had: self._waiting = True; return 'WAITING: a confirm card is showing and Nova asked the user out loud. Stop here.'
            if r is None: return f"No built-in command matches '{cmd}'."
            return r or 'Done.'
        if name == 'open_url':
            url = str(a.get('url', '')).strip()
            if not re.match(r'https?://', url): url = 'https://' + url
            self.on_gui(lambda: open_url(url)); time.sleep(4)
            return f'Opened {url}. Use read_tab (empty tab = current) to read it.'
        if name == 'read_app':
            app = str(a.get('app', '')).strip(); chat = str(a.get('chat', '') or '').strip()
            if 'discord' in app.lower() and chat:
                self.on_gui(lambda: self.isl.open_msg_app()); time.sleep(0.8)
                if not ag.discord_open_dm(chat): return f"I can't see a DM with {chat} in Discord's list."
                time.sleep(1.5)
            txt = ag.app_text(app)
            return txt[-5000:] if txt else f"{app} isn't open."
        if name == 'message_claude':
            sess = str(a.get('session', '')).strip(); msg = str(a.get('message', '')).strip()
            if not sess or not msg: return 'Need the session name and the message.'
            self.on_gui(lambda: self.isl.ask_confirm(f'Send to Claude ({sess[:24]})?', f'“{msg[:70]}”', 'Send',
                                                     lambda: threading.Thread(target=self._claude_send, args=(key, sess, msg), daemon=True).start(),
                                                     'Sending it to Claude.'))
            self._waiting = True; return 'WAITING: the user is confirming the message to Claude. Stop here.'
        if name == 'read_tab':
            words = str(a.get('tab', '') or '')
            title, txt = self.on_gui(lambda: ag.tab_text(words))          # UI Automation lives on the GUI thread
            if not title: return "No matching Zen tab is open."
            if not txt:                                    # Zen unloaded it: switch to it so it loads, then read again
                hit = self.on_gui(lambda: ag.find_tab(words)) if words else None
                if hit:
                    self.on_gui(lambda: ag.select_tab(hit[2])); time.sleep(3); title, txt = self.on_gui(lambda: ag.tab_text(words))
            return f'TAB: {title}\n{txt[:9000]}' if txt else f"Couldn't read the text of {title}."
        if name == 'look_at_screen':
            txt, _ = self._vision(key, 'Answer briefly and concretely (what apps/windows/text you see): ' + str(a.get('question', 'What is on the screen?')))
            return txt or 'Could not read the screen.'
        if name in ('click', 'type_text', 'press_keys', 'scroll'):          # hands: only when the user asked for an ACTION
            said = getattr(self, '_raws', {}).get(threading.get_ident(), '').lower()
            if not re.search(r'\b(click|press|tap|hit|select|choose|open|go|goes|take me|navigate|play|pause|scroll|type|write|enter|'
                             r'fill|switch|show|pull up|bring up|start|turn|close|watch|search|find|upload|post|do it|skip|like|subscribe)\b', said):
                return ("BLOCKED: the user only asked a question, so don't click or type (it would change their pages). "
                        "Answer from read_tab / look_at_screen, or say you couldn't see it.")
        if name == 'click':
            target = str(a.get('target', ''))
            txt, rects = self._vision(key, f'Find this on the screenshots: {target}. Reply JSON {{"screen": <number>, "point": [y, x]}} '
                                           'with y and x from 0 to 1000 inside that screenshot, or {"screen": -1} if it is not visible.', as_json=True)
            try: d = json.loads(re.sub(r'^```(json)?|```$', '', txt).strip())
            except Exception: return 'Could not work out where that is.'
            i = int(d.get('screen', -1))
            if i < 0 or i >= len(rects) or not d.get('point'): return f"I can't see {target} on screen."
            l, t, r, b = rects[i]; y, x = d['point'][:2]
            px, py = l + (r - l) * float(x) / 1000, t + (b - t) * float(y) / 1000
            do = lambda: ag.click_at(px, py, a.get('button', 'left'), bool(a.get('double')))
            if self.RISKY.search(target):
                self.on_gui(lambda: self.isl.ask_confirm('Click it?', target[:60], 'Click', do, 'Done.'))
                self._waiting = True; return 'WAITING: this click needs the user to confirm. Stop here.'
            do(); time.sleep(0.7); return f'Clicked {target}.'
        if name == 'type_text':
            ag.type_text(str(a.get('text', ''))); return 'Typed it.'
        if name == 'press_keys':
            k = str(a.get('keys', ''))
            if 'enter' in k.lower() and self.CHAT_APPS.search(ag.foreground_title()):
                self.on_gui(lambda: self.isl.ask_confirm('Press Enter?', 'That might send a message', 'Send', lambda: ag.press(k), 'Done.'))
                self._waiting = True; return 'WAITING: pressing Enter here could send a message, so the user must confirm. Stop here.'
            ag.press(k); time.sleep(0.4); return f'Pressed {k}.'
        if name == 'scroll':
            n = int(a.get('amount') or 5); ag.scroll(n if a.get('direction') == 'up' else -n); time.sleep(0.4); return 'Scrolled.'
        if name == 'remember':
            ag.remember(str(a.get('fact', ''))); return 'Saved.'
        if name == 'forget':
            return f"Forgot {ag.forget(str(a.get('words', '')))} fact(s)."
        return 'Unknown tool.'

    def _claude_send(self, key, session, message):
        import nova_agent as ag
        from PySide6.QtWidgets import QApplication
        def say(t): self.isl.announce.emit(t)
        h = ag._app_hwnd('claude')
        if not h: say("Claude isn't open."); return
        u32.keybd_event(0x12, 0, 0, 0); u32.keybd_event(0x12, 0, 2, 0); u32.ShowWindow(h, 9); u32.SetForegroundWindow(h); time.sleep(1.0)
        def find_click(what):
            txt, rects = self._vision(key, f'Find this on the screenshots: {what}. Reply JSON {{"screen": <number>, "point": [y, x]}} '
                                           'with y and x from 0 to 1000 inside that screenshot, or {"screen": -1} if it is not visible.', as_json=True)
            d = json.loads(re.sub(r'^```(json)?|```$', '', txt).strip()); i = int(d.get('screen', -1))
            if i < 0 or i >= len(rects) or not d.get('point'): return False
            l, t, r, b = rects[i]; y, x = d['point'][:2]; ag.click_at(l + (r - l) * float(x) / 1000, t + (b - t) * float(y) / 1000); return True
        try:
            if not find_click(f"the session/chat named '{session}' in the Claude desktop app's left sidebar list"):
                say(f"I can't see a Claude session called {session}."); return
            time.sleep(1.5)
            if not find_click("the message input box at the bottom of the Claude desktop app (where you type a reply)"):
                say("I couldn't find Claude's message box."); return
            time.sleep(0.4)
            def put(): self.isl._self_clip_n += 1; QApplication.clipboard().setText(message)
            self.on_gui(put); time.sleep(0.2); keys(0x11, 0x56); time.sleep(0.5)
            if 'Claude' not in ag.foreground_title(): say("Claude wasn't in front, so I didn't send it."); return
            keys(0x0D)
        except Exception as e: say(f"Couldn't message Claude: {str(e)[:60]}")

    @staticmethod
    def _unbacked_numbers(say, evidence):
        """Numbers in Nova's answer that don't appear anywhere in what the tools read (= probably made up)."""
        norm = lambda x: x.replace(',', '').lower()
        ev = norm(evidence)
        bad = []
        for n in re.findall(r'\$?\d[\d,]*(?:\.\d+)?\s?[km]?\b', say, re.I):
            core = norm(n).strip().lstrip('$').rstrip('km ').strip()
            if not core or len(core.replace('.', '')) <= 1: continue          # single digits ('2 tabs') are fine
            alts = {core}
            try:                                                               # 23,300 == 23.3K, 1500 == 1.5K
                v = float(core)
                if v >= 1000: alts |= {f'{v / 1000:.1f}k', f'{v / 1000:g}k'}
                if v >= 1e6: alts |= {f'{v / 1e6:.1f}m', f'{v / 1e6:g}m'}
            except ValueError: pass
            if not any(a in ev for a in alts): bad.append(n.strip())
        return bad

    def _guard(self, cmd):
        """Code-level safety net under the brain: refuse commands the user's own words don't back up."""
        import difflib
        said = re.findall(r"[a-z0-9']+", getattr(self, '_raws', {}).get(threading.get_ident(), getattr(self, '_raw', '')).lower())   # this request's words
        m = re.match(r'\s*(?:message|text|dm|call|ring)\s+([a-z0-9_.]+)', cmd.lower())
        if m:
            who = m.group(1)
            if not (who in said or difflib.get_close_matches(who, said, n=1, cutoff=0.7)):
                return f"BLOCKED: the user never said the name '{who}' in this request. Don't message or call anyone; ask who they mean."
        if re.search(r'\b(post|upload)\b', cmd.lower()) and not re.search(r'\b(post|upload|share|put)', ' '.join(said)):
            return 'BLOCKED: the user did not ask to post anything.'
        return None

    def _context(self):
        isl = self.isl; bits = [time.strftime('Now: %A %d %B %Y, %I:%M %p') + (f" ({self.env['CFG'].get('city')})." if self.env['CFG'].get('city') else '.')]
        try:
            if isl.music.get('has'): bits.append(f"Now playing: {isl.music.get('title', '')} by {isl.music.get('artist', '')} ({'playing' if isl.music.get('playing') else 'paused'}).")
            wx = isl.h_wx.text()
            if wx: bits.append('Weather: ' + wx)
            try:
                import nova_agent as ag
                ts = ag.tab_titles(); act = ag.active_tab_title()
                if ts: bits.append('Open Zen tabs: ' + ' | '.join(('[ON SCREEN] ' if x == act else '') + x[:70] for x in ts[:20]) + '.')
            except Exception: pass
            if getattr(isl, 'game', None): bits.append(f'User is currently playing {isl.game[0]} (fullscreen: the screen may be hidden from capture).')
        except Exception: pass
        try:
            import nova_agent as ag; bits.append('Active window: ' + ag.foreground_title()[:80])
        except Exception: pass
        return ' '.join(bits)

    def _brain_job(self, raw, key, followup=False):
        import nova_agent as ag
        if time.time() - getattr(self, '_hist_t', 0) > 180: self.history = []      # new topic after 3 quiet minutes
        hist = getattr(self, 'history', [])[-6:]; self._raws = getattr(self, '_raws', {}); self._raws[threading.get_ident()] = raw
        msg = ('FOLLOW-UP (no wake word): ' if followup else '') + raw
        contents = hist + [{'role': 'user', 'parts': [{'text': msg}]}]
        system = self.PERSONA.format(themes=', '.join(self.env['THEMES']), zen=', '.join(ZEN_THEMES),
                                     apps=', '.join(a['name'] for a in self.isl_apps()),
                                     memory='; '.join(ag.load_memory()) or 'nothing yet') + '\nContext: ' + self._context()
        out = {'say': '', 'actions': []}; self._waiting = False; used = []; seen = [system, raw]
        start = time.time()
        try:
            for step in range(8):                       # look -> act -> look again, a few steps at most
                body = {'system_instruction': {'parts': [{'text': system}]}, 'contents': contents, 'tools': self.TOOLS,
                        'generationConfig': {'temperature': 0.6, 'maxOutputTokens': 400, 'thinkingConfig': {'thinkingLevel': 'minimal'}}}
                resp = self._gemini(key, body)
                parts = resp['candidates'][0].get('content', {}).get('parts', [])
                calls = [p['functionCall'] for p in parts if 'functionCall' in p]
                contents.append({'role': 'model', 'parts': parts})      # kept as-is: Gemini needs its thought signatures back
                if not calls:
                    out['say'] = ''.join(p.get('text', '') for p in parts if 'text' in p and not p.get('thought')).strip(); break
                results = []
                for c in calls[:4]:
                    try: r = self._tool(key, c.get('name'), c.get('args') or {})
                    except Exception as e: r = f'That failed: {str(e)[:120]}'
                    used.append(f"{c.get('name')}({json.dumps(c.get('args') or {})[:80]}) -> {str(r)[:80]}"); seen.append(str(r))
                    results.append({'functionResponse': {'name': c.get('name'), 'response': {'result': r}}})
                if self._waiting: out['say'] = ''; break
                contents.append({'role': 'user', 'parts': results})
                if time.time() - start > 60: out['say'] = "That's taking a while, so I've stopped there."; break
        except urllib.error.HTTPError as e:
            out['say'] = ("That key isn't working. Check the Gemini key in settings." if e.code in (401, 403) else
                          "I've hit Google's free limit for now, try again in a bit." if e.code == 429 else
                          "Google's servers are busy right now, try me again in a sec.")
        except Exception:
            out['say'] = "Google's servers are busy right now, try me again in a sec."
        if not out['say'] and not self._waiting and not followup and used:
            try:
                contents.append({'role': 'user', 'parts': [{'text': 'Now tell the user the answer / what you did, in one or two short spoken sentences. Use only what the tools returned.'}]})
                resp = self._gemini(key, {'system_instruction': {'parts': [{'text': system}]}, 'contents': contents,
                                          'generationConfig': {'temperature': 0.5, 'maxOutputTokens': 200, 'thinkingConfig': {'thinkingLevel': 'minimal'}}})
                out['say'] = ''.join(p.get('text', '') for p in resp['candidates'][0].get('content', {}).get('parts', []) if 'text' in p and not p.get('thought')).strip()
            except Exception: out['say'] = 'Done.'
        bad = self._unbacked_numbers(out['say'], ' '.join(seen))
        if bad and not self._waiting:
            try:
                contents.append({'role': 'model', 'parts': [{'text': out['say']}]})
                contents.append({'role': 'user', 'parts': [{'text': f"CHECK: these numbers are NOT in any tool result: {', '.join(bad)}. "
                                 "You made them up. Rewrite your answer using only numbers that appear in the tool results; if the page "
                                 "didn't show it, say you couldn't see that number. One or two short spoken sentences."}]})
                resp = self._gemini(key, {'system_instruction': {'parts': [{'text': system}]}, 'contents': contents,
                                          'generationConfig': {'temperature': 0.2, 'maxOutputTokens': 200, 'thinkingConfig': {'thinkingLevel': 'minimal'}}})
                fixed = ''.join(p.get('text', '') for p in resp['candidates'][0].get('content', {}).get('parts', []) if 'text' in p and not p.get('thought')).strip()
                if fixed and not self._unbacked_numbers(fixed, ' '.join(seen)): out['say'] = fixed
                else: out['say'] = "I couldn't see that number on the page, sorry."
                self.log(f'  fact-check: removed made-up numbers {bad}')
            except Exception: out['say'] = "I couldn't see that number on the page, sorry."
        out['say'] = re.sub(r'[*_#`]', '', out['say'])
        if out['say'] or not followup:
            did = ('[already done, do not repeat: ' + '; '.join(u.split(' -> ')[0] for u in used) + '] ') if used else ''
            self.history = (hist + [{'role': 'user', 'parts': [{'text': msg}]}, {'role': 'model', 'parts': [{'text': did + (out['say'] or '(done)')}]}])[-6:]
            self._hist_t = time.time()
        for u in used: self.log('  tool: ' + u)
        self.log(f"brain: {out['say']!r}")
        self.isl.brain_done.emit(json.dumps(out))

    def run_actions(self, actions):
        """Run the brain's chosen actions through Nova's normal commands (never back into the brain)."""
        for a in (actions or [])[:4]:
            if isinstance(a, str) and a.strip(): self._handle(a, allow_brain=False)

    # ------------------------------------------------------------ apps & web
    def _load_start_apps(self):
        try:
            out = subprocess.run(['powershell', '-NoProfile', '-Command', 'Get-StartApps | ConvertTo-Json -Compress'],
                                 capture_output=True, text=True, creationflags=0x08000000, timeout=20).stdout
            self._start_apps = {a['Name'].lower(): a['AppID'] for a in json.loads(out)}
        except Exception: self._start_apps = {}

    # ------------------------------------------------------------ closing apps ("I'm gaming, close unnecessary stuff")
    # background helpers that hold no unsaved work; (exe, friendly name, only-if-no-window)
    BLOAT = [('msedge.exe', 'Edge (background)', True), ('EpicWebHelper.exe', "Epic's web helper", True),
             ('EpicGamesLauncher.exe', 'Epic Games Launcher', False), ('GameBar.exe', 'Xbox Game Bar', False),
             ('XboxGameBarWidgets.exe', 'Game Bar widgets', False), ('SpotifyXboxGamebarWebView.exe', 'Spotify Game Bar widget', False),
             ('EdgeGameAssist.exe', 'Edge Game Assist', False), ('RadeonSoftware.exe', 'Radeon Software window', False),
             ('ArmouryCrate.exe', 'Armoury Crate', False), ('RazerAppEngine.exe', 'Razer Synapse', False),
             ('Widgets.exe', 'Windows Widgets', False), ('msedgewebview2.exe', None, None)]       # webview2: never (Discord/Claude use it)

    def _procs(self):
        """{exe name: [(pid, MB)]} for everything running."""
        import csv, io
        out = subprocess.run(['tasklist', '/FO', 'CSV', '/NH'], capture_output=True, text=True, creationflags=0x08000000).stdout
        procs = {}
        for row in csv.reader(io.StringIO(out)):
            if len(row) >= 5:
                try: mb = int(re.sub(r'\D', '', row[4])) // 1024
                except ValueError: mb = 0
                procs.setdefault(row[0], []).append((int(row[1]), mb))
        return procs

    def _window_pids(self):
        pids = set()
        @ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)
        def cb(h, l):
            if u32.IsWindowVisible(h) and u32.GetWindowTextLengthW(h) > 0:
                p = wt.DWORD(); u32.GetWindowThreadProcessId(h, ctypes.byref(p)); pids.add(p.value)
            return True
        u32.EnumWindows(cb, 0); return pids

    # apps with windows you use: closed politely (like clicking X) so they save; listed FIRST on the confirm card
    MAIN_APPS = [(['claude.exe'], 'Claude'), (['zen.exe'], 'Zen')]
    RIOT = (['RiotClientServices.exe', 'Riot Client.exe', 'RiotClientUx.exe', 'RiotClientUxRender.exe', 'RiotClientCrashHandler.exe'], 'Riot Client')

    def free_up(self, m, t):
        procs, win = self._procs(), self._window_pids()
        low = {k.lower(): k for k in procs}
        def have(exes): return [low[e.lower()] for e in exes if e.lower() in low]
        def size(exes): return sum(mb for e in exes for _, mb in procs[e])
        found = []                                                   # (exes, name, MB, polite)
        for exes, name in self.MAIN_APPS:
            ex = have(exes)
            if ex: found.append((ex, name, size(ex), True))
        if not have(['VALORANT-Win64-Shipping.exe', 'VALORANT.exe']):    # Riot Client: only when Valorant isn't running
            ex = have(self.RIOT[0])
            if ex: found.append((ex, self.RIOT[1], size(ex), False))
        for exe, name, only_bg in self.BLOAT:
            if not name or exe.lower() not in low: continue
            e = low[exe.lower()]
            if only_bg and any(pid in win for pid, _ in procs[e]): continue       # you've got a window open in it: leave it
            found.append(([e], name, size([e]), False))
        if not found: return "You're already lean, nothing unnecessary is running."
        total = sum(f[2] for f in found)
        names = ', '.join(f[1] for f in found)
        mains = [f[1] for f in found if f[3]]
        def go(): threading.Thread(target=close_all, daemon=True).start()     # never freeze the island while apps close
        def close_all():
            for exes, name, _, polite in found:
                for exe in exes:
                    if polite: subprocess.run(['taskkill', '/IM', exe], capture_output=True, creationflags=0x08000000)       # like clicking X
                    else: subprocess.run(['taskkill', '/F', '/T', '/IM', exe], capture_output=True, creationflags=0x08000000)
            time.sleep(6)                                            # Claude only hides to the tray on X: make sure it's closed
            if any(f[1] == 'Claude' for f in found):
                subprocess.run(['taskkill', '/F', '/T', '/IM', 'claude.exe'], capture_output=True, creationflags=0x08000000)
        size_s = f'{total / 1024:.1f} GB' if total >= 1024 else f'{total} MB'
        rest = len(found) - len(mains)
        title = (f"Close {' and '.join(mains)}" + (f' + {rest} more?' if rest else '?')) if mains else f'Close {len(found)} background apps?'
        self.isl.ask_confirm(title, f'{names} · frees ~{size_s}', 'Close', go,
                             f'Closed them, freed about {size_s}. Good luck out there.')
        return ''

    # games and the launchers that come with them ("I'm done gaming" closes both)
    GAME_SET = {'valorant': (['VALORANT-Win64-Shipping.exe', 'VALORANT.exe'], ['Riot Client.exe', 'RiotClientServices.exe', 'RiotClientCrashHandler.exe'], 'the Riot Client'),
                'rocket league': (['RocketLeague.exe'], ['EpicGamesLauncher.exe', 'EpicWebHelper.exe'], 'Epic'),
                'roblox': (['RobloxPlayerBeta.exe'], [], ''),
                'fortnite': (['FortniteClient-Win64-Shipping.exe', 'FortniteLauncher.exe'], ['EpicGamesLauncher.exe', 'EpicWebHelper.exe'], 'Epic'),
                'rainbow six': (['RainbowSix.exe', 'RainbowSix_BE.exe'], ['upc.exe', 'UbisoftConnect.exe'], 'Ubisoft Connect'),
                'league': (['League of Legends.exe', 'LeagueClient.exe', 'LeagueClientUx.exe'], ['Riot Client.exe', 'RiotClientServices.exe'], 'the Riot Client')}

    def _close_games(self, names, launchers_alone=False):
        """Close the games (and their launchers). launchers_alone: also close a launcher that's open with no game,
        e.g. you opened the Riot Client and changed your mind. (Riot Vanguard, the anti-cheat, is never touched.)"""
        procs = {k.lower(): k for k in self._procs()}
        closing, said = [], []
        for n in names:
            games, launchers, lname = self.GAME_SET[n]
            g = [procs[e.lower()] for e in games if e.lower() in procs]
            if not g:
                l = [procs[e.lower()] for e in launchers if e.lower() in procs]
                if launchers_alone and l: closing += l; said.append(lname or 'the launcher')
                continue
            closing += g + [procs[e.lower()] for e in launchers if e.lower() in procs]
            said.append(n.title() if n != 'valorant' else 'VALORANT')
            if lname and any(e.lower() in procs for e in launchers): said.append(lname)
        if not closing: return None
        def run():
            for e in closing: subprocess.run(['taskkill', '/T', '/IM', e], capture_output=True, creationflags=0x08000000)   # ask nicely
            time.sleep(6)
            for e in closing: subprocess.run(['taskkill', '/F', '/T', '/IM', e], capture_output=True, creationflags=0x08000000)  # then make sure
        threading.Thread(target=run, daemon=True).start()
        return 'Closing ' + ' and '.join(dict.fromkeys(said)) + '. GG.'

    def done_gaming(self, m, t):
        named = [n for n in self.GAME_SET if n in t]
        r = self._close_games(named or list(self.GAME_SET), launchers_alone=True)
        return r or "No game or launcher is running right now."

    def close_app(self, m, t):
        want = m.group('app').strip().lower()
        if re.fullmatch(r'(it|this|that|the timer|timer|stopwatch|everything|all)', want): return None
        game = next((n for n in self.GAME_SET if n in want or want in n.split()), None)
        if game: return self._close_games([game]) or f"{game.title()} isn't running."
        procs = self._procs()
        hits = [exe for exe in procs if want.replace(' ', '') in exe.lower().replace(' ', '')]
        if not hits:
            best = difflib.get_close_matches(want.replace(' ', ''), [e.lower()[:-4] for e in procs], n=1, cutoff=0.75)
            hits = [e for e in procs if best and e.lower()[:-4] == best[0]]
        if not hits: return f"I can't see {want} running."
        if any(re.search(r'claude|explorer|dwm|python', e, re.I) for e in hits): return f"I won't close {want}, it'd break things."
        win = self._window_pids()
        @ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)
        def cb(h, l):          # ask its windows to close normally (like clicking X), so nothing unsaved is lost
            p = wt.DWORD(); u32.GetWindowThreadProcessId(h, ctypes.byref(p))
            if any(p.value == pid for e in hits for pid, _ in procs[e]) and u32.IsWindowVisible(h): u32.PostMessageW(h, 0x0010, 0, 0)
            return True
        u32.EnumWindows(cb, 0)
        if not any(pid in win for e in hits for pid, _ in procs[e]):      # background-only: no window to close, so end it
            for e in hits: subprocess.run(['taskkill', '/T', '/IM', e], capture_output=True, creationflags=0x08000000)
        return f"Closing {hits[0][:-4]}."

    def open_thing(self, m, t):
        what = m.group(2).strip()
        what = re.sub(r'^(up |the |my )', '', what).strip()
        for site, url in SITES.items():
            if what == site or what.startswith(site): open_url(url); return f'Opening {site}.'
        if what.startswith('http') or re.match(r'^[\w-]+\.(com|gg|tv|net|org|io)\b', what):
            open_url(what if what.startswith('http') else 'https://' + what); return f'Opening {what}.'
        apps = {a['name'].lower(): a for a in self.isl_apps()}
        hit = difflib.get_close_matches(what, list(apps), n=1, cutoff=0.6) or [k for k in apps if what in k or k in what]
        if hit:
            a = apps[hit[0]]; self.isl.launch(a); return f"Opening {a['name']}."
        sa = self._start_apps or {}
        hit = difflib.get_close_matches(what, list(sa), n=1, cutoff=0.6) or [k for k in sa if k.startswith(what)]
        if hit:
            subprocess.Popen(['explorer.exe', f'shell:AppsFolder\\{sa[hit[0]]}']); return f'Opening {hit[0].title()}.'
        return f"I couldn't find {what}."

    def isl_apps(self):
        return self.env['CFG'].get('apps', [])

    def youtube_search(self, m, t):
        q = next(g for g in m.groups()[1:] if g) if any(m.groups()[1:]) else ''
        open_url('https://www.youtube.com/results?' + urllib.parse.urlencode({'search_query': q})); return f'Searching YouTube for {q}.'

    @staticmethod
    def _speakable(title):
        name = re.split(r' [-|–—] ', title)[0]                                   # drop ' - JB Hi-Fi' / ' - YouTube'
        site = (re.split(r' [-|–—] ', title) + [''])[1] if ' - ' in title else ''
        short = ' '.join((re.sub(r'\s+\S*\d\S*', '', name).strip() or name).split()[:5])   # skip model numbers, max 5 words
        return short + (f' on {site}' if site and len(site) < 20 else '')

    def switch_tab(self, m, t):
        import nova_agent as ag
        q = (m.group('q') or m.group('q2') or t) if m else t
        ranked = ag.rank_tabs(q)
        active = ag.active_tab_title()
        if re.search(r'\b(other|another|different|next)\b', t):           # "the other monitor tab": not the one I'm on
            ranked = [r for r in ranked if r[1] != active] or ranked
        elif len(ranked) > 1 and ranked[0][1] == active: ranked = ranked[1:] + ranked[:1]   # already on it: they mean another
        if not ranked: return f"I can't see a {' '.join(ag._spoken_words(q)) or 'matching'} tab open in Zen."
        top = [r for r in ranked if r[0] >= ranked[0][0] - 0.01]
        if len(top) > 1 and not re.search(r'\b(other|another|different|next)\b', t):     # a tie: ask, don't guess
            names = ', or '.join(' '.join(self._speakable(r[1]).split(' on ')[0].split()[:3]) for r in top[:3])   # short: it's spoken
            n = {2: 'Two', 3: 'Three'}.get(len(top[:3]), str(len(top)))
            return f"{n} of those: {names}. Which one?"
        hit = ranked[0]; ag.select_tab(hit[3]); focus_zen(0.1)
        return f"Switched to {self._speakable(hit[1])}."

    def close_tab(self, m, t):
        """'close this tab' / 'close the fridge tab'. Only ever closes ONE Zen tab (Ctrl+W; Ctrl+Shift+T brings it back)."""
        import nova_agent as ag
        q = m.group('q') or ''
        if q and not re.fullmatch(r'(this|that|current|the current|the|my)( one)?', q.strip()):
            hit = ag.find_tab(q)
            if not hit: return f"I can't see a {q} tab to close."
            ag.select_tab(hit[2]); time.sleep(0.4)
        title = ag.active_tab_title()
        if not title: return "Zen isn't open."
        focus_zen(0); time.sleep(0.6)
        if 'Zen Browser' not in ag.foreground_title(): return "I couldn't bring Zen to the front, so I didn't close anything."
        keys(0x11, 0x57)                                                      # Ctrl+W (only once Zen is definitely in front)
        return f"Closed {self._speakable(title)}."

    def store_search(self, m, t):
        store = next(k for k in STORES if re.search(k, t)); q = (m.group('q1') or m.group('q2') or '').strip(' .,')
        q = re.sub(r'^(up |the |this |that |a )+', '', q)
        name, url = STORES[store]; open_url(url + urllib.parse.quote_plus(q)); return f'Searching {name} for {q}.'

    def google(self, m, t):
        q = m.group(4); open_url('https://www.google.com/search?' + urllib.parse.urlencode({'q': q})); return f'Searching for {q}.'

    # ------------------------------------------------------------ media & sound
    def play_pause(self, m, t): self.isl.w.submit(self.isl.w.media_cmd('toggle')); return 'Done.'
    def next_song(self, m, t): self.isl.w.submit(self.isl.w.media_cmd('next')); return 'Skipping.'
    def prev_song(self, m, t): self.isl.w.submit(self.isl.w.media_cmd('prev')); return 'Going back.'

    def volume(self, m, t):
        self.env['get_volume'](); ep = self.env['_VOL']['ep']; cur = ep.GetMasterVolumeLevelScalar()
        n = re.search(r'(\d+)', t)
        if re.search(r'\bunmute\b', t): ep.SetMute(False, None); return 'Sound on.'
        if re.search(r'\bmute\b', t): ep.SetMute(True, None); return 'Muted.'
        if n: ep.SetMasterVolumeLevelScalar(max(0, min(100, int(n.group(1)))) / 100, None); return f'Volume {n.group(1)}.'
        if re.search(r'\b(up|louder|raise|increase)\b', t): ep.SetMasterVolumeLevelScalar(min(1, cur + 0.1), None); return 'Louder.'
        if re.search(r'\b(down|quieter|lower|decrease)\b', t): ep.SetMasterVolumeLevelScalar(max(0, cur - 0.1), None); return 'Quieter.'
        return f'Volume is at {round(cur * 100)}.'

    def mic(self, m, t):
        ep = self.env['mic_endpoint'](); mute = not re.search(r'\bun ?mute\b', t); ep.SetMute(mute, None)
        if hasattr(self.isl, '_update_mic_btn'): self.isl._update_mic_btn()
        return 'Mic muted.' if mute else 'Mic is on.'

    # ------------------------------------------------------------ time
    def timer(self, m, t):
        total = 0
        for qty, unit in re.findall(r'(\d+(?:\.\d+)?|\w+) (hour|minute|min|second|sec)s?', t):
            v = num(qty)
            if v is None: continue
            total += v * (3600 if unit.startswith('h') else 60 if unit.startswith('m') else 1)
        if not total: return 'How long should the timer be?'
        self.isl.start_timer(int(total))
        mins, secs = divmod(int(total), 60)
        return f"Timer set for {mins} minute{'s' if mins != 1 else ''}" + (f' {secs} seconds.' if secs else '.') if mins else f'Timer set for {secs} seconds.'
    def stopwatch(self, m, t):
        if not self.isl.sw_start: self.isl.toggle_stopwatch()
        return 'Stopwatch started.'
    def stop_timer(self, m, t): self.isl.stop_timers(); return 'Stopped.'
    def time_now(self, m, t): return 'It\'s ' + time.strftime('%I:%M %p').lstrip('0') + '.'
    def date_now(self, m, t): return 'It\'s ' + time.strftime('%A, %d %B') + '.'
    def weather(self, m, t):
        w = self.isl.h_wx.text()
        return f'Right now: {re.sub(r"[^\w°↑↓ .-]", "", w).replace("↑", "high ").replace("↓", "low ").strip()}.' if w and 'unavailable' not in w else "I can't get the weather right now."

    # ------------------------------------------------------------ screen text
    def grab_text(self, m, t): self.isl.start_snip(); return 'Drag around the text.'

    # ------------------------------------------------------------ wallpapers (by colour)
    def _index_walls(self):
        WORKSHOP_DIRS = self.env['WORKSHOP_DIRS']
        from PySide6.QtGui import QImageReader
        from PySide6.QtCore import QSize
        idx = []
        for d in WORKSHOP_DIRS:
            if not os.path.isdir(d): continue
            for sub in os.listdir(d):
                pj = os.path.join(d, sub, 'project.json')
                try: meta = json.load(open(pj, encoding='utf-8-sig'))
                except Exception: continue
                r = QImageReader(os.path.join(d, sub, meta.get('preview', ''))); r.setScaledSize(QSize(24, 14)); img = r.read()
                if img.isNull(): continue
                hues = {}; lum = 0; sat = 0; n = 0
                for y in range(img.height()):
                    for x in range(img.width()):
                        c = img.pixelColor(x, y); h, l, s = colorsys.rgb_to_hls(c.redF(), c.greenF(), c.blueF())
                        lum += l; sat += s; n += 1
                        if s > 0.25 and 0.12 < l < 0.9: hues[int(h * 360) // 15 * 15] = hues.get(int(h * 360) // 15 * 15, 0) + 1
                idx.append({'title': meta.get('title', sub), 'pj': pj, 'lum': lum / n, 'sat': sat / n, 'hues': {k: v / n for k, v in hues.items()},
                            'tags': [x.lower() for x in meta.get('tags', [])]})
        self._wall_index = idx; return idx

    def wallpaper(self, m, t):
        idx = self._wall_index or self._index_walls()
        if not idx: return "I couldn't find any Wallpaper Engine wallpapers."
        want = [c for c in COLOURS if re.search(r'\b' + c + r'\b', t)]
        def score(w):
            s = random.uniform(0, 0.05)
            for c in want:
                if c in ('black', 'dark'): s += (1 - w['lum']) * 1.4
                elif c in ('white', 'light'): s += w['lum'] * 1.4
                else:
                    target = COLOURS[c]
                    s += sum(v for h, v in w['hues'].items() if min(abs(h - target), 360 - abs(h - target)) <= 22) * 3
                if c in w['tags'] or c in w['title'].lower(): s += 0.5
            if re.search(r'\b(slick|clean|minimal|simple)\b', t): s += (1 - w['sat']) * 0.3
            return s
        pick = max(idx, key=score) if want else random.choice(idx)
        self.isl.set_wall(pick['pj'], pick['title'])
        return f"Switched to {pick['title']}."

    # ------------------------------------------------------------ themes
    def island_theme(self, m, t):
        THEMES = self.env['THEMES']
        names = {k.lower(): k for k in THEMES}
        hit = next((names[n] for n in names if n in t), None)
        if not hit: return 'Which theme? ' + ', '.join(THEMES) + '.'
        self.isl.set_theme(hit); return f'Island theme is now {hit}.'

    def zen_theme(self, m, t):
        hit = next((z for z in ZEN_THEMES if re.search(r'\b' + z + r'\b', t)), None)
        if not hit: return 'Which Zen theme? ' + ', '.join(ZEN_THEMES) + '.'
        threading.Thread(target=self._apply_zen_theme, args=(hit,), daemon=True).start()
        return f'Switching Zen to {hit}. It will reopen in a few seconds.'

    def _apply_zen_theme(self, name):
        """Close Zen gently (keeps your tabs), set the theme pref, reopen."""
        @ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)
        def cb(h, l):
            cls = ctypes.create_unicode_buffer(64); u32.GetClassNameW(h, cls, 64)
            if cls.value == 'MozillaWindowClass' and u32.IsWindowVisible(h): u32.PostMessageW(h, 0x0010, 0, 0)
            return True
        u32.EnumWindows(cb, 0)
        for _ in range(40):
            if 'zen.exe' not in subprocess.run(['tasklist', '/FI', 'IMAGENAME eq zen.exe', '/NH'], capture_output=True, text=True, creationflags=0x08000000).stdout: break
            time.sleep(0.5)
        prefs = os.path.join(ZEN_PROFILE, 'prefs.js')
        s = open(prefs, encoding='utf-8').read()
        line = f'user_pref("zen.claude.theme", "{name}");'
        s = re.sub(r'user_pref\("zen\.claude\.theme", "[^"]*"\);', line, s) if 'zen.claude.theme' in s else s + '\n' + line + '\n'
        open(prefs, 'w', encoding='utf-8').write(s)
        time.sleep(1.5); subprocess.Popen([ZEN_EXE])

    # ------------------------------------------------------------ discord (always confirmed first)
    def _clean_name(self, s):
        return re.sub(r'\b(on discord|in discord|discord|please|now|a call with|with)\b', '', s).strip(' .,!?')

    def _discord_send(self, who, text=None, call=False):
        """After you confirmed: open the DM straight from Discord's DM list (no searching), type + send (or call),
        then put you back where you were. Falls back to Discord's search, filtered to PEOPLE ('@name')."""
        import nova_agent as ag
        from PySide6.QtWidgets import QApplication
        prev = u32.GetForegroundWindow()
        prev_chat = None                                      # the chat Discord had open, to switch back to afterwards
        try:
            h = ag._app_hwnd('discord'); tb = ctypes.create_unicode_buffer(256); u32.GetWindowTextW(h, tb, 256)
            t = tb.value.rsplit(' - Discord', 1)[0].strip() if tb.value.endswith(' - Discord') else ''
            if t and not t.startswith('#') and '|' not in t and t.lower() != 'friends': prev_chat = t
        except Exception: pass
        if not self.isl.open_msg_app(): self.isl.announce.emit('Open Discord first, then ask me again.'); return
        def paste(s):
            def do(): self.isl._self_clip_n += 1; QApplication.clipboard().setText(s)
            self.on_gui(do); time.sleep(0.15); keys(0x11, 0x56)
        def job():
            try:
                time.sleep(0.9)
                name = ag.discord_open_dm(who)
                if not name:                                       # not in the DM list: search people only
                    keys(0x11, 0x4B); time.sleep(0.5); paste('@' + who); time.sleep(1.0); keys(0x0D)
                time.sleep(1.1)
                if call: keys(0x11, 0xDE); return                  # Ctrl+' starts a call
                if 'Discord' not in ag.foreground_title(): self.isl.announce.emit("Discord didn't come to the front, so I didn't send it."); return
                ag.discord_focus_box(); time.sleep(0.25); paste(text); time.sleep(0.35); keys(0x0D)
                time.sleep(0.6)
                if prev_chat and ag._squash(prev_chat) != ag._squash(name or who):
                    try: ag.discord_open_dm(prev_chat)              # Discord back on the chat you had open
                    except Exception: pass
                if prev:                                           # back to what you were doing
                    u32.keybd_event(0x12, 0, 0, 0); u32.keybd_event(0x12, 0, 2, 0); u32.SetForegroundWindow(prev)
            except Exception as e: self.isl.announce.emit(f"Discord didn't cooperate: {str(e)[:60]}")
        threading.Thread(target=job, daemon=True).start()

    def discord_call(self, m, t):
        who = self._clean_name(m.group(2))
        if not who: return 'Who should I call?'
        self.isl.ask_confirm(f'Call {who.title()} on Discord?', 'Say yes or no', 'Call',
                             lambda: self._discord_send(who, call=True), f'Calling {who}.')
        return ''      # Nova asks the question itself (confirm card)

    def discord_message(self, m, t):
        who = self._clean_name(m.group('who')); text = m.group('msg').strip(' .')
        if not who or not text: return 'Who should I message, and what should it say?'
        self.isl.ask_confirm(f'Send to {who.title()}?', f'“{text[:60]}”', 'Send',
                             lambda: self._discord_send(who, text), f'Sent to {who}.')
        return ''

    # ------------------------------------------------------------ "how's my channel going?" (public stats)
    UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126 Safari/537.36',
          'Accept-Language': 'en-US,en;q=0.9'}

    def _get(self, url):
        req = urllib.request.Request(url, headers=self.UA)
        return urllib.request.urlopen(req, timeout=15).read().decode('utf-8', 'replace')

    def _youtube_stats(self, handle):
        html = self._get(f'https://www.youtube.com/{handle}/videos')
        subs = re.search(r'"subscriberCountText":\{"accessibility":\{"accessibilityData":\{"label":"([^"]+)"', html) or \
               re.search(r'"subscriberCountText":\{"simpleText":"([^"]+)"', html) or re.search(r'([\d.,]+[KM]? subscribers)', html)
        vids = re.findall(r'"title":\{"runs":\[\{"text":"([^"]{3,120})"\}\][^{}]*?\},"[^"]*?"?[\s\S]{0,600}?"viewCountText":\{"simpleText":"([^"]+)"', html)[:6]
        if not vids:   # newer layout
            titles = re.findall(r'"lockupMetadataViewModel":\{"title":\{"content":"([^"]+)"', html)[:6]
            views = re.findall(r'"content":"([\d.,KM]+ views)"', html)[:6]
            vids = list(zip(titles, views))
        return {'subscribers': subs.group(1) if subs else 'unknown', 'latest_videos': [{'title': t, 'views': v} for t, v in vids]}

    def _tiktok_stats(self, handle):
        html = self._get(f'https://www.tiktok.com/{handle}')
        f = lambda k: (re.search(rf'"{k}":(\d+)', html) or [None, None])[1]
        return {'followers': f('followerCount'), 'likes': f('heartCount'), 'videos': f('videoCount')}

    def channel_stats(self, m, t):
        ch = self.env['CFG'].get('channels', {})
        want = [s for s in ('youtube', 'tiktok', 'instagram') if re.search(s.replace('tiktok', r'tik ?tok').replace('instagram', 'insta'), t)] or \
               [s for s in ('youtube', 'tiktok') if ch.get(s)]
        if 'instagram' in want and len(want) == 1:
            return "I can't read Instagram stats. Instagram hides them unless you're logged into their app. I can do YouTube and TikTok."
        missing = [s for s in want if s != 'instagram' and not ch.get(s)]
        if missing:
            return f"I don't know your {' or '.join(missing)} handle yet. Tell Claude your @ name and I'll remember it."
        def job():
            data, errors = {}, []
            for s in want:
                try:
                    if s == 'youtube': data['youtube'] = self._youtube_stats(ch['youtube'])
                    elif s == 'tiktok': data['tiktok'] = self._tiktok_stats(ch['tiktok'])
                except Exception as e: errors.append(f'{s}: {str(e)[:60]}')
            if not data:
                self.isl.announce.emit("I couldn't reach your channel pages right now, try again in a bit."); return
            q = (f"The user asked: '{t}'. Here are their PUBLIC channel stats right now: {json.dumps(data)}. "
                 + (f"Couldn't fetch: {errors}. " if errors else '') +
                 "Tell them how it's going in 2-3 short spoken sentences: highlight the best performer and something encouraging. "
                 "Don't read out every number.")
            self.isl.brain_relay.emit(q)
        threading.Thread(target=job, daemon=True).start()
        return None      # island shows "Thinking..." while we fetch + the brain summarises

    # ------------------------------------------------------------ uploads (always confirmed; you log in yourself)
    UPLOADER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'uploader.py')
    PYW = os.path.join(os.path.dirname(os.__file__), '..', 'pythonw.exe')

    @staticmethod
    def _site(t):
        return 'tiktok' if re.search(r'tik ?tok', t) else 'youtube' if 'youtube' in t else 'instagram' if 'insta' in t else None

    def social_login(self, m, t):
        site = self._site(t)
        open_url({'tiktok': 'https://www.tiktok.com/login', 'youtube': 'https://studio.youtube.com',
                  'instagram': 'https://www.instagram.com/accounts/login/'}[site])
        return f'Opened {site.title()} in Zen. Log in there and I can post for you.'

    def _has_audio(self, path):
        try:
            out = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'stream=codec_type', '-of', 'csv=p=0', path],
                                 capture_output=True, text=True, creationflags=0x08000000, timeout=10).stdout
            return 'audio' in out
        except Exception: return True

    CLIP_DIRS = ('\\medal\\', '\\obs\\', 'replay', '\\captures\\', '\\clips\\', '\\appdata\\', '\\temp\\', '\\cache', '\\node_modules\\', '\\$recycle.bin\\')
    def newest_videos(self, n=12, clips=False):
        """Newest .mp4 / .mov files anywhere on your PC, newest first, from Windows' search index (instant, every drive it
        indexes). Game clips (Medal, OBS, Xbox captures) and app caches are skipped unless clips=True. [] if the index is off."""
        try:
            import comtypes, comtypes.client
            comtypes.CoInitialize()
            cn = comtypes.client.CreateObject('ADODB.Connection', dynamic=True)
            cn.Open("Provider=Search.CollatorDSO;Extended Properties='Application=Windows';")
            rs = comtypes.client.CreateObject('ADODB.Recordset', dynamic=True)
            rs.Open(f"SELECT TOP {n * 4} System.ItemPathDisplay FROM SystemIndex WHERE (System.FileExtension = '.mp4' OR "
                    "System.FileExtension = '.mov') AND System.Size > 300000 ORDER BY System.DateModified DESC", cn)
            out = []
            while not rs.EOF and len(out) < n:
                p = rs.Fields.Item(0).Value; rs.MoveNext()
                if p and os.path.exists(p) and (clips or not any(c in p.lower() for c in self.CLIP_DIRS)): out.append(p)
            rs.Close(); cn.Close()
        except Exception: out = []
        extra = self._folder_videos()                                  # places Windows doesn't index (Claude sessions, your extra folders)
        allv = {os.path.normcase(p): p for p in out + extra}
        def mt(p):
            try: return os.path.getmtime(p)
            except OSError: return 0
        return sorted(allv.values(), key=mt, reverse=True)[:n]

    def _folder_videos(self):
        """Videos in folders Windows search skips: the folders your Claude sessions work in (AppData\\Local\\Claude-Data)
        plus any "video_dirs" in config. Walked at most every 30 s, node_modules / .git / caches skipped."""
        now = time.time(); c = getattr(self, '_fv_cache', None)
        if c and now - c[0] < 30: return c[1]
        import glob
        roots = [os.path.expandvars(d) for d in self.env['CFG'].get('video_dirs', [])]
        roots += glob.glob(os.path.expandvars(r'%LOCALAPPDATA%\Claude-Data\*\scratch-workspaces'))
        skip = {'node_modules', '.git', '__pycache__', '.cache', 'cache', 'public', 'remotion', '.venv', 'venv'}
        found = []
        for r in roots:
            base = r.rstrip('\\').count(os.sep)
            for root, dirs, files in os.walk(r):
                if root.count(os.sep) - base >= 7: dirs[:] = []
                dirs[:] = [d for d in dirs if d.lower() not in skip and not d.startswith('.')]
                for f in files:
                    if f.lower().endswith(('.mp4', '.mov')):
                        p = os.path.join(root, f)
                        try:
                            if os.path.getsize(p) > 300000 and now - os.path.getmtime(p) < 30 * 86400: found.append(p)
                        except OSError: pass
        self._fv_cache = (now, found); return found

    def _can_auto_caption(self, video):
        m = re.search(r'day\s*(\d+)', os.path.basename(video), re.I); studio = (self.env['CFG'].get('watch_dirs') or [''])[0]
        return bool(m and studio and any(os.path.exists(os.path.join(studio, *sub, f'interview-{m.group(1)}', 'shotlist.md')) for sub in ((), ('series',))))

    def postable_videos(self, limit=60):
        """Every finished video in your stories folder ("videos_dir", all series) plus new videos with sound from anywhere
        else (Claude sessions, Videos, Downloads...), newest first. Sound checks are cached and run side by side."""
        found = {}
        vd = self.env['CFG'].get('videos_dir', '')
        if vd and os.path.isdir(vd):
            for root, dirs, files in os.walk(vd):
                dirs[:] = [d for d in dirs if d.lower() not in ('node_modules', '.git')]
                for f in files:
                    if f.lower().endswith(('.mp4', '.mov')): found[os.path.normcase(os.path.join(root, f))] = os.path.join(root, f)
        others = [p for p in self.newest_videos(20) if os.path.normcase(p) not in found]
        cache = getattr(self, '_audio_cache', {})
        def audio(p):
            try: key = (p, os.path.getmtime(p))
            except OSError: return False
            if key not in cache: cache[key] = self._has_audio(p)
            return cache[key]
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(8) as ex: ok = list(ex.map(audio, others))
        self._audio_cache = cache
        for p, a in zip(others, ok):
            if a: found[os.path.normcase(p)] = p
        def mt(p):
            try: return os.path.getmtime(p)
            except OSError: return 0
        return sorted(found.values(), key=mt, reverse=True)[:limit]

    def _csv_caption(self, video):
        """A captions.csv next to the video (columns: file, [title,] caption) -> its caption saved as a small text file."""
        import csv, tempfile
        f = os.path.join(os.path.dirname(video), 'captions.csv')
        if not os.path.exists(f): return None
        try:
            for row in csv.DictReader(open(f, encoding='utf-8-sig', newline='')):
                low = {k.strip().lower(): (v or '').strip() for k, v in row.items() if k}
                if os.path.basename(low.get('file', '')).lower() == os.path.basename(video).lower() and low.get('caption'):
                    out = os.path.join(tempfile.gettempdir(), 'holo_caption_' + os.path.splitext(os.path.basename(video))[0] + '.txt')
                    open(out, 'w', encoding='utf-8').write(low['caption']); return out
        except Exception: pass
        return None

    def latest_video(self):
        """Newest finished video WITH sound, anywhere on your PC (Windows search), else Videos / Desktop / Downloads."""
        for p in self.newest_videos(12):
            if self._has_audio(p): return p
        try:   # the REAL Downloads folder (yours is on D:, not the default C: one)
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders') as k:
                dl = os.path.expandvars(winreg.QueryValueEx(k, '{374DE290-123F-4565-9164-39C4925E467B}')[0])
        except OSError: dl = os.path.expandvars(r'%USERPROFILE%\Downloads')
        roots = self.env['CFG'].get('watch_dirs', []) + [os.path.expandvars(p) for p in
                 (r'%USERPROFILE%\Videos', r'%USERPROFILE%\Desktop')] + [dl]
        cands = []
        for r in roots:
            for root, dirs, files in os.walk(r):
                dirs[:] = [d for d in dirs if d not in ('node_modules', '.git')]
                for f in files:
                    if f.lower().endswith(('.mp4', '.mov')):
                        p = os.path.join(root, f)
                        try: cands.append((os.path.getmtime(p), p))
                        except OSError: pass
        for _, p in sorted(cands, reverse=True)[:12]:
            if self._has_audio(p): return p
        return None

    UPLOAD_LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'upload_log.txt')

    def _ulog(self, msg):
        try:
            with open(self.UPLOAD_LOG, 'a', encoding='utf-8') as f: f.write(time.strftime('%Y-%m-%d %H:%M:%S  ') + msg + '\n')
        except Exception: pass

    def auto_caption(self, video):
        """No caption next to the video? Write one from the What If episode's shot list (what actually happens in it),
        in the same style as your earlier captions, ending with the question / call to action the episode ends on."""
        name = os.path.basename(video)
        mday = re.search(r'day\s*(\d+)', name, re.I)
        if not mday: return None
        day = int(mday.group(1)); studio = (self.env['CFG'].get('watch_dirs') or [''])[0]
        shot = next((f for f in (os.path.join(studio, f'interview-{day}', 'shotlist.md'),
                                 os.path.join(studio, 'series', f'interview-{day}', 'shotlist.md')) if os.path.exists(f)), None)
        if not shot: return None
        words = [row.split('|')[-2].strip() for row in open(shot, encoding='utf-8').read().splitlines() if row.startswith('| ') and row.split('|')[1].strip().isdigit()]
        script = ' '.join(w for w in words if w)
        prev = []
        for f in sorted(os.listdir(os.path.dirname(video)), reverse=True):
            if f.endswith('.caption.txt') and len(prev) < 2:
                try: prev.append(open(os.path.join(os.path.dirname(video), f), encoding='utf-8').read().strip())
                except Exception: pass
        cap = None
        try:   # Claude writes it (hooks off, so the island doesn't show "Claude is working" for this)
            prompt = ('Write a TikTok/Instagram/YouTube Shorts caption for this episode of an animated series. '
                      f'Match the style of these earlier captions exactly (3 lines: hook line with the vote + a funny twist and emoji, '
                      f'a line asking viewers to comment what happens next based on how the episode ends, then the same hashtags):\n\n'
                      + '\n---\n'.join(prev) + f'\n\nThis is Day {day}. Episode script: {script}\n\nReply with ONLY the caption.')
            r = subprocess.run(['cmd', '/c', 'claude', '-p', '--settings', '{"disableAllHooks": true}'], input=prompt,
                               capture_output=True, text=True, encoding='utf-8', timeout=150, creationflags=0x08000000)
            out = (r.stdout or '').strip()
            if out and '#' in out and len(out) < 600: cap = out
            else: self._ulog(f'auto caption: Claude gave nothing usable ({(r.stderr or "")[:120]})')
        except Exception as e: self._ulog(f'auto caption: Claude failed: {e}')
        if not cap:    # fallback: built straight from the script
            vote = re.search(r'you voted ([^.!?]+)', script, re.I)
            ask = ('Comment ANYTHING. Top comment, Jack does it 👇' if re.search(r'comment anything|top comment', script, re.I)
                   else 'What should Jack fix next? 👇')
            cap = (f"Day {day} and you voted {vote.group(1).strip()} ...this did NOT go how he planned 😭" if vote else f'Day {day} of the job interview story 😭') \
                  + f'\n{ask}\n#whatif #story #jobinterview #animation #fyp'
        f = os.path.splitext(video)[0] + '.caption.txt'
        open(f, 'w', encoding='utf-8').write(cap + '\n'); self._ulog(f'auto caption written: {f}')
        return f

    def social_upload(self, m, t):
        if re.search(r'\b(socials?|all|everywhere)\b', t): sites = ['tiktok', 'youtube', 'instagram']
        else: sites = [s for s, p in (('tiktok', r'tik ?tok'), ('youtube', r'youtube|yt\b'), ('instagram', r'insta')) if re.search(p, t)]
        if not sites: return 'Which one: TikTok, YouTube or Instagram?'
        picked = self.__dict__.pop('pick_video', None)            # chosen with the card's up / down buttons
        video = self.env['CFG'].get('upload_video') or picked or self.latest_video()
        if not video: return "I can't find a finished video with sound. Make sure the final video is exported first."
        cap_file = os.path.splitext(video)[0] + '.caption.txt'
        if not os.path.exists(cap_file): cap_file = os.path.join(os.path.dirname(video), 'caption.txt')
        if not os.path.exists(cap_file): cap_file = self._csv_caption(video) or cap_file
        caption = open(cap_file, encoding='utf-8').read().strip() if os.path.exists(cap_file) else ''
        names = ' and '.join({'tiktok': 'TikTok', 'youtube': 'YouTube', 'instagram': 'Instagram'}.get(s, s.title()) for s in sites)
        if not caption and not picked and self._can_auto_caption(video):   # What If episode: write one, then ask you like normal
            self._ulog(f'no caption for {video}: writing one')
            def make():
                f = self.auto_caption(video)
                ui = getattr(self.isl, 'ui', None)
                if f and ui: ui.emit(lambda: self.social_upload(m, t))
                elif ui: ui.emit(lambda: (setattr(self, 'pick_video', video), self.social_upload(m, t)))     # couldn't: show the card anyway
            threading.Thread(target=make, daemon=True).start()
            return f'{os.path.basename(video)[:40]} has no caption yet, so I\'m writing one from the episode. One sec.'
        def go():
            def job():      # one Zen session for every site; the uploader prints one result line per site, as each finishes
                ui = getattr(self.isl, 'ui', None); upd = (lambda **k: ui.emit(lambda: self.isl.upload_update(**k))) if ui else (lambda **k: None)
                upd(sites=list(sites)); results = []
                try:
                    self._ulog(f'posting {video} to {",".join(sites)}')
                    pr = subprocess.Popen([os.path.abspath(self.PYW).replace('pythonw', 'python'), self.UPLOADER, 'upload', ','.join(sites), video, cap_file],
                                          stdout=subprocess.PIPE, stderr=open(self.UPLOAD_LOG, 'a', encoding='utf-8'), text=True, encoding='utf-8', creationflags=0x08000000)
                    order = list(sites)
                    for line in pr.stdout:
                        if not line.strip().startswith('{'): continue
                        try: x = json.loads(line)
                        except Exception: continue
                        results.append(x); self._ulog('result: ' + line.strip()); site = order[len(results) - 1] if len(results) <= len(order) else None
                        if site: upd(site=site, ok=bool(x.get('ok')))
                    pr.wait(timeout=2400)
                except Exception as e: self._ulog(f'upload crashed: {e}')
                upd(finished=True)
                msgs = [x['msg'] for x in results] or ['The upload crashed before it finished.']
                self.isl.announce.emit(' '.join(msgs))
            threading.Thread(target=job, daemon=True).start()
        name = os.path.splitext(os.path.basename(video))[0]
        if not picked or not getattr(self, '_recent_videos', None):    # everything you could post, to flip through
            vids = self.postable_videos()
            self._recent_videos = vids if video in vids else [video] + vids
        vids = self._recent_videos; vi = vids.index(video) if video in vids else 0
        def flip(step):
            self.pick_video = vids[(vi + step) % len(vids)]; self.social_upload(m, t)
        body = (f'{vi + 1}/{len(vids)} · ' if len(vids) > 1 else '') + name[:34] + (f' · “{caption[:30]}”' if caption else ' · no caption')
        self.isl.ask_confirm(f'Post to {names}?', body, 'Post', go, f'Uploading to {names}. I’ll tell you when it’s live.',
                             flip=flip if len(vids) > 1 else None)
        return ''

    # ------------------------------------------------------------ "tell me when my render is done"
    def watch_render(self, m, t):
        dirs = self.env['CFG'].get('watch_dirs', [])
        if getattr(self, '_watching', False): return "I'm already watching your renders. I'll shout when they're done."
        self._watching = True
        threading.Thread(target=self._render_watch, args=(dirs,), daemon=True).start()
        return "On it. I'll tell you as soon as each video finishes rendering."

    def _render_watch(self, dirs):
        """A video counts as finished once its file stops growing for 15 s. Watches for up to 3 hours."""
        start = time.time() - 120; sizes = {}; done = set(); last_activity = time.time()
        while time.time() - last_activity < 3 * 3600:
            for d in dirs:
                for root, _, files in os.walk(d):
                    for f in files:
                        if not f.lower().endswith(('.mp4', '.mov', '.webm')): continue
                        p = os.path.join(root, f)
                        try: st = os.stat(p)
                        except OSError: continue
                        if st.st_mtime < start or p in done: continue
                        prev = sizes.get(p)
                        if prev and prev[0] == st.st_size and time.time() - st.st_mtime > 15:
                            done.add(p); last_activity = time.time()
                            name = os.path.basename(root) if f.lower().startswith(('picture', 'out', 'video')) else os.path.splitext(f)[0]
                            self.isl.announce.emit(f"Your video {name.replace('-', ' ')} just finished rendering.")
                        elif not prev or prev[0] != st.st_size: sizes[p] = (st.st_size, time.time()); last_activity = time.time()
            time.sleep(5)
        self._watching = False

    # ------------------------------------------------------------ help text for Whisper
    def vocab(self):
        THEMES = self.env['THEMES']
        names = ', '.join(a['name'] for a in self.isl_apps())
        return (f'open {names}, YouTube Shorts, wallpaper, Zen theme, island theme' +
                ', timer, stopwatch, volume, mute mic, call on Discord, message Sam saying, tell me when the render is done, '
                'Claude, What If video, rendering, upload, weather, JB Hi-Fi, Kmart, Amazon, Harvey Norman.')

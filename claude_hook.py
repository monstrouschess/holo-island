# Claude Code hook -> Holo Island (made by Claude).
# Claude Code runs this on: UserPromptSubmit (working), Notification / PermissionRequest (needs you), Stop (done).
# It only writes a tiny status file next to the island; it never blocks or changes anything Claude does.
import sys, os, json, time

STATE = sys.argv[1] if len(sys.argv) > 1 else 'done'
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'claude_status.json')
def _stdin():
    try:                                   # pythonw has no sys.stdin, so read the raw pipe (fd 0) directly
        if sys.stdin is not None: return sys.stdin.read()
        chunks = []
        while True:
            b = os.read(0, 65536)
            if not b: break
            chunks.append(b)
        return b''.join(chunks).decode('utf-8', 'replace')
    except Exception: return ''
try:
    data = json.loads(_stdin().lstrip('﻿') or '{}')
except Exception:
    data = {}
msg = str(data.get('message') or data.get('tool_name') or '')[:120]
cwd = str(data.get('cwd') or '')
try:
    tmp = OUT + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump({'state': STATE, 't': time.time(), 'session': str(data.get('session_id') or '')[:40],
                   'project': os.path.basename(cwd.rstrip('\\/')) if cwd else '', 'message': msg}, f)
    os.replace(tmp, OUT)
except Exception:
    pass
sys.exit(0)

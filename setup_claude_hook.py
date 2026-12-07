# Optional: shows Claude Code's status on the island ("Claude is working 0:40", "Claude needs you", done).
# Adds small hooks to your Claude Code settings (~/.claude/settings.json). Your existing settings and hooks are kept.
# Run again any time; it won't add duplicates. To undo, remove the entries that mention claude_hook.py.
import json, os, sys, shutil

here = os.path.dirname(os.path.abspath(__file__))
hook = os.path.join(here, 'claude_hook.py')
pythonw = os.path.join(os.path.dirname(sys.executable), 'pythonw.exe')
exe = pythonw if os.path.exists(pythonw) else sys.executable
path = os.path.join(os.path.expanduser('~'), '.claude', 'settings.json')

os.makedirs(os.path.dirname(path), exist_ok=True)
try: cfg = json.load(open(path, encoding='utf-8'))
except FileNotFoundError: cfg = {}
if os.path.exists(path): shutil.copy2(path, path + '.bak-holo')

events = {'UserPromptSubmit': 'working', 'PostToolUse': 'working', 'Notification': 'needs', 'PermissionRequest': 'needs', 'Stop': 'done'}
hooks = cfg.setdefault('hooks', {})
added = 0
for ev, state in events.items():
    groups = hooks.setdefault(ev, [])
    if any('claude_hook.py' in json.dumps(g) for g in groups): continue
    entry = {'hooks': [{'type': 'command', 'command': exe, 'args': [hook, state], 'timeout': 10}]}
    if ev == 'PostToolUse': entry['matcher'] = '*'
    groups.append(entry); added += 1
json.dump(cfg, open(path, 'w', encoding='utf-8'), indent=2)
print(f'Claude Code hooks: {added} added ({len(events) - added} were already there). Start a new Claude Code session to use them.')

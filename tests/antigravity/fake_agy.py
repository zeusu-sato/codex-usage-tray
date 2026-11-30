import os
import sys
import time
import subprocess

mode = os.environ['FAKE_AGY_MODE']
log = os.environ['FAKE_AGY_LOG']
if os.name == 'nt':
    import ctypes
    k = ctypes.windll.kernel32
    k.SetConsoleOutputCP(65001)
    k.SetConsoleCP(65001)
    handle = k.GetStdHandle(-10)
    k.SetConsoleMode(handle, 0x200)
else:
    import tty
    tty.setraw(0)

def out(value):
    os.write(1, value.encode('utf-8'))

if mode == 'exit':
    sys.exit(0)
if mode in ('child', 'ignore_keys'):
    if mode == 'child':
        child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])
        with open(log + '.pid', 'w') as f:
            f.write(str(child.pid))
    else:
        with open(log + '.pid', 'w') as f:
            f.write(str(os.getpid()))
if mode == 'login':
    out('Please sign in')
elif mode == 'setup':
    out('Choose theme\r\n> Dark\r\n> Light')
elif mode == 'trust':
    out('Do you trust this folder? Yes/No')
elif mode in ('banner', 'banner_stuck', 'banner_trust', 'banner_words', 'banner_inner_trust'):
    extra = {'banner_words': ' ┃ Sign in to try the new theme\r\n ┃ ● Option A\r\n ┃ ● Option B\r\n', 'banner_inner_trust': ' ┃ Do you trust this folder? (y/n)\r\n'}.get(mode, '')
    out('Antigravity CLI 1.5.20\r\nuser@example.com (Google AI Pro)\r\n ┃ Gemini 4 Carbon now available!\r\n' + extra + ' ┃ esc to dismiss\r\n> Auto mode: edits & safe commands auto-approved (shift+tab to cycle)\r\n? for shortcuts' + ('\r\nDo you trust this folder? Yes/No' if mode == 'banner_trust' else ''))
elif mode not in ('silent', 'child', 'ignore_keys'):
    out('Antigravity CLI\r\n>\r\nauto · Gemini · high')

usage = '''Antigravity CLI 1.5.20
user@example.invalid (Google AI Pro)
Gemini 4 Neon (High)
>
└ Models & Quota
  Account: user@example.invalid
GEMINI MODELS
  Models within this group: Gemini 4 Neon, Gemini 4 Carbon
  Weekly Limit Remaining
    [██████████░] 95.97%
    Refreshes in 6d 11h 50m
  Five Hour Limit Remaining
    [██████████░] 93.40%
    Refreshes in 4h 30m
CLAUDE AND GPT MODELS
  Models within this group: Claude Opus 5.5, Claude Sonnet 5.5, GPT-OSS 120B
  Weekly Limit Remaining
    [███████████] 100.00%
    Quota available
  Five Hour Limit Remaining
    [███████████] 100.00%
    Quota available
↑/↓ Scroll · esc Close
auto · Gemini 4 Neon · high'''
buf = b''
while True:
    data = os.read(0, 1)
    if not data:
        break
    with open(log, 'ab') as f:
        f.write(data)
    if mode in ('child', 'ignore_keys'):
        continue
    buf += data
    if buf.endswith(b'/usage'):
        candidate = '' if mode == 'no_suggestion' else ('/other  Other command\r\n' if mode == 'other_first' else '') + '/usage  Show models & quota'
        out('\x1b[2;1H\x1b[2K> /usage\r\n\x1b[2K' + candidate)
    if data == b'\r':
        out('\x1b[?1049h' + usage.replace('\n', '\r\n'))
    if data == b'\x1b':
        if mode in ('banner', 'banner_words'):
            out('\x1b[2J\x1b[HAntigravity CLI\r\n>\r\nauto · Gemini · high')
            mode = 'ok'
        elif mode != 'banner_stuck':
            out('\x1b[?1049l')
    if data == b'\x03':
        break


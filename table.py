#!/usr/bin/env python3
"""Open a two-seat Magic table.   python3 table.py decks/A.txt decks/B.txt [--fuzz]
Prints one private key per seat. Give each pilot only its own key (see PILOT.md)."""

import os, secrets, subprocess, sys, time
import runtime

H = os.path.dirname(os.path.abspath(__file__))
a = [x for x in sys.argv[1:] if x != '--fuzz']
if len(a) != 2:
    sys.exit(__doc__)
port = os.environ.get('TABLE_PORT', '7788')
for d in a:
    if not os.path.isfile(d):
        sys.exit(f'No such deck file: {d}')
runtime.ready()
out = os.path.join(H, 'games', time.strftime('%Y%m%d-%H%M%S'))
os.makedirs(out)
cmd = runtime.command(out, port, *(['-Dfuzz=true'] if '--fuzz' in sys.argv else []))
ka, kb, km = (secrets.token_hex(8) for _ in range(3))
da, db = map(os.path.abspath, a)
try:
    p = subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE,
        stdout=open(out + '/out.txt', 'w'),
        stderr=open(out + '/err.txt', 'w'),
        start_new_session=True,
    )
except FileNotFoundError:
    sys.exit('Java was not found. Install it with: brew install openjdk@21')
p.stdin.write(f'Ada {ka} {da}\nBen {kb} {db}\n{km}\n'.encode())
p.stdin.close()
for _ in range(240):
    if 'ready' in open(out + '/out.txt').read():
        break
    if p.poll() is not None:
        sys.exit('The table did not start:\n' + open(out + '/err.txt').read()[-1500:])
    time.sleep(0.5)
print(
    f'Table open. Logs will be in {out}\nseat Ada ({a[0]}): {ka}\nseat Ben ({a[1]}): {kb}\nreferee key (status only, or add "D0 full" for everything): {km}\nThe table runs in the background as process {p.pid}. It closes 20 minutes after the game ends; to stop it sooner: kill {p.pid}'
)

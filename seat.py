import sys, socket, os

# usage: python3 seat.py KEY            wait for your next decision
#        python3 seat.py KEY D12 "command" ["command" ...]   answer decision D12
key, a = sys.argv[1], sys.argv[2:]
solo = ('pass', 'ok', 'turn', 'next')
cmds = a[1:]
if len(cmds) > 1 and any(c.strip().lower() in solo for c in cmds):
    sys.exit("REFUSED: send pass/ok/turn/next alone. Nothing was sent.")
if any(c.strip().startswith('#') for c in cmds[1:]):
    sys.exit(
        'REFUSED: option numbers change after the first command, so use names or ids. Nothing was sent.'
    )
s = socket.create_connection(('127.0.0.1', int(os.environ.get('TABLE_PORT', '7788'))), timeout=590)
s.sendall(('\n'.join([key] + a) + '\n\x04\n').encode())
b = b''
while True:
    d = s.recv(65536)
    if not d:
        break
    b += d
print(b.decode())

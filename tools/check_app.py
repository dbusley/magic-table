#!/usr/bin/env python3
"""Start the built app, play one game between two of Forge's AIs, and stop it.

python tools/check_app.py EXE"""

import glob, json, os, shutil, signal, socket, subprocess, sys, tempfile, time
import urllib.error, urllib.request

PORTS = range(8777, 8797)  # where the app looks for a free one
FRIENDS = 8797  # the app's port for friends
ADDRESS = 'https://magic-table-check.tail1234.ts.net'  # made up, for friends.txt
START, GAME, GONE = 300, 600, 10  # seconds. The first start unpacks the cards.


def ask(port, path, body=None):
    head = {} if body is None else {'X-Magic-Table': '1', 'Content-Type': 'application/json'}
    data = None if body is None else json.dumps(body).encode()
    url = f'http://127.0.0.1:{port}{path}'
    with urllib.request.urlopen(urllib.request.Request(url, data, head), timeout=60) as r:
        return json.loads(r.read())


def answering(port):
    try:
        # Asked first, as Windows takes seconds to refuse a connection.
        socket.create_connection(('127.0.0.1', port), timeout=0.5).close()
        ask(port, '/options')
        return True
    except (OSError, ValueError):
        return False


def status(port, host):
    """The status of the page at `port` for this Host."""
    request = urllib.request.Request(f'http://127.0.0.1:{port}/', headers={'Host': host})
    try:
        with urllib.request.urlopen(request, timeout=60) as r:
            return r.status
    except urllib.error.HTTPError as e:
        with e:
            return e.code


def friends():
    """RuntimeError unless the port for friends gives the page to the address in friends.txt only."""
    named = ADDRESS[len('https://') :]
    for host, wanted in (
        (named, 200),
        ('other.tail1234.ts.net', 403),
        (f'127.0.0.1:{FRIENDS}', 403),
    ):
        try:
            got = status(FRIENDS, host)
        except OSError:
            raise RuntimeError(f'The app has no port for friends at {FRIENDS}.') from None
        if got != wanted:
            raise RuntimeError(f"The friends' port answered {got} to Host {host}.")


def processes(mark):
    """The ids of the processes with `mark` in their command line."""
    if os.name == 'nt':
        script = 'Get-CimInstance Win32_Process | % { "$($_.ProcessId) $($_.CommandLine)" }'
        command = ['powershell', '-NoProfile', '-Command', script]
    else:
        command = ['ps', '-A', '-ww', '-o', 'pid=,args=']
    out = subprocess.run(command, stdout=subprocess.PIPE, check=True).stdout
    lines = out.decode('utf-8', 'replace').splitlines()
    return [int(line.split()[0]) for line in lines if mark in line]


def gone(mark):
    """False if a process was still there after GONE seconds. It is killed then."""
    end = time.monotonic() + GONE
    while processes(mark):
        if time.monotonic() >= end:
            for pid in processes(mark):
                try:
                    os.kill(pid, getattr(signal, 'SIGKILL', signal.SIGTERM))
                except OSError:
                    pass  # It ended meanwhile.
            return False
        time.sleep(0.2)
    return True


def play(app, folder, taken):
    """The winner of one game. RuntimeError with what is wrong."""

    def alive():
        if app.poll() is not None:
            with open(os.path.join(folder, 'said.txt'), 'rb') as f:
                said = f.read().decode('utf-8', 'replace').strip().splitlines()
            raise RuntimeError(f'The app ended with code {app.returncode}: {(said or [""])[-1]}')
        time.sleep(0.2)

    end = time.monotonic() + START
    port = None
    while port is None:
        alive()
        if time.monotonic() >= end:
            raise RuntimeError(f'The app did not answer within {START} seconds.')
        port = next((p for p in PORTS if p not in taken and answering(p)), None)
    game = {'deck_a': 'red', 'deck_b': 'auras', 'ada': 'ai', 'ben': 'ai', 'games': 1, 'votes': 1}
    refused = ask(port, '/start', game).get('error')
    if refused:
        raise RuntimeError(f'The app did not start the game: {refused}')
    end = time.monotonic() + GAME
    while time.monotonic() < end:
        for path in glob.glob(os.path.join(glob.escape(folder), 'games', '*', 'summary.json')):
            try:
                with open(path, encoding='utf-8') as f:
                    summary = json.load(f)
            except ValueError:
                continue  # Half written.
            if summary['winner'] not in ('Ada', 'Ben'):
                why = f'{summary["winner"]}, {summary["detail"]}'
                raise RuntimeError(f'The game had no winner: {why}')
            return summary['winner']
        now = ask(port, '/options')
        if now.get('error') and not now.get('running'):
            raise RuntimeError(f'The game did not run: {now["error"]}')
        alive()
    raise RuntimeError(f'The game had no end after {GAME} seconds.')


def main(args):
    if len(args) != 1:
        print('Give the program to check: python tools/check_app.py EXE')
        return 1
    exe = os.path.abspath(args[0])
    folder = tempfile.mkdtemp(prefix='magic-table-check-')
    mark = os.path.basename(folder)  # Windows may give the rest of the path in two forms.
    taken = {p for p in PORTS if answering(p)}
    app = problem = None
    try:
        with open(os.path.join(folder, 'friends.txt'), 'w', encoding='utf-8') as f:
            f.write(ADDRESS + '\n')
        with open(os.path.join(folder, 'said.txt'), 'wb') as said:
            app = subprocess.Popen(
                [exe, '--from=' + os.path.join(os.path.dirname(exe), 'app')]
                + ['--folder=' + folder, '--no-browser', '--pictures=no'],
                stdin=subprocess.DEVNULL,
                stdout=said,
                stderr=subprocess.STDOUT,
            )
        winner = play(app, folder, taken)
        # After the game, so that every port of the app is open by now.
        friends()
    except (OSError, ValueError, KeyError, RuntimeError) as e:
        problem = str(e)
    finally:
        if app:
            app.kill()
            app.wait()
        if not gone(mark) and not problem:
            problem = (
                f'A process of the game was still there {GONE} seconds after the app was stopped.'
            )
        shutil.rmtree(folder, ignore_errors=True)
    print(' '.join(problem.split()) if problem else f'The app works: {winner} won.')
    return 1 if problem else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))

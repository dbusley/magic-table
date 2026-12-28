#!/usr/bin/env python3
"""A model's pilot for a table that another program started (spec 042).

python3 pilot.py models   for each line on stdin, the local models that can be used
python3 pilot.py load     find a model and load it
python3 pilot.py seat     play one seat until the game is over or stdin closes

Everything it is told comes on stdin and everything it says goes to stdout, one JSON object on
each line."""

from __future__ import annotations

import json, os, queue, signal, socket, sys, threading
import play

CONTEXT, MAX_TOKENS = 16384, 3000
_GRACE = 0.8  # how long the last lines have to be read, once the pilot is not wanted


class _Out:
    """The JSON lines on stdout. A thread of its own writes them, so that a reader that does not
    read holds up neither the game nor the end."""

    def __init__(self, fd=1):
        self.fd, self.lines, self.lock = fd, queue.Queue(), threading.Lock()
        self.written = threading.Event()  # all is written, or nobody can read it
        threading.Thread(target=self._write, daemon=True).start()

    def _write(self):
        try:
            for line in iter(self.lines.get, None):
                while line:
                    line = line[os.write(self.fd, line) :]
        except OSError:
            pass  # the reader is gone
        self.written.set()

    def _add(self, x):
        # half of an emoji becomes ?, as UTF-8 cannot write it
        self.lines.put((json.dumps(x, ensure_ascii=False) + '\n').encode('utf-8', 'replace'))

    def put(self, x):
        with self.lock:
            self._add(x)

    def say(self, who, **x):  # what Seat asks of a Recorder
        self.put({'say': x})

    def end(self, last=None):
        """Nothing is printed after what last() gives, as the writing stops there. Nothing can be
        said while it is made."""
        with self.lock:
            if last:
                self._add(last())
            self.lines.put(None)


def _request(line, *names):
    """The values of a first line. Exit code 2 for one that cannot be used."""
    try:
        q = json.loads(line.decode('utf-8'))
        return [q[n] for n in names]
    except Exception:  # nothing of it is printed, as it may hold a key
        sys.exit(2)


def _models(lines, out):
    for line in lines:
        try:
            names = play.Model.available(json.loads(line.decode('utf-8'))['url'])
        except Exception:
            names = []
        out.put({'models': names})
    out.end()


def _load(line, out):
    url, name = _request(line, 'url', 'model')
    try:
        m = play.Model(url, name, CONTEXT, MAX_TOKENS)
        m.warm()
        out.end(lambda: {'model': m.name, 'url': m.url})
    except (Exception, SystemExit) as e:  # Model exits when there is none
        problem = str(e)
        out.end(lambda: {'problem': problem})


def _seat(line, out, closed):
    port, key, name, url, model, votes, coach = _request(
        line, 'port', 'key', 'name', 'url', 'model', 'votes', 'help'
    )
    over = threading.Event()  # the game is over, or stdin closed
    seat = [play.Seat(port, key, name, None, False)]  # until the model is found
    fail = []

    def run():
        try:
            m = play.Model(url, model, CONTEXT, MAX_TOKENS)
            seat[0] = play.Seat(port, key, name, m, False, coach, votes)
            seat[0].rec = out
            seat[0].play()
        except SystemExit:
            fail.append('the model server stopped answering (no local model found)')
        except (ConnectionError, socket.timeout) as e:
            fail.append(f'lost the table ({e})')
        except Exception as e:
            fail.append(str(e))
        finally:
            over.set()

    def watch():
        try:
            while os.read(0, 4096):
                pass
        except OSError:
            pass
        closed.set()
        over.set()

    def last():
        x = seat[0]
        counts = dict(x.n, model=x.model.name if x.model else model, seconds=round(x.t))
        problem = fail[0] if fail else ''
        return {'end': {'problem': problem, 'seat': counts, 'log': list(x.log)}}

    threading.Thread(target=watch, daemon=True).start()
    threading.Thread(target=run, daemon=True).start()
    over.wait()
    out.end(last)


def main():
    # They reach every program in the terminal. The one that started this closes stdin instead.
    for s in (signal.SIGINT, signal.SIGHUP):
        signal.signal(s, signal.SIG_IGN)
    # A socket must not get the number of a closed stdin, stdout or stderr.
    while (fd := os.open(os.devnull, os.O_RDWR)) <= 2:
        pass
    os.close(fd)
    sys.stdout = sys.stderr  # play.py prints notes, and stdout is for JSON only
    if sys.argv[1:] not in (['models'], ['load'], ['seat']):
        print(__doc__, file=sys.stderr)
        sys.exit(2)
    out, closed = _Out(), threading.Event()
    stdin = open(0, 'rb', closefd=False)
    if sys.argv[1] == 'models':
        _models(stdin, out)
        closed.set()
    elif sys.argv[1] == 'load':
        _load(stdin.readline(), out)
    else:
        _seat(stdin.readline(), out, closed)
    # A reader gets all the time it needs, for as long as the pilot is wanted.
    while not closed.is_set() and not out.written.wait(0.05):
        pass
    out.written.wait(_GRACE)
    os._exit(0)  # a call to the model may still be open


if __name__ == '__main__':
    main()

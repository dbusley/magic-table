"""pilot.py with a stand-in table and a stand-in model server (spec 042). No real model server is
asked: every address is a stand-in's, also the two that pilot.py takes for itself."""

import http.server, io, json, os, queue, shutil, signal, socketserver, subprocess, sys, tempfile
import threading, time, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import pilot, play

PILOT = os.path.join(ROOT, 'pilot.py')
KEY = 'feedc0de5ec4e711'
WAIT = 30  # for what has to happen. A slow computer must not fail a test.

# Runs pilot.py with the two addresses on this computer led to stand-ins, and no waiting between
# the tries of Model.ask. A port without a stand-in leads to port 9, where nothing listens.
GUARD = '''
import json, os, runpy, sys, time, types
root = sys.argv.pop(1)
sys.path.insert(0, root)
import play
ports = dict(zip(('1234', '11434'), os.environ.get('STAND_INS', '9 9').split()))
real = play.fetch

def fetch(req, timeout):
    url = req if isinstance(req, str) else req.full_url
    for port, stand in ports.items():
        if url.startswith('http://127.0.0.1:' + port + '/'):
            url = url.replace(port, stand, 1)
            if isinstance(req, str):
                req = url
            else:
                req.full_url = url
    return real(req, timeout)

play.fetch = fetch
play.time = types.SimpleNamespace(sleep=lambda s: None, time=time.time)
if os.environ.get('TABLE_WAIT'):  # how long Seat waits for the table
    connect, wait = play.socket.create_connection, float(os.environ['TABLE_WAIT'])
    play.socket = types.SimpleNamespace(create_connection=lambda to, timeout: connect(to, wait))
leave = os._exit

def dump(code):
    if os.environ.get('DUMP'):
        null = os.stat(os.devnull)
        closed = [fd for fd in (0, 1, 2) if os.path.samestat(os.fstat(fd), null)]
        with open(os.environ['DUMP'], 'w') as f:
            json.dump(dict(env=dict(os.environ), argv=sys.argv, null=closed), f)
    leave(code)

os._exit = dump
sys.argv[0] = os.path.join(root, 'pilot.py')
runpy.run_path(sys.argv[0], run_name='__main__')
'''

DECK = '''4 Swamp | no cost | Basic Land - Swamp | ({T}: Add {B}.)
4 Test Bear | {1}{B} | Creature - Bear | 2/2 | Sample rules text.
2 Test Bolt | {B} | Instant | Test Bolt deals 2 damage to any target.
'''
BOARD = (
    '== Turn {0} (MINE) {1} | me 20 life, lib 50 | them 2 life, hand 5 | pool 0\n'
    '  THEIRS {{Test Ogre=1}}\n  MINE {{Swamp=2, Test Bear=1}}\n  MY HAND {{Test Bolt=1}}\n'
)
MAIN = BOARD.format(3, 'MAIN1') + '    #0 play Swamp id1\n    #1 cast Test Bear {1}{B} id2\n'
MAIN2 = BOARD.format(3, 'MAIN2') + (
    '    #0 cast Test Bear {1}{B} id2\n    #1 cast Test Bolt {B} id5\n'
)
ATTACK = (
    '? ATTACK with which? [choose 0..2]\n'
    '    #0 Test Bear 2/2 id3 -> player\n    #1 Test Imp 1/1 id4 -> player\n'
)
TARGET = (
    '? TARGET for Test Bolt: CARDNAME deals 2 damage to any target. [choose 1]\n'
    '  HARMFUL\n    #0 Ben\n    #1 Test Ogre 3/3 [theirs] id9\n    #2 Ada\n'
)
KEEP = (
    '? KEEP? bottom 0 | Swamp, Swamp, Swamp, Test Bear, Test Bear,  [choose 1]\n'
    '    #0 yes\n    #1 no\n'
)
PRINTOUTS = [
    KEEP + '>>> DECISION D1\n',
    '  | Turn: Turn 3 (Ada)\n' + MAIN + '>>> DECISION D2\n',
    BOARD.format(3, 'ATTACK') + ATTACK + '>>> DECISION D3\n',
    BOARD.format(3, 'MAIN2') + TARGET + '>>> DECISION D4\n',
    MAIN2 + '>>> DECISION D5\n',
    'GAME OVER. Winner: Ada on turn 3\n',
]
FACTS = '  FACT they can block only one attacker\n'
MODEL = 'stand-in/tiny'


def reply(choice, why='because'):
    return json.dumps(dict(reason=why, choice=choice, plan='attack next turn'))


# some replies cannot be used, and with votes they do not all agree
REPLIES = [reply([1]), 'no idea', reply([2], 'the other'), reply([1], 'again'), reply([9])]


class Threaded(socketserver.ThreadingMixIn, socketserver.TCPServer):
    daemon_threads = True


class Table:
    """A stand-in table. It answers each command with the next printout."""

    def __init__(self, test, printouts=PRINTOUTS, then=None):
        """then(table, command) answers in place of the next printout, unless it gives None."""
        self.printouts, self.then, self.at, self.got = printouts, then, 0, []
        table = self

        class Handler(socketserver.StreamRequestHandler):
            def handle(self):
                lines = []
                for line in iter(self.rfile.readline, b''):
                    if line == b'\x04\n':
                        break
                    lines.append(line.decode().rstrip('\n'))
                said = table.answer('\n'.join(lines))
                self.wfile.write(said.encode())

        self.server = Threaded(('127.0.0.1', 0), Handler)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, args=(0.01,), daemon=True).start()
        test.addCleanup(self.server.server_close)
        test.addCleanup(self.server.shutdown)

    def answer(self, request):
        self.got.append(request)
        key, *rest = request.split('\n')
        command = '\n'.join(rest[1:])
        if key != KEY:
            return 'wrong key\n'
        if command == 'deck':
            return DECK
        if command == 'facts':
            return FACTS
        if command.startswith('card ') or command == 'mana':
            return ''
        if command and command != 'view':
            said = self.then and self.then(self, command)
            if said is not None:
                return said
            self.at += 1
        return self.printouts[min(self.at, len(self.printouts) - 1)]


class Server:
    """A stand-in model server. replies: a text or an error status for each call, again from the
    start when they run out. A call from number `hold` on is not answered until release(), and
    the first is answered after `slow` seconds."""

    def __init__(self, test, replies=REPLIES, models=(MODEL,), ollama=False, hold=None, slow=0):
        self.replies, self.models, self.ollama, self.hold = replies, models, ollama, hold
        self.paths, self.bodies, self.state = [], [], 'loaded'
        self.called, self.released = queue.Queue(), threading.Event()
        self.hold_list = threading.Event()
        self.hold_list.set()
        server = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                server.paths.append(self.path)
                if self.path == '/v1/models':
                    server.called.put('list')
                    server.hold_list.wait(60)
                    self.send(200, {'data': [{'id': m} for m in server.models]})
                elif self.path == '/api/version' and server.ollama:
                    self.send(200, {'version': '1'})
                elif self.path == '/api/v0/models':
                    at = dict(state=server.state, loaded_context_length=16384)
                    self.send(200, {'data': [dict(id=m, **at) for m in server.models]})
                else:
                    self.send(404, {})

            def do_POST(self):
                server.paths.append(self.path)
                body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                server.bodies.append(body)
                n = len(server.bodies) - 1
                server.called.put(n)
                if n == 0:
                    time.sleep(slow)
                if server.hold is not None and n >= server.hold:
                    server.released.wait(60)
                said = server.replies[n % len(server.replies)]
                if isinstance(said, int):
                    return self.send(said, 'gone\nfor\x01good')
                message = {'message': {'content': said}}
                self.send(200, message if server.ollama else {'choices': [message]})

            def send(self, status, body):
                try:
                    self.send_response(status)
                    self.end_headers()
                    self.wfile.write(json.dumps(body).encode())
                except OSError:
                    pass  # the pilot has ended

            def log_message(self, *args):
                pass

        self.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.port = self.server.server_port
        self.url = f'http://127.0.0.1:{self.port}'
        threading.Thread(target=self.server.serve_forever, args=(0.01,), daemon=True).start()
        test.addCleanup(self.server.server_close)
        test.addCleanup(self.server.shutdown)
        test.addCleanup(self.release)

    def release(self):
        self.released.set()
        self.hold_list.set()

    def wait_for(self, what):
        """Wait until this call has reached the server."""
        while self.called.get(timeout=WAIT) != what:
            pass


class Pilot:
    """pilot.py in a process of its own."""

    def __init__(self, test, *args, env=None, guard=True, stdout=subprocess.PIPE, shell=None):
        command = [sys.executable, '-c', GUARD, ROOT] if guard else [sys.executable, PILOT]
        command += args
        if shell:
            command = ['/bin/sh', '-c', f'exec "$@" {shell}', 'sh', *command]
        self.process = subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=stdout,
            stderr=subprocess.PIPE,
            cwd=test.home,
            env=dict(test.env, **(env or {})),
        )
        self.lines, self.raw, self.errors = queue.Queue(), [], io.BytesIO()
        self.readers = []
        if stdout == subprocess.PIPE:
            self.read(self.process.stdout, self._line)
        self.read(self.process.stderr, self.errors.write)
        test.addCleanup(self.stop)

    def read(self, pipe, take):
        def run():
            for line in iter(pipe.readline, b''):
                take(line)
            pipe.close()

        self.readers.append(threading.Thread(target=run, daemon=True))
        self.readers[-1].start()

    def _line(self, line):
        self.raw.append(line)
        self.lines.put(line)

    def send(self, x):
        data = x if isinstance(x, bytes) else (json.dumps(x) + '\n').encode()
        self.process.stdin.write(data)
        self.process.stdin.flush()

    def line(self):
        return json.loads(self.lines.get(timeout=WAIT))

    def close(self):
        if not self.process.stdin.closed:
            self.process.stdin.close()

    def wait(self):
        """The exit code, once everything it printed has been read."""
        code = self.process.wait(timeout=WAIT)
        for t in self.readers:
            t.join(timeout=WAIT)
        return code

    def all(self):
        """Every line, each of which has to be a whole JSON object in UTF-8."""
        lines = []
        for raw in self.raw:
            assert raw.endswith(b'\n'), raw[-100:]
            lines.append(json.loads(raw.decode('utf-8')))
            assert isinstance(lines[-1], dict)
        return lines

    def stderr(self):
        return self.errors.getvalue().decode('utf-8', 'replace')

    def stop(self):
        if self.process.poll() is None:
            self.process.kill()
            self.process.wait()
        self.close()


class Case(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.home)
        # a stand-in for LM Studio's program, which keeps what it was told
        self.lms = os.path.join(self.home, 'lms.txt')
        with open(os.path.join(self.home, 'lms'), 'w') as f:
            f.write(f'#!/bin/sh\necho "$@" >> "{self.lms}"\necho noise\n')
        os.chmod(os.path.join(self.home, 'lms'), 0o755)
        env = {k: v for k, v in os.environ.items() if not k.lower().endswith('_proxy')}
        self.env = dict(env, HOME=self.home, PATH=self.home + os.pathsep + '/usr/bin:/bin')

    def pilot(self, *args, **more):
        return Pilot(self, *args, **more)

    def seat(self, table, server, more=None, **options):
        p = self.pilot('seat', **options)
        p.send(dict(self.ask(table, server), **(more or {})))
        return p

    def ask(self, table, server):
        return dict(
            port=table.port,
            key=KEY,
            name='Ada',
            url=server.url,
            model=MODEL,
            votes=1,
            help=True,
        )

    def ended(self, p):
        """The end of a pilot: its last line, after exit code 0."""
        self.assertEqual(p.wait(), 0, p.stderr())
        lines = p.all()
        self.assertEqual([list(x) for x in lines].count(['end']), 1, lines)
        self.assertEqual(list(lines[-1]), ['end'])
        self.assertNotIn('Traceback', p.stderr())
        end = lines[-1]['end']
        self.assertEqual(list(end), ['problem', 'seat', 'log'])
        self.assertEqual(
            list(end['seat']),
            ['decisions', 'asked', 'bad', 'fallback', 'helped', 'model', 'seconds'],
        )
        return end


class SeatTest(Case):
    def in_a_thread(self, votes, coach, slow):
        """What a Seat in this process does on the same printouts and replies."""
        table, server, said = Table(self), Server(self, slow=slow), []
        model = play.Model(server.url, 'tiny', 16384, 3000)
        seat = play.Seat(table.port, KEY, 'Ada', model, False, coach, votes)

        class Recorder:
            def say(self, who, **x):
                said.append(x)

        seat.rec = Recorder()
        t = threading.Thread(target=seat.play, daemon=True)
        t.start()
        t.join(WAIT)
        self.assertFalse(t.is_alive())
        counts = dict(seat.n, model=model.name, seconds=round(seat.t))
        self.assertGreaterEqual(counts['seconds'], round(slow))
        return table.got, server, said, list(counts.items()), seat.log

    def test_plays_like_a_seat_in_a_thread(self):
        seen = set()
        for votes in (1, 5):
            for coach in (True, False):
                with self.subTest(votes=votes, coach=coach):
                    slow = 0.7 if (votes, coach) == (1, True) else 0  # rounds to 1 second
                    sent, there, said, counts, log = self.in_a_thread(votes, coach, slow)
                    table, server = Table(self), Server(self, slow=slow)
                    start = time.time()
                    p = self.seat(table, server, dict(model='tiny', votes=votes, help=coach))
                    end = self.ended(p)  # with stdin still open
                    took = time.time() - start
                    self.assertEqual(table.got, sent)
                    self.assertEqual(server.paths, there.paths)
                    self.assertEqual(server.bodies, there.bodies)
                    says = [x['say'] for x in p.all()[:-1]]
                    self.assertEqual([list(x) for x in p.all()[:-1]], [['say']] * len(says))
                    self.assertEqual(
                        [list(x.items()) for x in says], [list(x.items()) for x in said]
                    )
                    # How long the calls took differs between two runs, so it has bounds of its own.
                    # Seat asks one call after the other, also with votes, so together they cannot
                    # have taken longer than the whole process.
                    seconds = end['seat']['seconds']
                    self.assertIsInstance(seconds, int)
                    self.assertGreaterEqual(seconds, round(slow))
                    self.assertLessEqual(seconds, round(took))
                    same = dict(end['seat'], seconds=dict(counts)['seconds'])
                    self.assertEqual(list(same.items()), counts)
                    self.assertEqual(end['log'], log)
                    self.assertEqual(end['problem'], '')
                    self.assertTrue(says and len(log) >= 4)
                    self.assertEqual(table.at, len(PRINTOUTS) - 1)
                    seen.add(json.dumps([sent, says]))
        self.assertGreater(len(seen), 2)  # votes and help each change the game

    def test_ollama_is_told_both_sizes(self):
        table, server = Table(self), Server(self, ollama=True)
        self.ended(self.seat(table, server))
        self.assertEqual(server.bodies[0]['options']['num_ctx'], 16384)
        self.assertEqual(server.bodies[0]['options']['num_predict'], 3000)
        self.assertNotIn('/api/v0/models', server.paths)  # a seat does not warm
        lm = Server(self)
        self.ended(self.seat(Table(self), lm))
        self.assertEqual(lm.bodies[0]['max_tokens'], 3000)

    def test_ends_when_stdin_closes(self):
        table, server = Table(self), Server(self, hold=1)
        p = self.seat(table, server)
        first = p.line()['say']  # the line is there while the game goes on
        server.wait_for(1)
        self.assertIsNone(p.process.poll())
        start = time.monotonic()
        p.close()
        end = json.loads(p.lines.get(timeout=WAIT))
        self.assertLess(time.monotonic() - start, 1)
        self.assertEqual(self.ended(p), end['end'])
        self.assertEqual(end['end']['problem'], '')
        self.assertEqual(len(p.all()), 2)
        # the hand and the land need no model, and the question the model holds is not decided
        self.assertEqual(end['end']['seat']['decisions'], 3)
        self.assertEqual(end['end']['seat']['asked'], 2)
        self.assertEqual(len(end['end']['log']), 3)
        self.assertEqual(first['pick'], 'Test Bear 2/2 -> player')

    def test_ends_while_the_model_is_looked_for(self):
        table, server = Table(self), Server(self)
        server.hold_list.clear()
        p = self.seat(table, server)
        server.wait_for('list')
        start = time.monotonic()
        p.close()
        end = self.ended(p)
        self.assertLess(time.monotonic() - start, 5)
        self.assertEqual((end['problem'], end['log']), ('', []))
        self.assertEqual(list(end['seat'].values()), [0, 0, 0, 0, 0, MODEL, 0])
        self.assertEqual(table.got, [])

    def test_nothing_before_the_first_line(self):
        for command in ('seat', 'load'):
            cut = b'{"key": "%s\n' % KEY.encode()
            for first in (b'', b'\n', cut, b'[1]\n', b'\xff\n', b'{}\n'):
                with self.subTest(command=command, first=first):
                    p = self.pilot(command)
                    p.send(first)
                    p.close()
                    self.assertEqual(p.wait(), 2)
                    self.assertEqual(p.raw, [])
                    self.assertNotIn(KEY, p.stderr())
                    self.assertNotIn('Traceback', p.stderr())

    def test_usage(self):
        for args in ((), ('seat', KEY), ('play',), ('--help',)):
            with self.subTest(args=args):
                p = self.pilot(*args, guard=False)
                p.close()
                self.assertEqual(p.wait(), 2)
                self.assertEqual(p.raw, [])
                self.assertIn('pilot.py seat', p.stderr())
                self.assertNotIn(KEY, p.stderr())

    def test_does_not_outlive_its_starter(self):
        table, server = Table(self), Server(self, hold=0)
        # the pilot keeps the end of this pipe until it is gone
        alive, held = os.pipe()
        self.addCleanup(os.close, alive)
        starter = (
            'import subprocess, sys, time\n'
            'p = subprocess.Popen([sys.executable, "-c", *sys.argv[2:], "seat"],\n'
            '    stdin=subprocess.PIPE, stdout=subprocess.PIPE, pass_fds=[int(sys.argv[1])])\n'
            'p.stdin.write(sys.stdin.buffer.readline()); p.stdin.flush()\n'
            'print(p.pid, flush=True)\n'
            'time.sleep(600)\n'
        )
        parent = subprocess.Popen(
            [sys.executable, '-c', starter, str(held), GUARD, ROOT],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            env=self.env,
            pass_fds=[held],
        )
        os.close(held)
        self.addCleanup(parent.stdout.close)
        self.addCleanup(parent.wait)
        self.addCleanup(parent.kill)
        parent.stdin.write((json.dumps(self.ask(table, server)) + '\n').encode())
        parent.stdin.close()
        child = int(parent.stdout.readline())
        gone = threading.Event()

        def watch():
            os.read(alive, 1)
            gone.set()

        def stop():
            if not gone.is_set():
                os.kill(child, signal.SIGKILL)

        self.addCleanup(stop)
        threading.Thread(target=watch, daemon=True).start()
        server.wait_for(0)
        self.assertFalse(gone.is_set())
        parent.kill()
        self.assertTrue(gone.wait(2))

    def test_ignores_signals_of_the_terminal(self):
        table, server = Table(self), Server(self, hold=0)
        p = self.seat(table, server)
        server.wait_for(0)
        for s in (signal.SIGINT, signal.SIGHUP, signal.SIGINT):
            p.process.send_signal(s)
        p.send(b'more on stdin changes nothing either\n')
        time.sleep(0.2)
        self.assertIsNone(p.process.poll())
        server.hold = 1
        server.released.set()
        self.assertIn('say', p.line())
        server.released.clear()
        p.close()
        self.assertEqual(self.ended(p)['problem'], '')

    def test_when_things_go_wrong(self):
        def problem(table, server, **more):
            p = self.seat(table, server, more)
            end = self.ended(p)
            self.assertNotIn(KEY.encode(), b''.join(p.raw))
            self.assertNotIn(KEY, p.stderr())
            return end

        with self.subTest('the game is over'):
            self.assertEqual(problem(Table(self), Server(self))['problem'], '')

        with self.subTest('the model server stops answering'):
            end = problem(Table(self), Server(self, replies=[reply([1])] + [500] * 9))
            self.assertEqual(
                end['problem'],
                'the model server stopped answering (HTTP 500: "gone\\nfor\\u0001good")',
            )
            self.assertEqual(len(end['log']), 3)

        nowhere = 'the model server stopped answering (no local model found)'
        for name, more in (
            ('no server has the model', dict(model='other')),
            ('no server at all', dict(url='http://127.0.0.1:9')),
        ):
            with self.subTest(name):
                table = Table(self)
                end = problem(table, Server(self), **more)
                self.assertEqual((end['problem'], end['log']), (nowhere, []))
                self.assertEqual(end['seat']['model'], more.get('model', MODEL))
                self.assertEqual(table.got, [])

        with self.subTest('the table is gone'):

            def leave(table, command):
                if table.at == 1:
                    table.server.shutdown()
                    table.server.server_close()

            end = problem(Table(self, then=leave), Server(self))
            self.assertRegex(end['problem'], r'^lost the table \(.*\)$')
            self.assertEqual(len(end['log']), 2)

        with self.subTest('no table'):
            table = Table(self)
            table.port = 9
            self.assertRegex(problem(table, Server(self))['problem'], r'^lost the table \(')

        with self.subTest('the table does not answer'):
            answer = threading.Event()
            self.addCleanup(answer.set)

            def hang(table, command):
                answer.wait(WAIT)

            p = self.seat(Table(self, then=hang), Server(self), env=dict(TABLE_WAIT='3'))
            self.assertEqual(self.ended(p)['problem'], 'lost the table (timed out)')

        with self.subTest('stuck'):

            def refuse(table, command):
                return '!! not that\n' + table.printouts[0]

            table = Table(self, PRINTOUTS[2:3], refuse)
            end = problem(table, Server(self, replies=[reply([1])]))
            self.assertEqual(end['problem'], 'stuck: !! not that')
            self.assertIn('   table said: !! not that', end['log'])

    def test_key_stays_secret(self):
        dumped = os.path.join(self.home, 'dump.json')
        table, server = Table(self), Server(self)
        p = self.seat(table, server, env=dict(DUMP=dumped))
        self.ended(p)
        with open(dumped) as f:
            kept = json.load(f)
        self.assertNotIn(KEY, json.dumps(kept))
        self.assertNotIn(KEY.encode(), b''.join(p.raw))
        self.assertNotIn(KEY, p.stderr())
        self.assertNotIn(KEY, json.dumps(server.bodies))
        self.assertTrue(table.got and all(r.startswith(KEY) for r in table.got))
        # values that no Seat can use
        for more in (dict(key=[KEY]), dict(port=KEY, votes=KEY), dict(votes=[KEY])):
            with self.subTest(more=more):
                p = self.seat(Table(self), Server(self), more)
                p.wait()
                self.assertNotIn(KEY, p.stderr())
                if 'port' not in more and 'votes' not in more:
                    self.assertNotIn(KEY.encode(), b''.join(p.raw))

    def full_pipe(self):
        """A pipe that nobody reads and that has no room left: every write to it waits."""
        read, write = os.pipe()
        os.set_blocking(write, False)
        for size in (4096, 1):
            try:
                while True:
                    os.write(write, b' ' * size)
            except BlockingIOError:
                pass
        os.set_blocking(write, True)
        return read, write

    def test_ends_when_nobody_reads(self):
        read, write = self.full_pipe()
        self.addCleanup(os.close, read)
        table, server = Table(self), Server(self, hold=2)
        p = self.seat(table, server, stdout=write)
        os.close(write)
        server.wait_for(2)  # the game goes on, though not one line can be written
        start = time.monotonic()
        p.close()
        self.assertEqual(p.wait(), 0)
        self.assertLess(time.monotonic() - start, 5)
        self.assertNotIn('Traceback', p.stderr())

    def test_waits_for_a_slow_reader(self):
        # many replies that cannot be used make a log that is longer than a pipe holds
        long = 'x' * 400
        for closed in (False, True):
            with self.subTest(closed=closed):
                read, write = self.full_pipe()
                pipe = os.fdopen(read, 'rb')
                self.addCleanup(pipe.close)
                server = Server(self, replies=[long], hold=252 if closed else None)
                printouts = PRINTOUTS[2:4 if closed else 3] + PRINTOUTS[-1:]
                p = self.seat(Table(self, printouts), server, dict(votes=250), stdout=write)
                os.close(write)
                server.wait_for(252 if closed else 251)
                if closed:
                    p.close()
                else:
                    time.sleep(pilot._GRACE + 0.5)  # the game is over, and stdin is open
                    self.assertIsNone(p.process.poll())
                *says, end = pipe.read().lstrip(b' ').splitlines(keepends=True)
                self.assertTrue(end.endswith(b'\n'))
                self.assertGreater(len(end), 70000)
                self.assertEqual(json.loads(end)['end']['problem'], '')
                self.assertEqual([list(json.loads(x)) for x in says], [['say']] * len(says))
                self.assertEqual(p.wait(), 0)

    def test_stdout_closed(self):
        with self.subTest('nobody has the other end'):
            read, write = os.pipe()
            os.close(read)
            table = Table(self)
            p = self.seat(table, Server(self), stdout=write)
            os.close(write)
            self.assertEqual(p.wait(), 0)
            self.assertEqual(table.at, len(PRINTOUTS) - 1)
            self.assertEqual(p.stderr(), '')
        for shell, null in (('>&-', [1]), ('>&- 2>&-', [1, 2])):
            with self.subTest(shell=shell):
                dumped = os.path.join(self.home, 'dump.json')
                table = Table(self)
                p = self.seat(table, Server(self), shell=shell, env=dict(DUMP=dumped))
                self.assertEqual(p.wait(), 0)
                self.assertEqual(table.at, len(PRINTOUTS) - 1)
                self.assertEqual((p.raw, p.stderr()), ([], ''))
                with open(dumped) as f:
                    self.assertEqual(json.load(f)['null'], null)
        for shell in ('<&-', '<&- >&- 2>&-'):
            with self.subTest(shell=shell):
                p = self.pilot('seat', shell=shell)
                self.assertEqual(p.wait(), 2)
                self.assertEqual(p.raw, [])


class Lines(Case):
    def test_stdout_is_json_only(self):
        odd = '{"reason": "half \\ud83d and \\u2028 ü", "choice": [1], "plan": "a\\nb\\u0001"}'
        table = Table(self, [PRINTOUTS[1], PRINTOUTS[2].replace('Test Imp', 'Test\x01 Imp\x85')])
        table.printouts += PRINTOUTS[-1:]
        first, second = Server(self, models=['other\ud83d']), Server(self, replies=[odd])
        env = dict(STAND_INS=f'{first.port} {second.port}', LANG='C', LC_ALL='C')
        p = self.seat(table, second, dict(url=None, help=False), env=env)
        end = self.ended(p)  # which reads every line as UTF-8 and JSON
        self.assertIn('is running, but has no model matching', p.stderr())
        self.assertNotIn(b'is running', b''.join(p.raw))
        self.assertEqual(end['problem'], '')
        says = [x['say'] for x in p.all()[:-1]]
        self.assertEqual(says[0]['why'], 'half ? and \u2028 ü')

    def test_models(self):
        one = Server(self, models=['google/gemma-3-4b', 'text-embed', 'half\ud83d'])
        two = Server(self, models=['qwen3:8b'])
        p = self.pilot('models', env=dict(STAND_INS=f'{one.port} {two.port}'))
        for url, models in (
            (None, ['google/gemma-3-4b', 'half?', 'qwen3:8b']),
            (two.url, ['qwen3:8b']),
            ('http://127.0.0.1:9', []),
        ):
            p.send(dict(url=url))
            self.assertEqual(p.line(), dict(models=models))
        self.assertIsNone(p.process.poll())
        p.close()
        self.assertEqual(p.wait(), 0)
        self.assertEqual((len(p.raw), p.stderr()), (3, ''))
        # no server answers
        p = self.pilot('models')
        p.send(dict(url=None))
        self.assertEqual(p.line(), dict(models=[]))
        # a line that cannot be used is answered too, and no server is asked for it
        before = len(one.paths)
        for line in (b'\n', b'no\n', b'{}\n', b'{"url": 5}\n', b'\xff\n'):
            p.send(line)
            self.assertEqual(p.line(), dict(models=[]))
        self.assertEqual(len(one.paths), before)
        p.close()
        self.assertEqual(p.wait(), 0)
        # what was asked before stdin closed is still answered
        p = self.pilot('models')
        p.send(b'{"url": "%s"}\n{"url": "%s"}' % (two.url.encode(), two.url.encode()))
        p.close()
        self.assertEqual(p.wait(), 0)
        self.assertEqual(p.all(), [dict(models=['qwen3:8b'])] * 2)

    def test_models_ends_when_nobody_reads(self):
        server = Server(self)
        read, write = os.pipe()
        os.set_blocking(write, False)
        try:
            while True:
                os.write(write, b' ' * 4096)
        except BlockingIOError:
            pass
        os.set_blocking(write, True)
        self.addCleanup(os.close, read)
        p = self.pilot('models', stdout=write)
        os.close(write)
        for _ in range(3):
            p.send(dict(url=server.url))
        p.close()
        self.assertEqual(p.wait(), 0)

    def test_load(self):
        def load(server, model, url=None, **env):
            p = self.pilot('load', env=env)
            p.send(dict(url=url or server.url, model=model))  # stdin stays open
            self.assertEqual(p.wait(), 0, p.stderr())
            (answer,) = p.all()
            return answer

        server = Server(self, models=['google/gemma-3-4b'])
        found = dict(model='google/gemma-3-4b', url=server.url)
        self.assertEqual(load(server, 'gemma', server.url + '/v1'), found)
        self.assertEqual(server.paths.count('/api/v0/models'), 1)  # warm, once
        self.assertFalse(os.path.exists(self.lms))  # it is loaded already
        server.state = 'not-loaded'
        self.assertEqual(load(server, 'google/gemma-3-4b'), found)
        with open(self.lms) as f:
            self.assertEqual(f.read(), 'load google/gemma-3-4b --context-length 16384 -y\n')

        answer = load(server, 'qwen')
        self.assertEqual(list(answer), ['problem'])
        self.assertTrue(answer['problem'].startswith('No local model found. '))
        self.assertEqual(load(server, 'qwen', 'http://127.0.0.1:9'), answer)
        self.assertEqual(list(load(server, 5)), ['problem'])
        # no url: the two addresses on this computer
        p = self.pilot('load', env=dict(STAND_INS=f'9 {server.port}'))
        p.send(dict(url=None, model='gemma'))
        self.assertEqual(p.wait(), 0)
        self.assertEqual(
            p.all(), [dict(model='google/gemma-3-4b', url='http://127.0.0.1:11434')]
        )

    def test_nothing_after_the_end(self):
        read, write = os.pipe()
        out = pilot._Out(write)
        out.say('Ada', q='', pick='x')
        out.end(lambda: dict(end=1))
        out.say('Ada', q='', pick='late')
        out.end(lambda: dict(end=2))
        self.assertTrue(out.written.wait(WAIT))
        os.close(write)
        with os.fdopen(read, 'rb') as f:
            self.assertEqual(f.read(), b'{"say": {"q": "", "pick": "x"}}\n{"end": 1}\n')

    def test_models_ends_its_output(self):
        with open(os.devnull, 'wb') as f:
            out = pilot._Out(f.fileno())
            pilot._models([], out)
            self.assertTrue(out.written.wait(WAIT))

    def test_a_line_is_written_whole_or_not_at_all(self):
        read, write = os.pipe()
        real = os.write
        # a write may take only a part of what it is given
        with mock.patch.object(pilot.os, 'write', lambda fd, data: real(fd, data[:3])):
            out = pilot._Out(write)
            out.end(lambda: dict(end='all of it'))
            self.assertTrue(out.written.wait(WAIT))
        os.close(write)
        with os.fdopen(read, 'rb') as f:
            self.assertEqual(f.read(), b'{"end": "all of it"}\n')
        # whatever is wrong with stdout, the pilot does not wait for it
        with open(os.devnull, 'rb') as f:
            out = pilot._Out(f.fileno())
            out.end(lambda: dict(end=1))
            self.assertTrue(out.written.wait(WAIT))


if __name__ == '__main__':
    unittest.main()

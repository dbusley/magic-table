"""Cloud models with your own key (specs 051 and 052). Stand-in servers on free ports of this computer and a
made up key. Nothing here may reach a real service, LM Studio or Ollama."""

import contextlib, glob, gzip, http.client, io, json, os, re, socket, ssl, sys, tempfile, threading
import time, types, unittest, urllib.error, urllib.parse, urllib.request, warnings
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import advice, attacks, bench, formats, measure, play, prompts, several, steps

DECK = os.path.join(ROOT, 'decks', 'red.txt')
# made up, and unlike the key of any service
KEY = 'Zq7pWm3xKt9vBn5hRd2jLs8fGy4c'
MESSAGES = [{'role': 'user', 'content': 'question'}]
ASK = '? CHOOSE one  [choose 1..1]\n    #0 Test Shock\n    #1 Test Bear\n>>> DECISION D4'
GOOD = '{"reason": "fine", "choice": [1], "plan": "go on"}'
TEMPERATURE_REFUSED = "Unsupported value: 'temperature' does not support 0.3 with this model."
FIELD_REFUSED = "'max_tokens' is not supported. Use 'max_completion_tokens' instead."
NOTE = (
    'NAME does not take a temperature, so it is left out. '
    'Its answers may vary more or less than those of other models.'
)
real_fetch = play.fetch


def answer(content=GOOD, usage=(100, 10), finish='stop', **more):
    d = dict(choices=[dict(message=dict(content=content), finish_reason=finish)], **more)
    if usage:
        d['usage'] = dict(prompt_tokens=usage[0], completion_tokens=usage[1])
    return 200, {}, json.dumps(d).encode()


def refuse(status, text='no', headers=None, **error):
    return status, headers or {}, json.dumps({'error': dict(message=text, **error)}).encode()


class Listener(ThreadingHTTPServer):
    daemon_threads = False  # so that server_close waits for them
    # six seats at once: with the usual 5, a slow computer can drop one before it is counted
    request_queue_size = 64

    def handle_error(self, request, client_address):
        pass


class Server:
    """A stand-in service. `script` gives (status, headers, body) for each request, one after the
    other, and its last entry is repeated."""

    def __init__(self, test, *script):
        self.script, self.requests = list(script) or [answer()], []
        self.lock = threading.Lock()
        server = self

        class Handler(BaseHTTPRequestHandler):
            timeout = 20

            def log_message(self, *a):
                pass

            def one(self):
                body = self.rfile.read(int(self.headers.get('Content-Length') or 0))
                with server.lock:
                    seen = types.SimpleNamespace(
                        method=self.command,
                        path=self.path,
                        headers=dict(self.headers.items()),
                        body=json.loads(body) if body else None,
                    )
                    server.requests.append(seen)
                    step = server.script[0]
                    if len(server.script) > 1:
                        server.script.pop(0)
                if callable(step):
                    step = step(seen)
                status, headers, out = step
                self.send_response(status)
                for k, v in headers.items():
                    self.send_header(k, v)
                self.send_header('Content-Length', str(len(out)))
                self.end_headers()
                self.wfile.write(out)

            do_GET = do_POST = do_CONNECT = one

        self.httpd = Listener(('127.0.0.1', 0), Handler)
        serving = threading.Thread(target=self.httpd.serve_forever, args=(0.01,), daemon=True)
        serving.start()
        # the last one runs first
        test.addCleanup(self.httpd.server_close)
        test.addCleanup(serving.join, 20)
        test.addCleanup(self.httpd.shutdown)
        self.url = f'http://127.0.0.1:{self.httpd.server_address[1]}'

    def bodies(self):
        return [r.body for r in self.requests]


class Base(unittest.TestCase):
    """No proxies, no real model servers, and waits that only take note."""

    def setUp(self):
        self.lm, self.ollama, self.fetched, self.waits = None, None, [], []
        env = {k: v for k, v in os.environ.items() if not k.lower().endswith('_proxy')}
        nap, mine = time.sleep, threading.current_thread()

        def sleep(s):
            # the patch is for every thread: one that an earlier test left behind must not count
            if threading.current_thread() is mine:
                self.waits.append(s)
            nap(min(s, 0.005))

        def fetch(req, timeout):
            url = req if isinstance(req, str) else req.full_url
            self.fetched.append(req)
            u = urllib.parse.urlsplit(url)
            stand = {1234: self.lm, 11434: self.ollama}.get(u.port)
            if not stand:
                raise OSError('no real model server in a test')
            new = stand.url + u.path
            if isinstance(req, str):
                return real_fetch(new, timeout)
            return real_fetch(urllib.request.Request(new, req.data, req.headers), timeout)

        connect = socket.create_connection

        def near(address, *a, **k):
            # whatever goes wrong, nothing leaves this computer or reaches a real model server
            if address[0] not in ('127.0.0.1', '::1', 'localhost') or address[1] in (1234, 11434):
                raise OSError('not in a test')
            return connect(address, *a, **k)

        for patch in (
            mock.patch.object(socket, 'create_connection', near),
            mock.patch.dict(os.environ, env, clear=True),
            mock.patch.object(play.time, 'sleep', sleep),
            mock.patch.object(play, 'fetch', fetch),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        # after the patches, so that it runs before they are lifted
        self.addCleanup(self.join_new, set(threading.enumerate()))

    def join_new(self, before):
        """Waits for the threads started since `before`. One that is left would call what the next
        test has patched, and between two tests the real address of a local model."""
        new = [t for t in threading.enumerate() if t not in before]
        for t in new:
            t.join(20)
        self.assertEqual([t.name for t in new if t.is_alive()], [], 'left running')

    def folder(self):
        t = tempfile.TemporaryDirectory(prefix='with space ')
        self.addCleanup(t.cleanup)
        return os.path.realpath(t.name)

    def cloud(self, url, limit=300, name='NAME', key=KEY, max_tokens=3000):
        return play.Cloud(url, name, key, max_tokens, play.Bill(limit))

    def ask(self, cloud, temp=0.3):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            try:
                return types.SimpleNamespace(reply=cloud.ask(MESSAGES, temp), lost='', out=out)
            except play.Lost as e:
                return types.SimpleNamespace(reply=None, lost=str(e), out=out)


class Table:
    """A stand-in for the table: every seat is asked `turns` times. The game is over when all of
    them have been, so that no result depends on which seat is faster."""

    def __init__(self, turns=2):
        self.turns, self.folder, self.seats = turns, None, set()
        self.asked, self.done = {}, set()
        self.lock = threading.Lock()

    def send(self, seat, *cmds):
        if cmds == ('deck',):
            return (
                '20 Test Shock | {R} | Instant | Sample.\n'
                '20 Test Bear | {G} | Creature - Bear | 2/2 | \n'
            )
        if cmds and cmds[0].startswith(('card ', 'facts', 'mana')):
            return ''
        with self.lock:
            k = self.asked[seat.name] = self.asked.get(seat.name, 0) + 1
            if k > self.turns:
                self.done.add(seat.name)
                if self.done >= self.seats:
                    with open(os.path.join(self.folder, 'result.txt'), 'w') as f:
                        f.write('seed 1\nGAME OVER. Winner: Ada on turn 5 | Ben lost\n')
                return 'THE GAME IS OVER'
        # a question of its own each time, so that no answer is taken off the menu
        return ASK.replace('CHOOSE one', f'CHOOSE one, number {k},')


class Runs(Base):
    """play.main() with real games, pilots and recorder, and stand-ins for Java and the table."""

    def play(
        self,
        *argv,
        ada='cloud:NAME',
        ben='ai',
        url=None,
        key='env',
        home=None,
        table=None,
        env=None,
        one_game=None,
    ):
        home = home or self.folder()
        table = table or Table()
        argv = ['play.py', DECK, DECK, '--no-view', '--ada', ada, '--ben', ben, *argv]
        if url:
            argv += ['--url', url]
        environ = dict(env or {})
        if key == 'env':
            argv += ['--key-env', 'TEST_KEY_VARIABLE']
            environ.setdefault('TEST_KEY_VARIABLE', KEY)
        seen = types.SimpleNamespace(cmds=[], children=[], stdin=b'', home=home, table=table)
        seen.readied = 0

        def ready():
            seen.readied += 1

        order = []

        def popen(cmd, stdin, stdout, stderr):
            order.append(os.path.basename(os.path.dirname(stdout.name)))
            stderr.close()
            stdout.write('ready\n')
            stdout.close()
            seen.cmds.append(cmd)
            seen.children.append(dict(os.environ))
            table.folder = os.path.dirname(stdout.name)
            table.asked, table.done = {}, set()
            pilots = (('Ada', ada), ('Ben', ben))
            table.seats = {n for n, w in pilots if w not in ('ai', 'me')}
            if ada == ben == 'ai':  # nobody would ask the table, so the game ends at once
                with open(os.path.join(table.folder, 'result.txt'), 'w') as f:
                    f.write('GAME OVER. Winner: Ada on turn 1')

            class In(io.BytesIO):
                def close(inner):
                    seen.stdin += inner.getvalue()
                    super().close()

            return types.SimpleNamespace(stdin=In(), poll=lambda: None, kill=lambda: None)

        out, code = io.StringIO(), None
        patches = [
            mock.patch.object(sys, 'argv', argv),
            mock.patch.object(play, 'H', home),
            mock.patch.object(play.runtime, 'ready', ready),
            mock.patch.object(play.runtime, 'command', lambda *a: ['stand-in', *map(str, a)]),
            mock.patch.object(play.subprocess, 'Popen', popen),
            mock.patch.object(play.Seat, 'send', lambda s, *c: table.send(s, *c)),
            mock.patch.dict(os.environ, environ),
        ]
        if one_game:
            patches.append(mock.patch.object(play, 'one_game', one_game))
        with contextlib.ExitStack() as stack, warnings.catch_warnings():
            warnings.simplefilter('ignore', ResourceWarning)
            for patch in patches:
                stack.enter_context(patch)
            before = set(threading.enumerate())
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                try:
                    play.main()
                except SystemExit as e:
                    code = str(e)
                finally:
                    # a seat can still be waiting for its model: not after the patches are gone
                    self.join_new(before)
            seen.environ_left = dict(os.environ)
        seen.out, seen.exit = out.getvalue(), code
        games = os.path.join(home, 'games')
        # in the order of playing. Names do not give it: two games of one second differ by a port.
        seen.games = sorted(os.listdir(games), key=order.index) if os.path.isdir(games) else []
        seen.records = bench.load(os.path.join(home, 'benchmarks'))
        seen.summaries = []
        for path in (os.path.join(games, g, 'summary.json') for g in seen.games):
            if os.path.exists(path):
                with open(path, encoding='utf-8') as f:
                    seen.summaries.append(json.load(f))
        return seen

    def files(self, home):
        """The text of every file of a run, unpacked."""
        texts = []
        for path in glob.glob(os.path.join(glob.escape(home), '**'), recursive=True):
            if os.path.isfile(path):
                opened = gzip.open if path.endswith('.gz') else open
                with opened(path, 'rt', encoding='utf-8') as f:
                    texts.append(os.path.basename(path) + '\n' + f.read())
        return '\n'.join(texts)


class Start(Runs):
    def refused(self, message, *argv, **kw):
        # one stand-in serves every case: starting one each time is slow
        server = self.server = getattr(self, 'server', None) or Server(self)
        kw.setdefault('url', server.url)
        r = self.play(*argv, **kw)
        self.assertEqual(r.exit, message, (argv, kw))
        self.assertEqual((server.requests, self.fetched, r.games, r.cmds), ([], [], [], []))
        self.assertEqual(r.readied, 0)
        self.assertNotIn(KEY, r.out + str(r.exit))
        return r

    def test_refusals(self):
        name = 'Name the model, for example --ada cloud:NAME. The service\'s website lists them.'
        for ada in ('cloud', 'cloud:', 'cloud:  '):
            self.refused(name, ada=ada)
        self.refused(name, ben='cloud:')
        no_url = 'A cloud: seat needs --url, the address of the service.'
        self.refused(no_url, url='')
        one = 'A cloud: seat needs the key, with --key-env or --key-file, not both.'
        self.refused(one, key=None)
        self.refused(one, '--key-file', KEY)
        unused = '--key-env, --key-file and --max-calls are only for a cloud: seat.'
        self.refused(unused, ada='ai', key='env', url=None)
        self.refused(unused, '--key-file', KEY, ada='ai', key=None)
        self.refused(unused, '--max-calls', '5', ada='ai', key=None)
        self.refused(unused, '--max-calls', '300', ada='local', key=None)
        for bad in ('0', '-1', 'x', '1.5', '', KEY, '9' * 5000):
            server = Server(self)
            r = self.play('--max-calls', bad, url=server.url)
            self.assertEqual(r.exit, '2', bad)
            self.assertIn('argument --max-calls: must be a whole number, 1 or more', r.out)
            if len(bad) > 3:
                self.assertNotIn(bad, r.out)
            self.assertEqual((server.requests, r.games), ([], []))

        https = '--url must be https, unless the server is on this computer.'
        parts = '--url must not have a user name, a password, a ? or a #.'
        for url in (
            'http://127.evil.example',
            'http://127.0.0.1.evil.example/v1',
            'http://api.example.invalid',
            'http://10.0.0.1',
            'http://0.0.0.0',
            'ftp://127.0.0.1',
            'file://localhost/x',
            '127.0.0.1:8000',
            KEY,
            'https://',
            'https:///v1',
            'https://[::1',
            'https://[::1]evil.example',
            'https://api.example.invalid:port',
            'https://api.example.invalid:99999',
            'https://api%2eexample.invalid',
            'https://api.example.invalid\\evil.invalid',
            'https://api.example.invalid/v 1',
            'https://api.example.invalid/\x1b[2J',
            'http://localhost\t.example.invalid',
        ):
            self.refused(https, url=url)
        for url in (
            f'https://user:{KEY}@api.example.invalid',
            f'https://{KEY}@api.example.invalid',
            'http://u@127.0.0.1',
            f'https://api.example.invalid/v1?key={KEY}',
            'https://api.example.invalid/v1?',
            f'https://api.example.invalid/#{KEY}',
            'https://api.example.invalid#',
        ):
            self.refused(parts, url=url)

        unset = 'The variable named by --key-env is not set.'
        self.refused(unset, '--key-env', KEY, key=None)
        self.refused(unset, '--key-env', '', key=None)
        unread = 'The file given with --key-file cannot be read.'
        for path in (KEY, '', self.folder(), 'a\0b'):
            self.refused(unread, '--key-file', path, key=None)
        short = (
            'That is not a key: it needs at least 8 characters, '
            'all printable ASCII and without spaces.'
        )
        keys = ['', '1234567', ' 1234567 \n', 'two words', 'line\nbreak']
        keys += ['clé-secrète', 'a\x7f' * 5]
        for bad in keys:
            self.refused(short, env={'TEST_KEY_VARIABLE': bad})
        folder = self.folder()
        for i, bad in enumerate((b'', b'1234567\n', b'\xff' * 20, b'two words\n', b'x' * 70000)):
            path = os.path.join(folder, str(i))
            with open(path, 'wb') as f:
                f.write(bad)
            self.refused(short, '--key-file', path, key=None)

        # eight characters, and white space around them, are a key
        near = ('http://127.0.0.1', 'http://[::1]', 'http://localhost', 'HTTP://LocalHost:8/v1')
        for url in near:
            r = self.play(url=url, env={'TEST_KEY_VARIABLE': ' 12345678\n'}, one_game=no_game)
            self.assertIsNone(r.exit, url)
        far = ('https://api.example.invalid/v1', 'https://[2001:db8::1]:5')
        for url in ('http://127.8.9.1:5', *far):
            r = self.play(url=url, one_game=no_game)
            self.assertIsNone(r.exit, url)
        path = os.path.join(folder, 'key')
        with open(path, 'w') as f:
            f.write(f'  {KEY}\n\n')
        r = self.play('--key-file', path, key=None, url='http://localhost', one_game=no_game)
        self.assertIsNone(r.exit)

    def test_key_file_outside(self):
        inside = 'The file given with --key-file is in this folder. Keep the key outside it.'
        home, away = self.folder(), self.folder()
        os.makedirs(os.path.join(home, 'a', 'b'))
        kept = os.path.join(away, 'key')
        deep = os.path.join(home, 'a', 'b', 'key')
        for path in (kept, deep, os.path.join(home, 'key')):
            with open(path, 'w') as f:
                f.write(KEY)
        os.symlink(deep, os.path.join(away, 'link-in'))
        os.symlink(os.path.join(home, 'a'), os.path.join(away, 'folder-in'))
        os.symlink(kept, os.path.join(home, 'link-out'))
        os.symlink(home, os.path.join(away, 'home'))
        cases = [
            os.path.join(home, 'key'),
            deep,
            os.path.join(away, 'link-in'),
            os.path.join(away, 'folder-in', 'b', 'key'),
            os.path.join(away, 'home', 'key'),
            os.path.join(home, 'link-out'),
            os.path.join(away, 'folder-in', '..', 'key'),
        ]
        head, tail = os.path.split(home)
        swapped = os.path.join(head, tail.swapcase(), 'key')
        if os.path.exists(swapped):  # the disk ignores capitals
            cases.append(swapped)
        for path in cases:
            server = Server(self)
            r = self.play('--key-file', path, key=None, url=server.url, home=home)
            self.assertEqual(r.exit, inside, path)
            self.assertEqual((server.requests, r.games), ([], []))
        previous = os.getcwd()
        self.addCleanup(os.chdir, previous)
        os.chdir(home)
        r = self.play('--key-file', 'key', key=None, url='http://localhost', home=home)
        self.assertEqual(r.exit, inside)
        os.chdir(previous)
        r = self.play('--key-file', kept, key=None, url='http://localhost', one_game=no_game)
        self.assertIsNone(r.exit)

    def test_says_what_leaves(self):
        line = (
            '{0}: {1}. Every prompt of this seat leaves this computer and goes to '
            'a server on this computer, which may pass it on: '
            'the board, {0}\'s hand and {0}\'s deck. '
            'At most {2} calls in this run.'
        )
        before = []

        def first(seen):
            before.append(sys.stdout.getvalue())
            return answer()

        server = Server(self, first)
        r = self.play(ben='cloud:other', url=server.url)
        self.assertIsNone(r.exit)
        for text in (line.format('Ada', 'NAME', 300), line.format('Ben', 'other', 300)):
            self.assertIn(text + '\n', before[0])
            self.assertEqual(r.out.count(text), 1)
        r = self.play('--max-calls', '7', url=server.url, ada='ai', ben='cloud:NAME')
        self.assertIn(line.format('Ben', 'NAME', 7), r.out)
        self.assertNotIn('Ada: NAME. Every', r.out)
        # the same name in both seats: a line for each
        r = self.play(ben='cloud:NAME', url=server.url, one_game=no_game)
        self.assertIn(line.format('Ada', 'NAME', 300), r.out)
        self.assertIn(line.format('Ben', 'NAME', 300), r.out)
        r = self.play(url='https://API.example.invalid:8443/v1', one_game=no_game)
        self.assertIn(
            'Ada: NAME. Every prompt of this seat leaves this computer and goes to '
            "api.example.invalid: the board, Ada's hand and Ada's deck. "
            'At most 300 calls in this run.',
            r.out,
        )
        self.assertNotIn('pass it on', r.out)
        r = self.play(ada='cloud:NA\x1b\x07ME', url=server.url, one_game=no_game)
        self.assertIn('Ada: NA ME. Every prompt', r.out)
        self.assertNotIn('\x1b', r.out.splitlines()[0])
        flushed = []

        class Out(io.StringIO):
            def flush(inner):
                flushed.append(inner.getvalue())

        def one_game(*a, **k):
            # on a pipe, a line that was not flushed may still be waiting
            self.assertTrue(flushed and 'Every prompt' in flushed[0])
            return no_game(*a, **k)

        argv = ['play.py', DECK, DECK, '--no-view', '--ada', 'cloud:NAME', '--url', server.url]
        with (
            contextlib.redirect_stdout(Out()),
            mock.patch.object(sys, 'argv', argv + ['--key-env', 'K']),
            mock.patch.dict(os.environ, K=KEY),
            mock.patch.object(play, 'H', self.folder()),
            mock.patch.object(play.runtime, 'ready', lambda: None),
            mock.patch.object(play, 'one_game', one_game),
        ):
            play.main()


def no_game(a, k, models, show, label='', seed=None):
    return dict(winner='Ada', turns=1, detail='x', seats={})


class Calls(Runs):
    def test_request(self):
        for base, path in (
            ('', '/v1/chat/completions'),
            ('/', '/v1/chat/completions'),
            ('/v1', '/v1/chat/completions'),
            ('/v1/', '/v1/chat/completions'),
            ('/v1beta/openai', '/v1beta/openai/chat/completions'),
            ('/v1beta/openai/', '/v1beta/openai/chat/completions'),
        ):
            server = Server(self)
            cloud = self.cloud(server.url + base, name='Org/Exact-Name:1', max_tokens=77)
            self.assertEqual((server.requests, cloud.name), ([], 'Org/Exact-Name:1'))
            self.assertEqual(self.ask(cloud, 0.8).reply, GOOD)
            (r,) = server.requests
            self.assertEqual((r.method, r.path), ('POST', path), base)
            self.assertEqual(
                list(r.body.items()),
                [
                    ('model', 'Org/Exact-Name:1'),
                    ('messages', MESSAGES),
                    ('stream', False),
                    ('max_tokens', 77),
                    ('temperature', 0.8),
                ],
            )
            self.assertEqual(r.headers['Authorization'], 'Bearer ' + KEY)
            self.assertEqual(r.headers['User-Agent'], 'magic-table')
            self.assertEqual(r.headers['Content-Type'], 'application/json')
        self.assertEqual(self.fetched, [])
        self.assertIs(cloud.ollama, False)
        self.assertIs(cloud.temperature, True)
        self.assertEqual((cloud.problem, cloud.host), ('', 'a server on this computer'))
        self.assertFalse(hasattr(cloud, 'warm'))
        self.assertEqual(self.cloud('https://Api.Example.invalid:1/v1').host, 'api.example.invalid')
        # a call may take 300 seconds, and content of null is an empty reply
        opened = []
        server = Server(self, answer(None))
        cloud = self.cloud(server.url)
        real = cloud._open

        def opens(req, timeout):
            opened.append(timeout)
            return real(req, timeout=timeout)

        cloud._open = opens
        self.assertEqual(self.ask(cloud).reply, '')
        self.assertEqual(opened, [300])

    def test_no_redirect(self):
        for status in (300, 301, 302, 303, 307, 308):
            other = Server(self)
            for to in (other.url + '/v1/chat/completions', 'http://[bad', '/v1/again', None):
                headers = {'Location': to} if to else {}
                server = Server(self, (status, headers, b''))
                cloud = self.cloud(server.url)
                r = self.ask(cloud)
                self.assertEqual(
                    r.lost,
                    'a server on this computer sent the call to another address, '
                    'which is never followed. Check --url',
                    (status, to),
                )
                self.assertEqual((len(server.requests), other.requests), (1, []), (status, to))
                self.assertEqual(cloud._bill.calls, 1, (status, to))
        self.assertEqual(self.waits, [])

    def test_never_through_a_proxy(self):
        proxy = Server(self, (403, {}, b''))
        server = Server(self)
        with mock.patch.dict(os.environ, http_proxy=proxy.url, https_proxy=proxy.url):
            self.assertEqual(self.ask(self.cloud(server.url)).reply, GOOD)
            self.assertEqual((proxy.requests, len(server.requests)), ([], 1))
            # for another host the proxy of the settings is used, and it never sees the key
            cloud = self.cloud('https://api.example.invalid')
            r = self.ask(cloud)
        self.assertEqual((len(proxy.requests), cloud._bill.calls), (4, 4))
        self.assertIn('the model server stopped answering (', r.lost)
        self.assertEqual({x.method for x in proxy.requests}, {'CONNECT'})
        self.assertNotIn(KEY, repr([(x.path, x.headers) for x in proxy.requests]))

    def test_certificates_are_checked(self):
        made = []
        real = urllib.request.build_opener

        def build(*handlers):
            made.append(real(*handlers))
            return made[-1]

        with mock.patch.object(urllib.request, 'build_opener', build):
            self.cloud('https://api.example.invalid')
        (https,) = [h for h in made[-1].handlers if isinstance(h, urllib.request.HTTPSHandler)]
        context = https._context
        if context is not None:
            checks = (context.verify_mode, context.check_hostname)
            self.assertEqual(checks, (ssl.CERT_REQUIRED, True))

    def test_cloud_against_local(self):
        cloud = Server(self)
        self.lm = Server(self, models_or_answer)
        r = self.play('--save', ben='local', url=cloud.url)
        self.assertIsNone(r.exit)
        self.assertTrue(cloud.requests and self.lm.requests)
        for x in cloud.requests:
            self.assertEqual(x.headers['Authorization'], 'Bearer ' + KEY)
            self.assertEqual((x.path, x.body['model']), ('/v1/chat/completions', 'NAME'))
        sent = repr([(x.path, x.headers, x.body) for x in self.lm.requests])
        self.assertNotIn(KEY, sent)
        self.assertNotIn('Authorization', sent)
        self.assertIn('local: tiny at http://127.0.0.1:1234', r.out)
        self.assertEqual(r.records[0]['pilots'], ['cloud:NAME', 'local:tiny'])
        self.assertEqual(
            {n: x['model'] for n, x in r.summaries[0]['seats'].items()},
            {'Ada': 'NAME', 'Ben': 'tiny'},
        )
        self.assertNotIn('temperature', r.summaries[0]['seats']['Ben'])
        # the local model's server is looked for on this computer, and never at --url
        self.assertEqual({x.path for x in cloud.requests}, {'/v1/chat/completions'})


def models_or_answer(seen):
    if seen.method == 'GET':
        if seen.path == '/v1/models':
            return 200, {}, b'{"data": [{"id": "tiny"}]}'
        return 404, {}, b'{}'
    if seen.path == '/api/chat':
        return 200, {}, json.dumps({'message': {'content': GOOD}}).encode()
    return answer()


class Key(Runs):
    def test_hiding(self):
        for text, want in (
            (KEY, '[key]'),
            (f'a {KEY} b {KEY}', 'a [key] b [key]'),
            (KEY[:8], '[key]'),
            (KEY[-8:], '[key]'),
            (KEY[3:11], '[key]'),
            (KEY[:7], KEY[:7]),
            (KEY[-7:] + ' ' + KEY[:7], KEY[-7:] + ' ' + KEY[:7]),
            (KEY.upper(), '[key]'),
            (KEY.lower()[:8], '[key]'),
            (KEY[:14] + ' and ' + KEY[14:], '[key] and [key]'),
            (KEY[14:] + KEY[:14], '[key]'),
            (''.join(f'\\u{ord(c):04x}' for c in KEY), '[key]'),
            (''.join(f'\\u{ord(c):04X}' for c in KEY[:8]), '[key]'),
            (''.join(f'\\\\u{ord(c):04x}' for c in KEY[:8]), '[key]'),
            ('x ' + KEY[:4] + '<think>hm</think>' + KEY[4:8] + ' y', 'x [key] y'),
            (
                KEY[:4] + '<think></think>' + ''.join(f'\\u{ord(c):04x}' for c in KEY[4:8]),
                '[key]',
            ),
            (f'<think>{KEY}</think> no', '<think>[key]</think> no'),
            (KEY[:4] + '\\n' + KEY[4:8], KEY[:4] + '\\n' + KEY[4:8]),
            ('an ordinary reply', 'an ordinary reply'),
            ('', ''),
        ):
            self.assertEqual(play._hide(text, KEY), want, text)
        # a key with characters that JSON and repr escape
        key = 'ab/cd"ef\\gh\\nij'
        self.assertEqual(play._hide('x ab\\/cd\\"ef\\\\gh y', key), 'x [key] y')
        self.assertEqual(play._hide('abcd\\nfgh', 'abcdnfgh'), 'abcd\\nfgh')
        # a real line break, which the log writes as backslash and n
        self.assertEqual(play._hide('<abcdef\nghij>', 'abcdef\\nghij'), '<[key]>')

    def echo(self):
        """A service that repeats the key, whole and in parts of 8 characters, in every way."""
        part = KEY[5:13]
        escaped = ''.join(f'\\u{ord(c):04x}' for c in KEY)
        replies = [
            answer(f'no json, but {KEY} and {part}'),
            answer('{"choice": [9], "plan": "' + escaped + '"}'),
            answer(
                '{"choice": [1], "reason": "see '
                + KEY
                + ' '
                + escaped
                + '", "plan": "keep '
                + part
                + ' and '
                + KEY[:4]
                + '<think></think>'
                + KEY[4:8]
                + '"}'
            ),
        ]
        return replies, part, escaped

    def test_repeated_key_is_hidden(self):
        replies, part, escaped = self.echo()
        for error in (
            refuse(400, f'bad key {KEY} {part}'),
            refuse(400, 'x' * 190 + KEY),
            refuse(500, escaped),
            refuse(400, 'split', type=KEY, code=part),
            (401, {}, KEY.encode()),
            (302, {'Location': f'https://{KEY}.example.invalid/{KEY}'}, b''),
        ):
            server = Server(self, *replies, error)
            r = self.play('--save', '--show', url=server.url, table=Table(turns=5))
            sent = repr([x.body for x in server.requests])
            self.assertEqual(len(server.requests) > 3, True, error)
            text = r.out + self.files(r.home) + sent + repr(r.records) + repr(r.summaries)
            # also what a reader of JSON would make of it
            for blob in (text, json.dumps(r.summaries)):
                decoded = blob.replace('\\\\', '\\').encode().decode('unicode_escape', 'replace')
                for found in (KEY, part, KEY[:8], escaped, KEY.upper()):
                    self.assertNotIn(found, blob, error)
                    if found != escaped:
                        self.assertNotIn(found, decoded, error)
            self.assertIn('[key]', self.files(r.home))
            self.assertIn('[key]', sent)
            self.assertIn('[key]', r.out)
            self.assertEqual(r.summaries[-1]['winner'], 'void')

    def test_exception_text(self):
        # only for a failed connection, and hidden
        for error, why in (
            (urllib.error.URLError(f'refused {KEY}\n{KEY[:9]}'), 'refused [key] [key]'),
            (ConnectionResetError(f'reset by {KEY}'), 'reset by [key]'),
            (urllib.error.URLError('y' * 300), 'y' * 200),
            (urllib.error.URLError(socket.timeout(KEY)), 'no answer in time'),
            (socket.timeout(KEY), 'no answer in time'),
            (http.client.BadStatusLine(KEY), 'the answer was not in the expected format'),
            (
                ValueError(f"Invalid header value b'Bearer {KEY}'"),
                'the answer was not in the expected format',
            ),
            (RuntimeError(KEY), 'the answer was not in the expected format'),
        ):
            cloud = self.cloud('https://api.example.invalid')
            tried = []

            def open(req, timeout, error=error):
                tried.append(req)
                raise error

            cloud._open = open
            r = self.ask(cloud)
            self.assertEqual((len(tried), cloud._bill.calls), (4, 4), why)
            self.assertEqual(r.lost, f'the model server stopped answering ({why})')
            self.assertEqual(cloud.problem, r.lost)

    def test_children_do_not_get_it(self):
        server = Server(self)
        r = self.play('--save', url=server.url)
        self.assertEqual(len(r.children), 1)
        for env in (*r.children, r.environ_left):
            self.assertNotIn('TEST_KEY_VARIABLE', env)
            self.assertNotIn(KEY, repr(env))
        self.assertNotIn(KEY, repr(r.cmds))
        self.assertNotIn(KEY.encode(), r.stdin)
        # and for the programs that the system starts, not only for os.environ
        with mock.patch.dict(os.environ, TEST_KEY_VARIABLE=KEY):
            self.assertEqual(play.cloud_key('TEST_KEY_VARIABLE', None), KEY)
            code = 'import os; print(os.environ.get("TEST_KEY_VARIABLE"))'
            child = play.subprocess.run(
                [sys.executable, '-I', '-c', code],
                capture_output=True,
                text=True,
            )
        self.assertEqual(child.stdout, 'None\n')


class Fields(Runs):
    def test_temperature_left_out(self):
        for status in (400, 422):
            server = Server(self, refuse(status, TEMPERATURE_REFUSED), answer())
            cloud = self.cloud(server.url)
            r = self.ask(cloud)
            self.assertEqual((r.reply, r.out.getvalue()), (GOOD, NOTE + '\n'))
            self.assertEqual(self.ask(cloud).out.getvalue(), '')
            self.assertEqual(
                ['temperature' in b for b in server.bodies()], [True, False, False], status
            )
            self.assertEqual(server.bodies()[0]['messages'], server.bodies()[1]['messages'])
            self.assertFalse(cloud.temperature)
            self.assertEqual(cloud._bill.calls, 3)
        self.assertEqual(self.waits, [])
        # a second refusal is an ordinary one
        server = Server(self, refuse(400, TEMPERATURE_REFUSED))
        r = self.ask(self.cloud(server.url))
        self.assertEqual(
            r.lost,
            'a server on this computer refused the call (HTTP 400): ' + TEMPERATURE_REFUSED,
        )
        self.assertEqual(len(server.requests), 2)
        # other numbers are not this
        for status, said in ((404, 'has no model named'), (409, 'refused the call')):
            server = Server(self, refuse(status, TEMPERATURE_REFUSED + FIELD_REFUSED))
            self.assertIn(said, self.ask(self.cloud(server.url)).lost)
            self.assertEqual(len(server.requests), 1)
        # two seats with one model, refused at the same time: one note
        arrived = threading.Barrier(2)

        def together(seen):
            if 'temperature' in seen.body:
                arrived.wait(10)
                return refuse(400, TEMPERATURE_REFUSED)
            return answer()

        server = Server(self, together)
        cloud = self.cloud(server.url)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            threads = [threading.Thread(target=cloud.ask, args=(MESSAGES,)) for _ in range(2)]
            for t in threads:
                t.start()
            for t in threads:
                t.join(20)
        self.assertEqual((out.getvalue(), len(server.requests)), (NOTE + '\n', 4))

        def picky(seen):
            if 'temperature' in seen.body:
                return refuse(400, '`Temperature` may not be set.')
            return answer()

        server = Server(self, picky)
        r = self.play('--save', '--games', '2', url=server.url)
        self.assertEqual(r.out.count(NOTE), 1)
        self.assertEqual(['temperature' in b for b in server.bodies()], [True] + [False] * 4)
        for s in r.summaries:
            self.assertEqual(list(s['seats']['Ada'])[-1], 'temperature')
            self.assertEqual(s['seats']['Ada']['temperature'], 'left out')
        self.assertEqual(r.records[0]['cloud']['no_temperature'], ['NAME'])
        self.assertIn('with help, votes 1, no temperature: ', r.out)
        # one that takes it
        server = Server(self)
        r = self.play('--save', url=server.url)
        self.assertEqual(r.summaries[0]['seats']['Ada']['temperature'], 'sent')
        self.assertEqual(r.records[0]['cloud']['no_temperature'], [])
        self.assertNotIn('no temperature', r.out)
        self.assertNotIn('does not take', r.out)
        # with votes, the service's own temperature is used
        server = Server(self, picky)
        r = self.play('--votes', '3', url=server.url, table=Table(turns=1))
        self.assertEqual([b.get('temperature') for b in server.bodies()], [0.8, None, None])
        # each model learns for itself, and the record names those that refuse
        server = Server(self, lambda x: picky(x) if x.body['model'] == 'other' else answer())
        r = self.play('--save', ben='cloud:other', url=server.url)
        self.assertEqual(r.records[0]['cloud']['no_temperature'], ['other'])
        self.assertEqual(r.summaries[0]['seats']['Ada']['temperature'], 'sent')
        self.assertEqual(r.summaries[0]['seats']['Ben']['temperature'], 'left out')

    def test_fields_under_a_lock(self):
        server = Server(self, refuse(400, TEMPERATURE_REFUSED), answer())
        cloud = self.cloud(server.url, name='NA\x1b\x07ME')
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            asking = threading.Thread(target=cloud.ask, args=(MESSAGES,))
            with cloud._lock:
                asking.start()
                asking.join(0.3)
                self.assertTrue(asking.is_alive())
                self.assertEqual((cloud.temperature, out.getvalue()), (True, ''))
            asking.join(20)
        self.assertEqual(out.getvalue(), NOTE.replace('NAME', 'NA ME') + '\n')

    def test_max_completion_tokens(self):
        for status in (400, 422):
            server = Server(self, refuse(status, FIELD_REFUSED), answer())
            cloud = self.cloud(server.url, max_tokens=55)
            r = self.ask(cloud)
            self.assertEqual((r.reply, r.out.getvalue()), (GOOD, ''))
            self.ask(cloud)
            first, *later = server.bodies()
            self.assertEqual(first['max_tokens'], 55)
            self.assertNotIn('max_completion_tokens', first)
            for body in later:
                self.assertEqual(
                    list(body),
                    ['model', 'messages', 'stream', 'max_completion_tokens', 'temperature'],
                )
                self.assertEqual(body['max_completion_tokens'], 55)
            self.assertEqual(len(later), 2)

        def both(seen):
            if 'max_tokens' in seen.body:
                return refuse(400, FIELD_REFUSED)
            if 'temperature' in seen.body:
                return refuse(400, TEMPERATURE_REFUSED)
            return answer()

        def reversed_(seen):
            if 'temperature' in seen.body:
                return refuse(400, TEMPERATURE_REFUSED)
            if 'max_tokens' in seen.body:
                return refuse(400, FIELD_REFUSED)
            return answer()

        def together(seen):
            if 'temperature' in seen.body or 'max_tokens' in seen.body:
                return refuse(400, TEMPERATURE_REFUSED + ' ' + FIELD_REFUSED)
            return answer()

        for service, calls in ((both, 3), (reversed_, 3), (together, 2)):
            server = Server(self, service)
            cloud = self.cloud(server.url)
            self.assertEqual(self.ask(cloud).reply, GOOD)
            self.assertEqual(len(server.requests), calls)
            self.assertEqual(
                list(server.bodies()[-1]), ['model', 'messages', 'stream', 'max_completion_tokens']
            )
        # names max_tokens only: it is never the other field
        server = Server(self, refuse(400, 'max_tokens is too large'))
        self.assertIn('max_tokens is too large', self.ask(self.cloud(server.url)).lost)
        self.assertEqual(len(server.requests), 1)
        self.assertNotIn('max_completion_tokens', server.bodies()[0])
        server = Server(self, refuse(400, FIELD_REFUSED))
        self.assertIn('refused the call', self.ask(self.cloud(server.url)).lost)
        self.assertEqual(len(server.requests), 2)
        server = Server(self)
        cloud = self.cloud(server.url)
        self.ask(cloud), self.ask(cloud)
        self.assertNotIn('max_completion_tokens', repr(server.bodies()))


HERE = 'a server on this computer'
NO_CREDIT = f'{HERE} says that this key has no credit left, or has reached its spending limit'
BUSY = f'{HERE} limits how fast this key may ask, and waiting did not help'
NO_MODEL = f'{HERE} has no model named NAME, or --url is not its address (HTTP %d)'
STOPPED = 'the model server stopped answering (%s)'
ROWS = [
    # what the service says, the message, the requests, the waits
    (refuse(402), NO_CREDIT, 1, []),
    (refuse(429, type='insufficient_quota'), NO_CREDIT, 1, []),
    (refuse(429, code='credit_balance_exhausted'), NO_CREDIT, 1, []),
    (refuse(429, code='project_spend_limit_exceeded'), NO_CREDIT, 1, []),
    (refuse(429, code='organization_usage_limit_exceeded'), NO_CREDIT, 1, []),
    (refuse(429, type='Billing_Error'), NO_CREDIT, 1, []),
    (
        refuse(
            429, type='rate_limit_error', details=dict(error_code='enforced_spend_limit_reached')
        ),
        NO_CREDIT,
        1,
        [],
    ),
    (refuse(401, code='quota'), NO_CREDIT, 1, []),
    (refuse(500, type='billing'), NO_CREDIT, 1, []),
    (refuse(400, 'Your Credit Balance is too low'), NO_CREDIT, 1, []),
    (refuse(400, 'You reached your specified workspace Spend Limit.'), NO_CREDIT, 1, []),
    (refuse(400, 'credit balance', code=400), NO_CREDIT, 1, []),
    (refuse(400, TEMPERATURE_REFUSED, code='quota'), NO_CREDIT, 1, []),
    ((429, {}, b'[{"error": {"message": "slow", "type": "quota"}}]'), NO_CREDIT, 1, []),
    (refuse(401), f'{HERE} refused the key (HTTP 401)', 1, []),
    (refuse(403, 'credit balance'), f'{HERE} refused the key (HTTP 403)', 1, []),
    (refuse(401, code='model_not_found'), f'{HERE} refused the key (HTTP 401)', 1, []),
    (refuse(404), NO_MODEL % 404, 1, []),
    ((404, {}, b'<html>'), NO_MODEL % 404, 1, []),
    (refuse(400, code='model_not_found'), NO_MODEL % 400, 1, []),
    (refuse(429, code='model_not_found'), NO_MODEL % 429, 1, []),
    (refuse(429), BUSY, 4, [5, 20, 60]),
    (refuse(429, 'spend limit, credit balance'), BUSY, 4, [5, 20, 60]),
    (refuse(429, headers={'Retry-After': '0'}), BUSY, 4, [0, 0, 0]),
    (refuse(429, headers={'Retry-After': '7'}), BUSY, 4, [7, 7, 7]),
    (refuse(429, headers={'Retry-After': '60'}), BUSY, 4, [60, 60, 60]),
    (refuse(429, headers={'Retry-After': '1.5'}), BUSY, 4, [1.5, 1.5, 1.5]),
    (refuse(429, headers={'Retry-After': '60.5'}), BUSY, 1, []),
    (refuse(429, headers={'Retry-After': '61'}), BUSY, 1, []),
    (refuse(429, headers={'Retry-After': '3600'}), BUSY, 1, []),
    (refuse(429, headers={'Retry-After': 'Fri, 01 Jan 2027'}), BUSY, 4, [5, 20, 60]),
    (refuse(429, headers={'Retry-After': '-5'}), BUSY, 4, [5, 20, 60]),
    (refuse(409, 'a\nconflict\x1b'), f'{HERE} refused the call (HTTP 409): a conflict', 1, []),
    # hidden before it is cut: the other way round, 5 characters of the key would be left
    (
        refuse(400, 'x' * 195 + KEY),
        f'{HERE} refused the call (HTTP 400): ' + 'x' * 195 + '[key]',
        1,
        [],
    ),
    (refuse(400, 'z' * 300), f'{HERE} refused the call (HTTP 400): ' + 'z' * 200, 1, []),
    ((413, {}, b'too large'), f'{HERE} refused the call (HTTP 413)', 1, []),
    ((422, {}, b'{"error": "text"}'), f'{HERE} refused the call (HTTP 422)', 1, []),
    ((400, {}, b'{"message": "plain"}'), f'{HERE} refused the call (HTTP 400): plain', 1, []),
    ((400, {}, b'{"error": {"message": 5}}'), f'{HERE} refused the call (HTTP 400)', 1, []),
    ((400, {}, b'[]'), f'{HERE} refused the call (HTTP 400)', 1, []),
    ((400, {}, b'"x"'), f'{HERE} refused the call (HTTP 400)', 1, []),
    (
        (400, {}, b'{"error": {"message": "a\\ud800b"}}'),
        f'{HERE} refused the call (HTTP 400): a?b',
        1,
        [],
    ),
    (refuse(408), STOPPED % 'HTTP 408: no', 4, [5, 20, 60]),
    (refuse(408, headers={'Retry-After': '7'}), STOPPED % 'HTTP 408: no', 4, [5, 20, 60]),
    ((500, {}, b'oops'), STOPPED % 'HTTP 500', 4, [5, 20, 60]),
    (refuse(503, 'overloaded'), STOPPED % 'HTTP 503: overloaded', 4, [5, 20, 60]),
    (refuse(529), STOPPED % 'HTTP 529: no', 4, [5, 20, 60]),
]  # fmt: skip
UNREADABLE = STOPPED % 'the answer was not in the expected format'
for body in (
    b'not json',
    b'\xff',
    b'[]',
    b'{}',
    b'{"error": {"message": "x"}}',
    b'{"choices": []}',
    b'{"choices": [{}]}',
    b'{"choices": [{"message": "x"}]}',
    b'[1]',
    b'"x"',
    b'{"choices": [1]}',
    b'{"choices": [{"message": {"content": [{"text": "x"}]}}]}',
):
    ROWS.append(((200, {}, body), UNREADABLE, 4, [5, 20, 60]))


class Wrong(Runs):
    def test_each_row(self):
        server = Server(self)
        for step, message, calls, waits in ROWS:
            server.script, server.requests = [step], []
            cloud = self.cloud(server.url)
            del self.waits[:]
            r = self.ask(cloud)
            seen = (r.lost, len(server.requests), self.waits)
            self.assertEqual(seen, (message, calls, waits), step)
            self.assertEqual((cloud.problem, cloud._bill.calls), (message, calls))
            # after that nothing more goes out
            self.assertEqual(self.ask(cloud).lost, message)
            self.assertEqual(len(server.requests), calls, step)

        # the body of an error cannot be read
        def broken(*a):
            raise http.client.IncompleteRead(b'')

        def open_(req, timeout):
            raise urllib.error.HTTPError(
                req.full_url, 401, KEY, {}, types.SimpleNamespace(read=broken, close=lambda: None)
            )

        cloud = self.cloud('https://api.example.invalid')
        cloud._open = open_
        self.assertEqual(self.ask(cloud).lost, 'api.example.invalid refused the key (HTTP 401)')
        # it gets better on the last try
        server = Server(self, refuse(500), refuse(429), (200, {}, b''), answer())
        cloud = self.cloud(server.url)
        del self.waits[:]
        self.assertEqual(self.ask(cloud).reply, GOOD)
        self.assertEqual((len(server.requests), self.waits, cloud.problem), (4, [5, 20, 60], ''))
        # no connection
        # refused by the connect itself: what a closed port does differs between systems
        cloud = self.cloud('http://127.0.0.1:9')
        refusal = ConnectionRefusedError(111, 'Connection refused')
        del self.waits[:]
        with mock.patch.object(socket, 'create_connection', side_effect=refusal) as connect:
            r = self.ask(cloud)
        self.assertEqual(connect.call_count, 4)
        self.assertRegex(r.lost, r'^the model server stopped answering \(.*refused.*\)$')
        self.assertEqual((cloud._bill.calls, self.waits), (4, [5, 20, 60]))
        # a certificate that cannot be checked, before and after the connection
        bad = ssl.SSLCertVerificationError(1, 'self signed')
        for error in (urllib.error.URLError(bad), bad):
            cloud = self.cloud('https://api.example.invalid')
            tried = []

            def open(req, timeout, error=error):
                tried.append(req)
                raise error

            cloud._open = open
            del self.waits[:]
            self.assertEqual(
                self.ask(cloud).lost,
                'the certificate of api.example.invalid could not be checked. With Python from '
                'python.org, run "Install Certificates.command" once',
            )
            self.assertEqual((len(tried), cloud._bill.calls, self.waits), (1, 1, []))
        # another failure of TLS is a lost connection
        cloud = self.cloud('https://api.example.invalid')
        tried = []

        def cut(req, timeout):
            tried.append(req)
            raise urllib.error.URLError(ssl.SSLError('handshake cut off'))

        cloud._open = cut
        del self.waits[:]
        self.assertIn('stopped answering (', self.ask(cloud).lost)
        self.assertEqual((len(tried), cloud._bill.calls, self.waits), (4, 4, [5, 20, 60]))
        # the limit, before anything is sent
        server = Server(self)
        cloud = self.cloud(server.url, limit=1)
        self.ask(cloud)
        self.assertEqual(
            self.ask(cloud).lost, 'the limit of 1 calls is reached. --max-calls allows more'
        )
        self.assertEqual((len(server.requests), cloud._bill.calls), (1, 1))
        # the limit also stops the tries
        server = Server(self, refuse(500))
        cloud = self.cloud(server.url, limit=2)
        self.assertEqual(
            self.ask(cloud).lost, 'the limit of 2 calls is reached. --max-calls allows more'
        )
        self.assertEqual(len(server.requests), 2)

    def test_ends_the_set(self):
        cases = [(refuse(402), NO_CREDIT), (refuse(401), None), (refuse(404), None)]
        cases += [(refuse(429), BUSY), ((302, {}, b''), None), (refuse(400), None)]
        cases += [(refuse(500), STOPPED % 'HTTP 500: no'), ((200, {}, b'x'), UNREADABLE)]
        cases += [(refuse(400, 'the server stopped'), None)]
        for step, message in cases:
            server = Server(self, answer(), answer(), step)
            r = self.play('--save', '--compare', '--games', '3', url=server.url)
            self.assertIsNone(r.exit)
            self.assertEqual(len(r.games), 2, step)  # the first pair's first game went well
            self.assertEqual([s['winner'] for s in r.summaries], ['Ada', 'void'])
            self.assertIn(f'\nCloud: {len(server.requests)} calls to ', r.out, step)
            said = [l for l in r.out.splitlines() if l.startswith('Stopping: ')]
            self.assertEqual(len(said), 1, step)
            if message:
                self.assertEqual(said[0], 'Stopping: ' + message)
            self.assertIn(said[0].removeprefix('Stopping: '), r.summaries[-1]['detail'])
            self.assertFalse(r.records[0]['finished'])
            self.assertEqual(r.records[0]['arms'][1]['void'], 1)

        # a certificate
        def open(*a, **k):
            raise urllib.error.URLError(ssl.SSLCertVerificationError())

        with mock.patch.object(play, '_opener', lambda local: types.SimpleNamespace(open=open)):
            r = self.play('--games', '3', url='https://api.example.invalid')
        self.assertEqual(len(r.games), 1)
        self.assertIn('Stopping: the certificate of api.example.invalid', r.out)
        # by the problem, not by the words: a game that is void for another reason goes on
        void = dict(winner='void', turns=0, detail='Ada: the model server stopped, or so', seats={})
        server = Server(self)
        given = []

        def one_game(a, k, models, show, label='', seed=None):
            given.append(models['cloud:NAME'])
            return dict(void, detail='stuck') if k == 1 else no_game(a, k, models, show)

        r = self.play('--games', '3', url=server.url, one_game=one_game)
        self.assertEqual((len(given), 'Stopping' in r.out), (3, False))

        # and a problem ends it, whatever the result says
        def gave_up(a, k, models, show, label='', seed=None):
            models['cloud:NAME'].problem = 'gone'
            return no_game(a, k, models, show)

        r = self.play('--save', '--games', '3', url=server.url, one_game=gave_up)
        self.assertEqual(r.out.count('Game '), 1)
        self.assertIn('Stopping: gone\n', r.out)
        self.assertFalse(r.records[0]['finished'])
        # a local model stays as it is
        r = self.play('--games', '3', ada='ai', key=None, one_game=lambda *a, **k: dict(void))
        self.assertIn('Stopping: the model server is not answering.\n', r.out)

    def test_after_a_lost_model_the_other_seat_sends_nothing(self):
        server = Server(self, refuse(401))
        bill = play.Bill(300)
        one, two = (play.Cloud(server.url, n, KEY, 1, bill) for n in ('a', 'b'))
        first = self.ask(one).lost
        self.assertEqual(self.ask(two).lost, first)
        self.assertEqual((len(server.requests), bill.calls), (1, 1))
        bill._stop('a later reason')
        self.assertEqual(self.ask(two).lost, first)


class Limit(Runs):
    def test_shared_by_both_seats(self):
        for limit in (1, 5):
            server = Server(self, answer(), refuse(500), answer())
            r = self.play(
                '--max-calls', str(limit), ben='cloud:other', url=server.url, table=Table(turns=50)
            )
            self.assertEqual(len(server.requests), limit)
            self.assertIn(f'Stopping: the limit of {limit} calls is reached.', r.out)
            self.assertIn(f'Cloud: {limit} call', r.out)
            self.assertEqual(r.summaries[0]['winner'], 'void')
        # many at once
        server = Server(self)
        bill = play.Bill(20)

        def run(name):
            cloud = play.Cloud(server.url, name, KEY, 1, bill)
            with contextlib.suppress(play.Lost):
                while True:
                    cloud.ask(MESSAGES)

        threads = [threading.Thread(target=run, args=(str(i),)) for i in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(20)
        self.assertEqual((len(server.requests), bill.calls), (20, 20))

    def test_counted_under_a_lock(self):
        bill = play.Bill(1000)
        interval = sys.getswitchinterval()
        self.addCleanup(sys.setswitchinterval, interval)
        sys.setswitchinterval(1e-6)

        def take():
            with contextlib.suppress(play.Lost):
                for _ in range(1000):
                    bill.take()
                    bill.add(dict(prompt_tokens=1, completion_tokens=2), True)

        threads = [threading.Thread(target=take) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(20)
        self.assertEqual(bill.calls, 1000)
        with bill._lock:
            waiting = threading.Thread(target=take)
            adding = threading.Thread(target=lambda: bill.add(None, False))
            waiting.start(), adding.start()
            waiting.join(0.05), adding.join(0.05)
            self.assertTrue(waiting.is_alive() and adding.is_alive())
        waiting.join(5), adding.join(5)

    def test_a_game_that_has_ended_sends_nothing(self):
        # the time limit ends a game while a seat waits to try again
        waiting, over = threading.Event(), threading.Event()
        threads = []
        server = Server(self, refuse(500))
        self.addCleanup(over.set)
        main, pause, looks = threading.current_thread(), time.sleep, []

        def nap(s):
            if s == 5:
                threads.append(threading.current_thread())
                waiting.set()
                over.wait(20)
                return
            if s == 1 and threading.current_thread() is main:
                # between the end of the game and the end of its process, the seat wakes up
                over.set()
                threads[0].join(20)
            pause(s)

        def clock():
            # the first look sets the end of the game. Later it is past, once the seat waits.
            looks.append(1)
            if len(looks) == 1:
                return 0
            waiting.wait(20)
            return 1000

        with (
            mock.patch.object(play.time, 'sleep', nap),
            mock.patch.object(play, 'minutes', lambda a: 1),
            mock.patch.object(play.time, 'monotonic', clock),
        ):
            r = self.play(url=server.url)
        self.assertEqual(r.summaries[0]['detail'], 'time limit of 1 minutes')
        self.assertEqual((len(server.requests), len(threads)), (1, 1))
        self.assertNotIn('Stopping', r.out)

    def test_nothing_after_ctrl_c(self):
        server = Server(self)
        kept = []

        def one_game(a, k, models, show, label='', seed=None):
            kept.append(models['cloud:NAME'])
            raise KeyboardInterrupt

        r = self.play(url=server.url, one_game=one_game)
        self.assertIn('Stopped early.', r.out)
        self.assertEqual(self.ask(kept[0]).reply, None)
        self.assertEqual(server.requests, [])

    def test_ctrl_c_while_a_seat_waits(self):
        waiting, wake = threading.Event(), threading.Event()
        threads = []
        server = Server(self, refuse(500))
        self.addCleanup(wake.set)
        main, pause = threading.current_thread(), time.sleep
        finish = play.viewer.Recorder.finish

        def nap(s):
            if s == 5:
                threads.append(threading.current_thread())
                waiting.set()
                wake.wait(20)
                return
            if threading.current_thread() is main and waiting.is_set() and not wake.is_set():
                raise KeyboardInterrupt
            pause(s)

        def written(recorder, result):
            wake.set()
            threads[0].join(20)
            finish(recorder, result)

        with (
            mock.patch.object(play.time, 'sleep', nap),
            mock.patch.object(play.viewer.Recorder, 'finish', written),
        ):
            r = self.play(url=server.url)
        self.assertIn('Stopped early.', r.out)
        self.assertIn('Cloud: 1 call to ', r.out)
        self.assertEqual((len(server.requests), len(threads)), (1, 1))

    def test_tokens_at_the_end(self):
        bill = play.Bill(300)
        for i in range(143):
            bill.take()
        self.assertEqual(
            bill.line('api.example.com'), 'Cloud: 143 calls to api.example.com, at most 300.'
        )
        bill.add(dict(prompt_tokens=512340, completion_tokens=21900), True)
        bill.add(dict(prompt_tokens=0, completion_tokens=0), True)
        bill.add(None, False)
        self.assertEqual(
            bill.line('api.example.com'),
            'Cloud: 143 calls to api.example.com, at most 300. 512,340 tokens sent, 21,900 '
            'received. 2 replies were cut off by --max-tokens. 1 answer did not say how many '
            'tokens it used.',
        )
        one = play.Bill(1)
        one.take()
        one.add('x', True)
        self.assertEqual(
            one.line('h'),
            'Cloud: 1 call to h, at most 1. 1 reply was cut off by --max-tokens. '
            '1 answer did not say how many tokens it used.',
        )
        one.add({}, False)
        self.assertIn('2 answers did not say how many tokens they used.', one.line('h'))
        for sent, received in ((3, 0), (0, 3)):
            bill = play.Bill(9)
            bill.add(dict(prompt_tokens=sent, completion_tokens=received), False)
            self.assertEqual(
                bill.line('h'),
                f'Cloud: 0 calls to h, at most 9. {sent} tokens sent, {received} received.',
            )
        for bad in (
            None,
            [],
            {'prompt_tokens': 1},
            {'completion_tokens': 1},
            {'prompt_tokens': -1, 'completion_tokens': 1},
            {'prompt_tokens': 1, 'completion_tokens': 1.5},
            {'prompt_tokens': True, 'completion_tokens': 1},
            {'prompt_tokens': '1', 'completion_tokens': 1},
        ):
            bill = play.Bill(9)
            bill.add(bad, False)
            self.assertEqual(
                bill.line('h'),
                'Cloud: 0 calls to h, at most 9. 1 answer did not say how many tokens it used.',
            )

        # after a full set, with what the service said
        server = Server(
            self,
            answer(usage=(1000, 7), finish='length'),
            answer(usage=None),
            (200, {}, b'x'),
            answer(),
        )
        r = self.play('--save', '--games', '2', url=server.url, table=Table(turns=2))
        line = (
            'Cloud: 5 calls to a server on this computer, at most 300. 1,200 tokens sent, 27 '
            'received. 1 reply was cut off by --max-tokens. 2 answers did not say how many tokens '
            'they used.'
        )
        lines = r.out.splitlines()
        self.assertIn(line, lines)
        at = lines.index(line)
        self.assertLess(next(i for i, l in enumerate(lines) if 'Ada, red' in l), at)
        self.assertLess(at, next(i for i, l in enumerate(lines) if l.startswith('Saved: ')))
        self.assertEqual(
            r.records[0]['cloud'],
            dict(calls=5, sent=1200, received=27, unknown=2, cut=1, no_temperature=[]),
        )
        self.assertEqual(
            list(r.records[0]['cloud']),
            ['calls', 'sent', 'received', 'unknown', 'cut', 'no_temperature'],
        )
        self.assertEqual(r.records[0]['schema'], 1)
        self.assertEqual(r.records[0]['pilots'], ['cloud:NAME', 'ai'])
        self.assertIsNone(r.records[0]['context'])
        self.assertIn('-NAME.json', os.listdir(os.path.join(r.home, 'benchmarks'))[0])
        self.assertIn(' NAME (Ada)  with help', r.out)
        # Ctrl+C
        server = Server(self)
        r = self.play(url=server.url, one_game=mock.Mock(side_effect=KeyboardInterrupt))
        self.assertIn('\nCloud: 0 calls to a server on this computer, at most 300.\n', r.out)
        # a lost model
        server = Server(self, refuse(401))
        r = self.play(url=server.url)
        self.assertIn('\nCloud: 1 call to a server on this computer, at most 300.\n', r.out)
        # the record is Ben's when only Ben is a model, and --compare takes a cloud model
        server = Server(self)
        r = self.play('--save', '--compare', ada='ai', ben='cloud:NAME', url=server.url)
        self.assertEqual([a['seat'] for a in r.records[0]['arms']], ['Ben', 'Ben'])
        self.assertEqual(r.records[0]['arms'][0]['calls'], 2)
        for argv in (('--save',), ('--compare',)):
            r = self.play(*argv, ada='ai', key=None)
            self.assertEqual(r.exit, f'{argv[0]} needs a local model in one of the seats.')


class Tools(Base):
    """The five tools that ask saved decisions (spec 052), each with a few of its real decisions."""

    ALL = (formats, several, advice, attacks, steps)
    # the decisions of a whole run with --samples 5
    WHOLE = {formats: 845, several: 2100, advice: 800, attacks: 2280, steps: 2280}
    ROW = ['case', 'format', 'sample']
    ASKED = ['replies', 'bad', 'picks', 'command', 'reason', 'plan']
    MARKS = ['strays', 'theirs', 'own_side', 'ended', 'seconds']
    LINE = {
        formats: ROW + ASKED + MARKS,
        several: ROW + ['label', 'mode'] + ASKED + MARKS + ['counts'],
        advice: ROW + ['label'] + ASKED + MARKS + ['counts'],
        attacks: ROW + ['label', 'mode'] + ASKED + MARKS + ['counts'],
        steps: ['case', 'format', *ASKED, *MARKS, 'label', 'mode', 'longest', 'asked']
        + ['sample', 'counts'],
    }

    @classmethod
    def setUpClass(cls):
        # read once: each run of a tool would read them twice
        cls.cases = {
            formats: formats.cases(prompts.FOLDER),
            several: several.cases(several.SAMPLE),
            advice: advice.cases(advice.SAMPLE),
            attacks: attacks.cases(),
            steps: steps.cases(),
        }

    def few(self, tool, whole=False):
        """The tool with its real cases. Unless `whole`, only a few of them are asked."""
        cases, real = self.cases[tool], tool._passes
        if tool is steps:
            # one with a question for the target and more after it, and one more
            two = [next(c for c in cases if len(c.targets) > 1), cases[-1]]
            cases = cases if whole else two
            passes = lambda samples: [(1, 'today'), (1, 'each')]
        else:
            passes = lambda sample, samples: [(n, f, c[:2]) for n, f, c in real(sample, samples)][
                :2
            ]
        stack = contextlib.ExitStack()
        stack.enter_context(mock.patch.object(tool, 'cases', lambda *a: cases))
        if not whole:
            stack.enter_context(mock.patch.object(tool, '_passes', passes))
        return stack

    def run_tool(
        self, tool, url, *argv, key=('--key-env', 'K'), model='NAME', whole=False, env=KEY
    ):
        r = types.SimpleNamespace(path=os.path.join(self.folder(), 'out.jsonl'), exit=None)
        argv = [*argv, '--out', r.path, *key]
        argv += ['--url', url] if url else []
        argv += ['--model', model] if model else []
        out = io.StringIO()
        environ = {} if env is None else {'K': env}
        with self.few(tool, whole), mock.patch.dict(os.environ, environ), warnings.catch_warnings():
            # LM Studio is asked for what it lacks, and Python warns about that when it likes
            warnings.simplefilter('ignore', ResourceWarning)
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                try:
                    r.code = tool.main(argv)
                except SystemExit as e:
                    r.exit = str(e.code)
            r.kept = 'K' in os.environ
        r.out, r.made = out.getvalue(), os.path.exists(r.path)
        r.text, r.rows = '', []
        if r.made:
            with open(r.path, encoding='utf-8') as f:
                r.text = f.read()
            r.rows = [json.loads(line) for line in r.text.splitlines()]
        return r

    def no_key(self, r):
        for i in range(len(KEY) - 7):
            self.assertNotIn(KEY[i : i + 8], r.out + r.text + str(r.exit))

    def line(self, calls, limit=300):
        s = '' if calls == 1 else 's'
        return f'Cloud: {calls} call{s} to a server on this computer, at most {limit}.'

    def test_each_tool_asks(self):
        for tool in self.ALL:
            with self.subTest(tool.__name__):
                before = []

                def first(seen):
                    before.append(sys.stdout.getvalue())
                    return models_or_answer(seen)

                self.lm = Server(self, models_or_answer)
                self.run_tool(tool, None, '--samples', '1', key=(), model='')
                server = Server(self, first)
                r = self.run_tool(tool, server.url, '--samples', '1')
                self.assertEqual((r.exit, r.code, r.kept), (None, 0, False), r.out)
                asked = [x.body['messages'] for x in self.lm.requests if x.method == 'POST']
                self.assertEqual([x['messages'] for x in server.bodies()], asked)
                self.assertGreater(len(asked), 3)
                for x in server.requests:
                    self.assertEqual((x.method, x.path), ('POST', '/v1/chat/completions'))
                    self.assertEqual(x.headers['Authorization'], 'Bearer ' + KEY)
                    self.assertEqual((x.body['model'], x.body['max_tokens']), ('NAME', 3000))
                leaves = (
                    'NAME: the saved decisions leave this computer and go to a server on this '
                    'computer. At most 300 calls in this run.\n'
                )
                self.assertTrue(before[0].startswith(leaves), before[0])
                self.assertEqual(r.out.count(leaves), 1)
                sent = self.line(len(server.requests))[:-1]
                tokens = f'{100 * len(asked):,} tokens sent, {10 * len(asked):,} received.'
                self.assertEqual(r.out.splitlines()[-1], f'{sent}. {tokens}')
                self.assertEqual([list(x) for x in r.rows], [self.LINE[tool] + ['temperature']] * 4)
                self.assertEqual({x['temperature'] for x in r.rows}, {'sent'})
                self.assertIn('\nModel: NAME\nTemperature: sent\nSamples: 1\n', r.out)
                self.no_key(r)
        # tools/measure.py still reads the file
        server = Server(self, models_or_answer)
        r = self.run_tool(formats, server.url, '--samples', '1')
        verdict, table = measure._format_test(
            dict(format='today', row='no_answer', below=50), r.text
        )
        self.assertIn('today', table)

    def test_refusals(self):
        server = Server(self, models_or_answer)
        other = os.path.join(self.folder(), 'key')
        with open(other, 'w') as f:
            f.write(KEY)
        path = ('--key-file', other)
        unnamed = (
            'A cloud model needs --model, its exact name, and --url, the address of the service.'
        )
        both = 'A cloud model needs the key with --key-env or --key-file, not both.'
        unused = '--max-calls is only for a cloud model, with --key-env or --key-file.'
        https = '--url must be https, unless the server is on this computer.'
        for tool in self.ALL:
            total = self.WHOLE[tool]

            def large(limit, total=total):
                return (
                    f'This run needs at least {total} calls, and the limit is {limit}. '
                    'Give a higher --max-calls or fewer --samples.'
                )

            for message, argv, more in (
                (unnamed, (), dict(model='')),
                (unnamed, (), dict(model='  ')),
                (unnamed, (), dict(url=None)),
                (unnamed, (), dict(key=path, url='')),
                (both, path, {}),
                (unused, ('--max-calls', '5'), dict(key=())),
                (unused, ('--max-calls', '300'), dict(key=())),
                (https, (), dict(url='http://127.evil.example/v1')),
                (
                    '--url must not have a user name, a password, a ? or a #.',
                    (),
                    dict(url=server.url + '?a=1'),
                ),
                ('The variable named by --key-env is not set.', (), dict(env=None)),
                # an empty value is still a key option, not a local model
                ('The variable named by --key-env is not set.', (), dict(key=('--key-env', ''))),
                (large(300), (), {}),
                (large(300), (), dict(key=path)),
                (large(total - 1), ('--max-calls', str(total - 1)), {}),
                (large(total // 5 - 1), ('--samples', '1', '--max-calls', str(total // 5 - 1)), {}),
            ):
                with self.subTest(tool=tool.__name__, argv=argv, **more):
                    if message.startswith('This run') and '--samples' in argv:
                        message = large(total // 5 - 1, total // 5)
                    url = more.pop('url', server.url)
                    r = self.run_tool(tool, url, *argv, whole=True, **more)
                    self.assertEqual((r.exit, r.made), (message, False), r.out)
                    self.assertEqual((r.out, server.requests, self.fetched), ('', [], []))
                    self.no_key(r)
            for bad in ('0', '-1', KEY):
                r = self.run_tool(tool, server.url, '--max-calls', bad)
                self.assertEqual((r.exit, r.made), ('2', False))
                self.assertIn('argument --max-calls: must be a whole number, 1 or more', r.out)
                self.no_key(r)
        # a run that just fits is not refused
        r = self.run_tool(formats, server.url, '--samples', '1', '--max-calls', '169', whole=True)
        self.assertEqual(r.code, 0, r.out)
        self.assertEqual(len(server.requests), 169)

    def test_temperature(self):
        refused = refuse(400, TEMPERATURE_REFUSED)
        report = '\nModel: NAME\nTemperature: left out, the service refuses it\nSamples: 1\n'
        for tool in self.ALL:
            with self.subTest(tool.__name__):
                server = Server(self, refused, models_or_answer)
                r = self.run_tool(tool, server.url, '--samples', '1')
                self.assertEqual([x['temperature'] for x in r.rows], ['left out'] * 4, r.out)
                self.assertIn(report, r.out)
                self.assertIn(self.line(len(server.requests))[:-1], r.out)
                self.assertNotIn('temperature', server.bodies()[-1])
                self.assertEqual({list(x)[-1] for x in r.rows}, {'temperature'})
        # each line says how it was after its decision
        server = Server(self, models_or_answer, refused, models_or_answer)
        r = self.run_tool(formats, server.url, '--samples', '1')
        self.assertEqual([x['temperature'] for x in r.rows], ['sent'] + ['left out'] * 3, r.out)
        self.assertIn(report, r.out)

    def test_lost(self):
        repeated = answer(
            json.dumps(dict(reason=f'the {KEY}', choice=[1], plan=f'and {KEY[5:13]}'))
        )
        for tool in self.ALL:
            with self.subTest(tool.__name__):
                for status, message in (
                    (401, 'a server on this computer refused the key (HTTP 401)'),
                    (400, 'a server on this computer refused the call (HTTP 400): not [key]'),
                ):
                    server = Server(self, repeated, refuse(status, f'not {KEY}'))
                    r = self.run_tool(tool, server.url, '--samples', '1')
                    self.assertEqual((r.exit, r.code, len(r.rows)), (None, 1, 1), r.out)
                    self.assertEqual(r.rows[0]['reason'], 'the [key]')
                    self.assertEqual(r.rows[0]['plan'], 'and [key]')
                    self.assertRegex(r.out, f'\n{re.escape(message)}\nUnfinished: 1 of \\d answers')
                    self.assertIn('\nModel: NAME\n', r.out)
                    self.assertEqual(len(server.requests), 2)
                    self.assertTrue(r.out.splitlines()[-1].startswith(self.line(2)[:-1]), r.out)
                    self.no_key(r)
                # the limit, with replies that cannot be used: just enough for the run, and no more
                server = Server(self, answer('?'), models_or_answer)
                r = self.run_tool(tool, server.url, '--samples', '1', '--max-calls', '4')
                self.assertEqual((r.code, len(server.requests)), (1, 4), r.out)
                self.assertIn('\nthe limit of 4 calls is reached. --max-calls allows more\n', r.out)
                self.assertIn(f'Unfinished: {len(r.rows)} of ', r.out)
                self.assertTrue(r.rows)
                self.assertTrue(r.out.splitlines()[-1].startswith(self.line(4, 4)[:-1]), r.out)
                # nothing at all was answered: the empty file goes
                server = Server(self, refuse(401))
                r = self.run_tool(tool, server.url, '--samples', '1')
                self.assertEqual((r.code, r.made), (1, False), r.out)
                self.assertEqual(r.out.splitlines()[-1], self.line(1))
                # retries are counted, and Ctrl+C while one waits ends with the calls
                server = Server(self, models_or_answer, refuse(500), models_or_answer, refuse(500))
                pause = play.time.sleep

                def press(s):
                    if s == 20:
                        raise KeyboardInterrupt
                    pause(s)

                with mock.patch.object(play.time, 'sleep', press):
                    r = self.run_tool(tool, server.url, '--samples', '1')
                self.assertEqual((r.code, len(server.requests)), (1, 5), r.out)
                self.assertIn('\nstopped\nUnfinished: ', r.out)
                self.assertTrue(r.out.splitlines()[-1].startswith(self.line(5)[:-1]), r.out)

    def test_local_is_unchanged(self):
        for tool in self.ALL:
            with self.subTest(tool.__name__):
                self.lm = Server(self, models_or_answer)
                r = self.run_tool(tool, None, '--samples', '1', key=(), model='')
                self.assertEqual((r.code, r.kept), (0, True), r.out)
                posts = [x for x in self.lm.requests if x.method == 'POST']
                for x in posts:
                    self.assertEqual(x.path, '/v1/chat/completions')
                    self.assertNotIn('Authorization', x.headers)
                    self.assertNotEqual(x.headers['User-Agent'], 'magic-table')
                    self.assertEqual(
                        list(x.body), ['model', 'messages', 'stream', 'max_tokens', 'temperature']
                    )
                self.assertEqual([list(x) for x in r.rows], [self.LINE[tool]] * 4)
                with self.few(tool):
                    told = tool.report(r.rows) if tool is formats else tool._report(r.rows, True)
                head, _, tail = r.out.partition('\nModel: ')
                self.assertEqual(tail, f'tiny\nSamples: 1\n\n{told}\n')
                self.assertRegex(
                    head,
                    r'\Atiny: \d+ answers to collect\.\n'
                    r'(sample 1 of 1, \w+: 2 decisions in \d+ s\n){2}\Z',
                )


class Local(Runs):
    def test_nothing_changes(self):
        for server in ('lm', 'ollama'):
            self.lm = self.ollama = None

            def service(seen, server=server):
                if seen.path == '/api/version':
                    found = (200, {}, b'{"version": "1"}')
                    return found if server == 'ollama' else (404, {}, b'{}')
                return models_or_answer(seen)

            stand = Server(self, service)
            setattr(self, server, stand)
            del self.fetched[:]
            r = self.play('--save', ada='local', key=None, table=Table(turns=1))
            self.assertIsNone(r.exit)
            asked = [x for x in stand.requests if x.method == 'POST']
            (post,) = asked
            body = post.body
            if server == 'lm':
                self.assertEqual(post.path, '/v1/chat/completions')
                self.assertEqual(
                    list(body), ['model', 'messages', 'stream', 'max_tokens', 'temperature']
                )
                self.assertEqual(
                    (body['model'], body['stream'], body['max_tokens'], body['temperature']),
                    ('tiny', False, 3000, 0.3),
                )
            else:
                self.assertEqual(post.path, '/api/chat')
                self.assertEqual(list(body), ['model', 'messages', 'stream', 'options'])
                self.assertEqual(
                    body['options'], dict(num_ctx=16384, num_predict=3000, temperature=0.3)
                )
            self.assertEqual([m['role'] for m in body['messages']], ['system', 'user'])
            self.assertEqual(body['messages'][0]['content'], play.SYSTEM)
            self.assertNotIn('Authorization', post.headers)
            self.assertNotEqual(post.headers['User-Agent'], 'magic-table')
            (summary,) = r.summaries
            self.assertEqual(
                list(summary), ['label', 'game', 'winner', 'turns', 'detail', 'folder', 'seats']
            )
            self.assertEqual(
                list(summary['seats']['Ada']),
                ['decisions', 'asked', 'bad', 'fallback', 'helped', 'model', 'seconds'],
            )
            (record,) = r.records
            self.assertEqual(
                list(record),
                ['schema', 'date', 'commit', 'dirty', 'decks', 'pilots', 'context']
                + ['max_tokens', 'finished', 'arms', 'deals'],
            )
            self.assertEqual(record['pilots'], ['local:tiny', 'ai'])
            self.assertEqual(record['context'], None if server == 'lm' else 16384)
            self.assertNotIn('Cloud', r.out)
            self.assertNotIn('leaves this computer', r.out)
            self.assertNotIn('temperature', r.out)
        # --url still says where a local model is
        self.lm = self.ollama = None
        stand = Server(self, models_or_answer)
        with mock.patch.object(play, 'fetch', real_fetch):
            r = self.play(ada='local', key=None, url=stand.url, table=Table(turns=1))
        self.assertIn(f'local: tiny at {stand.url}', r.out)


if __name__ == '__main__':
    unittest.main()

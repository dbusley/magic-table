"""The jobs of spec 020, with a stand-in model server, a stand-in Java and stand-in programs."""

import contextlib, http.server, io, itertools, json, os, shutil, socket, subprocess, sys, tempfile
import threading, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import bench, measure, play

FORMAT_LINE = 'format-test samples=5 format=all row=own_side below=40'
BENCH_LINE = (
    'benchmark ada=red ben=control_lantern games=100 hours=5 plain-above=12 help-above=46'
)
MARKS = ('pass', 'fail', 'too close to call')


class Parse(unittest.TestCase):
    def test_examples(self):
        format_test = dict(samples=5, format='all', row='own_side', below=40)
        benchmark = {
            'ada': 'red',
            'ben': 'control_lantern',
            'games': 100,
            'hours': 5,
            'plain-above': 12,
            'help-above': 46,
        }
        for line, kind, settings in (
            (FORMAT_LINE, 'format-test', format_test),
            (BENCH_LINE, 'benchmark', benchmark),
        ):
            head, *rest = line.split(' ')
            for order in (rest, rest[::-1], rest[2:] + rest[:2]):
                with self.subTest(order=order):
                    job = measure.parse(' '.join([head] + order))
                    self.assertEqual(job, measure.Job(kind, settings))
        for mark in ('plain-above', 'help-above'):
            job = measure.parse(f'benchmark ada=a-1 ben=b_2 games=1 hours=1 {mark}=1')
            want = {'ada': 'a-1', 'ben': 'b_2', 'games': 1, 'hours': 1, mark: 1}
            self.assertEqual(job.settings, want)
        for row in ('own_side', 'theirs', 'strays', 'ended', 'no_answer'):
            line = FORMAT_LINE.replace('row=own_side', 'row=' + row)
            self.assertEqual(measure.parse(line).settings['row'], row)

    def refused(self, line, why):
        with self.subTest(line=line):
            with self.assertRaises(ValueError) as e:
                measure.parse(line)
            self.assertEqual(str(e.exception), why)

    def test_refuses(self):
        for kind in ('', 'bench', 'Benchmark', 'format_test'):
            self.refused(f'{kind} samples=5', f'unknown kind {kind!r}')
        single = 'settings are name=value, separated by single spaces'
        for line in (
            FORMAT_LINE.replace(' row', '  row'),
            FORMAT_LINE + ' ',
            FORMAT_LINE.replace('samples=5', 'samples'),
            FORMAT_LINE.replace(' ', '\t', 2).replace('\t', ' ', 1) + ' x',
        ):
            with self.subTest(line=line):
                self.assertRaises(ValueError, measure.parse, line)
        self.refused(FORMAT_LINE + ' ', single)
        self.refused(FORMAT_LINE.replace(' row', '  row'), single)
        self.refused(FORMAT_LINE + ' votes=3', "unknown setting 'votes'")
        self.refused(FORMAT_LINE + ' games=3', "unknown setting 'games'")
        self.refused(BENCH_LINE + ' below=3', "unknown setting 'below'")
        self.refused(FORMAT_LINE + ' samples=5', 'samples appears twice')
        self.refused(BENCH_LINE + ' help-above=47', 'help-above appears twice')
        for line in (FORMAT_LINE, BENCH_LINE):
            for part in line.split(' ')[1:]:
                name = part.split('=')[0]
                if not name.endswith('-above'):
                    self.refused(line.replace(' ' + part, ''), f'{name} is missing')
        self.refused(
            BENCH_LINE.replace(' plain-above=12 help-above=46', ''),
            'a benchmark needs plain-above or help-above',
        )

        for line, name, low, high in (
            (FORMAT_LINE, 'samples', 1, 10),
            (FORMAT_LINE, 'below', 1, 99),
            (BENCH_LINE, 'games', 1, 150),
            (BENCH_LINE, 'hours', 1, 7),
            (BENCH_LINE, 'plain-above', 1, 99),
            (BENCH_LINE, 'help-above', 1, 99),
        ):
            old = next(p for p in line.split(' ') if p.startswith(name + '='))
            for value in (low, high):
                job = measure.parse(line.replace(old, f'{name}={value}'))
                self.assertEqual(job.settings[name], value)
            why = f'{name} must be a whole number from {low} to {high}'
            for value in (low - 1, high + 1, '', 'x', '1.5', '+2', '-1', '٣', '1_0', '9' * 5000):
                self.refused(line.replace(old, f'{name}={value}'), why)

        for line, name, good in (
            (FORMAT_LINE, 'format', 'all'),
            (BENCH_LINE, 'ada', 'red'),
            (BENCH_LINE, 'ben', 'control_lantern'),
        ):
            why = f'{name} must be lower-case letters, digits, _ and -'
            for value in ('', 'a/b', '../red', 'red.txt', '.', 'Red', 'a=b', 'a\\b'):
                self.refused(line.replace(f'{name}={good}', f'{name}={value}'), why)
        rows = 'row must be one of own_side, theirs, strays, ended, no_answer'
        for value in ('', 'bad', 'picks', 'own'):
            self.refused(FORMAT_LINE.replace('row=own_side', 'row=' + value), rows)


class Commands(unittest.TestCase):
    def test_commands(self):
        self.assertEqual(
            (measure.MODEL, measure.SERVER, measure.CONTEXT),
            ('google/gemma-3-4b', 'http://127.0.0.1:1234', 16384),
        )
        self.assertEqual(
            measure.command(measure.parse(FORMAT_LINE), '/x/out.jsonl'),
            [sys.executable]
            + 'tools/formats.py --model google/gemma-3-4b --url http://127.0.0.1:1234'.split()
            + ['--samples', '5', '--out', '/x/out.jsonl'],
        )
        self.assertEqual(
            measure.command(measure.parse(BENCH_LINE), 'unused'),
            [sys.executable]
            + (
                'play.py decks/red.txt decks/control_lantern.txt --ada local:google/gemma-3-4b'
                ' --ben ai --url http://127.0.0.1:1234 --compare --games 100 --save --no-view'
            ).split(),
        )
        other = measure.parse('format-test samples=1 format=today row=ended below=60')
        self.assertEqual(
            measure.command(other, '/y/answers.jsonl'),
            [sys.executable]
            + 'tools/formats.py --model google/gemma-3-4b --url http://127.0.0.1:1234'.split()
            + ['--samples', '1', '--out', '/y/answers.jsonl'],
        )
        other = measure.parse('benchmark ada=azorius ben=dimir games=2 hours=1 help-above=10')
        self.assertEqual(
            measure.command(other, 'unused'),
            [sys.executable]
            + (
                'play.py decks/azorius.txt decks/dimir.txt --ada local:google/gemma-3-4b'
                ' --ben ai --url http://127.0.0.1:1234 --compare --games 2 --save --no-view'
            ).split(),
        )


def stand_in_java(folder, name, says='openjdk version "21.0.2" 2024-01-16', code=0):
    path = os.path.join(folder, name)
    with open(path, 'w') as f:
        f.write(f"#!/bin/sh\necho '{says}' >&2\nexit {code}\n")
    os.chmod(path, 0o755)
    return path


class Server(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.paths.append(self.path)
        status, body = self.server.answer
        if status is None:
            self.wfile.write(body)
            return
        self.send_response(status)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def models(*entries):
    return 200, json.dumps({'data': list(entries)}).encode()


def entry(**more):
    e = dict(id='google/gemma-3-4b', state='loaded', loaded_context_length=16384)
    e.update(more)
    return {k: v for k, v in e.items() if v is not None}


class Ready(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Server)
        self.server.paths, self.server.answer = [], models(entry())
        threading.Thread(target=self.server.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        url = f'http://127.0.0.1:{self.server.server_port}'
        self.patch(mock.patch.object(measure, 'SERVER', url))
        self.java = stand_in_java(self.tmp, 'goodjava')
        self.patch(mock.patch.dict(os.environ, {'JAVA': self.java}))

    def patch(self, p):
        p.start()
        self.addCleanup(p.stop)

    def test_each_case(self):
        no_java = 'Java 21 or newer was not found.'
        no_server = 'LM Studio does not answer at 127.0.0.1:1234.'
        not_loaded = 'google/gemma-3-4b is not loaded in LM Studio.'
        context = 'google/gemma-3-4b is loaded with a context of {} tokens. It needs 16384.'

        with mock.patch.object(play, 'fetch', wraps=play.fetch) as fetch:
            self.assertEqual(measure.ready(), '')
        self.assertEqual(fetch.call_args[0][1], 5)
        self.assertEqual(self.server.paths, ['/api/v0/models'])
        # a proxy from the settings is not used for this computer
        with mock.patch.dict(os.environ, {'http_proxy': 'http://127.0.0.1:1', 'no_proxy': ''}):
            self.assertEqual(measure.ready(), '')

        # Java comes first, so everything else is wrong too
        self.server.answer = (500, b'')
        for name, says, code in (
            ('old', 'openjdk version "20.0.1"', 0),
            ('eight', 'java version "1.8.0_402"', 0),
            ('fails', 'openjdk version "21"', 1),
            ('silent', '', 0),
        ):
            java = stand_in_java(self.tmp, name, says, code)
            with self.subTest(name), mock.patch.dict(os.environ, {'JAVA': java}):
                self.assertEqual(measure.ready(), no_java)
        with mock.patch.dict(os.environ, {'JAVA': os.path.join(self.tmp, 'gone')}):
            self.assertEqual(measure.ready(), no_java)

        self.server.answer = models(entry())
        for says in ('openjdk version "21"', 'openjdk version "25.0.1" 2025', 'java version "100"'):
            java = stand_in_java(self.tmp, 'new', says)
            with self.subTest(says), mock.patch.dict(os.environ, {'JAVA': java}):
                self.assertEqual(measure.ready(), '')
        # without JAVA, or with an empty one, `java` on the PATH is asked
        stand_in_java(self.tmp, 'java')
        old = tempfile.mkdtemp(dir=self.tmp)
        stand_in_java(old, 'java', 'openjdk version "17"')
        for value in (None, ''):
            for path, want in ((self.tmp, ''), (old, no_java)):
                with mock.patch.dict(os.environ, {'PATH': path}):
                    os.environ.pop('JAVA')
                    if value is not None:
                        os.environ['JAVA'] = value
                    with self.subTest(value=value, path=path):
                        self.assertEqual(measure.ready(), want)
        # a JAVA that is too old is not replaced by a good `java`
        with mock.patch.dict(os.environ, {'JAVA': os.path.join(old, 'java'), 'PATH': self.tmp}):
            self.assertEqual(measure.ready(), no_java)

        for answer in (
            (500, b'{"data": []}'),
            (404, b''),
            (200, b'nonsense'),
            (200, b'[]'),
            (200, b'{"error": "x"}'),
            (200, b'{"data": {}}'),
            (None, b'not http at all\r\n\r\n'),
        ):
            with self.subTest(answer=answer):
                self.server.answer = answer
                self.assertEqual(measure.ready(), no_server)
        with socket.socket() as s:
            s.bind(('127.0.0.1', 0))
            free = s.getsockname()[1]
        with mock.patch.object(measure, 'SERVER', f'http://127.0.0.1:{free}'):
            self.assertEqual(measure.ready(), no_server)

        for answer in (
            models(),
            models(entry(id='google/gemma-3-4b-qat')),
            models(entry(state='not-loaded')),
            models(entry(state=None)),
            models('junk', entry(id='other')),
        ):
            with self.subTest(answer=answer):
                self.server.answer = answer
                self.assertEqual(measure.ready(), not_loaded)
        self.server.answer = models(entry(id='other', loaded_context_length=1), entry())
        self.assertEqual(measure.ready(), '')

        for length, said in ((4096, 4096), (16383, 16383), (None, 'unknown'), ('big', 'unknown')):
            with self.subTest(length=length):
                self.server.answer = models(entry(loaded_context_length=length))
                self.assertEqual(measure.ready(), context.format(said))
        for length in (16384, 32768):
            self.server.answer = models(entry(loaded_context_length=length))
            self.assertEqual(measure.ready(), '')


class Verdict(unittest.TestCase):
    def test_both_directions(self):
        for low, high, above, want in (
            (0.47, 0.60, True, 'pass'),
            (0.30, 0.45, True, 'fail'),
            (0.40, 0.50, True, 'too close to call'),
            (0.46, 0.60, True, 'too close to call'),
            (0.30, 0.46, True, 'too close to call'),
            (0.30, 0.45, False, 'pass'),
            (0.47, 0.60, False, 'fail'),
            (0.40, 0.50, False, 'too close to call'),
            (0.46, 0.60, False, 'too close to call'),
            (0.30, 0.46, False, 'too close to call'),
        ):
            with self.subTest(low=low, high=high, above=above):
                self.assertEqual(measure.verdict(low, high, 46, above), want)

    def test_hundred_games(self):
        for won, want in (
            (100, 'pass'),
            (56, 'pass'),
            (55, 'too close to call'),
            (37, 'too close to call'),
            (36, 'fail'),
            (0, 'fail'),
        ):
            with self.subTest(won=won):
                self.assertEqual(measure.verdict(*bench.interval(won, 100), 46, True), want)


def arm(help, ada=42, ben=58, draw=0, void=0, bad=143, calls=2519):
    return dict(help=help, seat='Ada', ada=ada, ben=ben, draw=draw, void=void, bad=bad, calls=calls)


def rec(plain=None, helped=None, **more):
    r = dict(finished=True, dirty=False, arms=[plain or arm(False), helped or arm(True)])
    r.update(more)
    return r


class Files(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)

    def file(self, text):
        path = os.path.join(self.tmp, 'result.json')
        with open(path, 'w', encoding='utf-8') as f:
            f.write(text)
        return path

    def judge(self, line, data):
        if not isinstance(data, str):
            if isinstance(data, list):
                data = ''.join(json.dumps(x) + '\n' for x in data)
            else:
                data = json.dumps(data)
        return measure.judge(measure.parse(line), self.file(data))


def bench_line(**marks):
    base = 'benchmark ada=red ben=control_lantern games=100 hours=5'
    return base + ''.join(f' {k}-above={v}' for k, v in marks.items())


HEAD = (
    '| | Won-lost | Win rate | 95% range | Draws | Void | Unusable replies | Mark | Verdict |\n'
    '| --- | --- | --- | --- | --- | --- | --- | --- | --- |\n'
)


class Benchmark(Files):
    def test_two_marks(self):
        # the mark that gives each verdict for 42 wins of 100
        mark = {'pass': 20, 'fail': 60, 'too close to call': 42}
        for plain, helped in itertools.product(MARKS, MARKS):
            if 'fail' in (plain, helped):
                want = 'fail'
            elif plain == helped == 'pass':
                want = 'pass'
            else:
                want = 'too close to call'
            with self.subTest(plain=plain, helped=helped):
                got, table = self.judge(bench_line(plain=mark[plain], help=mark[helped]), rec())
                self.assertEqual(got, want)
                rows = table.split('\n')[2:]
                self.assertTrue(rows[0].endswith(f'| above {mark[plain]}% | {plain} |'), table)
                self.assertTrue(rows[1].endswith(f'| above {mark[helped]}% | {helped} |'), table)
        for which in ('plain', 'help'):
            for name in MARKS:
                with self.subTest(which=which, one=name):
                    got = self.judge(bench_line(**{which: mark[name]}), rec())[0]
                    self.assertEqual(got, name)

    def test_table(self):
        got, table = self.judge(bench_line(help=46), rec(arm(False, 8, 92, 1, 2, 5, 3592)))
        self.assertEqual(got, 'too close to call')
        self.assertEqual(
            table,
            HEAD + '| Plain | 8-92 | 8% | 4% to 15% | 1 | 2 | 5 of 3592 calls | - | - |\n'
            '| With help | 42-58 | 42% | 33% to 52% | 0 | 0 | 143 of 2519 calls'
            ' | above 46% | too close to call |',
        )
        # the arms are told apart by `help`, not by their order, and draws are not in the rate
        data = rec()
        data['arms'] = [arm(True, 3, 1, draw=6), arm(False, 1, 3)]
        table = self.judge(bench_line(plain=50), data)[1]
        self.assertEqual(
            table.split('\n')[2:],
            [
                '| Plain | 1-3 | 25% | 5% to 70% | 0 | 0 | 143 of 2519 calls'
                ' | above 50% | too close to call |',
                '| With help | 3-1 | 75% | 30% to 95% | 6 | 0 | 143 of 2519 calls | - | - |',
            ],
        )
        table = self.judge(bench_line(help=46), rec(arm(False, 0, 0, draw=2)))[1]
        self.assertIn('| Plain | 0-0 | - | 0% to 100% | 2 | 0 |', table)
        # void games are in neither the win rate nor the range
        got, table = self.judge(bench_line(help=46), rec(helped=arm(True, 54, 36, void=10)))
        self.assertEqual(got, 'pass')
        self.assertIn('| With help | 54-36 | 60% | 50% to 70% | 0 | 10 |', table)
        # the range is judged before rounding: 56 wins are 46.2% and up, shown as 46%
        got, table = self.judge(bench_line(help=46), rec(helped=arm(True, 56, 44)))
        self.assertEqual(got, 'pass')
        self.assertIn('| 46% to 65% |', table)

    def test_saved(self):
        folder = os.path.join(self.tmp, 'benchmarks')
        nothing = 'The run saved no result.'

        def refused(before):
            with self.assertRaises(ValueError) as e:
                measure.saved(self.tmp, before)
            self.assertEqual(str(e.exception), nothing)

        refused(set())  # no folder yet
        os.mkdir(folder)
        refused(set())
        for name in ('old.json', 'new.json'):
            open(os.path.join(folder, name), 'w').close()
        self.assertEqual(measure.saved(self.tmp, {'old.json'}), os.path.join(folder, 'new.json'))
        refused({'old.json', 'new.json'})
        refused(set())


def answers(flags_by_case, fmt='all', row='own_side'):
    return [
        {'case': case, 'format': fmt, 'picks': [1], row: flag}
        for case, flags in flags_by_case.items()
        for flag in flags
    ]


def seven_of_85():
    """17 decisions with 5 answers each, 7 of them true."""
    flags = {f'd{i}': [False] * 5 for i in range(17)}
    flags['d0'] = [True] * 5
    flags['d1'] = [True, True, False, False, False]
    return flags


TABLE = (
    '| Format | Decisions | Answers | Share | 95% range | Mark | Verdict |\n'
    '| --- | --- | --- | --- | --- | --- | --- |\n'
)


class FormatTest(Files):
    def test_counts_decisions(self):
        other = answers({f'd{i}': [True] * 5 for i in range(17)}, 'today')
        got = self.judge(FORMAT_LINE, other + answers(seven_of_85()))
        row = '| all | 17 | 7 of 85 | 8% | 2% to 30% | below 40% | pass |'
        self.assertEqual(got, ('pass', TABLE + row))
        today = FORMAT_LINE.replace('format=all', 'format=today')
        got = self.judge(today, other + answers(seven_of_85()))
        self.assertEqual(got[0], 'fail')
        self.assertIn('| today | 17 | 85 of 85 | 100% |', got[1])
        # null is left out: of the answers, and of the decisions when nothing is left
        flags = seven_of_85()
        flags['d1'] += [None, None]
        flags['d17'] = [None] * 5
        table = self.judge(FORMAT_LINE, answers(flags))[1]
        self.assertIn('| all | 17 | 7 of 85 | 8% | 2% to 30% |', table)
        # each decision counts once, however many of its answers are left
        got = self.judge(FORMAT_LINE, answers({'a': [True], 'b': [False] * 9}))[1]
        self.assertIn('| all | 2 | 1 of 10 | 50% |', got)

        # the range is judged before rounding: it ends at 23.76%, shown as 24%
        flags = {f'd{i}': [False] * 5 for i in range(17)}
        flags['d0'] = [True, True, True, False, False]
        got = self.judge(FORMAT_LINE.replace('below=40', 'below=24'), answers(flags))
        self.assertEqual(got[0], 'pass')
        self.assertIn('| all | 17 | 3 of 85 | 4% | 0% to 24% | below 24% | pass |', got[1])

        for row in ('theirs', 'strays', 'ended'):
            line = FORMAT_LINE.replace('row=own_side', 'row=' + row)
            got = self.judge(line, answers({'a': [True, False]}, row=row))[1]
            self.assertIn('| all | 1 | 1 of 2 | 50% |', got)
        lines = [{'case': 'a', 'format': 'all', 'picks': p} for p in (None, [1], [], [2])]
        got = self.judge(FORMAT_LINE.replace('row=own_side', 'row=no_answer'), lines)[1]
        self.assertIn('| all | 1 | 1 of 4 | 25% |', got)

        got = self.judge(FORMAT_LINE, answers({'a': [None], 'b': [None]}))
        self.assertEqual(
            got,
            (
                'too close to call',
                TABLE + '| all | 0 | 0 of 0 | - | 0% to 100% | below 40% | too close to call |',
            ),
        )


class Refuse(Files):
    def refused(self, line, data, why):
        with self.subTest(data=str(data)[:200]):
            with self.assertRaises(ValueError) as e:
                self.judge(line, data)
            self.assertEqual(str(e.exception), why)
            self.assertNotIn(os.sep, str(e.exception))

    def test_each_case(self):
        unfinished = 'The run did not finish.'
        dirty = 'The code had changes that were not committed.'
        void = 'More than a tenth of the games were void.'
        none = 'There are no answers for this format.'
        unread = 'The result could not be read.'
        both = bench_line(plain=12, help=46)

        self.refused(both, rec(finished=False), unfinished)
        self.refused(both, rec(dirty=True), dirty)
        # 10 of 100 is a tenth, 11 is more. Draws and void games are games too.
        for good in (arm(True, 40, 50, 0, 10), arm(True, 40, 39, 11, 10)):
            self.judge(both, rec(helped=good))
        for bad in (arm(True, 40, 49, 0, 11), arm(True, 0, 0, 0, 1)):
            self.refused(both, rec(helped=bad), void)
        many = arm(False, 40, 49, 0, 11)
        self.refused(both, rec(plain=many), void)
        self.judge(bench_line(help=46), rec(plain=many))  # an arm without a mark may have them
        self.refused(bench_line(plain=12), rec(plain=many), void)

        self.refused(FORMAT_LINE, answers({'a': [True]}, 'today'), none)
        self.refused(FORMAT_LINE, '', none)

        for line in (both, FORMAT_LINE):
            for text in ('', 'nonsense', '{"finished": tru', '[1]', '"x"', '[' * 100000):
                if line == FORMAT_LINE and not text:
                    continue
                self.refused(line, text, unread)
            with self.assertRaises(ValueError) as e:
                measure.judge(measure.parse(line), os.path.join(self.tmp, 'gone'))
            self.assertEqual(str(e.exception), unread)
        for key in ('finished', 'dirty', 'arms'):
            data = rec()
            del data[key]
            self.refused(both, data, unread)
        for key in ('help', 'ada', 'ben', 'draw', 'void', 'bad', 'calls'):
            data = rec()
            del data['arms'][0][key]
            self.refused(both, data, unread)
        wrong = [('ada', '4'), ('ben', -1), ('draw', 1.5), ('void', None), ('help', 0)]
        for key, value in wrong + [('ada', 10**400)]:
            data = rec()
            data['arms'][1][key] = value
            self.refused(both, data, unread)
        self.refused(both, rec(finished='no'), unread)
        self.refused(both, rec(dirty=0), unread)
        self.refused(both, rec(arms=[arm(True)]), unread)
        self.refused(both, rec(arms=[arm(True), arm(True)]), unread)
        self.refused(both, rec(arms=[arm(False), arm(True), arm(True)]), unread)

        good = answers({'a': [True]})[0]
        for key in ('case', 'format', 'own_side'):
            self.refused(FORMAT_LINE, [{k: v for k, v in good.items() if k != key}], unread)
        self.refused(FORMAT_LINE, [dict(good, own_side='no')], unread)
        self.refused(FORMAT_LINE, [dict(good, case=['a'])], unread)
        no_answer = FORMAT_LINE.replace('row=own_side', 'row=no_answer')
        self.refused(no_answer, [{'case': 'a', 'format': 'all'}], unread)
        self.refused(FORMAT_LINE, json.dumps(good) + '\n{"case": "b", "form', unread)


# Each leaves a mark outside the repository, so a test can see whether it was started.
PLAY = '''import json, os, sys
open(os.environ['MARK'], 'a').write(os.getcwd() + chr(10) + ' '.join(sys.argv) + chr(10))
if os.environ.get('SAVE', '1') == '1':
    arm = dict(help=False, ada=60, ben=40, draw=0, void=0, bad=0, calls=1)
    done = os.environ.get('DONE', '1') == '1'
    rec = dict(finished=done, dirty=False, arms=[arm, dict(arm, help=True)])
    os.makedirs('benchmarks', exist_ok=True)
    json.dump(rec, open('benchmarks/new.json', 'w'))
sys.exit(int(os.environ.get('CODE', '0')))
'''
FORMATS = '''import json, os, sys
out = sys.argv[sys.argv.index('--out') + 1]
open(os.environ['MARK'], 'a').write(out + chr(10))
open(os.environ['URL_MARK'], 'a').write(sys.argv[sys.argv.index('--url') + 1] + chr(10))
open(out, 'x').write(json.dumps(dict(case='a', format='all', picks=[1], own_side=False)) + chr(10))
sys.exit(int(os.environ.get('CODE', '0')))
'''
SPEC = f'''---
id: "900-job"
jobs:
  - "{FORMAT_LINE}"
  - "benchmark ada=no_such_ada ben=no_such_ben games=2 hours=1 help-above=10"
---

# A spec
'''


class ByHand(unittest.TestCase):
    """Nothing here can start a game or reach a model, also if the stand-in folder is lost: the
    server is a dead port, so tools/formats.py stops at it, and the decks of the spec do not exist,
    so play.py stops before it starts anything."""

    def setUp(self):
        self.base = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.base)
        self.repo = os.path.join(self.base, 'repo')
        self.mark = os.path.join(self.base, 'mark')
        self.url_mark = os.path.join(self.base, 'url_mark')
        with socket.socket() as s:
            s.bind(('127.0.0.1', 0))
            self.url = f'http://127.0.0.1:{s.getsockname()[1]}'  # closed again, so dead
        for p in (
            mock.patch.object(measure, 'SERVER', self.url),
            mock.patch.object(measure, 'H', self.repo),
            mock.patch.object(tempfile, 'tempdir', self.base),
            mock.patch.dict(
                os.environ,
                MARK=self.mark,
                URL_MARK=self.url_mark,
                GIT_CONFIG_GLOBAL=os.devnull,
                GIT_CONFIG_NOSYSTEM='1',
                GIT_CEILING_DIRECTORIES=self.base,
                GIT_AUTHOR_NAME='Test',
                GIT_AUTHOR_EMAIL='test@example.invalid',
                GIT_COMMITTER_NAME='Test',
                GIT_COMMITTER_EMAIL='test@example.invalid',
            ),
        ):
            p.start()
            self.addCleanup(p.stop)
        self.ready = mock.patch.object(measure, 'ready', return_value='').start()
        self.addCleanup(mock.patch.stopall)
        self.write('play.py', PLAY)
        self.write('tools/formats.py', FORMATS)
        self.write('specs/900-job.md', SPEC)
        self.git('init', '-q')
        self.commit()

    def write(self, path, text):
        path = os.path.join(self.repo, path)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8') as f:
            f.write(text)

    def git(self, *args):
        subprocess.run(['git', *args], cwd=self.repo, check=True, stdout=subprocess.DEVNULL)

    def commit(self):
        self.git('add', '-A')
        self.git('commit', '-q', '-m', 'x')

    def run_main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = measure.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def started(self):
        if not os.path.exists(self.mark):
            return []
        with open(self.mark) as f:
            return f.read().splitlines()

    def stops(self, why, *args):
        with self.subTest(why=why, args=args):
            code, out, err = self.run_main(*(args or ('900', 'benchmark')))
            self.assertEqual((code, out, err), (1, '', why + '\n'))
            self.assertEqual(self.started(), [])

    def test_starts_nothing(self):
        self.ready.return_value = 'LM Studio does not answer at 127.0.0.1:1234.'
        for kind in ('benchmark', 'format-test'):
            self.stops('LM Studio does not answer at 127.0.0.1:1234.', '900', kind)
        self.ready.return_value = ''

        changed = 'There are changes that are not committed. Commit them first.'
        self.write('stray.txt', 'x')  # untracked counts too
        self.stops(changed)
        self.git('add', 'stray.txt')
        self.stops(changed)
        self.commit()
        self.write('stray.txt', 'y')
        self.stops(changed, '900', 'format-test')
        self.commit()

        self.stops('Usage: python3 tools/measure.py NNN KIND', '900')
        self.stops('Usage: python3 tools/measure.py NNN KIND', '900', 'benchmark', 'x')
        self.stops('There is no spec 901.', '901', 'benchmark')
        self.stops('There is no spec *.', '*', 'benchmark')
        self.stops('Spec 900 has no job of kind bench.', '900', 'bench')
        for text, why in (
            (SPEC.replace('---\nid', 'id'), 'Spec 900: no frontmatter'),
            (
                SPEC.replace('games=2', 'games=0'),
                'Spec 900: games must be a whole number from 1 to 150',
            ),
            (
                SPEC.replace(FORMAT_LINE, 'benchmark ada=a ben=b games=1 hours=1 help-above=1'),
                'Spec 900: two jobs of kind benchmark',
            ),
            ('---\nid: "900-job"\njobs: "x"\n---\n', 'Spec 900: jobs must be a list'),
            ('---\nid: "900-job"\n---\n', 'Spec 900 has no job of kind benchmark.'),
        ):
            self.write('specs/900-job.md', text)
            self.commit()
            self.stops(why)
        shutil.rmtree(os.path.join(self.repo, '.git'))
        self.write('specs/900-job.md', SPEC)
        self.stops('git status failed, so the folder cannot be checked.')

    def test_exit_code_of_the_program(self):
        # no arguments, so the real program stops before it looks for a model or starts anything
        tool = os.path.join(ROOT, 'tools', 'measure.py')
        r = subprocess.run([sys.executable, tool], capture_output=True, text=True, timeout=30)
        self.assertEqual(
            (r.returncode, r.stdout, r.stderr),
            (1, '', 'Usage: python3 tools/measure.py NNN KIND\n'),
        )

    def test_benchmark(self):
        self.write('benchmarks/old.json', '{}')
        self.commit()
        code, out, err = self.run_main('900', 'benchmark')
        self.assertEqual((code, err), (0, ''))
        self.assertEqual(
            self.started(),
            [
                self.repo,
                'play.py decks/no_such_ada.txt decks/no_such_ben.txt'
                ' --ada local:google/gemma-3-4b --ben ai'
                f' --url {self.url} --compare --games 2 --save --no-view',
            ],
        )
        self.assertTrue(out.startswith(HEAD + '| Plain | 60-40 |'), out)
        self.assertTrue(out.endswith('| above 10% | pass |\n\nVerdict: pass\n'), out)

    def test_fail_exits_0(self):
        self.write('specs/900-job.md', SPEC.replace('help-above=10', 'help-above=90'))
        self.commit()
        code, out, _ = self.run_main('900', 'benchmark')
        self.assertEqual(code, 0)
        self.assertTrue(out.endswith('\n\nVerdict: fail\n'), out)

    def test_format_test(self):
        code, out, err = self.run_main('900', 'format-test')
        self.assertEqual((code, err), (0, ''))
        (path,) = self.started()
        self.assertEqual(os.path.dirname(os.path.dirname(path)), self.base)
        first, rest = out.split('\n', 1)
        self.assertEqual(first, f'Answers go to {path}')
        self.assertTrue(rest.startswith(TABLE + '| all | 1 | 0 of 1 |'), out)
        self.run_main('900', 'format-test')  # a new folder each time
        self.assertEqual(len(set(self.started())), 2)
        with open(self.url_mark) as f:
            self.assertEqual(f.read().splitlines(), [self.url] * 2)

    def test_errors_after_the_run(self):
        for env, kind, why in (
            ({'CODE': '3'}, 'benchmark', 'The run ended with exit code 3.'),
            ({'CODE': '1'}, 'format-test', 'The run ended with exit code 1.'),
            ({'SAVE': '0'}, 'benchmark', 'The run saved no result.'),
            ({'DONE': '0'}, 'benchmark', 'The run did not finish.'),
        ):
            with self.subTest(env=env), mock.patch.dict(os.environ, env):
                shutil.rmtree(os.path.join(self.repo, 'benchmarks'), ignore_errors=True)
                code, out, err = self.run_main('900', kind)
                self.assertEqual((code, err), (1, why + '\n'))
                self.assertNotIn('Verdict', out)

    def test_ctrl_c_lets_the_run_save(self):
        real, waits = subprocess.Popen.wait, []

        def wait(proc, timeout=None):
            if proc.args[0] == sys.executable:
                waits.append(proc)
                if len(waits) == 1:
                    raise KeyboardInterrupt
            return real(proc, timeout)

        with mock.patch.object(subprocess.Popen, 'wait', wait):
            code, out, _ = self.run_main('900', 'benchmark')
        self.assertEqual(code, 0)
        self.assertIn('Verdict: pass', out)
        self.assertGreaterEqual(len(waits), 2)  # leaving the `with` waits once more


if __name__ == '__main__':
    unittest.main()

"""Saved benchmark results. No model, no network, no Java. Run: python3 -m unittest discover tests"""

import contextlib, copy, io, json, os, shutil, signal, subprocess, sys, tempfile, types, unittest, warnings
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tools'))
sys.path.insert(0, os.path.join(ROOT, 'tests'))
import bench, blunders, play
import test_blunders as made

DECK = os.path.join(ROOT, 'decks', 'red.txt')
WIN = 'seed 1\nGAME OVER. Winner: Ada on turn 5 | Ben lost\n'
# files saved before runs had deals, and how they were listed
OLD = [
    '20261224-232602-google-gemma-3-4b.json',
    '20261225-000010-google-gemma-3-4b.json',
    '20261225-021031-google-gemma-3-4b.json',
    '20261225-025859-google-gemma-3-4b.json',
    '20261225-035519-google-gemma-3-4b.json',
    '20261225-094955-google-gemma-3-4b.json',
    '20261226-023128-google-gemma-3-4b.json',
]
OLD_LINES = '''
2026-12-24 23:26  2767508  red vs red  google/gemma-3-4b (Ada)  plain, votes 1: 0-1, 0 draws, 0 void, 0% (0% to 79%)
2026-12-24 23:26  2767508  red vs red  google/gemma-3-4b (Ada)  with help, votes 1: 0-1, 0 draws, 0 void, 0% (0% to 79%)
2026-12-25 00:00  2767508  red vs red  google/gemma-3-4b (Ada)  plain, votes 1: 0-20, 0 draws, 0 void, 0% (0% to 16%)
2026-12-25 00:00  2767508  red vs red  google/gemma-3-4b (Ada)  with help, votes 1: 3-17, 0 draws, 0 void, 15% (5% to 36%)
2026-12-25 02:10  fa7e50f  red vs control_lantern  google/gemma-3-4b (Ada)  plain, votes 1: 2-18, 0 draws, 0 void, 10% (3% to 30%)
2026-12-25 02:10  fa7e50f  red vs control_lantern  google/gemma-3-4b (Ada)  with help, votes 1: 6-14, 0 draws, 0 void, 30% (15% to 52%)
2026-12-25 02:58  610804c  red vs red  google/gemma-3-4b (Ada)  plain, votes 1: 0-20, 0 draws, 0 void, 0% (0% to 16%)
2026-12-25 02:58  610804c  red vs red  google/gemma-3-4b (Ada)  with help, votes 1: 3-17, 0 draws, 0 void, 15% (5% to 36%)
2026-12-25 03:55  5a7f94e  red vs control_lantern  google/gemma-3-4b (Ada)  plain, votes 1: 1-19, 0 draws, 0 void, 5% (1% to 24%)
2026-12-25 03:55  5a7f94e  red vs control_lantern  google/gemma-3-4b (Ada)  with help, votes 1: 11-9, 0 draws, 0 void, 55% (34% to 74%)
2026-12-25 09:49  cc2ec8e+  red vs control_lantern  google/gemma-3-4b (Ada)  plain, votes 1: 8-92, 0 draws, 0 void, 8% (4% to 15%)
2026-12-25 09:49  cc2ec8e+  red vs control_lantern  google/gemma-3-4b (Ada)  with help, votes 1: 42-58, 0 draws, 0 void, 42% (33% to 52%)
2026-12-26 02:31  ea8d519  red vs control_lantern  google/gemma-3-4b (Ada)  plain, votes 1: 13-87, 0 draws, 0 void, 13% (8% to 21%)
2026-12-26 02:31  ea8d519  red vs control_lantern  google/gemma-3-4b (Ada)  with help, votes 1: 41-59, 0 draws, 0 void, 41% (32% to 51%)
'''
ARM = dict(
    name='plain',
    help=False,
    votes=1,
    seat='Ada',
    ada=3,
    ben=17,
    draw=0,
    void=0,
    rate=0.15,
    low=0.05,
    high=0.36,
    decisions=812,
    calls=640,
    bad=31,
    fallback=2,
    helped=0,
    seconds=1210,
)
RECORD = dict(
    schema=1,
    date='2026-12-24T22:40:00Z',
    commit='9ff65ba',
    dirty=False,
    decks=['red', 'red'],
    pilots=['local:google/gemma-3-4b', 'ai'],
    context=None,
    max_tokens=3000,
    finished=True,
    arms=[ARM],
)


def folder(test):
    t = tempfile.TemporaryDirectory(prefix='with space ')
    test.addCleanup(t.cleanup)
    return t.name


def args(**change):
    return types.SimpleNamespace(
        **dict(dict(deck_a=DECK, deck_b=DECK, context=None, max_tokens=3000), **change)
    )


class Model:
    """Stands in for a model server."""

    ollama = False

    def __init__(self, url, name, context, max_tokens):
        self.url, self.name = url or 'http://127.0.0.1:1234', name or 'stand-in/tiny'


class Ollama(Model):
    ollama = True


def game(winner='Ada', detail='', **seats):
    n = dict(decisions=10, asked=8, bad=2, fallback=1, helped=3, seconds=20, model='stand-in/tiny')
    seats = seats or dict(Ada=n)
    return dict(winner=winner, turns=5, detail=detail, seats=seats)


def run(test, *argv, games=(), model=Model, home=None):
    """play.main() with the games made up. A game that is an exception is raised, and one that is a
    function is called."""
    home = home or folder(test)
    games, calls, seeds = list(games), [], []
    shows, told = [], []

    class Show(play.viewer.Show):
        def __init__(self):
            super().__init__()
            shows.append(self)

    def one_game(a, k, models, show, label='', seed=None):
        calls.append((label, a.plain, a.votes))
        seeds.append(seed)
        told.append((show.record, show.over))
        g = games.pop(0) if games else game()
        if callable(g):
            g = g()
        if isinstance(g, BaseException):
            raise g
        return g

    out, err, code = io.StringIO(), io.StringIO(), None
    with (
        mock.patch.object(sys, 'argv', ['play.py', DECK, DECK, '--no-view', *argv]),
        mock.patch.object(play, 'H', home),
        mock.patch.object(play, 'Model', model),
        mock.patch.object(play, 'one_game', one_game),
        mock.patch.object(play.runtime, 'ready', lambda: None),
        mock.patch.object(play.viewer, 'Show', Show),
        contextlib.redirect_stdout(out),
        contextlib.redirect_stderr(err),
    ):
        try:
            play.main()
        except SystemExit as e:
            code = str(e)
    saved = os.path.join(home, 'benchmarks')
    return types.SimpleNamespace(
        out=out.getvalue(),
        exit=code,
        calls=calls,
        seeds=seeds,
        shown=out.getvalue() + err.getvalue() + repr(told + [(x.record, x.over) for x in shows]),
        files=sorted(os.listdir(saved)) if os.path.isdir(saved) else [],
        records=bench.load(saved),
    )


class Interval(unittest.TestCase):
    def test_known_values(self):
        self.assertEqual([round(x, 2) for x in bench.interval(0, 9)], [0, 0.30])
        self.assertEqual([round(x, 2) for x in bench.interval(1, 9)], [0.02, 0.44])
        self.assertEqual(bench.interval(0, 0), (0.0, 1.0))

    def test_play_uses_it(self):
        line = (
            ' ' * 11
            + 'Ada won 11%. With 9 games, the true rate could be anywhere from 2% to 44%.\n'
        )
        games = [game('Ada')] + [game('Ben')] * 8
        self.assertIn(line, run(self, '--games', '9', games=games).out)
        with mock.patch.object(bench, 'interval', return_value=(0.5, 0.6)):
            self.assertIn('from 50% to 60%', run(self, '--games', '9', games=games).out)


class Record(unittest.TestCase):
    def test_void_and_draws_left_out(self):
        games = [game(w) for w in ('Ada', 'Ben', 'draw', 'void')]
        arm = run(self, '--save', '--games', '4', games=games).records[0]['arms'][0]
        self.assertEqual((arm['ada'], arm['ben'], arm['draw'], arm['void']), (1, 1, 1, 1))
        self.assertEqual(
            (arm['rate'], arm['low'], arm['high']),
            (0.5, *(round(x, 2) for x in bench.interval(1, 2))),
        )
        self.assertEqual((arm['decisions'], arm['calls']), (40, 32))
        arm = run(self, '--save', games=[game('void')]).records[0]['arms'][0]
        self.assertEqual((arm['rate'], arm['low'], arm['high']), (0, 0, 1))

    def test_nothing_private(self):
        r = run(
            self, '--save', '--url', 'http://secret-host.example:9999/v1', '--ada', 'local:x/y'
        ).records[0]
        text = json.dumps(r)
        for private in (ROOT, DECK, '/decks', 'decks/', '.txt', 'secret-host', '9999', 'http'):
            self.assertNotIn(private, text)
        self.assertEqual(r['decks'], ['red', 'red'])
        self.assertEqual(r['pilots'], ['local:x/y', 'ai'])
        # some servers name a model by the file it was loaded from
        r = bench.record(
            args(), ['local:/home/someone/models/tiny.gguf', 'ai'], '', False, True, [ARM]
        )
        self.assertEqual(r['pilots'], ['local:tiny.gguf', 'ai'])

    def test_format(self):
        r = bench.record(args(), RECORD['pilots'], '9ff65ba', False, True, [ARM])
        self.assertRegex(r['date'], r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$')
        self.assertEqual(dict(r, date=RECORD['date']), RECORD)


class Files(unittest.TestCase):
    def test_round_trip_and_no_overwrite(self):
        d = os.path.join(folder(self), 'new')
        a, b = bench.save(RECORD, d), bench.save(RECORD, d)
        self.assertEqual(os.path.basename(a), '20261224-224000-google-gemma-3-4b.json')
        self.assertEqual(os.path.basename(b), '20261224-224000-google-gemma-3-4b-2.json')
        self.assertTrue(bench.save(RECORD, d).endswith('-3.json'))
        self.assertEqual(bench.load(d), [RECORD] * 3)
        older = dict(RECORD, date='2026-01-01T00:00:00Z', pilots=['local:z', 'ai'])
        bench.save(older, d)
        self.assertEqual(bench.load(d)[0], older)

    def test_names_are_safe(self):
        top = folder(self)
        d = os.path.join(top, 'a', 'b')
        p = bench.save(dict(RECORD, pilots=['local:../../x y/z', 'ai']), d)
        self.assertEqual(os.path.dirname(p), d)
        self.assertEqual(os.path.basename(p), '20261224-224000-..-..-x-y-z.json')
        self.assertEqual(os.listdir(top), ['a'])
        self.assertEqual(os.listdir(os.path.join(top, 'a')), ['b'])

    def test_bad_file_skipped(self):
        d = folder(self)
        bench.save(RECORD, d)
        bad = ['{', '[]', '{"schema": 2, "arms": []}', '{"schema": 1, "arms": 3}']
        for i, text in enumerate(bad):
            with open(os.path.join(d, f'bad{i}.json'), 'w') as f:
                f.write(text)
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(bench.load(d), [RECORD])
        for i in range(len(bad)):
            self.assertIn(f'bad{i}.json', err.getvalue())


class Run(unittest.TestCase):
    def test_ctrl_c_writes_unfinished(self):
        r = run(self, '--save', '--games', '3', games=[game('Ada'), KeyboardInterrupt()])
        self.assertEqual(len(r.files), 1)
        self.assertFalse(r.records[0]['finished'])
        self.assertEqual(r.records[0]['arms'][0]['ada'], 1)
        r = run(self, '--save', '--compare', games=[KeyboardInterrupt()])
        self.assertEqual([x['ada'] + x['void'] for x in r.records[0]['arms']], [0, 0])
        self.assertFalse(r.records[0]['finished'])

    def test_finished_flag(self):
        self.assertTrue(run(self, '--save', '--games', '2').records[0]['finished'])
        lost = game('void', 'Ada: the model server stopped answering (gone)')
        r = run(self, '--save', '--games', '3', games=[lost])
        self.assertFalse(r.records[0]['finished'])
        self.assertEqual(r.records[0]['arms'][0]['void'], 1)
        r = run(self, '--save', games=[game('void', 'stuck')])
        self.assertTrue(r.records[0]['finished'])

    def test_other_endings_write_nothing(self):
        with self.assertRaises(RuntimeError):
            run(self, '--save', games=[RuntimeError('boom')])
        r = run(self, '--save', games=[SystemExit('Java was not found.')])
        self.assertEqual(r.files, [])

    def test_save_option(self):
        self.assertEqual(run(self).files, [])
        r = run(self, '--save')
        self.assertEqual(len(r.files), 1)
        self.assertTrue(r.files[0].endswith('-stand-in-tiny.json'))
        self.assertEqual([(x['name'], x['help']) for x in r.records[0]['arms']], [('', True)])
        r = run(self, '--save', '--plain')
        self.assertFalse(r.records[0]['arms'][0]['help'])
        r = run(self, '--save', '--compare')
        self.assertEqual(len(r.files), 1)
        self.assertEqual(
            [(x['name'], x['help']) for x in r.records[0]['arms']],
            [('plain', False), ('with help', True)],
        )
        r = run(self, '--save', '--ada', 'ai')
        self.assertEqual(r.exit, '--save needs a local model in one of the seats.')
        self.assertEqual((r.calls, r.files), ([], []))

    def test_which_seat(self):
        def n(k):
            return dict(
                decisions=k, asked=k + 1, bad=k + 2, fallback=k + 3, helped=k + 4, seconds=k + 5
            )

        games = [game('Ben', Ben=n(1)), game('Ben', Ben=n(1)), game('Ada', Ben=n(1))]
        r = run(self, '--save', '--ada', 'ai', '--ben', 'local', '--games', '3', games=games)
        arm = r.records[0]['arms'][0]
        self.assertEqual((arm['seat'], arm['ada'], arm['ben']), ('Ben', 1, 2))
        self.assertEqual(
            (arm['rate'], arm['low'], arm['high']),
            tuple(round(x, 2) for x in (2 / 3, *bench.interval(2, 3))),
        )
        keys = ('decisions', 'calls', 'bad', 'fallback', 'helped', 'seconds')
        self.assertEqual([arm[k] for k in keys], [3, 6, 9, 12, 15, 18])
        self.assertIn('Ada won 33%.', r.out)
        both = game('Ada', Ada=n(1), Ben=n(100))
        r = run(self, '--save', '--ada', 'local:a', '--ben', 'local:b', games=[both])
        arm = r.records[0]['arms'][0]
        self.assertEqual((arm['seat'], arm['decisions']), ('Ada', 1))
        self.assertTrue(r.files[0].endswith('-a.json'))

    def test_context(self):
        self.assertIsNone(run(self, '--save', '--context', '8000').records[0]['context'])
        r = run(self, '--save', '--context', '8000', model=Ollama)
        self.assertEqual(r.records[0]['context'], 8000)

    @unittest.skipUnless(shutil.which('git'), 'needs git')
    def test_commit_and_dirty(self):
        def state(home):
            r = run(self, '--save', home=home).records[-1]
            shutil.rmtree(os.path.join(home, 'benchmarks'))
            return r['commit'], r['dirty']

        home = folder(self)
        self.assertEqual(state(home), ('', False))

        def git(*c):
            who = ['-c', 'user.name=t', '-c', 'user.email=t@example.invalid']
            return subprocess.run(
                ['git', '-C', home, *who, '-c', 'commit.gpgsign=false', *c],
                check=True,
                capture_output=True,
                text=True,
            ).stdout.strip()

        tracked = os.path.join(home, 'tracked')
        open(tracked, 'w').close()
        git('init', '-q')
        git('add', 'tracked')
        git('commit', '-q', '-m', 'one')
        head = git('rev-parse', '--short', 'HEAD')
        open(os.path.join(home, 'untracked'), 'w').close()
        self.assertEqual(state(home), (head, False))
        with open(tracked, 'w') as f:
            f.write('changed')
        self.assertEqual(state(home), (head, True))
        with mock.patch.dict(os.environ, PATH=folder(self)):
            self.assertEqual(state(home), ('', False))
        inside = os.path.join(home, 'unpacked')  # a download inside someone else's repository
        os.mkdir(inside)
        self.assertEqual(state(inside), ('', False))

    def test_blunders(self):
        home = folder(self)

        def saved(name, winner, steps):
            made.game_files(os.path.join(home, 'games', name), steps)
            return dict(game(winner), folder=name)

        own = made.damage('#2', *made.ADA_BOTH)
        other = made.damage('#1', *made.ADA_BOTH)
        end = made.act(3, 'turn', made.CAST_BEAR)
        games = [
            saved('p1', 'Ada', [own, end]),
            saved('h1', 'Ben', [other]),
            saved('p2', 'void', [own]),
            saved('h2', 'draw', [other, other]),
            saved('p3', 'Ben', [other]),
            saved('h3', 'void', [other]),
        ]
        with mock.patch.object(blunders, 'arm', wraps=blunders.arm) as arm:
            r = run(self, '--save', '--compare', '--games', '3', games=games, home=home)
        where = lambda *names: [os.path.join(home, 'games', n) for n in names]
        self.assertEqual(
            arm.call_args_list,
            [
                mock.call(where('p1', 'p3'), 'Ada', False),
                mock.call(where('h1', 'h2'), 'Ada', True),
            ],
        )
        self.assertEqual(
            [a['blunders'] for a in r.records[0]['arms']],
            [
                dict(games=2, skipped=0, own_side=[1, 2], ended=[1, 1], wasted=None),
                dict(games=2, skipped=0, own_side=[0, 0], ended=[0, 0], wasted=None),
            ],
        )
        # the file is saved first, and then the lines of bench.py for its arms
        lines = r.out.splitlines()
        at = next(i for i, l in enumerate(lines) if l.startswith('Saved: '))
        self.assertEqual(lines[at + 1 :], bench._listed(r.records[0]))
        self.assertEqual(
            lines[at + 2],
            '    blunders in 2 games: own side 1 of 2 (50%), ended turn with castable creature '
            '1 of 1 (100%), Firebrand wasted not counted',
        )
        self.assertNotIn('could not be counted', r.out)
        # a model in Ben's seat, and a game that cannot be counted
        with mock.patch.object(blunders, 'arm', wraps=blunders.arm) as arm:
            r = run(self, '--save', '--plain', '--ada', 'ai', '--ben', 'local', games=[game('Ben')])
        self.assertEqual(arm.call_args.args[1:], ('Ben', False))
        self.assertIsNone(r.records[0]['arms'][0]['blunders'])
        self.assertIn('Blunders could not be counted, so the record has null for them.', r.out)
        # no ended game: nothing to count, and nothing failed
        r = run(self, '--save', games=[game('void')])
        self.assertIsNone(r.records[0]['arms'][0]['blunders'])
        self.assertNotIn('could not be counted', r.out)
        # a run stopped early has counts for the games that ended
        with mock.patch.object(blunders, 'arm', return_value=None) as arm:
            stopped = [dict(game(), folder='g1'), KeyboardInterrupt()]
            run(self, '--save', '--games', '3', games=stopped)
        self.assertEqual([os.path.basename(x) for x in arm.call_args.args[0]], ['g1'])
        # without --save nothing is counted or even loaded
        with mock.patch.object(play, '_counter') as load:
            with mock.patch.object(blunders, 'arm') as arm:
                run(self, '--compare', games=[dict(game(), folder='g')])
        load.assert_not_called()
        arm.assert_not_called()
        with mock.patch.dict(sys.modules):
            del sys.modules['blunders']
            run(self)
            self.assertNotIn('blunders', sys.modules)

    def test_blunders_loaded_before_the_first_game(self):
        def loaded():
            self.assertIn('blunders', sys.modules)
            return game()

        with mock.patch.dict(sys.modules):
            del sys.modules['blunders']
            run(self, '--save', games=[loaded])

    def test_blunders_load_on_their_own(self):
        # a fresh process, where only the repository is on the path, as for python3 play.py
        code = (
            'import sys; sys.path.insert(0, sys.argv[1]); import play; '
            'print(getattr(play._counter(), "__name__", "not loaded"))'
        )
        env = {k: v for k, v in os.environ.items() if k != 'PYTHONPATH'}
        done = subprocess.run(
            [sys.executable, '-B', '-c', code, ROOT],
            capture_output=True,
            text=True,
            cwd=folder(self),
            env=env,
        )
        self.assertEqual((done.stdout, done.stderr), ('blunders\n', ''))

    def test_blunders_fail(self):
        field = dict(games=1, skipped=0, own_side=[0, 0], ended=[0, 0], wasted=None)
        options = ('--save', '--compare', '--games', '2')
        games = [dict(game(w), folder='g') for w in ('Ada', 'Ben', 'draw', 'Ada')]

        def counted():
            try:
                r = run(self, *options, games=games)
            except BaseException as e:
                self.fail(f'the record was lost: {e!r}')
            rec = dict(r.records[0], date='')
            arms = [dict(a) for a in rec['arms']]
            fields = [a.pop('blunders') for a in arms]
            said = [l for l in r.out.splitlines() if 'could not be counted' in l]
            return dict(rec, arms=arms), fields, said

        with mock.patch.object(blunders, 'arm', return_value=field):
            as_before, fields, said = counted()
        self.assertEqual((fields, said), ([field, field], []))
        line = 'Blunders could not be counted ({}), so the record has null for them.'

        def fails(name):
            rec, fields, said = counted()
            self.assertEqual(rec, as_before)
            self.assertEqual(fields, [None, None])
            self.assertEqual(said, [line.format(name)])

        for error in (RuntimeError, KeyboardInterrupt, SystemExit, MemoryError, OSError):
            with mock.patch.object(blunders, 'arm', side_effect=[field, error('x')]):
                fails(error.__name__)
        # what json cannot write would leave half a file
        with mock.patch.object(blunders, 'arm', return_value={'games': {1}}):
            fails('TypeError')

        # its code cannot be loaded
        with mock.patch.dict(sys.modules, blunders=None):
            fails('ModuleNotFoundError')

        class Broken:
            def __init__(self, error):
                self.error = error

            def find_spec(self, name, path=None, target=None):
                if name == 'blunders':
                    raise self.error('broken')

        for error in (SyntaxError, SystemExit):
            with (
                mock.patch.dict(sys.modules),
                mock.patch.object(sys, 'meta_path', [Broken(error), *sys.meta_path]),
            ):
                del sys.modules['blunders']
                fails(error.__name__)

        # Ctrl+C twice while counting, and once more while the file is written
        ignored = []

        def twice(*args):
            try:
                signal.raise_signal(signal.SIGINT)
            except KeyboardInterrupt:
                signal.raise_signal(signal.SIGINT)  # pressed again while the first is handled
                ignored.append(True)
                raise

        def pressed(rec, folder, save=bench.save):
            signal.raise_signal(signal.SIGINT)
            return save(rec, folder)

        before = signal.signal(signal.SIGINT, signal.default_int_handler)
        self.addCleanup(signal.signal, signal.SIGINT, before)
        with mock.patch.object(blunders, 'arm', twice):
            fails('KeyboardInterrupt')
        self.assertEqual(ignored, [True])
        with mock.patch.object(blunders, 'arm', return_value=field):
            with mock.patch.object(bench, 'save', pressed):
                self.assertEqual(counted(), (as_before, [field, field], []))
        self.assertIs(signal.getsignal(signal.SIGINT), signal.default_int_handler)

    def test_blunders_ctrl_c_between_lines(self):
        """Ctrl+C the first time each line of save() runs, once counting has begun."""
        before = signal.signal(signal.SIGINT, signal.default_int_handler)
        self.addCleanup(signal.signal, signal.SIGINT, before)
        self.addCleanup(sys.settrace, sys.gettrace())
        field = dict(games=1, skipped=0, own_side=[0, 0], ended=[0, 0], wasted=None)
        for counting in (dict(return_value=field), dict(side_effect=RuntimeError('x'))):
            at, covered = 0, 0
            while True:
                at += 1
                lines, pressed = [], []  # each line once, in the order first run

                def line(frame, event, arg):
                    # A loop comes back to its lines. A hook that raises on the jump back
                    # goes past the try blocks, which a real Ctrl+C does not.
                    if event == 'line' and frame.f_lineno not in lines:
                        lines.append(frame.f_lineno)
                        if len(lines) == at:
                            handler = signal.getsignal(signal.SIGINT)
                            pressed.append(handler is not signal.default_int_handler)
                            signal.raise_signal(signal.SIGINT)
                    return line

                def calls(frame, event, arg):
                    code = frame.f_code
                    if code.co_name == 'save' and code.co_filename == play.__file__:
                        return line

                home = folder(self)
                with mock.patch.object(blunders, 'arm', **counting):
                    sys.settrace(calls)
                    try:
                        run(self, '--save', games=[dict(game(), folder='g')], home=home)
                    except KeyboardInterrupt:
                        pass
                    finally:
                        sys.settrace(None)
                if not pressed:
                    break
                if pressed[0]:
                    covered += 1
                    saved = bench.load(os.path.join(home, 'benchmarks'))
                    self.assertEqual(len(saved), 1, f'lost at line {lines[-1]} of play.py')
            self.assertGreater(covered, 8, counting)


class Compare(unittest.TestCase):
    def test_same_votes_in_both_arms(self):
        self.assertEqual(
            run(self, '--compare').calls, [('plain', True, 1), ('with help', False, 1)]
        )
        self.assertEqual(
            run(self, '--compare', '--votes', '3').calls,
            [('plain', True, 3), ('with help', False, 3)],
        )


    def test_target_first(self):
        arm = dict(ARM, help=True, name='', target_first=dict(attacks=4, walker=2, failed=1))
        first, second = dealt(both=3, second=2)
        one = rec((True, first))
        two = rec((True, second))
        two['arms'] = [dict(arm, games=second)]
        said = 'with help, votes 1, target first'
        self.assertIn(said + ': 3-17', bench._listed(two)[0])
        self.assertNotIn('target first', bench._listed(one)[0])
        lines = bench.compare(one, two)
        self.assertNotIn('target first', lines[0])
        self.assertTrue(lines[1].endswith(said), lines[1])
        self.assertTrue(lines[2].startswith('5 deals. Won by both 3'), lines[2])
        # it stands before the other words, also in a run that never asked the two questions
        arm = dict(arm, target_first=dict(attacks=0, walker=0, failed=0))
        cloud = dict(two, arms=[arm], pilots=['cloud:NAME', 'ai'])
        cloud['cloud'] = dict(no_temperature=['NAME'])
        self.assertIn(said + ', no temperature: ', bench._listed(cloud)[0])
        # an old file, without the field
        self.assertNotIn('target first', bench._listed(RECORD)[0])


class Report(unittest.TestCase):
    def report(self, *records):
        d = folder(self)
        shutil.copy(os.path.join(ROOT, 'bench.py'), d)
        for r in records:
            bench.save(r, os.path.join(d, 'benchmarks'))
        return subprocess.run(
            [sys.executable, os.path.join(d, 'bench.py')],
            check=True,
            capture_output=True,
            text=True,
            cwd=ROOT,
        ).stdout

    def test_line(self):
        self.assertEqual(
            self.report(RECORD),
            '2026-12-24 22:40  9ff65ba  red vs red  google/gemma-3-4b (Ada)  plain, votes 1: 3-17, 0 draws, 0 void, 15% (5% to 36%)\n',
        )

    def test_other_lines(self):
        r = copy.deepcopy(RECORD)
        r.update(dirty=True, finished=False, pilots=['ai', 'local:m'])
        r['arms'][0].update(seat='Ben', help=True, rate=0.85, low=0.64, high=0.95)
        self.assertEqual(
            self.report(r),
            '2026-12-24 22:40  9ff65ba+  red vs red  m (Ben)  with help, votes 1: 17-3, 0 draws, 0 void, 85% (64% to 95%), unfinished\n',
        )
        self.assertIn('  no-git  ', self.report(dict(RECORD, commit='')))
        self.assertEqual(self.report(), 'No saved runs.\n')

    def test_blunders(self):
        helped = dict(games=100, skipped=0, own_side=[0, 0], ended=[44, 663], wasted=[32, 35])
        plain = dict(games=100, skipped=0, own_side=[179, 309], ended=[94, 597], wasted=None)
        listed = (
            '2026-12-24 22:40  9ff65ba  red vs red  google/gemma-3-4b (Ada)  plain, votes 1: '
            '3-17, 0 draws, 0 void, 15% (5% to 36%)'
        )

        def report(*fields):
            arms = [dict(ARM, blunders=b) for b in fields]
            return self.report(dict(RECORD, arms=arms)).splitlines()

        first = (
            'own side 0 of 0, ended turn with castable creature 44 of 663 (7%), '
            'Firebrand wasted 32 of 35 (91%)'
        )
        second = (
            'own side 179 of 309 (58%), ended turn with castable creature 94 of 597 (16%), '
            'Firebrand wasted not counted'
        )
        self.assertEqual(
            report(helped, plain),
            [
                listed,
                '    blunders in 100 games: ' + first,
                listed,
                '    blunders in 100 games: ' + second,
            ],
        )
        self.assertIn('own side 0 of 5 (0%), ', bench.blunders(dict(helped, own_side=[0, 5])))
        self.assertEqual(
            bench.blunders(dict(helped, games=97, skipped=3)),
            'blunders in 97 games, 3 skipped: ' + first,
        )
        broken = [None, {}, [], 'x', 3]
        broken += [{k: v for k, v in helped.items() if k != gone} for gone in helped]
        for key, values in (
            ('games', (None, '100', 0, -1, 1.5, True)),
            ('skipped', (None, -1, '0')),
            ('own_side', (3, [], [1], [1, 2, 3], ['1', '2'], 'ab', [3, 2], [-1, 2], [1.0, 2])),
            ('wasted', ({'a': 1, 'b': 2}, [True, True])),
        ):
            broken += [dict(helped, **{key: value}) for value in values]
        for b in broken:
            self.assertEqual(bench.blunders(b), '', b)
        self.assertEqual(report(*broken), [listed] * len(broken))
        self.assertEqual(self.report(RECORD), listed + '\n')


def table(test, result, seed=None, ada='ai'):
    """play.one_game without Java: the table writes this result.txt at once."""
    home, engine = folder(test), folder(test)
    os.mkdir(os.path.join(engine, 'lib'))
    seen = types.SimpleNamespace(cmd=None, seats=[], meta=None, ended=None, home=home)
    seats, show, out = [], play.viewer.Show(), io.StringIO()

    def popen(cmd, stdin, stdout, stderr):
        seen.cmd = cmd
        stderr.close()
        stdout.write('ready\n')
        stdout.close()
        with open(os.path.join(os.path.dirname(stdout.name), 'result.txt'), 'w') as f:
            f.write(result)
        return types.SimpleNamespace(stdin=io.BytesIO(), poll=lambda: None, kill=lambda: None)

    class Recorder:
        def __init__(self, show, port, admin, out, meta, hide=None):
            seen.meta = self.meta = meta

        def start(self):
            pass

        def finish(self, ended):
            seen.ended = ended

    class Seat:
        def __init__(self, *a):
            seen.seats.append(a[1:])  # without the port
            seats.append(self)
            self.name, self.model, self.log, self.n, self.t = a[2], None, [], {}, 0

        def play(self):
            pass

    a = types.SimpleNamespace(
        ada=ada, ben='ai', deck_a=DECK, deck_b=DECK, show=False, plain=False, votes=1, minutes=1
    )
    with (
        mock.patch.object(play, 'H', home),
        mock.patch.object(play.runtime, 'ready', lambda: engine),
        mock.patch.object(play.subprocess, 'Popen', popen),
        mock.patch.object(play.viewer, 'Recorder', Recorder),
        mock.patch.object(play, 'Seat', Seat),
        mock.patch.object(play.time, 'sleep', lambda s: None),
        mock.patch.dict(os.environ, JAVA='no-such-java'),
        warnings.catch_warnings(),
        contextlib.redirect_stdout(out),
        contextlib.redirect_stderr(out),
    ):
        warnings.simplefilter('ignore', ResourceWarning)
        seeded = () if seed is None else (seed,)
        seen.result = play.one_game(a, 1, {}, show, '', *seeded)
    seen.printed, seen.viewer = out.getvalue(), dict(vars(show))
    seen.given = [dict(vars(x)) for x in seats]
    return seen


class Cloud(unittest.TestCase):
    """Records with a cloud model (spec 051)."""

    def test_listed_and_compared(self):
        games = [dict(seed=1, winner='Ada'), dict(seed=2, winner='Ben')]
        plain = dict(ARM, games=games)
        helped = dict(plain, name='with help', help=True)
        numbers = dict(calls=9, sent=100, received=10, unknown=1, cut=2)
        old = dict(RECORD, arms=[plain, helped])
        cloud = dict(
            old,
            pilots=['cloud:some/model-1', 'ai'],
            cloud=dict(numbers, no_temperature=['some/model-1']),
        )
        takes_it = dict(cloud, cloud=dict(numbers, no_temperature=['another']))
        start = '2026-12-24 22:40  9ff65ba  '
        line = start + 'red vs red  some/model-1 (Ada)  plain, votes 1, no temperature: 3-17, '
        self.assertTrue(bench._listed(cloud)[0].startswith(line), bench._listed(cloud)[0])
        self.assertIn('with help, votes 1, no temperature: ', bench._listed(cloud)[1])
        for r in (takes_it, old):
            self.assertNotIn('temperature', '\n'.join(bench._listed(r)))
        self.assertIn('some/model-1 (Ada)  plain, votes 1: ', bench._listed(takes_it)[0])
        # one run, and a cloud model against a local one
        first, second = bench.compare(cloud)[:2]
        self.assertEqual(
            (first, second),
            (
                'First:  ' + start + 'some/model-1 (Ada)  plain, votes 1, no temperature',
                'Second: ' + start + 'some/model-1 (Ada)  with help, votes 1, no temperature',
            ),
        )
        lines = bench.compare(old, cloud)
        self.assertEqual(
            lines[0], 'First:  ' + start + 'google/gemma-3-4b (Ada)  plain, votes 1'
        )
        self.assertTrue(lines[1].endswith('some/model-1 (Ada)  plain, votes 1, no temperature'))
        # a local model of the same name takes a temperature
        mixed = dict(cloud, pilots=['local:some/model-1', 'cloud:some/model-1'])
        self.assertNotIn('temperature', bench._listed(mixed)[0])
        # Ben's seat
        bens = dict(cloud, pilots=['ai', 'cloud:some/model-1'], arms=[dict(plain, seat='Ben')])
        self.assertIn('some/model-1 (Ben)  plain, votes 1, no temperature', bench._listed(bens)[0])
        # a file that someone has changed by hand is still listed
        for broken in (None, 3, {}, dict(no_temperature=None), dict(no_temperature='some/model-1')):
            self.assertNotIn('temperature', bench._listed(dict(cloud, cloud=broken))[0])
        # the file is named after the model
        saved = bench.save(cloud, folder(self))
        self.assertEqual(os.path.basename(saved), '20261224-224000-some-model-1.json')


class Deals(unittest.TestCase):
    def test_seeds(self):
        self.assertEqual(bench.seed(1, 1), 236075316168197)
        self.assertEqual(bench.seed(1, 2), 113502810311931)
        self.assertEqual(bench.seed(2, 1), 123847488542511)
        seeds = [bench.seed(d, k) for d in (1, 2) for k in range(1, 1001)]
        self.assertEqual(len(set(seeds)), 2000)
        self.assertTrue(all(0 <= x < 2**48 for x in seeds))

    def test_same_list_in_every_run(self):
        def twice(deals):
            return [bench.seed(deals, k) for k in (1, 2, 3) for _ in range(2)]

        options = ('--compare', '--save', '--games', '3')
        self.assertEqual(run(self, *options).seeds, twice(1))
        self.assertEqual(run(self, *options).seeds, twice(1))
        self.assertEqual(run(self, *options, '--deals', '2').seeds, twice(2))
        self.assertEqual(run(self, '--save', '--games', '3').seeds, twice(1)[::2])
        # the yardstick: no model, no file, the same deals
        yardstick = run(self, '--ada', 'ai', '--deals', '2', '--games', '3')
        self.assertEqual((yardstick.seeds, yardstick.files), (twice(2)[::2], []))
        self.assertEqual(run(self, '--compare', '--seed', '7').seeds, [7, 7])

    def test_random_without_options(self):
        self.assertEqual(run(self, '--games', '2').seeds, [None, None])
        self.assertEqual(run(self, '--compare').seeds, [None, None])
        cmd = table(self, WIN).cmd
        self.assertEqual(cmd[0], 'no-such-java')
        self.assertFalse([x for x in cmd if 'seed' in x])
        for seed in (0, 7, 2**63 - 1):
            cmd = table(self, WIN, seed).cmd
            self.assertEqual([x for x in cmd if 'seed' in x], [f'-Dseed={seed}'])
            self.assertLess(cmd.index(f'-Dseed={seed}'), cmd.index('-cp'))

    def test_seed_never_shown(self):
        number = '8675309123'
        for options in (('--seed', number), ('--seed', number, '--compare')):
            self.assertNotIn(number, run(self, *options).shown)
        listed = str(bench.seed(1, 1))
        for options in (('--save', '--compare'), ('--deals', '1', '--games', '2')):
            self.assertNotIn(listed, run(self, *options).shown)
        # also when the game crashed, and result.txt is all there is to say why
        for result in (WIN, f'seed {number}\nGAME CRASHED: boom | Ada life 20\n'):
            seen = table(self, result, int(number), ada='local')
            summary = os.path.join(seen.home, 'games', seen.result['folder'], 'summary.json')
            with open(summary) as f:
                shown = [seen.seats, seen.given, seen.meta, seen.ended, seen.result, f.read()]
            shown += [seen.printed, seen.viewer]
            self.assertEqual(len(seen.seats), 1)
            self.assertNotIn(number, repr(shown))
        self.assertTrue(seen.result['detail'].startswith('GAME CRASHED: boom'))

    def test_refused_options(self):
        number = '--seed must be a whole number from 0 to 9223372036854775807.'
        deals = '--deals must be a whole number, 1 or more.'
        one = '--seed only works with one game, so use --games 1.'
        cases = [(['--seed', x], number) for x in ('-1', '9223372036854775808', 'x', '1.5', '')]
        cases += [(['--deals', x], deals) for x in ('0', '-1', 'x', '1.5', '')]
        cases += [
            (['--seed', '7', '--save'], '--seed cannot be used with --save.'),
            (['--seed', '7', '--deals', '1'], '--seed cannot be used with --deals.'),
            (['--seed', '7', '--games', '2'], one),
            (['--seed', '7', '--games', '0'], one),
        ]
        for options, message in cases:
            with self.subTest(options=options):
                model = mock.Mock(side_effect=Model)
                r = run(self, *options, model=model)
                self.assertEqual((r.exit, r.calls, r.files), (message, [], []))
                model.assert_not_called()
        for options, seed in (
            (['--seed', '0'], 0),
            (['--seed', '9223372036854775807', '--games', '1'], 2**63 - 1),
            (['--deals', '1'], bench.seed(1, 1)),
            (['--deals', '12'], bench.seed(12, 1)),
        ):
            r = run(self, *options)
            self.assertEqual((r.exit, r.seeds), (None, [seed]))

    def test_file_keeps_games(self):
        def kept(deals, *winners):
            return [dict(seed=bench.seed(deals, k), winner=w) for k, w in enumerate(winners, 1)]

        winners = ('Ada', 'void', 'draw', 'Ben')
        r = run(self, '--save', '--games', '4', games=[game(w) for w in winners]).records[0]
        self.assertEqual((r['schema'], r['deals']), (1, 1))
        self.assertEqual(r['arms'][0]['games'], kept(1, *winners))
        games = [game('Ada'), game('Ben'), game('void'), KeyboardInterrupt()]
        r = run(self, '--save', '--compare', '--deals', '3', '--games', '2', games=games)
        r = r.records[0]
        self.assertEqual((r['deals'], r['finished']), (3, False))
        self.assertEqual([a['games'] for a in r['arms']], [kept(3, 'Ada', 'void'), kept(3, 'Ben')])
        lost = game('void', 'Ada: the model server stopped answering (gone)')
        r = run(self, '--save', '--games', '3', games=[lost]).records[0]
        self.assertEqual(r['arms'][0]['games'], kept(1, 'void'))

    def test_old_files_list_the_same(self):
        d = folder(self)
        shutil.copy(os.path.join(ROOT, 'bench.py'), d)
        os.mkdir(os.path.join(d, 'benchmarks'))
        for name in OLD:
            shutil.copy(os.path.join(ROOT, 'benchmarks', name), os.path.join(d, 'benchmarks'))

        def listed():
            return command(d).stdout.splitlines()

        self.assertEqual(listed(), OLD_LINES.strip().splitlines())
        new = os.path.join(d, 'benchmarks')
        bench.save(dict(RECORD, date='2027-01-01T00:00:00Z', deals=1), new)
        bench.save(dict(RECORD, date='2027-01-02T00:00:00Z', deals=12, finished=False), new)
        self.assertTrue(listed()[-2].endswith('15% (5% to 36%), deals 1'))
        self.assertTrue(listed()[-1].endswith('15% (5% to 36%), deals 12, unfinished'))


def command(where, *files):
    """python3 bench.py in that folder."""
    return subprocess.run(
        [sys.executable, os.path.join(where, 'bench.py'), *files],
        capture_output=True,
        text=True,
        cwd=where,
    )


def dealt(both=0, neither=0, first=0, second=0, void=0, seats=('Ada', 'Ada'), start=0):
    """The games of two arms that fall into these groups."""
    games = ([], [])
    groups = [(True, True)] * both + [(False, False)] * neither
    groups += [(True, False)] * first + [(False, True)] * second + [(None, True)] * void
    for seed, group in enumerate(groups, start):
        for arm, won, seat in zip(games, group, seats):
            other = 'Ben' if seat == 'Ada' else 'Ada'
            arm.append(dict(seed=seed, winner={True: seat, False: other, None: 'void'}[won]))
    return games


def rec(*arms, **change):
    """A record with deals. An arm is (help, games)."""
    arms = [dict(ARM, help=h, games=g) for h, g in arms]
    new = dict(RECORD, date='2026-12-27T20:10:00Z', commit='1a2b3c4', deals=1, arms=arms)
    return dict(new, **change)


def in_ben(record):
    """The same results with the model in Ben's seat."""
    swap = {'Ada': 'Ben', 'Ben': 'Ada'}
    arms = [
        dict(a, seat='Ben', games=[dict(g, winner=swap[g['winner']]) for g in a['games']])
        for a in record['arms']
    ]
    return dict(record, arms=arms, pilots=record['pilots'][::-1])


def both_arms(**groups):
    first, second = dealt(**groups)
    return rec((False, first), (True, second))


HEAD = '2026-12-27 20:10  1a2b3c4  google/gemma-3-4b (Ada)  '


class Pairs(unittest.TestCase):
    def test_groups(self):
        for seats in (('Ada', 'Ada'), ('Ben', 'Ben'), ('Ben', 'Ada')):
            a, b = dealt(1, 2, 3, 4, seats=seats)
            arms = [dict(seat=s, games=g) for s, g in zip(seats, (a, b))]
            # void and drawn, on either side and on both
            for seed, x, y in (
                (100, 'void', 'Ada'),
                (101, 'Ada', 'void'),
                (102, 'draw', 'Ben'),
                (103, 'Ben', 'draw'),
                (104, 'void', 'void'),
            ):
                a.append(dict(seed=seed, winner=x))
                b.append(dict(seed=seed, winner=y))
            a.append(dict(seed=200, winner=seats[0]))  # only one arm has these
            b.append(dict(seed=201, winner=seats[1]))
            b.reverse()  # matched by seed, not by order
            want = dict(both=1, neither=2, first=3, second=4, dropped=5, same=3)
            self.assertEqual(bench.pairs(*arms), want, seats)

    def test_chance(self):
        self.assertEqual(bench.chance(0, 0), 1.0)
        self.assertEqual(bench.chance(0, 5), 0.0625)
        self.assertEqual(bench.chance(5, 0), 0.0625)
        self.assertEqual(round(bench.chance(0, 6), 3), 0.031)
        self.assertEqual(round(bench.chance(5, 15), 3), 0.041)
        self.assertEqual(round(bench.chance(15, 5), 3), 0.041)
        self.assertEqual(round(bench.chance(6, 14), 3), 0.115)
        self.assertEqual(bench.chance(3, 3), 1.0)

    def printed(self, *records):
        d = folder(self)
        shutil.copy(os.path.join(ROOT, 'bench.py'), d)
        done = command(d, *[bench.save(r, os.path.join(d, 'in')) for r in records])
        self.assertEqual((done.returncode, done.stderr), (0, ''))
        return done.stdout.splitlines()

    def test_printed(self):
        sample = both_arms(both=12, neither=42, first=14, second=30, void=2)
        self.assertEqual(
            self.printed(sample),
            [
                'First:  ' + HEAD + 'plain, votes 1',
                'Second: ' + HEAD + 'with help, votes 1',
                '98 deals. Won by both 12, by neither 42, only by the first 14,'
                ' only by the second 30. 2 left out.',
                'More than chance: a split this uneven comes up 2% of the time by chance.',
                'Same winner in 54 of 98 deals. Unrelated deals would give about 52.',
            ],
        )
        for first, second, verdict in (
            (5, 15, 'More than chance: a split this uneven comes up 4%'),
            (0, 5, 'Could be chance: a split this uneven comes up 6%'),
            (6, 14, 'Could be chance: a split this uneven comes up 12%'),
            (4, 16, 'More than chance: a split this uneven comes up 1%'),
            (0, 8, 'More than chance: a split this uneven comes up less than 1%'),
            (0, 0, 'Could be chance: a split this uneven comes up 100%'),
            (8, 19, 'Could be chance: a split this uneven comes up 5%'),
            # p = 0.049983 and 0.050016, then 0.009982 and 0.010014
            (117, 150, 'More than chance: a split this uneven comes up 5%'),
            (125, 159, 'Could be chance: a split this uneven comes up 5%'),
            (130, 176, 'More than chance: a split this uneven comes up less than 1%'),
            (143, 191, 'More than chance: a split this uneven comes up 1%'),
        ):
            out = self.printed(both_arms(both=1, first=first, second=second))
            self.assertEqual(out[3], verdict + ' of the time by chance.')
        # 1.67 unrelated deals round up
        out = self.printed(both_arms(both=1, neither=2))
        self.assertIn(' 0 left out.', out[2])
        self.assertEqual(out[4], 'Same winner in 3 of 3 deals. Unrelated deals would give about 2.')

        # plain is the first, also when the file has the arm with help first
        plain, helped = dealt(first=1)
        out = self.printed(rec((True, helped), (False, plain)))
        self.assertEqual(out[0], 'First:  ' + HEAD + 'plain, votes 1')
        self.assertIn('only by the first 1, only by the second 0.', out[2])

        # two runs: plain with plain and help with help, whatever their order, here in Ben's seat
        plain, helped = dealt(first=1), dealt(second=2)
        a = in_ben(rec((False, plain[0]), (True, helped[0]), pilots=['local:m', 'ai']))
        b = in_ben(rec((True, helped[1]), (False, plain[1]), pilots=['local:x\x1b[2J', 'ai']))
        b.update(date='2026-12-28T08:00:00Z', commit='ff', dirty=True, finished=False)
        b['arms'][0]['votes'] = 5
        out = self.printed(a, b)
        self.assertEqual(len(out), 10)
        second = 'Second: 2026-12-28 08:00  ff+  x [2J (Ben)  '
        self.assertEqual(
            out[:3],
            [
                'First:  2026-12-27 20:10  1a2b3c4  m (Ben)  plain, votes 1',
                second + 'plain, votes 1, unfinished',
                '1 deals. Won by both 0, by neither 0, only by the first 1,'
                ' only by the second 0. 0 left out.',
            ],
        )
        self.assertEqual(out[5], 'First:  2026-12-27 20:10  1a2b3c4  m (Ben)  with help, votes 1')
        self.assertEqual(out[6], second + 'with help, votes 5, unfinished')
        self.assertIn('only by the first 0, only by the second 2.', out[7])

        # one run with help against two arms matches help only
        one = rec((True, dealt(first=3)[0]))
        out = self.printed(one, both_arms(second=3))
        self.assertEqual(len(out), 5)
        self.assertEqual(out[0], 'First:  ' + HEAD + 'with help, votes 1')
        self.assertEqual(out[1], 'Second: ' + HEAD + 'with help, votes 1')
        # one arm each: compared whatever their help
        out = self.printed(one, rec((False, dealt(first=3)[1])))
        self.assertEqual(len(out), 5)
        self.assertEqual(out[1], 'Second: ' + HEAD + 'plain, votes 1')
        self.assertIn('only by the first 3,', out[2])
        # also the other way round: two arms first, one arm second, matched by help
        out = self.printed(both_arms(second=3), one)
        self.assertEqual(len(out), 5)
        self.assertEqual(out[0], 'First:  ' + HEAD + 'with help, votes 1')
        self.assertEqual(out[1], 'Second: ' + HEAD + 'with help, votes 1')

    def test_refused(self):
        d = folder(self)
        shutil.copy(os.path.join(ROOT, 'bench.py'), d)

        def path(r):
            return bench.save(r, os.path.join(d, 'in'))

        def refused(message, *files):
            done = command(d, *files)
            got = (done.returncode, done.stdout, done.stderr)
            self.assertEqual(got, (1, '', message + '\n'), files)

        games = dealt(both=1, first=1)
        one, two = path(rec((False, games[0]))), path(both_arms(both=1))
        missing, broken = os.path.join(d, 'missing.json'), os.path.join(d, 'broken.json')
        with open(broken, 'w') as f:
            f.write('{')
        other = path(dict(rec((False, games[0])), schema=2))
        deep = os.path.join(d, 'deep.json')
        with open(deep, 'w') as f:
            f.write('[' * 1000000)
        for bad in (missing, broken, other, deep):
            refused(f'Cannot read {bad}.', bad)
            refused(f'Cannot read {bad}.', two, bad)
        old = path(dict(RECORD, arms=[ARM, dict(ARM, help=True)]))
        for files in ([old], [two, old], [old, two], [path(RECORD)]):
            refused('A run without saved games cannot be compared.', *files)
        for half in (0, 1):  # one arm with games, one without
            arms = rec((False, games[0]), (True, games[1]))['arms']
            del arms[half]['games']
            refused('A run without saved games cannot be compared.', path(dict(RECORD, arms=arms)))
        refused('This run has one arm, so give a second run to compare it with.', one)
        for change, message in (
            (dict(decks=['red', 'dimir']), 'The two runs have different decks.'),
            (dict(decks=['dimir', 'red']), 'The two runs have different decks.'),
            (dict(pilots=['local:a', 'local:b']), 'The two runs have different opponents.'),
        ):
            refused(message, one, path(rec((False, games[1]), **change)))
        # the same two decks in the other seats are other decks
        swapped = [
            path(rec((False, games[i]), decks=decks))
            for i, decks in enumerate((['red', 'dimir'], ['dimir', 'red']))
        ]
        refused('The two runs have different decks.', *swapped)
        # two models: the one that is not reported is the opponent
        models = [
            path(rec((False, games[i]), pilots=['local:m', f'local:{x}']))
            for i, x in enumerate('ab')
        ]
        refused('The two runs have different opponents.', *models)
        ben = in_ben(rec((False, games[1])))
        refused('The two runs report different seats.', one, path(ben))
        helped = path(rec((True, games[0]), (True, games[1])))
        refused('The two runs have no plain arm or arm with help in common.', one, helped)
        none = 'No deal is left to compare.'
        refused(none, one, path(rec((False, dealt(both=2, start=50)[0]))))
        refused(none, path(both_arms(void=3)))
        # one of the two comparisons has nothing left
        refused(none, path(rec((False, games[0]), (True, []))), two)
        done = command(d, one, one, one)
        usage = 'Usage: python3 bench.py [FILE [FILE]]\n'
        self.assertEqual((done.returncode, done.stdout, done.stderr), (1, '', usage))
        # another model, other votes and another commit are what one compares
        changed = rec((False, games[1]), pilots=['local:new', 'ai'], commit='0000000')
        changed['arms'][0]['votes'] = 5
        self.assertEqual(command(d, one, path(changed)).returncode, 0)


if __name__ == '__main__':
    unittest.main()

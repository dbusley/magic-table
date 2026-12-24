"""Saved benchmark results. No model, no network, no Java. Run: python3 -m unittest discover tests"""

import contextlib, copy, io, json, os, shutil, subprocess, sys, tempfile, types, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import bench, play

DECK = os.path.join(ROOT, 'decks', 'red.txt')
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
    """play.main() with the games made up. A game that is an exception is raised."""
    home = home or folder(test)
    games, calls = list(games), []

    def one_game(a, k, models, show, label=''):
        calls.append((label, a.plain, a.votes))
        g = games.pop(0) if games else game()
        if isinstance(g, BaseException):
            raise g
        return g

    out, code = io.StringIO(), None
    with (
        mock.patch.object(sys, 'argv', ['play.py', DECK, DECK, '--no-view', *argv]),
        mock.patch.object(play, 'H', home),
        mock.patch.object(play, 'Model', model),
        mock.patch.object(play, 'one_game', one_game),
        mock.patch.object(play.runtime, 'ready', lambda: None),
        contextlib.redirect_stdout(out),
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


class Compare(unittest.TestCase):
    def test_same_votes_in_both_arms(self):
        self.assertEqual(
            run(self, '--compare').calls, [('plain', True, 1), ('with help', False, 1)]
        )
        self.assertEqual(
            run(self, '--compare', '--votes', '3').calls,
            [('plain', True, 3), ('with help', False, 3)],
        )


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


if __name__ == '__main__':
    unittest.main()

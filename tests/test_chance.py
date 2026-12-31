import contextlib, hashlib, io, json, math, os, random, re, sys, tempfile, unittest
from unittest import mock

H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(H, x) for x in ('tests', 'training', 'tools')] + [H]
import data, export, games_db
from test_training import example, make_db
from test_viewer import HTML, NODE, PAGE, node, page_part

NAMES = ('Ada', 'Ben')
PURE = page_part('// pure:start', '// pure:end')
RUN = """
const [calls] = JSON.parse(SENT());
const f = {startOf, viewOf, features, chance, chances, chanceText};
process.stdout.write(JSON.stringify(calls.map(([name, args]) =>
    name == 'viewOf' ? f.viewOf(args[0], args[1], args[1][args[2]], args[3]) : f[name](...args))));
"""


def ask(*calls):
    """What the page's functions say, one answer for each (name, args)."""
    r = node(PURE + RUN, json.dumps([calls]))
    if r.returncode:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


def card(name, kind='', pt=None):
    """A card in a picture. kind: l for a land, lo for a planeswalker."""
    c = dict(i=1, n=name)
    if kind:
        c[kind] = 1 if kind == 'l' else 4
    if pt is not None:
        c['pt'] = pt
    return c


def player(name, life=20, hand=3, bf=(), **more):
    hand = [card(f'{name} held {i}') for i in range(hand)]
    return dict(dict(name=name, life=life, lib=50, hand=hand, gy=[], ex=[], bf=list(bf)), **more)


def picture(turn=1, phase='MAIN1', active='Ada', a=None, b=None, log=()):
    players = [player('Ada', **(a or {})), player('Ben', **(b or {}))]
    return dict(turn=turn, phase=phase, active=active, players=players, log=list(log))


def board(rng):
    lands = ['Mountain', 'Island', 'Swamp', 'Blooming Marsh', 'Plains']
    some = [card(rng.choice(lands), 'l') for _ in range(rng.randrange(6))]
    some += [card('Bear', pt=f'{rng.randrange(-2, 5)}/2') for _ in range(rng.randrange(4))]
    some += [card('Jace', 'lo') for _ in range(rng.randrange(2))]
    return some


def made_up(seed, turns=8):
    """The pictures of one game: each turn has some before the draw and some after it."""
    rng, frames = random.Random(seed), []
    first = rng.choice(NAMES)
    for turn in range(turns + 1):
        active = first if turn % 2 else NAMES[1 - NAMES.index(first)]
        phases = ['UPKEEP', 'DRAW', 'MAIN1', 'COMBAT_DAMAGE', 'END_OF_TURN']
        if turn == 0:
            phases = ['']
        elif turn % 3 == 0:
            phases = ['UPKEEP', 'DRAW']  # nothing after the draw yet
        for i, phase in enumerate(phases):
            sides = [
                dict(life=rng.randrange(1, 25), hand=rng.randrange(8), bf=board(rng))
                for _ in NAMES
            ]
            log = [f'Turn: Turn {turn} ({active})'] if turn and not i else []
            frames.append(picture(turn, phase, active if turn else '', *sides, log=log))
    return frames


def game(frames, pilots=('google/gemma-3-4b', "Forge's AI"), **more):
    top = dict(decks=['Mono-Red', 'Dimir Deceit'], pilots=list(pilots), label='x', live=False)
    return dict(dict(top, result='', frames=frames), **more)


def odds(g, frames, *ats):
    return ask(*(('chances', [g, frames, at]) for at in ats))


@unittest.skipUnless(NODE, 'Node is not installed: check the page criteria of spec 072 by hand')
class Page(unittest.TestCase):
    def test_the_page_and_python_agree(self):
        with open(os.path.join(H, 'tests', 'chances.json'), encoding='utf-8') as f:
            examples = json.load(f)
        self.assertEqual(len(examples), 200)
        views = [e['view'] for e in examples]
        got = ask(*(('chance', [v]) for v in views), *(('features', [v]) for v in views))
        for e, chance in zip(examples, got[:200]):
            self.assertAlmostEqual(chance, e['chance'], delta=0.0001, msg=e['view'])
        columns = list(zip(*got[200:]))
        self.assertEqual(len(columns), 22)
        for i, column in enumerate(columns):
            self.assertTrue(any(x > 0 for x in column), f'feature {i} is never on')
            # the first six say who is ahead, so they can also be below 0
            off = (lambda x: x < 0) if i < 6 else (lambda x: x == 0)
            self.assertTrue(any(map(off, column)), f'feature {i} is never off')

    def test_the_page_has_todays_model(self):
        with open(os.path.join(H, 'training', 'model.py'), 'rb') as f:
            today = hashlib.sha256(f.read()).hexdigest()[:12]
        (line,) = re.findall(r'(?m)^const CHANCE=(.*);$', HTML)
        self.assertEqual(
            json.loads(line)['model'],
            today,
            'training/model.py has changed. Run: build/training/bin/python training/export.py',
        )

    def test_the_page_reads_a_picture_as_the_index_does(self):
        for seed in range(6):
            frames = made_up(seed)
            frames[5]['players'][0].update(gy=[card('B'), card('A')], ex=[card('')])
            first = frames[1]['active']
            pilots = ('google/gemma-3-4b', "Forge's AI" if seed % 2 else 'you')
            label = ['x, plain', 'x, with help', 'x'][seed % 3]
            g = game(frames, pilots, label=label)
            rows = list(games_db._turns(frames))
            row = dict(id='g', label=label, round=1, seed=seed, starter=first, winner='Ada')
            row.update(deck_a='Mono-Red', deck_b='Dimir Deceit', turns=9, detail='')
            row.update(pilot_a=pilots[0], pilot_b=pilots[1], help_b=None)
            row['help_a'] = games_db._help(H, 'no-transcript', label, pilots[0])
            with tempfile.TemporaryDirectory() as folder:
                db = os.path.join(folder, 'games.sqlite')
                # data.load leaves out a game with a person, so the pilots are set after it
                make_db(db, [(dict(row, pilot_b="Forge's AI"), rows)])
                examples = data.load(db)
            last = len(frames) - 1
            chosen = ask(*(('startOf', [frames, frames.index(f)]) for f in _last_of_turns(frames)))
            for start, want in zip(chosen, rows):
                self.assertEqual((start['turn'], start['phase']), (want['turn'], want['phase']))
                self.assertEqual(len(start['players'][0]['hand']), want['hand_a'])
                self.assertEqual(start['players'][1]['life'], want['life_b'])
            at = [next(i for i, f in enumerate(frames) if f == s) for s in chosen]
            views = ask(*(('viewOf', [g, frames, i, n]) for i in at for n in NAMES))
            self.assertEqual(len(views), len(examples))
            for got, e in zip(views, examples):
                want = json.loads(json.dumps(e.view._asdict()))
                self.assertEqual(got, want)
            self.assertIsNone(ask(('startOf', [frames, 0]))[0])
            self.assertGreater(last, 20)
        # help comes first, then the end of the label
        frames = made_up(1)
        for given, label, want in (
            ([True, None], 'x, plain', ', with help'),
            ([False, None], 'x', ', plain'),
            (None, 'x, with help', ', with help'),
            (None, 'x', ''),
        ):
            g = game(frames, label=label, help=given)
            (v,) = ask(('viewOf', [g, frames, 4, 'Ada']))
            self.assertEqual(v['my_pilot'], 'google/gemma-3-4b' + want)
            self.assertEqual(v['their_pilot'], "Forge's AI")

    def test_nothing_from_later_in_the_game_counts(self):
        frames = made_up(3)
        g = game(frames, result='Ada wins on turn 8')
        ats = range(len(frames) - 1)
        before = odds(g, frames, *ats)
        self.assertGreater(len({json.dumps(x) for x in before}), 4)
        for at in ats:
            later = made_up(99)
            changed = frames[: at + 1] + later[at + 1 :] + later[:3]
            for f in changed[at + 1 :]:
                f['log'] = ['Turn: Turn 1 (Ada)', 'Turn: Turn 1 (Ben)']
            self.assertEqual(odds(dict(g, frames=changed), changed, at), [before[at]], at)
        # and within a turn it changes once at most: at the first picture after the draw
        turns = {}
        for f, x in zip(frames, before):
            if f['phase'] not in ('', 'UPKEEP', 'DRAW'):
                turns.setdefault(f['turn'], set()).add(json.dumps(x))
        self.assertTrue(all(len(x) == 1 for x in turns.values()), turns)

    def test_a_person_sees_only_their_own_number(self):
        frames = made_up(5)
        for seat, pilots in enumerate((('you', "Forge's AI"), ("Forge's AI", 'you'))):
            hidden = json.loads(json.dumps(frames))
            for f in hidden:
                other = f['players'][1 - seat]
                other['hand'] = [dict(i=0, n='') for _ in other['hand']]
            running = dict(live=True, people=[NAMES[seat]])
            ats = range(3, len(frames))
            named = odds(game(frames, pilots, **running), frames, *ats)
            unnamed = odds(game(hidden, pilots, **running), hidden, *ats)
            self.assertEqual(named, unnamed)
            own = ask(*(('startOf', [frames, at]) for at in ats))
            views = ask(
                *(
                    ('viewOf', [game(frames, pilots), frames, frames.index(s), NAMES[seat]])
                    for s in own
                )
            )
            mine = ask(*(('chance', [v]) for v in views))
            self.assertEqual(named, [{NAMES[seat]: p} for p in mine])
            # a server that went away has not finished the game
            gone = odds(game(hidden, pilots, live=False), hidden, *ats)
            self.assertEqual(gone, named)
            # once it is over, both
            over = game(frames, pilots, result='Ada wins on turn 8')
            self.assertEqual(sorted(odds(over, frames, 3)[0]), list(NAMES))

    def test_both_numbers_add_up(self):
        frames = made_up(7)
        ats = range(3, len(frames))
        for g in (game(frames, live=True), game(frames, result='Ben wins on turn 8')):
            got = odds(g, frames, *ats[:-1])
            for x in got:
                self.assertEqual(sorted(x), list(NAMES))
                self.assertAlmostEqual(x['Ada'] + x['Ben'], 1, places=12)
        # Ada's is the middle between her own and what Ben's leaves
        at = 4
        (start,) = ask(('startOf', [frames, at]))
        views = ask(*(('viewOf', [g, frames, frames.index(start), n]) for n in NAMES))
        a, b = ask(*(('chance', [v]) for v in views))
        self.assertAlmostEqual(odds(g, frames, at)[0]['Ada'], (a + 1 - b) / 2, places=12)
        shares = [i / 2000 for i in range(2001)]
        said = ask(*(('chanceText', [p]) for p in shares), *(('chanceText', [1 - p]) for p in shares))
        for p, mine, theirs in zip(shares, said, said[2001:]):
            ends = {'under 1% to win': 'over 99% to win', 'over 99% to win': 'under 1% to win'}
            if mine in ends:
                self.assertEqual(theirs, ends[mine], p)
            else:
                self.assertEqual(int(mine.split('%')[0]) + int(theirs.split('%')[0]), 100, p)
        self.assertEqual(
            ask(*(('chanceText', [p]) for p in (0.62, 0.004, 0.0099, 0.01, 0.99, 0.993))),
            ['62% to win', 'under 1% to win', 'under 1% to win', '1% to win', '99% to win']
            + ['over 99% to win'],
        )

    def test_when_there_is_no_number(self):
        frames = [picture(0, '', ''), picture(1), picture(2, active='Ben')]
        self.assertEqual(sorted(odds(game(frames), frames, 1)[0]), list(NAMES))

        def none(frames, at=1, pilots=('a', 'b'), **top):
            self.assertEqual(odds(game(frames, pilots, **top), frames, at), [{}], (frames, top))

        none(frames, 0)
        none([picture(1, a=dict(life=0))], 0)
        none([picture(1), picture(1, 'COMBAT_DAMAGE', b=dict(life=-3))])
        # dead only in the picture that stands for the turn
        none([picture(1, a=dict(life=0)), picture(1, 'END_OF_TURN')])
        none(frames, 2, result='Ada wins on turn 2')
        self.assertTrue(odds(game(frames, result='Ada wins on turn 2'), frames, 1)[0])
        none(frames, format='brawl')
        none(frames, pilots=("Forge's AI", 'a friend'))
        none(frames, pilots=('a friend', 'you'), live=True)
        none(frames, pilots=('you', 'you'))
        for key in ('decks', 'pilots'):
            g = game(frames)
            del g[key]
            self.assertEqual(odds(g, frames, 1), [{}], key)
        for key in ('turn', 'phase', 'active', 'players', 'log'):
            broken = json.loads(json.dumps(frames))
            del broken[1][key]
            none(broken)
        for key in ('name', 'life', 'lib', 'hand', 'gy', 'ex', 'bf'):
            broken = json.loads(json.dumps(frames))
            del broken[1]['players'][1][key]
            none(broken)
        for bad in (dict(i=1), dict(i=1, n='Bear', pt='x'), None):
            broken = json.loads(json.dumps(frames))
            broken[1]['players'][0]['bf'] = [bad]
            none(broken)
        none([], 0)
        none(frames, 7)

    def test_the_opponents_deck_changes_nothing(self):
        frames, known = made_up(5), _known()
        note = ' It has never seen your deck, so take it as a rough guess.'
        for seat, pilots in enumerate((('you', "Forge's AI"), ("Forge's AI", 'you'))):
            name = NAMES[seat]
            for mine, unseen in ((known[0], False), ('My own deck', True)):
                seen = []
                for theirs in (known[1], 'Their secret deck', '', None):
                    decks = [mine, theirs] if seat == 0 else [theirs, mine]
                    g = game(frames, pilots, live=True, decks=decks)
                    numbers = odds(g, frames, *range(3, len(frames)))
                    bar = dict(feed=[], decks=decks, pilots=pilots, live=True, result='')
                    text, whys = said(bar, name, numbers[-1])
                    seen.append([numbers, text, whys])
                    self.assertEqual(list(numbers[-1]), [name])
                    self.assertEqual(whys[0].endswith(note), unseen, whys)
                    self.assertNotIn('one of these', whys[0])
                self.assertTrue(all(x == seen[0] for x in seen), seen)

    def test_the_bar_says_it(self):
        known = _known()
        note = (
            'An estimate from what Ada can see at the start of this turn: life, lands, creatures '
            'and cards in hand. It learned from games between Forge\'s AI and small local models, '
            'so it takes a person to play like Forge\'s AI.'
        )
        rough = ' It has never seen one of these decks, so take it as a rough guess.'
        # a finished game, also one of a person, goes by both decks
        for decks, says in ((known[:2], note), ([known[0], 'My own deck'], note + rough)):
            for pilots in ((), ('you', "Forge's AI")):
                over = dict(feed=[], decks=decks, pilots=pilots, live=False, result='Ada wins')
                text, whys = said(over, 'Ada', {'Ada': 0.62})
                self.assertTrue(text.endswith('3 in hand · 50 in library · 62% to win'), text)
                self.assertEqual(whys, [says])
        self.assertTrue(said(over, 'Ada', {})[0].endswith('50 in library'))


def said(g, name, numbers):
    """What side() writes about this player: the line, and its hover texts."""
    code = (
        PAGE
        + 'const el=(t,c,x)=>{const e=document.createElement(t);if(c)e.className=c;'
        + 'if(x!=null)e.textContent=x;return e};\n'
        + PURE
        + page_part('function side(', 'let held=')
        + """
const [G, p, odds] = JSON.parse(SENT());
const bubble = () => '', scrolled = () => {}, lastLife = {}, ids = new Set(), hands = true;
// no pictures came before, so no card in a hand is new
const at = 0;
Object.assign(G, {frames: [], cards: {}});
const card = () => node('div'), lands = () => node('div'), box = node('div');
const real = document.createElement;
document.createElement = tag => Object.assign(real(tag), {classList: {add() {}, remove() {}},
    firstChild: {textContent: ''}, style: {setProperty() {}}, getAttribute: () => ''});
Object.defineProperty(box, 'firstChild', {get() { return this.children[0] }});
side(box, p, {active: 'Ada'}, false, {}, odds);
const meta = box.children[0].children[2].children[2];
process.stdout.write(JSON.stringify([meta.textContent, meta.children.map(c => c.dataset.why)]));
"""
    )
    r = node(code, json.dumps([g, player(name), numbers]))
    if r.returncode:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


def _known():
    """The decks that the model in the page has seen."""
    return json.loads(re.search(r'(?m)^const CHANCE=(.*);$', HTML)[1])['known']


def _last_of_turns(frames):
    last = {f['turn']: f for f in frames if f['turn']}
    return list(last.values())


class _Scaler:
    mean_ = [1.5] * 22
    scale_ = [0.5 + i / 10 for i in range(22)]


class _Regression:
    coef_ = [[(i - 9) / 20 for i in range(22)]]
    intercept_ = [0.25]

    def predict_proba(self, rows):
        z = lambda row: self.intercept_[0] + sum(c * x for c, x in zip(self.coef_[0], row))
        return [[1 - p, p] for p in (1 / (1 + math.exp(-z(row))) for row in rows)]


class _Pipeline:
    def __init__(self, *steps):
        self.steps = [(str(i), step) for i, step in enumerate(steps)]

    def predict_proba(self, rows):
        scaler, regression = (step for _, step in self.steps)
        return regression.predict_proba(
            [[(x - m) / s for x, m, s in zip(row, scaler.mean_, scaler.scale_)] for row in rows]
        )


# training/model.py of a made-up repository. It writes down what it is given to learn from
STAND_IN = """
import json, os, sys
sys.path.insert(0, %r)
from test_chance import _Pipeline, _Regression, _Scaler

class Model:
    def fit(self, views, won, weights):
        with open(os.path.join(os.path.dirname(__file__), 'learned.json'), 'w') as f:
            json.dump([[v.my_deck, v.turn, w] for v, w in zip(views, won)], f)
        self._model = _Pipeline(_Scaler(), _Regression())

    def chances(self, views):
        return [p for _, p in self._model.predict_proba([[v.turn] * 22 for v in views])]

def make():
    return Model()
"""

PAGE_FILE = 'first\nconst CHANCE={};\nlast\n'


def _split_games():
    """Examples of which some are in the training set, some in the test set and some held out."""
    some = [example(deal=deal, turn=deal) for deal in range(1, 31)]
    held = example(deal=40, turn=40, matchup=('Mono-Red', 'Mono-Red'))
    return some + [held]


class Export(unittest.TestCase):
    def test_the_line_gives_the_models_own_chance(self):
        pipeline = _Pipeline(_Scaler(), _Regression())
        line = export.line(pipeline, b'the source', ['A </script>', 'B'])
        self.assertNotIn('\n', line)
        self.assertNotIn('</', line)
        self.assertTrue(line.startswith('const CHANCE=') and line.endswith(';'), line)
        said = json.loads(line[len('const CHANCE=') : -1])
        self.assertEqual(sorted(said), ['bias', 'known', 'model', 'weights'])
        self.assertEqual(said['model'], hashlib.sha256(b'the source').hexdigest()[:12])
        self.assertEqual(said['known'], ['A </script>', 'B'])
        self.assertEqual(len(said['weights']), 22)
        for number in re.findall(r'-?\d+\.\d+', line):
            self.assertEqual(len(number.split('.')[1]), 6, number)
        rng = random.Random(1)
        for _ in range(20):
            row = [rng.randrange(-3, 4) for _ in range(22)]
            z = said['bias'] + sum(w * x for w, x in zip(said['weights'], row))
            self.assertAlmostEqual(1 / (1 + math.exp(-z)), pipeline.predict_proba([row])[0][1], 4)
        for wrong in (
            _Pipeline(_Regression()),
            _Pipeline(_Scaler(), _Scaler()),
            _Pipeline(_Regression(), _Scaler()),
            _Pipeline(_Scaler(), _Scaler(), _Regression()),
            object(),
        ):
            with self.assertRaises(ValueError):
                export.line(wrong, b'', [])

    def test_it_learns_on_the_training_set_and_fails_cleanly(self):
        def repository(folder, model=STAND_IN % os.path.join(H, 'tests'), page=PAGE_FILE):
            for name in ('training', 'tests'):
                os.makedirs(os.path.join(folder, name), exist_ok=True)
            with open(os.path.join(folder, 'viewer.html'), 'w') as f:
                f.write(page)
            if model is not None:
                with open(os.path.join(folder, 'training', 'model.py'), 'w') as f:
                    f.write(model)

        def run(folder, load=_split_games, db=()):
            out = io.StringIO()
            found = mock.patch.object(data, 'load', lambda db: load()) if load else None
            with mock.patch.object(export, '_H', folder), found or contextlib.nullcontext():
                with contextlib.redirect_stderr(out), contextlib.redirect_stdout(out):
                    code = export._main(list(db))
            return code, out.getvalue()

        def read(folder, *path):
            with open(os.path.join(folder, *path), encoding='utf-8') as f:
                return f.read()

        with tempfile.TemporaryDirectory() as folder:
            repository(folder)
            self.assertEqual(run(folder)[0], 0)
            train = data.split(_split_games()).train
            self.assertTrue(0 < len(train) < 30)
            learned = json.loads(read(folder, 'training', 'learned.json'))
            self.assertEqual(sorted(t for _, t, _ in learned), sorted(e.view.turn for e in train))
            first, line, last = read(folder, 'viewer.html').splitlines()
            self.assertEqual((first, last), ('first', 'last'))
            said = json.loads(line[len('const CHANCE=') : -1])
            self.assertEqual(said['known'], ['Dimir Deceit', 'Mono-Red'])
            examples = json.loads(read(folder, 'tests', 'chances.json'))
            self.assertEqual(len(examples), 200)
            self.assertEqual(sorted(examples[0]['view']), sorted(data.View._fields))

        def missing():
            raise FileNotFoundError

        cases = [
            (dict(model='import a_package_that_is_not_here'), {}, 'pip install -r'),
            (dict(), dict(load=missing), 'tools/games_db.py'),
            (dict(), dict(load=None, db=('--db', 'nowhere.sqlite')), 'tools/games_db.py'),
            (dict(), dict(load=list), 'no usable game'),
            (dict(model=None), {}, 'no training/model.py'),
            (dict(page='first\n'), {}, 'const CHANCE='),
            (dict(page=PAGE_FILE + 'const CHANCE={};\n'), {}, 'const CHANCE='),
            (
                dict(model=(STAND_IN % os.path.join(H, 'tests')).replace('_Scaler(), ', '')),
                {},
                'logistic regression',
            ),
        ]
        for made, ran, says in cases:
            with tempfile.TemporaryDirectory() as folder:
                repository(folder, **made)
                code, said = run(folder, **ran)
                self.assertEqual(code, 1, said)
                self.assertIn(says, said)
                self.assertEqual(read(folder, 'viewer.html'), made.get('page', PAGE_FILE))
                self.assertEqual(os.listdir(os.path.join(folder, 'tests')), [])


if __name__ == '__main__':
    unittest.main()

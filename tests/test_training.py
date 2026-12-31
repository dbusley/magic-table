import ast, contextlib, json, os, random, shutil, sqlite3, subprocess, sys, tempfile, unittest

H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(H, 'training'), os.path.join(H, 'tools'), H]
import data, evaluate, games_db

GEMMA = 'google/gemma-3-4b'
FORGE = "Forge's AI"
MIRROR = ('Mono-Red', 'Mono-Red')
# By the SHA-256 of 048:SEED, these of the seeds 1 to 30 are in the test set.
TEST_SEEDS = (5, 8, 10, 13, 14, 17, 24, 26, 27)
TRAIN_SEEDS = tuple(s for s in range(1, 31) if s not in TEST_SEEDS)
COUNTS = 'life library hand graveyard exile lands creatures walkers power'.split()
NO_MODEL = 'There is no training/model.py, so this is only the baseline.'
ONCE = 'Each look at these numbers that leads to a change of the model makes them worth less.'
NO_INDEX = 'There is no index of the games. Make it with: python3 tools/games_db.py'
INSTALL = (
    'python3 -m venv build/training',
    'build/training/bin/pip install -r training/requirements.txt',
)


def turn(n, active='Ada', a=None, b=None):
    """A row of the table turns. a and b change the columns of one side."""
    row = dict(turn=n, phase='MAIN1', active=active)
    for side, over in (('a', a or {}), ('b', b or {})):
        values = dict.fromkeys(COUNTS, 0)
        values.update(life=20, board=[], hand_cards=[])
        values.update(over)
        row.update({f'{key}_{side}': value for key, value in values.items()})
    return row


def game(gid, seed=1, rows=None, decks=('Mono-Red', 'Dimir Deceit'), **over):
    """One game: its row of the table games, and its turns."""
    row = dict(id=gid, label='x', round=1, deck_a=decks[0], deck_b=decks[1], pilot_a=GEMMA)
    row.update(pilot_b=FORGE, help_a=1, help_b=None, seed=seed, starter='Ada', winner='Ada')
    row.update(turns=9, detail='')
    row.update(over)
    return row, [turn(1)] if rows is None else rows


def make_db(path, games, without=()):
    """without: columns of the table games that an older database lacks."""
    of_games, of_turns = games_db._columns()
    for column in without:
        del of_games[column]
    with contextlib.closing(sqlite3.connect(path)) as con, con:
        con.execute(games_db._table('games', of_games, 'id'))
        con.execute(games_db._table('turns', of_turns, 'game, turn'))
        for row, turns in games:
            row = {k: v for k, v in row.items() if k not in without}
            games_db._add(con, 'games', row)
            for t in turns:
                t = {k: json.dumps(v) if isinstance(v, list) else v for k, v in t.items()}
                games_db._add(con, 'turns', dict(t, game=row['id']))
    return path


def load(games):
    with tempfile.TemporaryDirectory() as folder:
        return data.load(make_db(os.path.join(folder, 'games.sqlite'), games))


def view(**over):
    values = dict(turn=1, my_turn=True, i_started=True, my_deck='Mono-Red', my_pilot=GEMMA)
    values.update(their_pilot=FORGE, my_board=(), their_board=(), my_hand_cards=())
    values.update({f'{who}_{key}': 0 for who in ('my', 'their') for key in COUNTS})
    values.update(my_life=20, their_life=20)
    values.update(over)
    return data.View(**values)


def example(
    won=1, weight=1.0, deal=1, gid=None, matchup=('Dimir Deceit', 'Mono-Red'), **over
) -> data.Example:
    return data.Example(view(**over), won, weight, gid or f'g{deal}', deal, matchup)


class Load(unittest.TestCase):
    def test_both_sides(self):
        ada = dict(life=19, library=50, hand=6, graveyard=1, exile=2, lands=3, creatures=4)
        ada.update(walkers=5, power=7, board=['B', 'A'], hand_cards=['D', 'C'])
        ben = dict(life=11, library=40, hand=8, graveyard=9, exile=10, lands=12, creatures=13)
        ben.update(walkers=14, power=15, board=['E'], hand_cards=['F'])
        games = [
            game(
                'g1',
                seed=5,
                decks=('Zoo', 'Abzan'),
                starter='Ben',
                rows=[turn(2, 'Ben', ada, ben), turn(3, 'Ada', ada, ben)],
            ),
            game('g2', help_a=0, winner='Ben'),
            game('g3', help_a=None),
        ]
        got = load(games)
        counted = dict(turn=2, i_started=False, my_board=('A', 'B'), their_board=('E',))
        mine = view(
            **counted,
            my_turn=False,
            my_deck='Zoo',
            my_pilot=GEMMA + ', with help',
            their_pilot=FORGE,
            my_hand_cards=('C', 'D'),
            **{f'my_{k}': ada[k] for k in COUNTS},
            **{f'their_{k}': ben[k] for k in COUNTS},
        )
        theirs = view(
            turn=2,
            my_turn=True,
            i_started=True,
            my_deck='Abzan',
            my_pilot=FORGE,
            their_pilot=GEMMA + ', with help',
            my_board=('E',),
            their_board=('A', 'B'),
            my_hand_cards=('F',),
            **{f'my_{k}': ben[k] for k in COUNTS},
            **{f'their_{k}': ada[k] for k in COUNTS},
        )
        first = [e for e in got if e.game == 'g1']
        self.assertEqual(
            first[:2],
            [
                data.Example(mine, 1, 0.5, 'g1', 5, ('Abzan', 'Zoo')),
                data.Example(theirs, 0, 0.5, 'g1', 5, ('Abzan', 'Zoo')),
            ],
        )
        self.assertEqual([e.view.turn for e in first], [2, 2, 3, 3])
        self.assertEqual([e.view.my_turn for e in first], [False, True, True, False])
        for who in (GEMMA + ', with help', FORGE):
            self.assertEqual(sum(e.weight for e in first if e.view.my_pilot == who), 1)
        self.assertEqual(
            [(e.view.my_pilot, e.won) for e in got if e.game == 'g2'],
            [(GEMMA + ', plain', 0), (FORGE, 1)],
        )
        self.assertEqual([e.view.my_pilot for e in got if e.game == 'g3'], [GEMMA, FORGE])

    def test_only_what_the_player_sees(self):
        def made(hidden, deck, winner, seed, turns, detail, more):
            rows = [turn(1, b=dict(hand=2, hand_cards=hidden, life=18))]
            rows += [turn(2, 'Ben', b=dict(hand=2, hand_cards=hidden))] + more
            over = dict(winner=winner, turns=turns, detail=detail)
            return load([game('g1', seed, rows, ('Mono-Red', deck), **over)])

        one = made(['Secret', 'Other'], 'Dimir Deceit', 'Ada', 3, 2, 'Ben life 0', [])
        two = made(['Island', 'Swamp'], 'Mono-White Auras', 'Ben', 4, 30, 'else', [turn(3)])
        ada = lambda got: [e.view for e in got if e.view.my_deck == 'Mono-Red']
        self.assertEqual(ada(one), ada(two)[:2])
        self.assertEqual(len(ada(two)), 3)
        for hidden in ('Secret', 'Other', 'Dimir Deceit', 'Ben life'):
            self.assertNotIn(hidden, repr(ada(one)))
        self.assertEqual(
            data.View._fields,
            (
                'turn',
                'my_turn',
                'i_started',
                'my_deck',
                'my_pilot',
                'their_pilot',
                *(
                    f'{who}_{key}'
                    for key in 'life library hand graveyard exile lands creatures power walkers'.split()
                    for who in ('my', 'their')
                ),
                'my_board',
                'their_board',
                'my_hand_cards',
            ),
        )

    def test_coached_games_are_left_out(self):
        # both pilots have the names of models, so no other rule leaves these out
        both = dict(pilot_a='model-a', pilot_b='model-b', help_b=1)
        games = [
            game('plain', **both),
            game('ada', coach_a='m', **both),
            game('ben', coach_b='m, n', **both),
            game('none', coach_a=None, coach_b=None, **both),
        ]
        self.assertEqual({e.game for e in load(games)}, {'plain', 'none'})
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, 'games.sqlite')
            old = [game('g', **both)]
            make_db(path, old, without=('coach_a', 'coach_b'))
            self.assertEqual({e.game for e in data.load(path)}, {'g'})

    def test_usable_games(self):
        dead = [turn(1), turn(2, a=dict(life=0)), turn(3, b=dict(life=-4)), turn(4, a=dict(life=1))]
        got = load(
            [
                game('good', rows=dead),
                game('forge', pilot_a=FORGE, help_a=None, winner='Ben'),
                game('void', winner='void'),
                game('draw', winner='draw'),
                game('you', pilot_a='you', help_a=None),
                game('you-b', pilot_b='you'),
                game('stand', pilot_a='stand-in'),
                game('stand-b', pilot_b='stand-in'),
                game('no-seed', seed=None),
                game('no-starter', starter=None),
                game('over', rows=[turn(1, b=dict(life=0))]),
            ]
        )
        self.assertEqual({e.game for e in got}, {'good', 'forge'})
        good = [e for e in got if e.game == 'good']
        self.assertEqual([e.view.turn for e in good], [1, 1, 4, 4])
        self.assertEqual({e.weight for e in good}, {0.5})


class Splitting(unittest.TestCase):
    def examples(self):
        got = []
        for seed in range(1, 41):
            for n in range(3):
                got.append(example(deal=seed, gid=f'a{seed}', turn=n))
            got.append(example(deal=seed, gid=f'b{seed}', matchup=('Azorius', 'Mono-Red')))
        got += [example(deal=s, gid=f'm{s}', matchup=MIRROR) for s in (41, 42)]
        return got

    def test_deals_stay_together(self):
        got = self.examples()
        parts = data.split(got)
        deals = [{e.deal for e in p} for p in (parts.train, parts.test, parts.held_out)]
        self.assertFalse(deals[0] & deals[1] | deals[0] & deals[2] | deals[1] & deals[2])
        self.assertEqual(sorted(parts.train + parts.test + parts.held_out), sorted(got))
        self.assertEqual(parts.dropped, 0)
        for k in (5, 3):
            folds = data.folds(got, k)
            self.assertEqual(len(folds), k)
            for learn, check in folds:
                self.assertFalse({e.deal for e in learn} & {e.deal for e in check})
                self.assertEqual(sorted(learn + check), sorted(got))
                self.assertTrue(check)
            self.assertEqual(sorted(e for _, check in folds for e in check), sorted(got))
        self.assertEqual(len(data.folds(got)), 5)

    def test_held_out(self):
        # Mono-Red is in both seats, so there is no other way round, but the pair is sorted
        swapped = [
            game('g1', 1, decks=('Mono-Red', 'Dimir Deceit')),
            game('g2', 2, decks=('Dimir Deceit', 'Mono-Red')),
            game('g3', 3, decks=('Azorius', 'Zoo')),
        ]
        parts = data.split(load(swapped), ('Mono-Red', 'Dimir Deceit'))
        self.assertEqual({e.game for e in parts.held_out}, {'g1', 'g2'})
        self.assertEqual({e.game for e in parts.train + parts.test}, {'g3'})
        self.assertEqual(data.HELD_OUT, MIRROR)
        got = [
            example(deal=1, gid='m', matchup=MIRROR),
            # deal 1 is in the training set and 5 in the test set, and each is dropped
            example(deal=1, gid='d', turn=1),
            example(deal=1, gid='d', turn=2),
            example(deal=5, gid='m5', matchup=MIRROR),
            example(deal=5, gid='e'),
            example(deal=2, gid='kept'),
        ]
        parts = data.split(got)
        self.assertEqual(parts.held_out, [got[0], got[3]])
        self.assertEqual((parts.train, parts.test, parts.dropped), ([got[5]], [], 2))
        # games are counted: not their 2 deals, 4 turn numbers or 6 examples
        got += [example(deal=1, gid='d', turn=n) for n in (3, 4)]
        got += [example(deal=1, gid='second', turn=1)]
        self.assertEqual(data.split(got).dropped, 3)

    def test_stable(self):
        got = self.examples()
        where = lambda examples: {
            e.game: name
            for name, part in data.split(examples)._asdict().items()
            if name != 'dropped'
            for e in part
        }
        fold_of = lambda examples: {
            e.game: i for i, (_, check) in enumerate(data.folds(examples)) for e in check
        }
        before, folds = where(got), fold_of(got)
        more = [example(deal=s, gid=f'new{s}') for s in range(41, 90)]
        shuffled = got + more
        random.Random(1).shuffle(shuffled)
        after = where(shuffled)
        # deals 41 and 42 are of the held out matchup, so their new games are dropped
        self.assertEqual({g: after[g] for g in before}, before)
        self.assertNotIn('new41', after)
        self.assertEqual({g: fold_of(shuffled)[g] for g in folds}, folds)
        # a deal that is new to the held out matchup takes its games out
        late = where(got + [example(deal=1, gid='late', matchup=MIRROR)])
        self.assertEqual(
            late, {g: w for g, w in before.items() if g not in ('a1', 'b1')} | {'late': 'held_out'}
        )
        # The first 12 hex digits of shasum -a 256 for 048:SEED, where a fifth of 2^48 is
        # 0x333333333333.3, and for 048:fold:SEED, by 5:
        # 5: 11f54d013605, test.  20: 35057d7691db, train.  787716832076375: 812209c3cf55, train.
        # By 5 the second hash of these leaves 2, 4 and 4.
        parts = data.split([example(deal=s) for s in (5, 20, 787716832076375)])
        self.assertEqual([e.deal for e in parts.test], [5])
        self.assertEqual([e.deal for e in parts.train], [20, 787716832076375])
        of = fold_of([example(deal=s) for s in (5, 20, 787716832076375)])
        self.assertEqual(of, {'g5': 2, 'g20': 4, 'g787716832076375': 4})


class Fixed:
    """A stand-in that states what the function says about a view."""

    def __init__(self, say=lambda v: v.my_life / 100):
        self.say, self.fitted, self.asked = say, [], []

    def fit(self, views, won, weights):
        self.fitted.append((list(views), list(won), list(weights)))

    def chances(self, views):
        self.asked.append(list(views))
        return [self.say(v) for v in views]


class Judging(unittest.TestCase):
    def test_baseline(self):
        def seen(pilot, mine, theirs, won, weight):
            return example(won, weight, my_pilot=pilot, my_life=mine, their_life=theirs)

        train = [
            seen('P', 9, 5, 1, 0.5),
            seen('P', 20, 19, 0, 0.25),
            seen('P', 3, 4, 0, 1.0),
            seen('Q', 9, 5, 1, 1.0),
            seen('Q', 9, 5, 1, 1.0),
            seen('Q', 7, 7, 1, 1.0),
        ]
        on = [seen(p, m, 10, 0, 1.0) for p in 'PQR' for m in (11, 10, 9)]
        got = evaluate.predict(evaluate.Baseline(), train, on)
        want = [
            (0.5 + 1) / (0.75 + 2),  # P higher: 1 of 2 games weighs 0.5 of 0.75
            0.5,  # P is known, and has no example with equal life
            1 / 3,  # P lower: 0 of weight 1
            3 / 4,  # Q higher: 2 of 2
            2 / 3,  # Q equal: 1 of 1
            0.5,  # Q is known, and was never behind
            (2.5 + 1) / (2.75 + 2),  # R is new: all who were higher
            2 / 3,  # all who were equal
            1 / 3,  # all who were lower
        ]
        for g, w in zip(got, want):
            self.assertAlmostEqual(g, w)
        self.assertEqual(len(got), 9)

    def test_scores(self):
        long = [example(0, 0.1, 2, turn=n) for n in range(10)]
        both = [example(1, 1.0, 1)] + long
        said, base = [0.5] + [1.0] * 10, [0.5] * 11
        # one game with (0.5 - 1)^2 and one with (1 - 0)^2, each of weight 1
        self.assertAlmostEqual(evaluate.brier(said, both), (0.25 + 1) / 2)
        middle, low, high = evaluate.gain(said, base, both)
        self.assertAlmostEqual(middle, 0.25 - 0.625)
        # two deals drawn twice: the first twice gains 0, the second twice 0.25 - 1
        self.assertAlmostEqual(low, -0.75)
        self.assertAlmostEqual(high, 0.0)
        first, last = evaluate.calibration(said, both)
        # Wilson for 1 of 1 and 0 of 1: 1 / 4.8416 = 0.206543
        self.assertEqual(
            (first.low, first.high, first.deals, first.said, first.won), (0.4, 0.6, 1, 0.5, 1)
        )
        self.assertAlmostEqual(first.range[0], 0.206543, 5)
        self.assertAlmostEqual(first.range[1], 1.0)
        self.assertEqual(
            (last.low, last.high, last.deals, last.said, last.won), (0.8, 1.0, 1, 1.0, 0)
        )
        self.assertAlmostEqual(last.range[0], 0.0)
        self.assertAlmostEqual(last.range[1], 0.793457, 5)
        # said and won are weighted: 0.62 weighs 1, and 0.7 weighs 3 times 1/3 in all
        mixed = [example(1, 1.0, 1)] + [example(0, 1 / 4, 2) for _ in range(4)]
        (one,) = evaluate.calibration([0.62] + [0.7] * 4, mixed)
        self.assertAlmostEqual(one.said, 0.66)
        self.assertAlmostEqual(one.won, 0.5)
        self.assertEqual(one.deals, 2)
        edges = [0.0, 0.199999, 0.2, 0.4, 0.6, 0.6000000000000001, 0.8, 1.0]
        got = evaluate.calibration(edges, [example(deal=i) for i in range(8)])
        self.assertEqual(
            [(b.low, b.deals) for b in got], [(0.0, 2), (0.2, 1), (0.4, 1), (0.6, 2), (0.8, 2)]
        )
        self.assertEqual([b.low for b in evaluate.calibration([0.9], [example()])], [0.8])

    def test_ranges_count_deals(self):
        once = [example(s % 2, 0.5, s, f'g{s}', turn=n) for s in (1, 2, 3) for n in (1, 2)]
        twice = once + [e._replace(game='again' + e.game) for e in once]
        said = [0.1, 0.3, 0.5, 0.7, 0.9, 0.95]
        one, two = evaluate.calibration(said, once), evaluate.calibration(said * 2, twice)
        self.assertEqual([(b.deals, b.range) for b in one], [(b.deals, b.range) for b in two])
        base = [0.5] * 6
        first = evaluate.gain(said, base, once)
        for a, b in zip(first, evaluate.gain(said * 2, base * 2, twice)):
            self.assertAlmostEqual(a, b)
        order = [5, 2, 0, 3, 1, 4]
        take = lambda things: [things[i] for i in order]
        self.assertEqual(evaluate.gain(take(said), base, take(once)), first)
        # 40 deals: deal i states i/41, the baseline 0, and all won. The range was worked out by
        # a few lines of their own with random.Random(48).random(), the same on every Python.
        many = [example(deal=i) for i in range(1, 41)]
        middle, low, high = evaluate.gain([i / 41 for i in range(1, 41)], [0.0] * 40, many)
        self.assertAlmostEqual(middle, 0.6707317073170731, 12)
        self.assertAlmostEqual(low, 0.5908685306365259, 12)
        self.assertAlmostEqual(high, 0.760291493158834, 12)

        # deals of unequal weight: deal i has i % 4 + 1 games. Worked out the same way, as the
        # drawn gains over the drawn weights. A mean of each deal's mean would give other ends.
        # A third of the deals have games of several turns, and each game still weighs 1.
        uneven = [
            example(deal=i, gid=f'{i}-{n}', weight=1 / turns, turn=t)
            for i in range(1, 41)
            for n in range(i % 4 + 1)
            for turns in [3 if i % 3 == 0 else 1]
            for t in range(turns)
        ]
        said = [e.deal / 41 for e in uneven]
        middle, low, high = evaluate.gain(said, [0.0] * len(uneven), uneven)
        self.assertAlmostEqual(middle, 0.6685306365258775, 12)
        self.assertAlmostEqual(low, 0.5749787780146915, 12)
        self.assertAlmostEqual(high, 0.7670553242117788, 12)

    def test_too_few(self):
        def made(deals):
            # the first 12 of each deal lose, and the model knows who wins
            examples = [example(int(i > 12), 1.0, i) for i in range(1, deals + 1)]
            return examples, [0.5] * deals, [float(e.won) for e in examples]

        name = 'Dimir Deceit / Mono-Red, seen by google/gemma-3-4b'
        examples, base, said = made(30)
        counted = '30 games, 30 deals. Brier: baseline 0.250, model 0.000. Gain +0.250 (+0.250 to +0.250).'
        self.assertEqual(
            evaluate.report('Test set', examples, base, said),
            [
                'Test set',
                f'All games: {counted}',
                f'{name}: {counted}',
                '  Calibration of the model:',
                '    0% to 20%: 12 deals, said 0%, won 0% (range 0% to 24%)',
                '    80% to 100%: 18 deals, said 100%, won 100% (range 82% to 100%)',
                '  Calibration of the baseline:',
                '    40% to 60%: 30 deals, said 50%, won 60% (range 42% to 75%)',
            ],
        )
        self.assertEqual(
            evaluate.report('T', examples, base, None),
            [
                'T',
                'All games: 30 games, 30 deals. Brier: baseline 0.250.',
                f'{name}: 30 games, 30 deals. Brier: baseline 0.250.',
                '  Calibration of the baseline:',
                '    40% to 60%: 30 deals, said 50%, won 60% (range 42% to 75%)',
            ],
        )
        examples, base, said = made(29)
        # 29 deals in 30 games, so games are not what is counted
        examples += [examples[-1]._replace(game='again')]
        base, said = base + [0.5], said + [1.0]
        counted = '30 games, 29 deals. Brier: baseline 0.250, model 0.000.'
        self.assertEqual(
            evaluate.report('T', examples, base, said)[1:],
            [
                f'All games: {counted} Gain +0.250 (+0.250 to +0.250).',
                f'{name}: {counted} too few deals to judge',
            ],
        )
        self.assertEqual(
            evaluate.report('T', examples, base, None)[2],
            f'{name}: 30 games, 29 deals. Brier: baseline 0.250. too few deals to judge',
        )
        self.assertEqual(evaluate.report('T', [], [], None), ['T', 'No games.'])
        # a line for each matchup and pilot, in order, each with its own chances: all won, so
        # the Brier score of a line is (1 - chance) squared
        mixed = [example(my_pilot=f'a, {x}') for x in ('with help', 'plain')]
        mixed.append(example(matchup=MIRROR))
        one = '1 games, 1 deals. Brier:'
        few = 'too few deals to judge'
        self.assertEqual(
            evaluate.report('T', mixed, [0.9, 0.8, 0.7], [0.6, 0.5, 0.4])[2:],
            [
                f'Dimir Deceit / Mono-Red, seen by a, plain: {one} baseline 0.040, model 0.250. {few}',
                f'Dimir Deceit / Mono-Red, seen by a, with help: {one} baseline 0.010, model 0.160. {few}',
                f'Mono-Red / Mono-Red, seen by {GEMMA}: {one} baseline 0.090, model 0.360. {few}',
            ],
        )


# A model that writes down what it is given. It knows nothing.
STAND_IN = '''
import json, os

LOG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'log.jsonl')
made = []


def write(**what):
    with open(LOG, 'a') as f:
        f.write(json.dumps(what) + '\\n')


class StandIn:
    def __init__(self):
        made.append(self)
        self.n = len(made)

    def fit(self, views, won, weights):
        kinds = sorted({type(v).__name__ for v in views})
        write(call='fit', n=self.n, kinds=kinds, views=views, won=won, weights=weights)

    def chances(self, views):
        kinds = sorted({type(v).__name__ for v in views})
        write(call='chances', n=self.n, kinds=kinds, views=views)
        return [v.my_life / 100 for v in views]


def make():
    return StandIn()
'''

LIBRARY = data.View._fields.index('my_library')


def numbered(games):
    """Give every game a library size of its own, so that a view tells which game it is from."""
    for i, (_, turns) in enumerate(games):
        for n, t in enumerate(turns):
            t.update(library_a=100 + i, library_b=100 + i, life_a=10 + (i + n) % 7)
    return games


def season():
    """30 games of one matchup with the seeds 1 to 30, and two of the held out one."""
    games = [
        game(f'g{s:02}', s, [turn(1), turn(2, 'Ben')], winner=('Ada', 'Ben')[s % 3 == 0])
        for s in range(1, 31)
    ]
    games += [game(f'm{s}', s, decks=MIRROR) for s in (41, 42)]
    games += [game('dropped', 41)]
    return numbered(games)


def long_season():
    """Games of uneven length. The lives, and so the stand-in's chances, run from 1 to 99."""
    r = random.Random(7)
    die = lambda sides: int(r.random() * sides) + 1  # random() is the same on every Python
    games = []

    def add(seed, decks, helped=1):
        rows = [
            turn(n, ('Ben', 'Ada')[n % 2], a=dict(life=die(99)), b=dict(life=die(99)))
            for n in range(1, die(4) + 1)
        ]
        mine, theirs = rows[0]['life_a'], rows[0]['life_b']
        winner = 'Ada' if r.random() * (mine + theirs) < mine else 'Ben'
        gid = f'g{len(games):03}'
        games.append(game(gid, seed, rows, decks, help_a=helped, winner=winner))

    for seed in range(1, 201):
        add(seed, ('Mono-Red', 'Dimir Deceit'))
    for seed in range(1, 21):  # played again, plain
        add(seed, ('Dimir Deceit', 'Mono-Red'), 0)
    for seed in range(201, 216):
        add(seed, ('Zoo', 'Abzan'))
    for seed in (*range(301, 336), *range(301, 311)):
        add(seed, MIRROR)
    for seed in (301, 302, 303):  # dropped
        add(seed, ('Zoo', 'Abzan'))
    return games


# Everything the command prints for long_season() with the stand-in. Worked out from the text of
# spec 048 by a script of its own, with exact fractions, not by the code that is tested here.
LONG_CROSS = """\
Training set: 172 games, 158 deals.
Test set: 63 games.
Held out, Mono-Red / Mono-Red: 45 games.
3 games left out because their deal is in the held out matchup.

Cross-validation on the training set
All games: 172 games, 158 deals. Brier: baseline 0.240, model 0.275. Gain -0.034 (-0.048 to -0.021).
Abzan / Zoo, seen by Forge's AI: 11 games, 11 deals. Brier: baseline 0.239, model 0.229. too few deals to judge
Abzan / Zoo, seen by google/gemma-3-4b, with help: 11 games, 11 deals. Brier: baseline 0.243, model 0.332. too few deals to judge
Dimir Deceit / Mono-Red, seen by Forge's AI: 161 games, 147 deals. Brier: baseline 0.240, model 0.253. Gain -0.013 (-0.039 to +0.014).
  Calibration of the model:
    0% to 20%: 64 deals, said 9%, won 20% (range 12% to 32%)
    20% to 40%: 64 deals, said 30%, won 40% (range 29% to 52%)
    40% to 60%: 54 deals, said 49%, won 53% (range 40% to 66%)
    60% to 80%: 61 deals, said 69%, won 57% (range 45% to 69%)
    80% to 100%: 47 deals, said 89%, won 56% (range 42% to 69%)
  Calibration of the baseline:
    20% to 40%: 120 deals, said 36%, won 34% (range 26% to 43%)
    40% to 60%: 67 deals, said 56%, won 63% (range 51% to 73%)
    60% to 80%: 37 deals, said 61%, won 41% (range 27% to 57%)
Dimir Deceit / Mono-Red, seen by google/gemma-3-4b, plain: 14 games, 14 deals. Brier: baseline 0.191, model 0.208. too few deals to judge
Dimir Deceit / Mono-Red, seen by google/gemma-3-4b, with help: 147 games, 147 deals. Brier: baseline 0.245, model 0.303. Gain -0.058 (-0.090 to -0.029).
  Calibration of the model:
    0% to 20%: 53 deals, said 11%, won 46% (range 33% to 59%)
    20% to 40%: 69 deals, said 29%, won 52% (range 40% to 63%)
    40% to 60%: 58 deals, said 49%, won 61% (range 48% to 72%)
    60% to 80%: 42 deals, said 70%, won 65% (range 50% to 78%)
    80% to 100%: 61 deals, said 90%, won 57% (range 45% to 69%)
  Calibration of the baseline:
    20% to 40%: 16 deals, said 39%, won 70% (range 46% to 87%)
    40% to 60%: 109 deals, said 48%, won 50% (range 41% to 59%)
    60% to 80%: 95 deals, said 63%, won 60% (range 50% to 70%)
"""

LONG_TEST = """\
Training set: 172 games, 158 deals.
Test set: 63 games, 57 deals.
Held out, Mono-Red / Mono-Red: 45 games, 35 deals.
3 games left out because their deal is in the held out matchup.

Test set
All games: 63 games, 57 deals. Brier: baseline 0.240, model 0.297. Gain -0.057 (-0.084 to -0.032).
Abzan / Zoo, seen by Forge's AI: 4 games, 4 deals. Brier: baseline 0.253, model 0.270. too few deals to judge
Abzan / Zoo, seen by google/gemma-3-4b, with help: 4 games, 4 deals. Brier: baseline 0.250, model 0.293. too few deals to judge
Dimir Deceit / Mono-Red, seen by Forge's AI: 59 games, 53 deals. Brier: baseline 0.239, model 0.310. Gain -0.070 (-0.118 to -0.023).
  Calibration of the model:
    0% to 20%: 22 deals, said 9%, won 38% (range 21% to 58%)
    20% to 40%: 26 deals, said 30%, won 42% (range 25% to 60%)
    40% to 60%: 24 deals, said 49%, won 56% (range 36% to 73%)
    60% to 80%: 27 deals, said 70%, won 55% (range 37% to 72%)
    80% to 100%: 25 deals, said 91%, won 53% (range 34% to 71%)
  Calibration of the baseline:
    20% to 40%: 44 deals, said 36%, won 40% (range 27% to 54%)
    40% to 60%: 43 deals, said 59%, won 61% (range 46% to 74%)
Dimir Deceit / Mono-Red, seen by google/gemma-3-4b, plain: 6 games, 6 deals. Brier: baseline 0.226, model 0.197. too few deals to judge
Dimir Deceit / Mono-Red, seen by google/gemma-3-4b, with help: 53 games, 53 deals. Brier: baseline 0.241, model 0.296. Gain -0.055 (-0.101 to -0.013).
  Calibration of the model:
    0% to 20%: 20 deals, said 10%, won 34% (range 17% to 56%)
    20% to 40%: 26 deals, said 29%, won 36% (range 21% to 55%)
    40% to 60%: 24 deals, said 50%, won 72% (range 52% to 86%)
    60% to 80%: 22 deals, said 69%, won 51% (range 31% to 70%)
    80% to 100%: 24 deals, said 89%, won 48% (range 30% to 67%)
  Calibration of the baseline:
    40% to 60%: 43 deals, said 43%, won 38% (range 25% to 53%)
    60% to 80%: 41 deals, said 62%, won 60% (range 44% to 73%)

Held out, Mono-Red / Mono-Red
All games: 45 games, 35 deals. Brier: baseline 0.253, model 0.329. Gain -0.076 (-0.104 to -0.051).
Mono-Red / Mono-Red, seen by Forge's AI: 45 games, 35 deals. Brier: baseline 0.255, model 0.354. Gain -0.099 (-0.154 to -0.052).
  Calibration of the model:
    0% to 20%: 18 deals, said 11%, won 51% (range 30% to 72%)
    20% to 40%: 20 deals, said 29%, won 53% (range 33% to 73%)
    40% to 60%: 15 deals, said 48%, won 37% (range 18% to 61%)
    60% to 80%: 19 deals, said 70%, won 45% (range 26% to 67%)
    80% to 100%: 19 deals, said 87%, won 42% (range 23% to 64%)
  Calibration of the baseline:
    20% to 40%: 30 deals, said 36%, won 44% (range 28% to 62%)
    40% to 60%: 26 deals, said 59%, won 50% (range 32% to 68%)
Mono-Red / Mono-Red, seen by google/gemma-3-4b, with help: 45 games, 35 deals. Brier: baseline 0.252, model 0.305. Gain -0.053 (-0.104 to -0.005).
  Calibration of the model:
    0% to 20%: 16 deals, said 9%, won 50% (range 28% to 72%)
    20% to 40%: 20 deals, said 27%, won 44% (range 25% to 65%)
    40% to 60%: 12 deals, said 50%, won 60% (range 33% to 81%)
    60% to 80%: 16 deals, said 71%, won 42% (range 22% to 65%)
    80% to 100%: 20 deals, said 89%, won 69% (range 47% to 85%)
  Calibration of the baseline:
    40% to 60%: 26 deals, said 43%, won 49% (range 31% to 67%)
    60% to 80%: 29 deals, said 62%, won 57% (range 39% to 73%)
"""


class Command(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tree = folder.name
        for name in ('bench.py', 'tools/games_db.py', 'training/data.py', 'training/evaluate.py'):
            os.makedirs(os.path.join(self.tree, os.path.dirname(name)), exist_ok=True)
            shutil.copy(os.path.join(H, name), os.path.join(self.tree, name))
        self.db = os.path.join(self.tree, 'games.sqlite')

    def model(self, code):
        with open(os.path.join(self.tree, 'training', 'model.py'), 'w') as f:
            f.write(code)

    def games(self, games):
        with contextlib.suppress(FileNotFoundError):
            os.remove(self.db)
        make_db(self.db, games)

    def run_it(self, *args, db=True):
        args = ['--db', self.db, *args] if db else list(args)
        command = [sys.executable, '-B', os.path.join(self.tree, 'training', 'evaluate.py'), *args]
        done = subprocess.run(command, capture_output=True, text=True, timeout=60)
        return done.returncode, done.stdout, done.stderr

    def log(self):
        path = os.path.join(self.tree, 'log.jsonl')
        with open(path) as f:
            calls = [json.loads(line) for line in f]
        os.remove(path)
        return calls

    def test_what_the_model_gets(self):
        self.model(STAND_IN)
        games = season()
        self.games(games)
        of = lambda views: sorted({v[LIBRARY] - 100 for v in views})
        train = [s - 1 for s in TRAIN_SEEDS]
        code, out, err = self.run_it()
        self.assertEqual((code, err), (0, ''))
        calls = self.log()
        self.assertEqual(
            [(c['call'], c['n']) for c in calls],
            [(k, n) for n in range(1, 6) for k in ('fit', 'chances')],
        )
        asked = []
        for fit, chances in zip(calls[::2], calls[1::2]):
            self.assertEqual((fit['kinds'], chances['kinds']), (['View'], ['View']))
            self.assertEqual(
                {len(v) for v in fit['views'] + chances['views']}, {len(data.View._fields)}
            )
            self.assertEqual(len(fit['won']), len(fit['views']))
            self.assertEqual(len(fit['weights']), len(fit['views']))
            self.assertLessEqual(set(fit['won']), {0, 1})
            self.assertEqual(set(fit['weights']), {0.5})
            self.assertFalse(set(of(fit['views'])) & set(of(chances['views'])))
            self.assertEqual(sorted(set(of(fit['views'])) | set(of(chances['views']))), train)
            asked += chances['views']
        # every example of the training set is predicted once: 21 games, 2 turns, 2 players
        self.assertEqual(len(asked), 84)
        self.assertEqual(of(asked), train)
        self.assertEqual(
            out.splitlines()[:5],
            [
                'Training set: 21 games, 21 deals.',
                'Test set: 9 games.',
                'Held out, Mono-Red / Mono-Red: 2 games.',
                '1 games left out because their deal is in the held out matchup.',
                '',
            ],
        )
        self.assertEqual(out.splitlines()[5], 'Cross-validation on the training set')
        for word in ('Test set\n', 'Held out, Mono-Red / Mono-Red\n'):
            self.assertNotIn(word, out)
        # Brier worked out from the examples: the stand-in states life / 100, whatever the fold
        parts = data.split(data.load(self.db))
        said = [e.view.my_life / 100 for e in parts.train]
        base = []
        on = []
        for learn, check in data.folds(parts.train):
            if check:
                on += check
                base += evaluate.predict(evaluate.Baseline(), learn, check)
        scores = f'baseline {evaluate.brier(base, on):.3f}, model {evaluate.brier(said, parts.train):.3f}.'
        self.assertIn(f'All games: 21 games, 21 deals. Brier: {scores}', out)

        # nothing about the test set or the held out matchup changes what is printed
        for row, turns in games:
            if row['seed'] in TEST_SEEDS or row['deck_b'] == 'Mono-Red':
                row['winner'] = {'Ada': 'Ben', 'Ben': 'Ada'}[row['winner']]
                size = dict(library=turns[0]['library_a'])
                turns += [
                    turn(3, a=size | dict(life=1), b=size),
                    turn(4, a=size, b=size | dict(life=40)),
                ]
        self.games(games)
        self.assertEqual(self.run_it(), (0, out, ''))
        self.log()

        code, out, err = self.run_it('--test')
        self.assertEqual((code, err), (0, ''))
        fit, test, held = self.log()
        self.assertEqual(
            [(c['call'], c['n']) for c in (fit, test, held)],
            [('fit', 1), ('chances', 1), ('chances', 1)],
        )
        self.assertEqual(of(fit['views']), train)
        self.assertEqual(of(test['views']), [s - 1 for s in TEST_SEEDS])
        self.assertEqual(of(held['views']), [30, 31])
        lines = out.splitlines()
        self.assertEqual(lines[0], ONCE)
        self.assertEqual(lines[2], 'Test set: 9 games, 9 deals.')
        self.assertLess(lines.index('Test set'), lines.index('Held out, Mono-Red / Mono-Red'))
        self.assertNotIn('Cross-validation', out)
        # both learn on the training set alone, whatever they are asked about
        parts = data.split(data.load(self.db))
        for title, on in (
            ('Test set', parts.test),
            ('Held out, Mono-Red / Mono-Red', parts.held_out),
        ):
            base = evaluate.predict(evaluate.Baseline(), parts.train, on)
            said = [e.view.my_life / 100 for e in on]
            scores = f'{evaluate.brier(base, on):.3f}, model {evaluate.brier(said, on):.3f}. Gain '
            self.assertIn(f' Brier: baseline {scores}', lines[lines.index(title) + 1])
        parts = data.split(data.load(self.db))

        # the order in which a model gets views does not follow the games or their results
        said = [e.view.my_life / 100 for e in parts.train]
        stand_in = Fixed()
        got = evaluate.predict(stand_in, parts.train, parts.train)
        self.assertEqual(got, said)
        backwards = Fixed()
        evaluate.predict(backwards, parts.train[::-1], parts.train[::-1])
        self.assertEqual(stand_in.asked, backwards.asked)
        self.assertEqual(stand_in.fitted[0][0], backwards.fitted[0][0])
        self.assertNotEqual(stand_in.asked[0], [e.view for e in parts.train])
        # nor who won, how long a game was, or which game, deal or matchup an example is of
        some = [example(i % 2, 1.0, i, turn=i) for i in range(40)]
        other = [
            e._replace(
                won=int(i % 3 == 0),
                weight=1 / (1 + i * 7 % 40),
                game=f'z{99 - i}',
                deal=99 - i,
                matchup=(f'm{99 - i}', 'n'),
            )
            for i, e in enumerate(some)
        ]
        one, two = Fixed(), Fixed()
        evaluate.predict(one, some, some)
        evaluate.predict(two, other, other)
        self.assertEqual(one.asked, two.asked)
        self.assertEqual(one.fitted[0][0], two.fitted[0][0])
        views, won, weights = stand_in.fitted[0]
        self.assertEqual(
            sorted(zip(views, won, weights)), sorted((e.view, e.won, e.weight) for e in parts.train)
        )

    def test_every_number(self):
        self.model(STAND_IN)
        self.games(long_season())
        for args, want in ((('--test',), f'{ONCE}\n{LONG_TEST}'), ((), LONG_CROSS)):
            code, out, err = self.run_it(*args)
            self.assertEqual((code, err), (0, ''))
            self.assertEqual(out.splitlines(), want.splitlines())

    def test_faults(self):
        code, out, err = self.run_it()
        self.assertEqual((code, out, err), (1, '', NO_INDEX + '\n'))
        # without --db it is build/games.sqlite
        self.assertEqual(self.run_it(db=False), (1, '', NO_INDEX + '\n'))
        self.assertFalse(os.path.exists(self.db))
        self.games([game('void', winner='void')])
        self.assertEqual(self.run_it(), (1, '', 'There is no usable game in the index.\n'))
        self.games([game('only', 5)])
        for args in ((), ('--test',)):
            self.assertEqual(
                self.run_it(*args), (1, '', 'There is no usable game in the training set.\n')
            )
        self.games(season())
        code, out, err = self.run_it()
        self.assertEqual((code, err, out.splitlines()[0]), (0, '', NO_MODEL))
        self.assertIn('Cross-validation', out)
        self.assertNotIn('model', out.partition('\n')[2])
        code, out, err = self.run_it('--test')
        self.assertEqual((code, err, out.splitlines()[:2]), (0, '', [ONCE, NO_MODEL]))

        missing = 'import no_such_package_048\n'
        for code_of_model in (
            missing + STAND_IN,
            STAND_IN.replace('return StandIn()', 'import no_such_package_048.sub'),
            STAND_IN.replace(
                'kinds = sorted', 'import no_such_package_048\n        kinds = sorted', 1
            ),
        ):
            self.model(code_of_model)
            code, out, err = self.run_it()
            self.assertEqual(code, 1)
            self.assertNotIn('Traceback', err)
            self.assertIn('no_such_package_048', err.splitlines()[0])
            self.assertEqual([line.strip() for line in err.splitlines()[1:]], list(INSTALL))
        for code_of_model, said in (
            ('import os.no_such_part\n' + STAND_IN, 'ModuleNotFoundError'),
            (
                STAND_IN.replace('return StandIn()', 'raise RuntimeError("boom")'),
                'RuntimeError: boom',
            ),
            (STAND_IN.replace('v.my_life / 100', '2'), 'ValueError: Value 1 of'),
        ):
            self.model(code_of_model)
            code, out, err = self.run_it()
            self.assertEqual(code, 1)
            self.assertIn('Traceback', err)
            self.assertIn(said, err)

        on = [example(deal=i, turn=i) for i in range(3)]
        for said, why in (
            ([0.5, 0.5], '2 values for 3 views'),
            ([0.5] * 4, '4 values for 3 views'),
            ([0.5, 1.000001, 0.5], 'Value 2 of 3 .*1.000001'),
            ([0.5, 0.5, -0.000001], 'Value 3 of 3 .*-1e-06'),
            ([float('nan'), 0.5, 0.5], 'Value 1 of 3 .*nan'),
            ([None, 0.5, 0.5], 'Value 1 of 3 .*None'),
            (['0.5', 0.5, 0.5], "Value 1 of 3 .*'0.5'"),
            ([True, 0.5, 0.5], 'Value 1 of 3 .*True'),
        ):
            model = Fixed()
            model.chances = lambda views, said=said: said
            with self.assertRaisesRegex(ValueError, why):
                evaluate.predict(model, on, on)
        model.chances = lambda views: (x for x in (0, 1, 0.5))
        self.assertEqual(sorted(evaluate.predict(model, on, on)), [0.0, 0.5, 1.0])

    def test_packages_stay_out(self):
        def imported(path):
            with open(os.path.join(H, path), encoding='utf-8') as f:
                for node in ast.walk(ast.parse(f.read())):
                    if isinstance(node, ast.Import):
                        yield from (alias.name.split('.')[0] for alias in node.names)
                    elif isinstance(node, ast.ImportFrom):
                        yield from [(node.module or '').split('.')[0]] if node.module else []
                        if node.level or not node.module:
                            yield from (alias.name for alias in node.names)

        tracked = subprocess.run(
            ['git', '-C', H, 'ls-files', '*.py'], capture_output=True, text=True, check=True
        ).stdout.split()
        ours = {'training', 'data', 'evaluate', 'model'}
        for path in tracked:
            if not path.startswith(('training/', 'tests/')):
                self.assertFalse(ours & set(imported(path)), path)
        standard = 'argparse collections hashlib importlib math numbers os random sys typing'
        allowed = set(standard.split()) | {'__future__', 'games_db', 'bench', 'data', 'model'}
        for path in ('training/data.py', 'training/evaluate.py'):
            self.assertLessEqual(set(imported(path)), allowed, path)


if __name__ == '__main__':
    unittest.main()

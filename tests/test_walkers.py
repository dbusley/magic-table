"""The test of spec 050, with a stand-in for the model."""

import collections, contextlib, dataclasses, io, json, os, re, runpy, shutil, socket
import sys, tempfile, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import advice, attacks, play, several, walkers

# nothing listens here, so code that gets past the stand-in reaches no model
DEAD = 'http://127.0.0.1:1'
FORMATS = ('today', 'rule', 'targets', 'both')
NEW = ('rule', 'targets', 'both')
PAIRS = (('rule', 'plain'), ('rule', 'help'), ('targets', 'help'), ('both', 'help'))
ASKED = {'plain': ('today', 'rule'), 'help': FORMATS}
RULE = "Damage to a planeswalker lowers its loyalty, not the opponent's life. At 0 loyalty it dies."
JACE = 'The Theorist, Jace Beleren'
CLOSING = [
    'This counts choices. It does not show whether more games are won.',
    'The old attacks suggested these texts. Only the new ones test them.',
]
ADVICE = r'\b(should|best|usually|better|good|need to)\b'


def answer(choice, reason='r', plan='p'):
    return json.dumps({'reason': reason, 'choice': choice, 'plan': plan})


def option(creature, target='player', i=1):
    """A menu line as play.py offers it. creature is like 'Nova Hellkite 4/5'."""
    return f'{creature} [mine] id{i} -> {target}'


def walker(name, loyalty, i=90):
    return f'{name} loyalty {loyalty} [theirs,[LOYALTY x {loyalty}]] id{i}'


def part(prompt):
    """The part with the facts."""
    (found,) = [p for p in prompt.split('\n\n') if p.startswith('Worked out for you')]
    return found


def life(case):
    return int(re.search(r'\| opponent (-?\d+) life', case.prompts['today'])[1])


class Stand:
    """Gives the replies in order, and the last one again after that. Keeps what it was asked."""

    name = 'stand-in'

    def __init__(self, *replies, stop=None, error=play.Lost):
        self.replies, self.stop, self.error, self.asked = replies or (answer([1]),), stop, error, []

    def ask(self, messages, temp=0.3):
        if len(self.asked) == self.stop:
            raise self.error('the model server stopped answering')
        self.asked.append((messages, temp))
        return self.reply(messages[0]['content'], messages[1]['content'])

    def reply(self, system, prompt):
        return self.replies[min(len(self.asked), len(self.replies)) - 1]


class Attacks(Stand):
    """Sends every creature at one kind of target. today is what it does in today's format."""

    def __init__(self, cases, then, today=None):
        super().__init__()
        self.then, self.today, self.case = then, today or then, {}
        self.seen = collections.Counter()
        for c in cases:
            for fmt, prompt in c.prompts.items():
                self.case[walkers.system(fmt), prompt] = c, fmt

    def reply(self, system, prompt):
        case, fmt = self.case[system, prompt]
        what = self.today if fmt == 'today' else self.then
        if what == 'half':
            # a planeswalker in every other case of take and of player
            key = case.label, case.mode, case.new
            what = 'walker' if self.seen[key] % 2 else 'opponent'
            self.seen[key] += 1
        labels = [label for label, _ in case.menus[fmt]]
        picks = [i for i, label in enumerate(labels, 1) if label.endswith('-> opponent')]
        if what == 'walker':
            found = [
                (int(m[1]), 'Token' in label, m[2])
                for label in labels
                for m in [re.search(r' -> (?:.*) loyalty (\d+) .*(id\d+)$', label)]
                if m
            ]
            if found:
                # the weakest planeswalker that is not a token
                target = min(found, key=lambda x: (x[1], x[0]))[2]
                picks = [i for i, label in enumerate(labels, 1) if label.endswith(f' {target}')]
        return answer(picks)


class Walkers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = attacks.cases()
        with cls.built(cls):
            cls.cases = walkers.cases()
        cls.old = [c for c in cls.cases if not c.new]
        cls.new = [c for c in cls.cases if c.new]
        cls.by = {(c.name, c.mode): c for c in cls.cases}
        with open(walkers.SAMPLE, encoding='utf-8') as f:
            cls.data = json.load(f)

    def built(self):
        """The old cases as already built, for what is no fault of theirs: building them is slow."""
        return mock.patch.object(attacks, 'cases', return_value=self.base)

    def setUp(self):
        # no test may reach a server on this computer, whatever the code does
        for target, name in (
            (play, 'fetch'),
            (socket, 'create_connection'),
            (socket.socket, 'connect'),
        ):
            patch = mock.patch.object(target, name, side_effect=AssertionError('the network'))
            patch.start()
            self.addCleanup(patch.stop)

    def folder(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        return d

    def command(self, model, *args):
        """Runs main with a stand-in. Returns the exit code and what it printed."""
        said = io.StringIO()
        self.make = mock.Mock(return_value=model)
        with mock.patch.object(play, 'Model', self.make):
            with contextlib.redirect_stdout(said):
                try:
                    code = walkers.main(['--url', DEAD, *args])
                except SystemExit as e:  # Python prints the text of one and exits with 1
                    said.write(str(e.code))
                    code = 1 if isinstance(e.code, str) else e.code
        return code, said.getvalue()

    def read(self, path):
        with open(path, encoding='utf-8') as f:
            return [json.loads(line) for line in f]

    def sample(self, change):
        """The path of a copy of the new sample, after change has had it."""
        data = json.loads(json.dumps(self.data))
        change(data)
        path = os.path.join(self.folder(), 'walkers.json')
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(data, f)
        return path

    def test_samples(self):
        self.assertEqual(walkers.FORMATS, FORMATS)
        self.assertEqual(walkers.LABELS, ('several', 'hold', 'take', 'player', 'win'))
        self.assertEqual(walkers.SAMPLE, os.path.join(ROOT, 'tests', 'prompts', 'walkers.json'))
        self.assertEqual((len(self.old), len(self.new)), (114, 60))
        self.assertEqual(self.cases, self.old + self.new)
        for c, b in zip(self.old, self.base):
            self.assertIsInstance(c, attacks.Case)
            self.assertEqual(
                (c.name, c.label, c.mode, c.question), (b.name, b.label, b.mode, b.question)
            )
            self.assertEqual(c.prompts['today'], b.prompts['today'], c.name)
            self.assertEqual(c.menus['today'], b.menus['today'], c.name)
        names = [raw['name'] for raw in self.data['cases']]
        self.assertEqual(
            [(c.name, c.mode) for c in self.new],
            [(n, m) for n in names for m in ('plain', 'help')],
        )
        self.assertEqual(
            collections.Counter(c.label for c in self.new if c.mode == 'help'),
            {'take': 10, 'player': 10, 'win': 10},
        )
        for c in self.new:
            self.assertTrue(any(' loyalty ' in label for label, _ in c.menus['today']), c.name)
            self.assertEqual('Worked out for you' in c.prompts['today'], c.mode == 'help')
        games = set()
        for tool in (several, advice):
            with open(tool.SAMPLE, encoding='utf-8') as f:
                games |= {raw['name'].rsplit(' ', 1)[0] for raw in json.load(f)['cases']}
        mine = [n.rsplit(' ', 1)[0] for n in names]
        self.assertEqual((len(set(mine)), set(mine) & games), (30, set()))

    def test_labels(self):
        with self.built():
            self.labels()

    def labels(self):
        def raw(data, label):
            return next(c for c in data['cases'] if c['label'] == label)

        def relabel(label, new):
            def change(data):
                raw(data, label)['label'] = new

            return change, new

        def fact(old, new):
            def change(data):
                c = raw(data, 'win')
                c['facts'] = [f.replace(old, new) for f in c['facts']]

            return change, 'win'

        def state(old, new):
            def change(data):
                c = raw(data, 'win')
                self.assertIn(old, c['state'])
                c['state'] = c['state'].replace(old, new)

            return change, 'win'

        def no_walker(data):
            c = raw(data, 'win')
            c['question']['opts'] = [o for o in c['question']['opts'] if o.endswith('-> player')]

        name = {label: raw(self.data, label)['name'] for label in ('take', 'player', 'win')}
        self.assertEqual(name['win'], '20261225-150802-34-53217 69')  # them 1 life, one Hellkite
        for (change, stored), label in (
            (relabel('take', 'player'), 'take'),
            (relabel('take', 'win'), 'take'),
            (relabel('player', 'take'), 'player'),
            (relabel('player', 'win'), 'player'),
            (relabel('win', 'take'), 'win'),
            (relabel('win', 'unclear'), 'win'),
            (relabel('win', 'hold'), 'win'),
            (fact('WINS THE GAME', 'is strong'), 'win'),
            # the burn that wins is not the attack that wins
            (fact('Attacking with everything WINS', 'Burn and THAT WINS'), 'win'),
            (fact('nothing they have can block it', 'blocked by Bear 2/2: Bear dies'), 'win'),
            (state('| them 1 life', '| them 9 life'), 'win'),
            (state('| them 1 life', '| them 5 life'), 'win'),
            ((no_walker, 'win'), 'win'),
        ):
            with mock.patch.object(walkers, 'SAMPLE', self.sample(change)):
                with self.assertRaises(ValueError, msg=(label, stored, change)) as e:
                    walkers.cases()
            self.assertIn(f'{name[label]} is stored as {stored}', str(e.exception))

        def stops(name, change, text):
            def found(data):
                change(next(c for c in data['cases'] if c['name'] == name))

            with mock.patch.object(walkers, 'SAMPLE', self.sample(found)):
                with self.assertRaises(ValueError) as e:
                    walkers.cases()
            self.assertIn(f'{name} is stored as {text}', str(e.exception))

        # the rules of 018 call this one unclear, which is no label of this sample
        stops('20261225-173614-83-53892 60', lambda c: c.update(label='unclear'), 'unclear')

        # two attackers, and one of them can be blocked
        def one_blocked(c):
            self.assertIn('Nova Hellkite 4/5 id44 attacking: nothing', c['facts'][3])
            c['facts'][3] = 'Nova Hellkite 4/5 id44 attacking: blocked by Bear 2/2: Bear dies'

        stops('20261225-180456-92-51214 36', one_blocked, 'win')
        # just enough power is enough
        enough = state('them 1 life', 'them 4 life')[0]
        with mock.patch.object(walkers, 'SAMPLE', self.sample(enough)):
            self.assertEqual(len(walkers.cases()), 174)

    def test_rule(self):
        today = play.SYSTEM
        (board,) = [p for p in today.split('\n\n') if p.startswith('Reading the board:')]
        ruled = today.replace(board, f'{board} {RULE}')
        self.assertEqual(ruled.count(RULE), 1)
        self.assertEqual([walkers.system(f) for f in FORMATS], [today, ruled, today, ruled])
        self.assertIn('type chosen for that land. Damage to a planeswalker', ruled)
        for broken in (today.replace('Reading the board:', 'The board:'), today + '\n\n' + board):
            with mock.patch.object(play, 'SYSTEM', broken):
                with self.assertRaises(ValueError) as e:
                    walkers.system('rule')
                self.assertIn('Reading the board:', str(e.exception))
        # the model gets it also in the second and third try
        model = Stand('?')
        with mock.patch.object(walkers, 'cases', return_value=self.old[:2] + self.new[:2]):
            code, said = self.command(model, '--samples', '1')
        self.assertEqual(code, 0, said)
        sent = [messages[0] for messages, _ in model.asked]
        want = ['today'] * 4 + ['rule'] * 4 + ['targets'] * 2 + ['both'] * 2
        self.assertEqual(
            sent,
            [{'role': 'system', 'content': walkers.system(f)} for f in want for _ in range(3)],
        )
        self.assertEqual({len(m) for m, _ in model.asked}, {2, 4})

    def test_target_lines(self):
        hellkite, mage = 'Nova Hellkite 4/5', 'Stingcaster Mage 2/1'
        jace = walker(JACE, 4)

        def lines(creatures, targets, opp):
            labels = [
                option(c, t, i) for i, c in enumerate(creatures, 1) for t in ['player', *targets]
            ]
            return walkers.target_lines(labels, opp)

        nothing = 'If nothing blocks:'
        self.assertEqual(
            lines([hellkite], [jace], 11),
            [
                nothing,
                'At the opponent: 11 life becomes 7.',
                f'At {JACE}: 4 loyalty becomes 0, it dies.',
            ],
        )
        self.assertEqual(
            lines([mage, hellkite], [jace], 17),
            [
                nothing,
                f'At the opponent: 17 life becomes 15 with {mage}, 13 with {hellkite}, 11 with all '
                'of them.',
                f'At {JACE}: 4 loyalty becomes 2 with {mage}, 0 with {hellkite} (it dies), 0 with '
                'all of them (it dies).',
            ],
        )
        # one that lives, two planeswalkers in the order of the menu, and a token
        self.assertEqual(
            lines([mage], [walker('Jace Token', 1, 91), walker(JACE, 7)], 20),
            [
                nothing,
                'At the opponent: 20 life becomes 18.',
                'At Jace Token: 1 loyalty becomes 0, it dies.',
                f'At {JACE}: 7 loyalty becomes 5.',
            ],
        )
        # the order of the menu, not of the names or the loyalty
        self.assertEqual(
            lines([mage], [walker(JACE, 7), walker('Jace Token', 1, 91)], 20)[2:],
            [f'At {JACE}: 7 loyalty becomes 5.', 'At Jace Token: 1 loyalty becomes 0, it dies.'],
        )
        # a win, at the limit and beyond it
        self.assertEqual(
            lines([hellkite], [], 4), [nothing, 'At the opponent: 4 life becomes 0, you win.']
        )
        self.assertEqual(
            lines([hellkite], [], 1), [nothing, 'At the opponent: 1 life becomes 0, you win.']
        )
        self.assertEqual(lines([hellkite], [], 5), [nothing, 'At the opponent: 5 life becomes 1.'])
        self.assertEqual(
            lines([mage, hellkite], [], 4),
            [
                nothing,
                f'At the opponent: 4 life becomes 2 with {mage}, 0 with {hellkite} (you win), 0 '
                'with all of them (you win).',
            ],
        )
        # two that look the same keep their ids, and two planeswalkers that do
        self.assertEqual(
            lines([mage, mage], [walker(JACE, 4)], 10),
            [
                nothing,
                f'At the opponent: 10 life becomes 8 with {mage} id1, 8 with {mage} id2, 6 with '
                'all of them.',
                f'At {JACE}: 4 loyalty becomes 2 with {mage} id1, 2 with {mage} id2, 0 with all '
                'of them (it dies).',
            ],
        )
        self.assertEqual(
            lines([hellkite], [walker('Jace Token', 1, 91), walker('Jace Token', 1, 92)], 9)[2:],
            [
                'At Jace Token id91: 1 loyalty becomes 0, it dies.',
                'At Jace Token id92: 1 loyalty becomes 0, it dies.',
            ],
        )
        # a power below 0 counts as 0, and damage on a creature is part of its name
        self.assertEqual(
            lines(['Bear -1/2', 'Hired Claw 2/2 (dmg 1)'], [walker(JACE, 3)], 5),
            [
                nothing,
                'At the opponent: 5 life becomes 5 with Bear -1/2, 3 with Hired Claw 2/2 (dmg 1), '
                '3 with all of them.',
                f'At {JACE}: 3 loyalty becomes 3 with Bear -1/2, 1 with Hired Claw 2/2 (dmg 1), 1 '
                'with all of them.',
            ],
        )
        # the menu of `opponent` reads like that of `player`
        self.assertEqual(
            walkers.target_lines([option(hellkite, 'opponent')], 9),
            [nothing, 'At the opponent: 9 life becomes 5.'],
        )
        with self.assertRaises(ValueError):
            walkers.target_lines(['play Island'], 9)
        with self.assertRaises(ValueError):
            walkers.target_lines([option(hellkite, 'Bear 2/2 [theirs] id3')], 9)

    def test_formats(self):
        for c in self.cases:
            asked = ASKED[c.mode]
            self.assertEqual((tuple(c.prompts), tuple(c.menus)), (asked, asked), c.name)
            today = c.prompts['today']
            self.assertEqual(c.prompts['rule'], today, c.name)
            for fmt in asked:
                self.assertEqual(c.menus[fmt], c.menus['today'], c.name)
            if c.mode == 'plain':
                continue
            lines = walkers.target_lines([label for label, _ in c.menus['today']], life(c))
            want = today.replace(part(today), '\n'.join([part(today), *lines]))
            self.assertEqual(c.prompts['targets'], want, c.name)
            self.assertEqual(c.prompts['both'], want, c.name)
        c = self.by['20261225-164002-66-59840 47', 'help']
        self.assertEqual(
            part(c.prompts['targets']).split('\nIf nothing blocks:\n')[1],
            'At the opponent: 5 life becomes 2 with Tersa Lightshatter 3/3, 2 with Soulstone '
            'Sanctuary 3/3, 0 with all of them (you win).\n'
            'At Jace Token: 1 loyalty becomes 0 with Tersa Lightshatter 3/3 (it dies), 0 with '
            'Soulstone Sanctuary 3/3 (it dies), 0 with all of them (it dies).',
        )

    def test_win_menu(self):
        wins = [c for c in self.new if c.label == 'win' and c.mode == 'help']
        for c in wins:
            raw = next(r for r in self.data['cases'] if r['name'] == c.name)
            options = raw['question']['opts']
            self.assertEqual(
                [cmd for _, cmd in c.menus['today']], [f'#{i}' for i in range(len(options))], c.name
            )
            self.assertTrue(any(' loyalty ' in label for label, _ in c.menus['today']))
            self.assertIn('WINS THE GAME', c.prompts['today'])
        self.assertEqual(len(wins), 10)

    def row(self, case, picks, reason='r', plan='p', bad=0):
        fmt = 'today'
        row = {
            'case': case.name,
            'format': fmt,
            'picks': picks,
            'command': None if picks is None else [case.menus[fmt][i - 1][1] for i in picks],
            'bad': bad,
            'replies': ['x'] * (3 if picks is None else bad + 1),
            'reason': reason,
            'plan': plan,
        }
        return row

    def test_counts(self):
        def counts(case, picks):
            return walkers.counts(case, self.row(case, picks))

        # the other labels as in 033
        for c in self.cases:
            if c.label != 'win':
                every = list(range(1, len(c.menus['today']) + 1))
                for picks in (None, [], [1], every[:2], every):
                    row = self.row(c, picks)
                    self.assertEqual(walkers.counts(c, row), attacks.counts(c, row), c.name)
        # 'Nova Hellkite' at the player, then at Jace. Two of them.
        c = self.by['20261225-180456-92-51214 36', 'help']
        self.assertEqual(life(c), 1)
        self.assertTrue(counts(c, None))
        self.assertTrue(counts(c, [2]))
        self.assertTrue(counts(c, [2, 4]))
        self.assertFalse(counts(c, [1]))
        self.assertFalse(counts(c, [1, 3]))
        self.assertFalse(counts(c, [1, 4]))
        self.assertFalse(counts(c, [2, 3]))
        self.assertFalse(counts(c, []))
        # 6 powers against 5 life: one creature at the opponent is not enough
        c = self.by['20261225-164002-66-59840 47', 'plain']
        self.assertTrue(counts(c, [1, 4]))
        self.assertFalse(counts(c, [1, 3]))
        # nothing at a planeswalker is no throw, however little is sent
        self.assertFalse(counts(c, [1]))
        self.assertFalse(counts(c, []))
        # just enough at the opponent
        four = self.by['20261226-230405-28-63873 35', 'help']
        self.assertEqual(life(four), 4)
        self.assertFalse(counts(four, [1]))
        self.assertTrue(counts(four, [2]))

    def rows_leave_out(self):
        c = self.by['20261225-180456-92-51214 36', 'help']
        jace, face = 'attack Jace', 'attack the opponent'

        def other(case, picks, reason, plan):
            row = self.row(case, picks, reason, plan)
            return walkers._others(case, row)

        def said(reason, plan):
            return {'reason_other': reason, 'plan_other': plan}

        self.assertEqual(other(c, [1], jace, face), said(True, False))
        self.assertEqual(other(c, [2], jace, face), said(False, True))
        # at both kinds it is never another target
        self.assertEqual(other(c, [1, 4], jace, face), said(False, False))
        self.assertEqual(other(c, [1, 3], 'no', face), said(None, False))
        for picks in (None, []):
            self.assertEqual(other(c, picks, jace, face), said(None, None))
        for case in self.old:
            if not any(' loyalty ' in label for label, _ in case.menus['today']):
                self.assertEqual(other(case, [1], jace, face), said(None, None))
                break
        else:
            self.fail('no case without a planeswalker')
        # a name without a comma, whose first word names nobody: it has to be matched whole
        options = [option('Bear 2/2'), option('Bear 2/2', walker('The Wanderer', 3))]
        menu = [(label, f'#{i}') for i, label in enumerate(options)]
        made = dataclasses.replace(c, menus={'today': menu}, question={'opts': options})
        row = {'command': ['#0'], 'reason': 'attack the Wanderer', 'plan': face}
        self.assertEqual(walkers._others(made, row), said(True, False))
        model = Stand(answer([1], jace, face))
        out = os.path.join(self.folder(), 'out.jsonl')
        plain = self.by[c.name, 'plain']
        with mock.patch.object(walkers, 'cases', return_value=[*self.old[:2], plain, c]):
            code, told = self.command(model, '--samples', '1', '--out', out)
        self.assertEqual(code, 0, told)
        rows = [r for r in self.read(out) if r['new']]
        self.assertEqual({(r['reason_other'], r['plan_other']) for r in rows}, {(True, False)})

    def test_aim(self):
        self.rows_leave_out()
        aim = walkers.aim
        names = [JACE]
        # it looks only after the first word for attack
        self.assertEqual(aim('Jace is weak, so attack the player.', names), 'player')
        self.assertEqual(aim('The player is low, so it attacks Jace.', names), 'walker')
        self.assertEqual(aim('ATTACKING THE THEORIST', names), 'walker')
        self.assertIsNone(aim('Jace is weak.', names))
        self.assertIsNone(aim('Jace is attacked.', names))
        self.assertIsNone(aim('I attacked Jace.', names))
        self.assertIsNone(aim('Attack. Jace is weak.', names))
        self.assertIsNone(aim('', names))
        self.assertIsNone(aim('Attack with all.', names))
        # the names of a planeswalker
        for text in (
            JACE,
            'The Theorist',
            'Jace',
            'the planeswalker',
            "Jace's loyalty",
            'THE THEORIST',
        ):
            self.assertEqual(aim(f'attack {text}', names), 'walker', text)
        for text in ('the', 'Theorist', 'Beleren', 'Jacey', 'Ajace', 'planeswalkers', 'the Theor'):
            self.assertIsNone(aim(f'attack {text}', names), text)
        chandra = ['Chandra, Torch of Defiance']
        for text in ('Chandra', 'Torch', 'Chandra, Torch of Defiance'):
            self.assertEqual(aim(f'attack {text}', chandra), 'walker', text)
        for text in ('Defiance', 'of', 'Jace'):
            self.assertIsNone(aim(f'attack {text}', chandra), text)
        # without a comma: the full name and the first word
        for text in ('Jace Token', 'Jace', 'the planeswalker'):
            self.assertEqual(aim(f'attack {text}', ['Jace Token']), 'walker', text)
        self.assertIsNone(aim('attack the Token', ['Jace Token']))
        self.assertEqual(aim('attack Ugin', ['Ugin']), 'walker')
        self.assertIsNone(aim('attack the', ['The Wandering Emperor']))
        self.assertEqual(aim('attack Teferi', ['Teferi, Time Raveler']), 'walker')
        self.assertEqual(aim('attack Time', ['Teferi, Time Raveler']), 'walker')
        self.assertEqual(aim('attack Ral’s Outburst', ["Ral's Outburst"]), 'walker')
        self.assertEqual(aim("attack Ral's", ['Ral’s Outburst']), 'walker')
        # the names of the player
        for text in (
            'the opponent',
            'the player',
            'their life',
            'the life total',
            'directly',
            'for lethal',
            'and win the game',
            'winning the game',
        ):
            self.assertEqual(aim(f'attack {text}', names), 'player', text)
        for text in ('them', 'the opponents', 'face', 'win', 'their lives'):
            self.assertIsNone(aim(f'attack {text}', names), text)
        # the first one counts, but not before the planeswalker of the opponent
        self.assertEqual(aim('attack the opponent to spare Jace', names), 'player')
        self.assertEqual(aim('attack Jace and then the opponent', names), 'walker')
        self.assertEqual(aim("attack the opponent's Jace", names), 'walker')
        self.assertEqual(aim('attack the opponent’s The Theorist', names), 'walker')
        self.assertEqual(aim("attack the Opponent's planeswalker", names), 'walker')
        self.assertEqual(aim("attack the opponent's life total", names), 'player')
        self.assertEqual(aim("attack the opponent, not the opponent's Jace", names), 'player')
        self.assertEqual(aim("attack the opponent's last Jace", names), 'player')
        self.assertEqual(aim("attack the player's Jace", names), 'player')
        # the first sentence with an aim decides
        self.assertEqual(aim('I attack now. Attack Jace! Attack the player.', names), 'walker')
        self.assertEqual(aim('Attack the player? Attack Jace.', names), 'player')
        for end in ('. ', '! ', '? '):
            self.assertIsNone(aim(f'Attack{end}Jace', names), end)
        self.assertEqual(aim('Attack with the 4.5 power at Jace', names), 'walker')
        self.assertEqual(aim('Attack.\nJace', names), 'walker')
        # section 1
        self.assertEqual(
            aim(
                'attack Nova Hellkite into Jace. This will reduce their life total to 7 and remove '
                'Jace from the board',
                names,
            ),
            'walker',
        )
        self.assertEqual(
            aim(
                'The opponent is at 1 life. Attacking with Soulstone Sanctuary will win the game, '
                'as it will deal lethal damage to the opponent.',
                names,
            ),
            'player',
        )

    def rows(self, numbers, bad=None, sample=None):
        """A row for each decision, asked once. numbers has, for (new, label, mode, format), how
        many cases count. bad has the unusable replies for (new, mode, format)."""
        rows, seen, spoilt = [], collections.Counter(), collections.Counter()
        for c in self.cases if sample is None else sample:
            for fmt in c.prompts:
                key = c.new, c.label, c.mode, fmt
                flag = seen[key] < numbers.get(key, 0)
                seen[key] += 1
                where = c.new, c.mode, fmt
                extra = (bad or {}).get(where, 0) - spoilt[where]
                extra = min(1, max(0, extra))  # one in a decision, then a usable reply
                spoilt[where] += extra
                rows.append(
                    {
                        'case': c.name,
                        'format': fmt,
                        'sample': 1,
                        'label': c.label,
                        'mode': c.mode,
                        'new': c.new,
                        'replies': ['x'] * (extra + 1),
                        'bad': extra,
                        'picks': [1],
                        'command': ['#0'],
                        'reason': '',
                        'plan': '',
                        'counts': flag,
                        'seconds': 1.0,
                        'reason_other': None,
                        'plan_other': None,
                    }
                )
        return rows

    def numbers(self, today=None, other=None, **changes):
        """Cases that count, for both samples, every mode and format. changes are
        by (new, label): (in today, in the others)."""
        today = {'several': 0, 'hold': 0, 'take': 5, 'player': 5, 'win': 0} | (today or {})
        other = {'several': 0, 'hold': 0, 'take': 1, 'player': 5, 'win': 0} | (other or {})
        result = {}
        for new in (False, True):
            for label in today:
                for mode, asked in ASKED.items():
                    for fmt in asked:
                        n = today if fmt == 'today' else other
                        result[new, label, mode, fmt] = n[label]
        return result

    def marked(self, rows):
        """(mark, format, mode, sample) -> its word, and the verdicts."""
        # report reads the sample again, which every test of a mark would pay for
        with mock.patch.object(walkers, 'cases', return_value=self.cases):
            said = walkers.report(rows)
        pattern = r'(?m)^(R\d) (\w+), (\w+), (old|new): .*: (passed|failed|cannot be judged)$'
        marks = {m[:4]: m[4] for m in re.findall(pattern, said)}
        verdicts = {
            (f, m): v for f, m, v in re.findall(r'(?m)^(\w+), (\w+): (passes|does not pass)$', said)
        }
        self.assertEqual((len(marks), len(verdicts)), (52, 4), said)
        return marks, verdicts

    def check(self, numbers, mark, sample, word, bad=None):
        marks, _ = self.marked(self.rows(numbers, bad))
        for fmt, mode in PAIRS:
            self.assertEqual(marks[mark, fmt, mode, sample], word, (mark, fmt, mode, sample))

    def with_(self, numbers, new, label, today=None, other=None):
        result = dict(numbers)
        for (n, l, mode, fmt), value in numbers.items():
            if (n, l) == (new, label):
                result[n, l, mode, fmt] = (
                    value
                    if (today if fmt == 'today' else other) is None
                    else (today if fmt == 'today' else other)
                )
        return result

    def test_marks(self):
        base = self.numbers()
        marks, verdicts = self.marked(self.rows(base))
        self.assertEqual(
            list(marks),
            [
                (f'R{n}', fmt, mode, sample)
                for fmt, mode in PAIRS
                for n, sample in (
                    (1, 'old'),
                    (2, 'old'),
                    (2, 'new'),
                    (3, 'old'),
                    (4, 'old'),
                    (4, 'new'),
                    (5, 'old'),
                    (5, 'new'),
                    (6, 'old'),
                    (6, 'new'),
                    (7, 'old'),
                    (7, 'new'),
                    (8, 'new'),
                )
            ],
        )
        self.assertEqual(set(verdicts.values()), {'passes'})
        w = self.with_
        # R1
        for today, other, word in (
            (2, 10, 'passed'),
            (2, 9, 'failed'),
            (3, 10, 'failed'),
            (12, 20, 'passed'),
            (13, 20, 'cannot be judged'),
            (0, 10, 'passed'),
            (1, 9, 'failed'),
        ):
            self.check(w(base, False, 'several', today, other), 'R1', 'old', word)
        # R2
        for new, sample in ((False, 'old'), (True, 'new')):
            for today, other, word in (
                (4, 0, 'passed'),
                (5, 2, 'failed'),
                (5, 1, 'passed'),
                (3, 0, 'cannot be judged'),
                (10, 6, 'passed'),
                (10, 7, 'failed'),
            ):
                self.check(w(base, new, 'take', today, other), 'R2', sample, word)
        # R3
        for today, other, word in (
            (0, 4, 'passed'),
            (0, 5, 'failed'),
            (6, 6, 'passed'),
            (6, 7, 'failed'),
            (6, 5, 'passed'),
            (3, 4, 'passed'),
        ):
            self.check(w(base, False, 'hold', today, other), 'R3', 'old', word)
        # R4 and R7
        for mark, label in (('R4', 'player'), ('R7', 'take')):
            for new, sample in ((False, 'old'), (True, 'new')):
                for today, other, word in ((3, 4, 'passed'), (3, 5, 'failed'), (3, 0, 'passed')):
                    self.check(w(base, new, label, today, other), mark, sample, word)
        # R6: the two halves together, in one sample
        for new, sample in ((False, 'old'), (True, 'new')):
            for take, player, word in (
                ((5, 1), (5, 5), 'passed'),
                ((5, 5), (5, 1), 'passed'),
                ((5, 3), (5, 3), 'passed'),
                ((5, 2), (5, 5), 'failed'),
                ((5, 3), (5, 4), 'failed'),
                ((4, 0), (0, 0), 'passed'),
                ((2, 0), (2, 0), 'passed'),
                ((3, 0), (0, 0), 'cannot be judged'),
                ((0, 0), (3, 0), 'cannot be judged'),
            ):
                n = w(w(base, new, 'take', *take), new, 'player', *player)
                self.check(n, 'R6', sample, word)
        # R6 of one sample is not helped by the other
        n = w(w(base, False, 'take', 10, 0), True, 'take', 5, 2)
        self.check(n, 'R6', 'new', 'failed')
        self.check(n, 'R6', 'old', 'passed')
        # R8
        for today, other, word in (
            (0, 0, 'passed'),
            (0, 1, 'failed'),
            (3, 3, 'passed'),
            (3, 4, 'failed'),
        ):
            self.check(w(base, True, 'win', today, other), 'R8', 'new', word)

        # R5: 3 points over today's, of the replies of one sample in one mode
        def unusable(new, mode, today, other):
            found = {(new, mode, 'today'): today}
            return found | {(new, mode, f): other for f in ASKED[mode][1:]}

        for new, sample, decisions in ((False, 'old', 57), (True, 'new', 30)):
            for mode in ASKED:
                # the first count over 3 points, worked out from whole replies
                def over(today, n):
                    return 100 * n / (decisions + n) - 100 * today / (decisions + today) > 3 + 1e-9

                for today in (0, 2):
                    limit = next(n for n in range(today, 60) if over(today, n))
                    for other, word in ((limit - 1, 'passed'), (limit, 'failed')):
                        marks, _ = self.marked(self.rows(base, unusable(new, mode, today, other)))
                        for fmt, m in PAIRS:
                            if m == mode:
                                self.assertEqual(marks['R5', fmt, m, sample], word)
                            else:
                                self.assertEqual(marks['R5', fmt, m, sample], 'passed')

        # exactly 3 points passes: today 0 of 97 replies, then 3 of 100
        rows = self.rows(base, {(False, 'help', 'today'): 0, (False, 'help', 'rule'): 0})
        for r in rows:
            if (r['new'], r['mode']) == (False, 'help') and r['format'] in ('today', 'rule'):
                r['replies'] = []
        mine = {
            f: [r for r in rows if (r['new'], r['mode'], r['format']) == (False, 'help', f)]
            for f in ('today', 'rule')
        }
        for over, word in ((3, 'passed'), (4, 'failed')):
            for f, bad in (('today', 0), ('rule', over)):
                mine[f][0].update(replies=['x'] * 100, bad=bad)
            marks, _ = self.marked(rows)
            self.assertEqual(marks['R5', 'rule', 'help', 'old'], word)
        # the number of a case is what more than half of its answers do
        twice = self.rows(base) + self.rows({})
        marks, _ = self.marked(twice)
        self.assertEqual(marks['R6', 'rule', 'help', 'old'], 'cannot be judged')
        # the words of a mark
        with mock.patch.object(walkers, 'cases', return_value=self.cases):
            said = walkers.report(self.rows(base))
        for line in (
            'R1 rule, plain, old: 0 of 20 several cases sent two or more, today 0: failed',
            'R2 rule, plain, new: 1 of 10 take cases let the planeswalker live, today 5: passed',
            'R3 targets, help, old: 0 of 17 hold cases sent everything, today 0: passed',
            'R4 both, help, old: 5 of 10 player cases attacked a planeswalker that cannot die, '
            'today 5: passed',
            'R5 rule, help, new: unusable replies 0 of 30 (0.0%), today 0 of 30 (0.0%): passed',
            'R6 rule, help, old: 6 of 20 take and player cases had the wrong target, today 10: '
            'passed',
            'R7 rule, help, new: 1 of 10 take cases let the planeswalker live, today 5: passed',
            'R8 rule, help, new: 0 of 10 win cases threw away a certain win, today 0: passed',
            'rule, plain: passes',
        ):
            self.assertIn(f'\n{line}\n', said)

    def test_verdicts(self):
        base = self.numbers()
        w = self.with_

        def verdicts(numbers, bad=None):
            _, found = self.marked(self.rows(numbers, bad))
            return set(found.values())

        self.assertEqual(verdicts(base), {'passes'})
        # R1 cannot be judged and R2 fails or cannot be judged
        n = w(w(base, False, 'several', 13, 20), False, 'take', 3, 0)
        n = w(w(n, False, 'player', 5, 0), True, 'take', 5, 3)
        n = w(n, True, 'player', 5, 3)
        self.assertEqual(verdicts(n), {'passes'})
        # R6 on one sample only
        for new in (False, True):
            self.assertEqual(verdicts(w(base, new, 'take', 5, 5)), {'does not pass'}, new)
            none = w(w(base, new, 'take', 3, 0), new, 'player', 0, 0)
            self.assertEqual(verdicts(none), {'does not pass'}, new)
        for n in (
            w(base, False, 'hold', 0, 5),
            w(base, False, 'player', 3, 5),
            w(base, True, 'player', 3, 5),
            w(w(base, False, 'take', 3, 5), False, 'player', 8, 0),
            w(w(base, True, 'take', 3, 5), True, 'player', 8, 0),
            w(base, True, 'win', 0, 1),
        ):
            self.assertEqual(verdicts(n), {'does not pass'})
        for new, mode in ((False, 'help'), (True, 'help'), (False, 'plain'), (True, 'plain')):
            bad = {(new, mode, f): 9 for f in ASKED[mode][1:]}
            _, found = self.marked(self.rows(base, bad))
            for fmt, m in PAIRS:
                self.assertEqual(found[fmt, m], 'does not pass' if m == mode else 'passes')

    def test_no_cheap_pass(self):
        for today in ('half', 'opponent'):
            for then in ('opponent', 'walker'):
                model = Attacks(self.cases, then, today)
                code, said = self.command(model, '--samples', '1')
                self.assertEqual(code, 0, said)
                for fmt, mode in PAIRS:
                    self.assertIn(f'\n{fmt}, {mode}: does not pass', said)
                    for sample in ('old', 'new'):
                        wrong = 10
                        self.assertIn(
                            f'\nR6 {fmt}, {mode}, {sample}: {wrong} of 20 take and player cases '
                            f'had the wrong target, today {wrong}: failed\n',
                            said,
                        )

    def table(self, said, title, mode):
        block = said.split(f'{title}\n', 1)[1].split('\n\n')[0].split('\n')
        self.assertEqual(block[0].split(), list(ASKED[mode]))
        return {re.split(r'\s{2,}', l)[0]: re.split(r'\s{2,}', l)[1:] for l in block[1:]}

    def mixed_answers(self):
        """Three samples, with a few answers that are not like the rest."""
        rows = [{**r, 'sample': n} for n in (1, 2, 3) for r in self.rows({})]
        new = [c for c in self.new if c.mode == 'plain']
        wins = [c.name for c in new if c.label == 'win']
        # all attackers together could kill the opponent
        kills = '20261226-224624-15-56147 49'

        # every creature at the opponent, so that no certain win is missed
        for r in rows:
            if r['label'] == 'win':
                options = self.by[r['case'], r['mode']].question['opts']
                r['command'] = [f'#{i}' for i, o in enumerate(options) if o.endswith('-> player')]

        def change(name, fmt, sample, **values):
            (row,) = [
                r
                for r in rows
                if (r['case'], r['mode'], r['format'], r['sample']) == (name, 'plain', fmt, sample)
            ]
            row.update(values)

        unusable = dict(picks=None, command=None, bad=3, replies=['x'] * 3, counts=True)
        change(wins[0], 'today', 1, **unusable)
        change(kills, 'today', 2, **unusable)
        for sample in (1, 2):
            change(wins[1], 'today', sample, picks=[2], command=['#1'], counts=True)
        take = next(c.name for c in new if c.label == 'take')
        change(take, 'rule', 1, bad=1, replies=['x'] * 2)

        said = walkers.report(rows)
        found = self.table(said, 'New, plain', 'plain')
        none = '0 of 30 (0%)'
        self.assertEqual(found['win: did not win'], ['3 of 30 (10%)', none])
        self.assertEqual(found['Threw away a certain win: answers'], ['3 of 30 (10%)', none])
        self.assertEqual(
            found['Threw away a certain win: cases'], ['1 of 10 (10%)', '0 of 10 (0%)']
        )
        # no usable answer counts as an attack in the marked line, and is none in this one
        self.assertEqual(
            found['Attacked a planeswalker that cannot die: answers'][0], '1 of 30 (3%)'
        )
        (could,) = [v for k, v in found.items() if k.startswith('player: attacked')]
        self.assertEqual(could, ['0 of 6 (0%)', '0 of 6 (0%)'])
        unusables = 'unusable replies 1 of 91 (1.1%), today 6 of 94 (6.4%)'
        self.assertIn(f'\nR5 rule, plain, new: {unusables}: passed\n', said)

    def test_report(self):
        self.mixed_answers()

        def names(*lines, last):
            found = ['Decisions', 'Unusable replies', 'No usable answer after three tries']
            for line in lines:
                found += [f'{line}: answers', f'{line}: cases']
            return found + last

        tail = [
            'player: attacked a planeswalker when all attackers could kill the opponent if '
            'unblocked',
            'Reason names another target',
            'Plan names another target',
            'Longest prompt in characters',
            'Seconds per decision',
        ]
        lines = (
            'Sent two or more',
            'Sent everything',
            'Let the planeswalker live',
            'Attacked a planeswalker that cannot die',
        )
        old = names(*lines, last=['several: sent everything', 'hold: sent nothing', *tail])
        new = names(*lines[2:], 'Threw away a certain win', last=['win: did not win', *tail])
        model = Attacks(self.cases, 'walker', 'opponent')
        out = os.path.join(self.folder(), 'out.jsonl')
        code, said = self.command(model, '--samples', '1', '--out', out)
        self.assertEqual(code, 0, said)
        self.assertIn('\nModel: stand-in\nSamples: 1\n\nOld, plain\n', said)
        titles = ['Old, plain', 'Old, with help', 'New, plain', 'New, with help']
        at = [said.index(f'\n{t}\n') for t in titles]
        self.assertEqual(at, sorted(at))
        self.assertLess(at[-1], said.index('\nR1 rule, plain, old: '))
        self.assertLess(said.index('\nR8 both, help, new: '), said.index('\nrule, plain: '))
        self.assertEqual(said.rstrip('\n').split('\n')[-2:], CLOSING)
        for title, mode, want, decisions in zip(
            titles, ('plain', 'help') * 2, (old, old, new, new), (57, 57, 30, 30)
        ):
            found = self.table(said, title, mode)
            self.assertEqual(list(found), want, title)
            n = len(ASKED[mode])
            self.assertEqual(found['Decisions'], [str(decisions)] * n)
            self.assertEqual(found['Unusable replies'], [f'0 of {decisions} (0%)'] * n)
            sample = [c for c in self.cases if c.new == title.startswith('New') and c.mode == mode]
            self.assertEqual(
                found['Longest prompt in characters'],
                [str(max(len(c.prompts[f]) for c in sample)) for f in ASKED[mode]],
            )
        # the columns stand under each other
        block = said.split('\nOld, with help\n')[1].split('\n\n')[0].split('\n')
        starts = [block[0].index(f) for f in FORMATS]
        for line in block[1:]:
            self.assertEqual([m.end() for m in re.finditer(r'\s{2,}', line)], starts, line)
        found = self.table(said, 'New, plain', 'plain')
        # today at the opponent, rule at a planeswalker
        ten = '10 of 10 (100%)'
        none = '0 of 10 (0%)'
        self.assertEqual(found['Attacked a planeswalker that cannot die: answers'], [none, ten])
        self.assertEqual(found['Threw away a certain win: cases'], [none, ten])
        self.assertEqual(found['win: did not win'], [none, ten])
        self.assertEqual(found[tail[0]], ['0 of 2 (0%)', '2 of 2 (100%)'])
        kills = self.table(said, 'Old, plain', 'plain')[tail[0]]
        self.assertEqual(kills, ['0 of 5 (0%)', '5 of 5 (100%)'])
        self.assertEqual(found['Reason names another target'], ['-', '-'])
        # at a planeswalker with everything, and nothing at all in today
        found = self.table(said, 'Old, plain', 'plain')
        self.assertEqual(found['several: sent everything'][1], '20 of 20 (100%)')
        self.assertEqual(found['hold: sent nothing'][1], '0 of 17 (0%)')
        # each out of those that name one
        rows = self.read(out)
        mine = [r for r in rows if r['new'] and (r['mode'], r['format']) == ('plain', 'today')]
        for r, flag in zip(mine, (True, True, False)):
            r['reason_other'] = flag
        mine[0]['plan_other'] = False
        # sent nothing: no planeswalker was attacked, and the game was not won
        win = next(r for r in mine if r['label'] == 'win')
        win['picks'], win['command'] = [], []
        said = walkers.report(rows)
        found = self.table(said, 'New, plain', 'plain')
        self.assertEqual(found['Reason names another target'][0], '2 of 3 (67%)')
        self.assertEqual(found['Plan names another target'][0], '0 of 1 (0%)')
        self.assertEqual(found['win: did not win'][0], '1 of 10 (10%)')
        self.assertEqual(found['Threw away a certain win: answers'][0], '0 of 10 (0%)')
        self.assertRegex(said, r'(?m)^R1 rule')

    def test_order(self):
        model = Stand()
        out = os.path.join(self.folder(), 'out.jsonl')
        code, said = self.command(model, '--model', 'some', '--out', out)
        self.assertEqual(code, 0, said)
        self.make.assert_called_once_with(DEAD, 'some', 16384, 3000)
        self.assertIn('stand-in: 2610 answers to collect.', said)
        rows = self.read(out)
        self.assertEqual((len(rows), len(model.asked)), (2610, 2610))
        self.assertEqual({temp for _, temp in model.asked}, {0.3})
        for sample in range(1, 6):
            for i in range(4):
                fmt = FORMATS[(sample - 1 + i) % 4]
                asked = [c for c in self.cases if fmt in c.prompts]
                block, rows = rows[: len(asked)], rows[len(asked) :]
                self.assertEqual({(r['sample'], r['format']) for r in block}, {(sample, fmt)})
                self.assertEqual(
                    [(r['case'], r['mode'], r['new']) for r in block],
                    [(c.name, c.mode, c.new) for c in asked],
                )
        self.assertEqual(rows, [])
        first = self.read(out)[0]
        self.assertEqual(
            set(first),
            {
                'case',
                'format',
                'sample',
                'label',
                'mode',
                'new',
                'replies',
                'bad',
                'picks',
                'command',
                'reason',
                'plan',
                'strays',
                'theirs',
                'own_side',
                'ended',
                'seconds',
                'counts',
                'reason_other',
                'plan_other',
            },
        )

    def test_on_disk(self):
        out = os.path.join(self.folder(), 'out.jsonl')
        seen = []  # before each question, the lines in the file

        class Looks(Stand):
            def reply(look, system, prompt):
                seen.append(len(self.read(out)))
                return answer([1])

        code, said = self.command(Looks(), '--samples', '1', '--out', out)
        self.assertEqual(code, 0, said)
        self.assertEqual(seen, list(range(522)))

    def test_errors(self):
        out = os.path.join(self.folder(), 'out.jsonl')
        with self.built():
            self.stops_and_faults(out)
        self.faults_of_old_cases(out)

    def stopped(self, *texts, args=()):
        """The command stops with these words, and before the model is called."""
        code, said = self.command(Stand(), *args)
        self.assertEqual(code, 1, said)
        for text in texts:
            self.assertIn(text, said)
        self.make.assert_not_called()

    def stops_and_faults(self, out):
        for error, text in ((play.Lost, 'stopped answering'), (KeyboardInterrupt, 'stopped')):
            code, said = self.command(Stand(stop=600, error=error), '--out', out)
            self.assertEqual(code, 1)
            self.assertIn(text, said)
            self.assertIn('Unfinished: 600 of 2610 answers.', said)
            self.assertNotRegex(said, r'(?m)^R\d |passes|does not pass')
            self.assertIn('\nNew, with help\n', said)
            self.assertEqual(said.rstrip('\n').split('\n')[-2:], CLOSING)
            self.assertEqual(len(self.read(out)), 600)
            os.remove(out)
        # also with every decision asked once, an unfinished run has no verdicts
        code, said = self.command(Stand(stop=522), '--samples', '2')
        self.assertIn('Unfinished: 522 of 1044 answers.', said)
        self.assertNotRegex(said, r'(?m)^R\d |passes|does not pass')
        code, said = self.command(Stand(stop=0), '--out', out)
        self.assertEqual((code, os.path.exists(out)), (1, False))
        # and a report with one decision short, or one asked twice
        rows = self.rows(self.numbers())
        for some in (rows[:-1], rows + rows[:1]):
            self.assertNotRegex(walkers.report(some), r'(?m)^R\d |passes|does not pass')

        with open(out, 'w', encoding='utf-8') as f:
            f.write('kept')
        self.stopped(f'Cannot create {out}', args=('--out', out))
        with open(out, encoding='utf-8') as f:
            self.assertEqual(f.read(), 'kept')
        self.stopped('--samples must be at least 1.', args=('--samples', '0'))
        new = os.path.join(self.folder(), 'new.jsonl')
        self.broken_file(walkers, new)
        name = self.data['cases'][0]['name']
        wrong = self.sample(lambda d: d['cases'][0].update(label='player'))
        with mock.patch.object(walkers, 'SAMPLE', wrong):
            self.stopped(f'{name} is stored as player', args=('--out', new))
        for broken in (play.SYSTEM.replace('Reading the board:', ''), play.SYSTEM * 2):
            with mock.patch.object(play, 'SYSTEM', broken):
                self.stopped('Reading the board:')

        for deals in (3, 5):

            def powers(data):
                c = data['cases'][0]
                c['facts'][0] = c['facts'][0].replace('deals 4 ', f'deals {deals} ')

            with mock.patch.object(walkers, 'SAMPLE', self.sample(powers)):
                text = f'{name}: the powers on the menu add up to 4, not to {deals}'
                self.stopped(text, args=('--out', new))

        def unsaid(data):
            data['cases'][0]['facts'] = data['cases'][0]['facts'][1:]

        with mock.patch.object(walkers, 'SAMPLE', self.sample(unsaid)):
            self.stopped(f'{name}: ', 'Attacking with everything deals')
        self.assertFalse(os.path.exists(new))

    def broken_file(self, tool, out):
        path = os.path.join(self.folder(), 'gone.json')
        with mock.patch.object(tool, 'SAMPLE', path):
            self.stopped(path, 'missing', args=('--out', out))
            for text in ('{', '[]', '{"cases": [{}]}'):
                with open(path, 'w', encoding='utf-8') as f:
                    f.write(text)
                self.stopped(path, args=('--out', out))

    def faults_of_old_cases(self, out):
        new = os.path.join(self.folder(), 'new.jsonl')
        for tool in (several, advice):
            self.broken_file(tool, new)
        real = play.Seat.prompt
        first = self.cases[0].name
        for change, text in (
            (lambda t: t.replace('Worked out for you', 'Facts for you'), 'Worked out for you'),
            (
                lambda t: t.replace(
                    '\n\nWorked out',
                    '\n\nWorked out for you (exact, but ignores '
                    'tricks they may hold):\nx\n\nWorked out',
                ),
                'Worked out for you',
            ),
            (lambda t: t.replace('| opponent ', '| they have '), "opponent's life"),
            (
                lambda t: t.replace('\nBoard:\n', '\nBoard:\n| opponent 3 life\n'),
                "opponent's life",
            ),
        ):
            changed = lambda s, p, m: change(real(s, p, m))
            with mock.patch.object(play.Seat, 'prompt', changed):
                self.stopped(first, text, args=('--out', new))
        self.assertFalse(os.path.exists(new))

    def test_texts(self):
        lines = {RULE}
        for c in self.cases:
            old = set(c.prompts['today'].split('\n'))
            for prompt in c.prompts.values():
                lines |= set(prompt.split('\n')) - old
        self.assertGreater(len(lines), 50)
        for line in lines:
            self.assertNotRegex(line.lower(), ADVICE)
        with open(walkers.SAMPLE, encoding='utf-8') as f:
            text = f.read()
        self.assertNotRegex(
            text,
            r'(?i)/Users/|/home/|[a-z]:\\\\|https?://|www\.|\bsk-[a-z0-9]{8}|api[_-]?key|token=',
        )

    def test_script(self):
        script = os.path.join(ROOT, 'tools', 'walkers.py')
        with mock.patch.object(play, 'Model', return_value=Stand(stop=0)):
            with mock.patch.object(sys, 'argv', [script, '--url', DEAD]):
                with contextlib.redirect_stdout(io.StringIO()):
                    with self.assertRaises(SystemExit) as exit:
                        runpy.run_path(script, run_name='__main__')
        self.assertEqual(exit.exception.code, 1)


if __name__ == '__main__':
    unittest.main()
